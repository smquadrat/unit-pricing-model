"""Unit pricing and value check: what share of the buyer's savings does this quote take?

    streamlit run app.py

One question on one screen, then Assumptions, Seats and Method. Every number comes from the
unitpricing package. ui/ holds the look, the field registry and session state. Audits and
secondary analyses live in the README and the command line.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ui import theme as T
from ui.state import clear_all, current, load_values, render
from ui.unit_fields import (
    BY_KEY,
    FIELDS,
    LABEL_TO_PRODUCT,
    MAPS,
    PRODUCT_LABELS,
    build_data,
    defaults_for,
)
from unitpricing.analysis import sensitivity
from unitpricing.checks import run_checks
from unitpricing.compare import compare, crossover, sweep
from unitpricing.narrative import (
    CHECK_EVIDENCE,
    NO_SAVINGS,
    OVER,
    SEED_EVIDENCE,
    WITHIN,
    dollars,
    flip_line,
    flip_savings,
    hours_on_basis,
    money,
    pct0,
    pct1,
    result_line,
)
from unitpricing.scenario import ScenarioError, from_dict
from unitpricing.value import BASIS_PHRASES, LABELS, price_test, savings_by_source

ROOT = Path(__file__).parent
APP_NAME = "Unit pricing and value check"
SITE = "https://sebastianquadrat.com"
README = "https://github.com/smquadrat/unit-pricing-model#readme"
LINKS = [
    ("Model page", f"{SITE}/work/#unit-pricing"),
    ("Essay", f"{SITE}/writing/when-ai-does-the-work-price-the-work/"),
    ("Code on GitHub", "https://github.com/smquadrat/unit-pricing-model"),
    ("Deal review", "https://inference-cost-pricing.streamlit.app/?ref=unit-app"),
    ("Sales capacity", "https://sales-capacity-planning.streamlit.app/?ref=unit-app"),
]
PRODUCT_BLURB = {
    "sdk": "SDK generator: a developer-tools product that generates SDKs for a buyer’s API, priced per SDK with an "
    "endpoint allowance per SDK. Savings are the engineering hours the buyer would otherwise spend.",
    "doc": "Document extraction API: priced per document type with a pooled monthly page allowance. Savings are "
    "the hours spent keying pages by hand, less the review and setup the buyer still does.",
}
NEXT_STEP = {
    "sdk": "With real buyers, I would first measure how many support tickets typed SDKs actually prevent, from "
    "before-and-after ticket tags, since that one assumption carries most of the savings.",
    "document": "With real buyers, I would first take the pass rate and review minutes from the buyer’s own pilot, by "
    "document type, since net savings turn on them.",
}
# Inputs that multiply into one support-hours term: each moves savings by the same share.
SUPPORT_CHAIN = {"api_calls_per_month", "issues_per_million_calls", "hours_per_issue"}

st.set_page_config(page_title=APP_NAME, layout="wide")
st.html(T.CSS)


# Chart labels short enough for a phone. The full names stay in the text and the sensitivity rows.
SHORT = {
    "build": "Building SDKs",
    "maintenance": "Support issues",
    "onboarding": "Onboarding users",
    "spec_changes": "API change updates",
    "entry": "Keying by hand",
    "review": "Review cost",
    "setup": "Setup cost",
}


def plural(n: int, unit: Any) -> str:
    """The unit name for a count: 1 SDK, 3 SDKs."""
    return unit.primary if n == 1 else unit.primary_plural


def tier_limits(t: Any, unit: Any) -> str:
    """The fences of one tier in words, so every limit a buyer can hit is on screen."""
    parts = []
    if t.max_units:
        parts.append(f"{t.max_units} {unit.primary_plural if t.max_units > 1 else unit.primary}")
    if t.max_secondary:
        parts.append(f"{t.max_secondary:,.4g} {unit.secondary_plural}")
    return "Up to " + " and ".join(parts) if parts else "No limit"


def differs(a: Any, b: Any) -> bool:
    """True when an Assumptions-tab value has moved off its default. Floats compare with a tolerance, so clicking + then -
    on a 0.01 step never reports a change."""
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) > 1e-9
    return a != b


def show_table(df: pd.DataFrame) -> None:
    """A table on wide screens and one card per row on phones, so nothing clips at 390 px."""
    flat = df.reset_index()
    rows = [{str(k): str(v) for k, v in r.items()} for r in flat.to_dict("records")]
    st.html(T.table_and_cards(rows, [str(c) for c in flat.columns[1:]]))


def product_now() -> str:
    return LABEL_TO_PRODUCT.get(str(st.session_state.get("p")), "sdk")


# --------------------------------------------------------------------------
# Callbacks: every programmatic change runs here, before widgets are drawn
# --------------------------------------------------------------------------


def on_product() -> None:
    load_values(FIELDS, defaults_for(product_now()))


def on_reset_assumptions() -> None:
    load_values([f for f in FIELDS if f.where == "tab"], defaults_for(product_now()))


def on_reset() -> None:
    """Back to the first load: the default product and its values, written into every input so none keeps an edit."""
    clear_all()
    st.session_state["p"] = PRODUCT_LABELS["sdk"]
    load_values(FIELDS, defaults_for("sdk"))


FOOTER_NOTE = (
    "Structure follows a quoting and ROI model I built as a consultant to Stainless, rebuilt with synthetic prices and inputs."
)


def input_problem(product: str, v: dict[str, Any]) -> str | None:
    """A plain sentence when the inputs describe no buyer to price, naming the inputs by their labels."""
    if product == "sdk" and int(v["new"]) + int(v["existing"]) < 1:
        return "Set at least one SDK, new or already maintained."
    return None


def assumptions_tab(top_html: str, product: str, dflt: dict[str, Any], end_html: str = "") -> None:
    """Every value the product sets, editable, under the verdict or the message that replaces it. `end_html` repeats a
    message just above Reset, where a change near the bottom of the tab is made."""
    with tabs[1]:
        if not tabs[1].open:
            return
        st.html(top_html)
        st.html(
            T.note(
                "Each product sets these values for its buyer. Change any of them and the verdict above updates. "
                "Assumed value never counts toward the rule."
            )
        )
        for group in dict.fromkeys(f.group for f in FIELDS if f.where == "tab" and f.applies(product)):
            st.markdown(f"##### {group}")
            fs = [f for f in FIELDS if f.where == "tab" and f.group == group and f.applies(product)]
            for i in range(0, len(fs), 3):
                for col, f in zip(st.columns(3), fs[i : i + 3]):
                    render(f, dflt, col)
        if end_html:
            st.html(end_html)
        st.button("Reset these assumptions", on_click=on_reset_assumptions, key="reset_assumptions")


AFTER_FIX = "The verdict, numbers and charts come back as soon as these inputs can be priced together."


def stop_with(message: str, result_area: Any, product: str, dflt: dict[str, Any]) -> None:
    """Inputs that cannot be priced: say why where the result goes, keep every input on screen, then stop.
    Every tab says the same, so none is left blank."""
    box = T.problem_block(message, AFTER_FIX)
    with result_area:
        st.html(box)
    assumptions_tab(box, product, dflt, end_html=box)
    for later in (tabs[2], tabs[3]):
        with later:
            if later.open:
                st.html(T.problem_block(message, "This tab shows once the inputs can be priced together."))
    st.html(T.footer(FOOTER_NOTE, LINKS))
    st.stop()


@st.cache_data
def cached_checks() -> dict[str, Any]:
    return dict(run_checks().__dict__)


@st.cache_data
def cached_compare(data_json: str, link: float) -> dict[str, Any]:
    r = compare(from_dict(json.loads(data_json)), headcount_link=link)
    return {
        "schemes": {k: {"name": x.scheme, "out_of_line": x.out_of_line} for k, x in r["schemes"].items()},
        "seat_price": r["seat_price_per_month"],
    }


@st.cache_data
def cached_sweep(data_json: str) -> tuple[list[dict[str, float]], float | None]:
    runs = sweep(from_dict(json.loads(data_json)))
    rows = [{"link": r["headcount_link"], **{k: x.out_of_line for k, x in r["schemes"].items()}} for r in runs]
    return rows, crossover(runs)


# --------------------------------------------------------------------------
# Page
# --------------------------------------------------------------------------

st.html(T.header(APP_NAME, [LINKS[0], LINKS[2]]))
tabs = st.tabs(["Value check", "Assumptions", "Seats", "Method"], key="tab", on_change="rerun")

with tabs[0]:
    head_l, head_r = st.columns([2, 1], vertical_alignment="bottom")
    head_l.html(T.title(APP_NAME, "For a seller: what share of the buyer’s savings does this quote take?"))
    head_r.segmented_control(
        "Product",
        list(PRODUCT_LABELS.values()),
        default=PRODUCT_LABELS["sdk"],
        key="p",
        required=True,
        on_change=on_product,
        label_visibility="collapsed",
    )
    product = product_now()
    dflt = defaults_for(product)
    # First-year savings are the basis for the rule. The verdict also states the present-value share.
    basis = "first_year"
    st.html(T.note(PRODUCT_BLURB[product]))
    result_area = st.container()
    left, right = st.columns([1, 2], gap="medium")

    with left, st.container(border=True):
        derived_slot = st.empty()
        bench = [f for f in FIELDS if f.where == "bench" and f.applies(product)]
        values: dict[str, Any] = {}
        for group, tag in (("Deal", ""), ("Buyer’s work", "the buyer’s own figures")):
            st.html(T.group_label(group, tag))
            fs = [f for f in bench if f.group == group]
            for f in fs:
                values[f.key] = render(f, dflt)
        fixed_slot = st.empty()
        st.button("Reset", on_click=on_reset, width="stretch")

    for f in FIELDS:
        if f.key not in values:
            values[f.key] = current(f, dflt)

    def _n(x: Any) -> str:
        return f"{float(x):,g}"

    fixed_phrases = {
        "calls": lambda x: f"{_n(x)}M API calls a month",
        "hpi": lambda x: f"{_n(x)} hour{'' if float(x) == 1 else 's'} per support issue",
        "users": lambda x: f"{_n(x)} developer users",
        "review": lambda x: f"{_n(x)} minute{'' if float(x) == 1 else 's'} to review a flagged page",
    }
    shown_fixed = [
        fixed_phrases[f.key](values[f.key]) for f in FIELDS if f.key in fixed_phrases and f.where == "tab" and f.applies(product)
    ]
    fixed_slot.html(T.note("Set for this example: " + ", ".join(shown_fixed) + ". Change these and more on the Assumptions tab."))

    problem = input_problem(product, values)
    if problem:
        stop_with(problem, result_area, product, dflt)
    data = build_data(product, values)
    try:
        s = from_dict(data)
    except ScenarioError:
        stop_with("These inputs cannot be priced together. Undo the last change or press Reset.", result_area, product, dflt)

    rule = s.price_book.max_price_share
    q = s.quote()
    v = s.value()
    test = price_test(q.annual, v, basis, rule)
    line = result_line(s, q, v, basis, rule)
    flip = flip_line(s, q, v, basis, rule)
    unit = s.units
    b = s.effective_buyer
    phrase = BASIS_PHRASES[basis]

    changed = [f for f in FIELDS if f.where == "tab" and f.key in dflt and differs(values.get(f.key), dflt[f.key])]
    n_changed = f" · {len(changed)} assumption{'s' if len(changed) > 1 else ''} changed" if changed else ""
    # The rule is spelled out above the verdict, so the label line only says when the example has been changed.
    settings = n_changed.lstrip(" ·")
    settings_short = settings
    hrs = hours_on_basis(v, basis)
    hours_note = f"year one: {hrs:,.0f} hours × {dollars(b.cost_per_hour)}"
    if s.kind == "sdk":
        derived = (
            f"{s.units_needed} {plural(s.units_needed, s.units)}, each covering the API’s {s.secondary_used:,.4g} endpoints. "
            f"Tiers this buyer may use: {', '.join(s.allowed_tiers())}."
        )
    else:
        derived = (
            f"{s.units_needed} document types sharing {s.secondary_used:,.4g} thousand pages a month. "
            f"Tiers this buyer may use: {', '.join(s.allowed_tiers())}."
        )
    derived_slot.html(T.derived(derived))

    src = savings_by_source(v, basis)
    lead = max(src, key=lambda k_: src[k_]) if src else None
    lead_share = src[lead] / test["savings"] if lead and test["savings"] > 0 else 0.0

    how_desk, how_phone = T.how_block(
        "The price rule",
        [
            f"A quote passes when it takes no more than {pct0(rule)} of the buyer’s first-year savings: the staff hours "
            "the product saves, valued at the buyer’s hourly cost. Revenue the buyer might gain never counts. "
            f"<b>{WITHIN}:</b> at or under {pct0(rule)}. <b>{OVER}:</b> above it. <b>{NO_SAVINGS}:</b> these inputs "
            "save the buyer nothing. <b>Tier not allowed:</b> the buyer needs more than the chosen tier covers.",
        ],
    )
    with result_area:
        # One element, so the page adds no gap between the parts (the phone copy of the rule is hidden on desktop).
        st.html(
            how_desk
            + T.result_block(line.chip, line.tone, line.sentence, flip, settings, line.detail, settings_short)
            + how_phone
        )

    with right:
        fence = s.fence(q.tier)
        allowed_note = "a year"
        st.html(
            T.kpi_grid(
                [
                    ("Annual quote", dollars(q.annual), f"{q.units} {plural(q.units, unit)} on {q.tier}", bool(fence)),
                    ("Modeled savings", money(test["savings"]), hours_note, False),
                    (
                        "Quote as a share",
                        pct1(test["share"]) if test["has_savings"] else "No savings",
                        f"rule {pct0(rule)}",
                        not test["passes"],
                    ),
                    ("Price the rule allows", money(test["allowed_price"]), allowed_note, False),
                ]
            )
        )
        # ---------------------------------------------------------------- how the quote is built, a year
        amt = {ln.step: ln.amount for ln in q.lines}
        build = [
            (f"Base price, {q.units} {plural(q.units, unit)}", amt[2] * 12, "absolute"),
            ("Volume discount", (amt[3] - amt[2]) * 12, "relative"),
            (f"Overage, extra {unit.secondary_plural}", (amt[4] - amt[3]) * 12, "relative"),
            ("Platform fee", amt[6] - amt[5], "relative"),
            ("Add-ons", amt[7] - amt[6], "relative"),
            ("Annual quote", q.annual, "total"),
        ]
        build = [x for x in build if x[2] != "relative" or abs(x[1]) >= 0.5]

        st.html(
            T.chart_title(
                "How the quote is built",
                f"{q.tier} tier, a year. Steps 1 to 7 are on the Method tab.",
            )
        )
        qf = go.Figure(
            go.Waterfall(
                orientation="h",
                y=[x[0] for x in build],
                x=[x[1] for x in build],
                measure=[x[2] for x in build],
                text=(build_labels := T.waterfall_labels([x[1] for x in build], [x[2] for x in build], exact=True)),
                textposition="outside",
                textfont=dict(color=T.INK),
                connector=dict(line=dict(color=T.RULE, width=1)),
                increasing=dict(marker=dict(color=T.GREY)),
                decreasing=dict(marker=dict(color=T.LIGHT)),
                totals=dict(marker=dict(color=T.INK)),
                hovertemplate="%{y}: %{x:$,.0f}<extra></extra>",
                cliponaxis=False,
                showlegend=False,
            )
        )
        T.base_layout(qf, height=60 + 30 * len(build), showlegend=False)
        qf.update_yaxes(autorange="reversed", showgrid=False)
        # Room for the exact-dollar labels past the longest bar, a phone with long step names included.
        q_hi = max(q.annual, build[0][1], 1.0) * 1.6
        q_step = 10 ** math.floor(math.log10(q_hi / 2))
        while q_hi / q_step > 5:
            q_step *= 2
        q_ticks = [i * q_step for i in range(0, math.floor(q_hi / q_step) + 1)]
        qf.update_xaxes(
            range=[0, q_hi],
            tickvals=q_ticks,
            ticktext=T.tick_labels(q_ticks, build_labels),
            tickangle=0,
            title=T.axis_title("Dollars a year"),
        )
        qf.update_layout(margin=dict(t=4, b=4))
        st.plotly_chart(qf, config=T.PLOT_CONFIG, width="stretch", key="quote_build")
        st.html('<div class="wb-hr"></div>')

        quote_basis = test["quote_on_basis"]
        allowed_line = rule * test["savings"]
        quote_text = money(quote_basis)  # the share is in the box above
        key = ""
        if s.kind == "document":
            st.html(
                T.chart_title(
                    "Net savings in the first year, against the quote",
                    "Keying time removed, less the review and setup the buyer still does.",
                )
            )
            steps = [
                (SHORT["entry"], src.get("entry", 0.0), "relative"),
                (SHORT["review"], src.get("review", 0.0), "relative"),
                (SHORT["setup"], src.get("setup", 0.0), "relative"),
                ("Net savings", test["savings"], "total"),
            ]
            fig = go.Figure(
                go.Waterfall(
                    orientation="h",
                    y=[x[0] for x in steps],
                    x=[x[1] for x in steps],
                    measure=[x[2] for x in steps],
                    text=(step_labels := T.waterfall_labels([x[1] for x in steps], [x[2] for x in steps])),
                    textposition="outside",
                    textfont=dict(color=T.INK),
                    connector=dict(line=dict(color=T.RULE, width=1)),
                    increasing=dict(marker=dict(color=T.GREY)),
                    decreasing=dict(marker=dict(color=T.LIGHT)),
                    totals=dict(marker=dict(color=T.MUTED)),
                    hovertemplate="%{y}: %{x:$,.0f}<extra></extra>",
                    cliponaxis=False,
                    showlegend=False,
                )
            )
            fig.add_trace(
                go.Bar(
                    y=["The quote"],
                    x=[quote_basis],
                    orientation="h",
                    marker_color=T.INK,
                    text=[quote_text],
                    textposition="outside",
                    cliponaxis=False,
                    showlegend=False,
                    hovertemplate="The quote: %{x:$,.0f}<extra></extra>",
                )
            )
            top = max(src.get("entry", 0.0), quote_basis, allowed_line) * 1.3
            run = [src.get("entry", 0.0), src.get("entry", 0.0) + src.get("review", 0.0), test["savings"]]
            lo = min(0.0, *run) * 1.15
            T.base_layout(fig, height=250, showlegend=False)
            fig.update_yaxes(autorange="reversed", showgrid=False)
        else:
            st.html(
                T.chart_title(
                    "Savings by source in the first year, against the quote",
                    "Hours the buyer’s engineers would otherwise spend, valued at their cost."
                    + (f" {LABELS[lead]} is {pct0(lead_share)} of the total." if lead and test["savings"] > 0 else ""),
                )
            )
            # The same waterfall as document extraction: each source starts where the last ended, then the total.
            order = sorted(src, key=lambda k: src[k], reverse=True)
            steps = [(SHORT[k], src[k], "relative") for k in order] + [("Modeled savings", test["savings"], "total")]
            fig = go.Figure(
                go.Waterfall(
                    orientation="h",
                    y=[x[0] for x in steps],
                    x=[x[1] for x in steps],
                    measure=[x[2] for x in steps],
                    text=(step_labels := T.waterfall_labels([x[1] for x in steps], [x[2] for x in steps])),
                    textposition="outside",
                    textfont=dict(color=T.INK),
                    connector=dict(line=dict(color=T.RULE, width=1)),
                    increasing=dict(marker=dict(color=T.GREY)),
                    decreasing=dict(marker=dict(color=T.LIGHT)),
                    totals=dict(marker=dict(color=T.MUTED)),
                    hovertemplate="%{y}: %{x:$,.0f}<extra></extra>",
                    cliponaxis=False,
                    showlegend=False,
                )
            )
            fig.add_trace(
                go.Bar(
                    y=["The quote"],
                    x=[quote_basis],
                    orientation="h",
                    marker_color=T.INK,
                    text=[quote_text],
                    textposition="outside",
                    cliponaxis=False,
                    showlegend=False,
                    hovertemplate="The quote: %{x:$,.0f}<extra></extra>",
                )
            )
            top = max(test["savings"], quote_basis, allowed_line) * 1.3
            lo = 0.0
            T.base_layout(fig, height=250, showlegend=False)
            fig.update_yaxes(autorange="reversed", showgrid=False)
        if test["has_savings"]:
            f_s = flip_savings(q.annual, v, basis, rule)
            show_flip = f_s is not None and not fence and f_s[0] < top
            # The left label reads leftward from its line and the right one rightward, so they never overlap.
            flip_left = show_flip and f_s is not None and f_s[0] <= allowed_line
            # Near the right edge the label reads leftward from its line too, as long as it clears the other label.
            near_edge = show_flip and f_s is not None and f_s[0] > 0.7 * top and allowed_line < 0.42 * top
            fig.add_vline(x=allowed_line, line=dict(color=T.MUTED, width=1.2, dash="dash"))
            fig.add_annotation(
                x=allowed_line,
                y=1.0,
                yref="paper",
                text=f" {pct0(rule)} of savings ",
                showarrow=False,
                font=dict(color=T.MUTED, size=12),
                xanchor="left" if flip_left or not show_flip else "right",
                yanchor="bottom",
            )
            if show_flip and f_s is not None:
                fig.add_vline(x=f_s[0], line=dict(color=T.RULE, width=1, dash="dot"))
                fig.add_annotation(
                    x=f_s[0],
                    y=1.0,
                    yref="paper",
                    text=f" Quote hits the rule at {money(f_s[0])} ",
                    showarrow=False,
                    font=dict(color=T.MUTED, size=12),
                    xanchor="right" if flip_left or near_edge else "left",
                    yanchor="bottom",
                )
        fig.update_layout(margin=dict(t=30, b=4))
        hi = max(top, 1.0)
        step = 10 ** math.floor(math.log10(hi / 2))
        while hi / step > 5:
            step *= 2
        ticks = [i * step for i in range(math.ceil(lo / step), math.floor(hi / step) + 1)]
        # Uppercase K and M, like every other number in the app.
        fig.update_xaxes(
            range=[lo, hi],
            tickvals=ticks,
            ticktext=T.tick_labels(ticks, step_labels),
            tickangle=0,
            title=T.axis_title("Dollars, first year"),
        )
        # Phones get the same chart without the flip marker: its label would collide with the rule's, and the
        # verdict above already gives that figure.
        with st.container(key="desk_savings"):
            st.plotly_chart(fig, config=T.PLOT_CONFIG, width="stretch", key="savings_desk")
        phone_fig = go.Figure(fig)
        phone_fig.layout.annotations = [a for a in phone_fig.layout.annotations if "of savings" in str(a.text)]
        phone_fig.layout.shapes = [sh for sh in phone_fig.layout.shapes if sh.line.dash == "dash"]
        with st.container(key="phone_savings"):
            st.plotly_chart(phone_fig, config=T.PLOT_CONFIG, width="stretch", key="savings_phone")
        if key:
            st.html(key)
        assumed_label = "faster processing" if s.kind == "document" else "faster user growth"
        st.html(T.note(f"Revenue the buyer might gain from {assumed_label} never counts toward the rule. Method shows it."))

    # ---------------------------------------------------------------- what moves savings
    st.html('<div class="wb-hr"></div>')
    st.markdown(f"#### Which inputs move {phrase}")
    swings_all = sensitivity(b, 0.10, basis)
    swings = [w for w in swings_all if max(abs(w.low_change), abs(w.high_change)) > 1e-9]
    if not swings or swings[0].base_npv == 0:
        st.info("No modeled savings with these inputs, so there is nothing to move.")
    else:
        base = swings[0].base_npv
        # Traffic, issue rate and hours per issue multiply into one support term, so they move savings identically.
        chain = [w for w in swings if w.field in SUPPORT_CHAIN]
        same = len(chain) > 1 and max(w.high_change for w in chain) - min(w.high_change for w in chain) < 1e-9
        # Inputs that are not on the first screen are marked, so nobody looks for a control that isn't there.
        on_screen = {
            path.split(".")[-1] for k_, (path, _) in MAPS[product].items() if k_ in BY_KEY and BY_KEY[k_].where == "bench"
        }
        rows_s = []
        for w in swings:
            if same and w.field in SUPPORT_CHAIN:
                if w is chain[0]:
                    rows_s.append(
                        (
                            "Support work: calls × issue rate × hours per issue · calls and hours on Assumptions tab",
                            w.low_change,
                            w.high_change,
                        )
                    )
                continue
            rows_s.append((w.label + ("" if w.field in on_screen else " · Assumptions tab"), w.low_change, w.high_change))
        rows_s = rows_s[:5]  # the five that move savings most

        def swing_text(x_: float) -> str:
            return f"{x_:+.1%} ({'+' if x_ >= 0 else '−'}{money(abs(x_) * base)})".replace("-", "−") if x_ else ""

        st.html(T.legend([("Input 10% lower", T.LIGHT), ("Input 10% higher", T.MUTED)]))
        rows_html = [(name, lo_, swing_text(lo_), hi_, swing_text(hi_)) for name, lo_, hi_ in rows_s]
        st.html(T.swing_rows(rows_html, T.LIGHT, T.MUTED))
        chain_note = ""
        if same and s.kind == "sdk":
            share = src.get("maintenance", 0.0) / test["savings"] if test["savings"] else 0.0
            chain_note = f" API calls, issue rate and hours per issue multiply, so they share one bar ({pct0(share)} of savings)."
        st.caption(
            f"Change in {phrase} ({money(base)}) when each input moves 10%. Counts such as {unit.primary_plural} move by "
            f"one, so their bars can run longer. Inputs marked Assumptions tab can be changed on that tab.{chain_note}"
        )
    st.html(T.note(NEXT_STEP[s.kind]))

# --------------------------------------------------------------------------
# Assumptions: every value set for the product, editable, with the verdict on top
# --------------------------------------------------------------------------

assumptions_tab(T.result_block(line.chip, line.tone, line.sentence, "", settings, line.detail, settings_short), product, dflt)

# --------------------------------------------------------------------------
# Other tabs: rendered only when open
# --------------------------------------------------------------------------

with tabs[2]:
    if tabs[2].open:
        # The comparison runs on the SDK generator, whichever product the first tab shows.
        se = SEED_EVIDENCE
        st.markdown("#### Per SDK against per engineer seat")
        st.markdown(
            f"Seats count engineers on the buyer’s API team, but the savings come from the work the SDKs do. On "
            f"{se['buyers']:,.0f} random buyers priced three ways that raise the same revenue, per-SDK pricing "
            "leaves fewer buyers paying a share of savings far from the median, unless headcount tracks API usage "
            f"very closely. A buyer is **out of line** when its price takes more than double the median buyer’s "
            "share of savings or less than half of it."
        )
        if s.kind != "sdk":
            st.html(T.note("This comparison uses the SDK generator example, since engineer seats only make sense there."))
        dj = json.dumps(data if s.kind == "sdk" else build_data("sdk", defaults_for("sdk")))
        link = 0.6
        r = cached_compare(dj, link)
        rows_s, cross = cached_sweep(dj)
        r_cross = cached_compare(dj, cross) if cross is not None else None
        fig = go.Figure()
        for k, color, name in (
            ("seat", T.INK, "Per engineer seat"),
            ("per_sdk", T.GREY, "Per SDK"),
            ("layered", T.LIGHT, "Per SDK plus traffic"),
        ):
            fig.add_scatter(
                x=[x["link"] for x in rows_s],
                y=[x[k] for x in rows_s],
                name=name,
                mode="lines+markers",
                line=dict(color=color, width=2.5),
            )
        # The default's label sits left of its line and the catch-up label right of its, so they never meet.
        for x_, txt, pos in (
            (link, f"This example: {link:g}", "top left"),
            (cross, f"Seats catch up: {cross:g}" if cross else "", "top right"),
        ):
            if x_ is None:
                continue
            fig.add_vline(
                x=x_,
                line=dict(color=T.MUTED, width=1.5, dash="dash"),
                annotation_text=txt,
                annotation_position=pos,
                annotation_font=dict(color=T.MUTED, size=12),
            )
        # Legend under the axis title, and headroom above the lines so the dashed-line labels sit clear of them.
        T.base_layout(fig, height=340, legend=dict(orientation="h", y=-0.42, x=0))
        fig.update_layout(margin=dict(t=30, b=10))
        top = max(max(x[k] for x in rows_s) for k in ("seat", "per_sdk", "layered"))
        fig.update_yaxes(tickformat=".0%", range=[0, top * 1.3], title=T.axis_title("Buyers priced out of line"))
        # Two lines, so the title fits at phone width.
        fig.update_xaxes(title=T.axis_title("How closely engineering headcount<br>tracks API usage (correlation, 0 to 1)"))
        st.html(
            T.chart_title(
                "Buyers out of line, by how closely headcount follows API usage",
                f"One random sample of {se['buyers']:,.0f} buyers. Dashed lines mark this example and where seats catch up.",
            )
        )
        st.plotly_chart(fig, config=T.PLOT_CONFIG, width="stretch")
        names = {"seat": "Per engineer seat", "per_sdk": "Per SDK", "layered": "Per SDK plus traffic"}
        show_table(
            pd.DataFrame(
                {
                    "Scheme": [names[k] for k in ("layered", "per_sdk", "seat")],
                    f"Out of line at {link:g}": [pct1(r["schemes"][k]["out_of_line"]) for k in ("layered", "per_sdk", "seat")],
                    **(
                        {f"At {cross:g}": [pct1(r_cross["schemes"][k]["out_of_line"]) for k in ("layered", "per_sdk", "seat")]}
                        if r_cross is not None and cross is not None
                        else {}
                    ),
                    f"Range over {se['seeds']:.0f} samples at {link:g}": [
                        f"{pct0(se['layered_low'])} to {pct0(se['layered_high'])}",
                        f"{pct0(se['per_sdk_low'])} to {pct0(se['per_sdk_high'])}",
                        f"{pct0(se['seat_low'])} to {pct0(se['seat_high'])}",
                    ],
                }
            ).set_index("Scheme")
        )
        st.caption(
            (f"Seats catch up once the correlation reaches {cross:g}. " if cross is not None else "")
            + f"The ranking holds in {se['ranking_holds']:.0f} of {se['seeds']:.0f} "
            "random samples. The traffic layer charges per million API calls and raises 30% of revenue, but an SDK vendor "
            "cannot meter it: generated SDKs call the buyer’s own API and never touch the vendor’s servers. In practice it "
            "would be a band the buyer reports. These buyers are built on the premise that savings come from the "
            "work, so the comparison shows how pricing behaves under that premise and cannot test it."
        )

with tabs[3]:
    if tabs[3].open:
        ev = cached_checks()
        ce = CHECK_EVIDENCE
        iso = (
            "changing assumed revenue never moved modeled savings"
            if ev["isolation_max_change"] < 0.005
            else f"assumed revenue moved modeled savings by at most ${ev['isolation_max_change']:,.2f}"
        )
        st.markdown(f"#### The quote: {q.units} {plural(q.units, unit)} on {q.tier}, in seven steps")
        rows, prev = [], 0.0
        for ln in q.lines:
            if ln.step == 2:
                change = f"× {q.units}"
            elif ln.step == 5:
                change = "× 12"
            elif ln.step == 1:
                change = dollars(ln.amount)
            else:
                d = ln.amount - prev
                change = f"{'+' if d >= 0 else '−'}{dollars(abs(d))}"
            rows.append({"Step": str(ln.step), "What": ln.label, "Change": change, "Running total": dollars(ln.amount)})
            prev = ln.amount
        show_table(pd.DataFrame(rows).set_index("Step"))
        bands = " · ".join(f"{bd.rate:.0%} from unit {bd.min_units}" for bd in s.price_book.discount_bands)
        tier = next(t for t in s.price_book.tiers if t.name == q.tier)
        if unit.pooled:
            pool = tier.included_secondary * q.units
            over = max(0.0, s.secondary_used - pool)
            allowance = (
                f"{q.tier} includes {tier.included_secondary:,.4g} {unit.secondary_plural} per {unit.primary}, pooled: "
                f"{pool:,.4g} {unit.secondary_plural} for {q.units} {plural(q.units, unit)}"
                + (
                    f", so {over:,.4g} more {unit.secondary_plural} are billed as overage."
                    if over > 0
                    else ", which covers this buyer."
                )
            )
        else:
            over = max(0.0, s.secondary_used - tier.included_secondary)
            allowance = f"{q.tier} includes {tier.included_secondary:,.4g} {unit.secondary_plural} per {unit.primary}" + (
                f". The API has {s.secondary_used:,.4g}, so each of the {q.units} {plural(q.units, unit)} carries "
                f"{over:,.4g} extra at {dollars(tier.overage_per_secondary)} per {unit.secondary} a month."
                if over > 0
                else ", which covers this API."
            )
        st.caption(
            f"{allowance} Steps 1 to 4 are monthly. The volume discount is graduated like tax brackets and applies to "
            f"the base price only ({bands})."
        )
        st.markdown("**Every tier for this buyer, before add-ons**")
        tier_rows = []
        for t in sorted(s.price_book.tiers, key=lambda t: s.quote(t.name, add_ons=()).annual):
            tq = s.quote(t.name, add_ons=())
            tt = price_test(tq.annual, v, basis, rule)
            why = s.fence(t.name)
            tier_rows.append(
                {
                    "Tier": t.name,
                    "Annual quote": dollars(tq.annual),
                    f"Share of {phrase}": pct1(tt["share"]) if tt["has_savings"] else "No savings",
                    "Limits": tier_limits(t, unit),
                    "May this buyer use it?": "Yes" if not why else f"No: {why}",
                }
            )
        show_table(pd.DataFrame(tier_rows).set_index("Tier"))
        st.caption(
            "A fence is what forces a buyer up: past it, the lower tier is not offered. Every price is synthetic and "
            "resembles no real price book."
        )

        st.markdown("#### How the value check works")
        st.markdown(
            "- **Modeled savings.** Hours the buyer’s staff would otherwise spend, month by month, valued at their cost "
            "per hour. SDK buyer: building SDKs, handling support issues, onboarding new users and updating SDKs after "
            "API changes. Document buyer: keying pages by hand, less reviewing flagged pages and setting up document "
            "types.\n"
            "- **First-year and present-value savings.** First year counts the build month and the next 12 months. "
            "Present value discounts every month of the value check to today. The quote is then compared as the "
            "present value of one payment at the start of each year.\n"
            "- **The rule.** A quote passes when it takes no more than the rule’s share of first-year savings. The "
            "price the rule allows is that share, per year. The verdict also gives the share of present-value "
            "savings.\n"
            f"- **Assumed value.** Revenue the buyer might gain is kept apart: {money(v.assumed_revenue_npv)} in "
            "present value for these inputs. It never counts toward the rule."
        )
        st.markdown("#### Choices built in")
        st.markdown(
            "- The price test counts staff time only, so revenue upside cannot rescue a weak price.\n"
            "- The rule uses first-year savings, so later growth cannot flatter an annual quote.\n"
            f"- The quote is per {unit.primary}, a unit both sides can count. A fairer unit the vendor cannot meter "
            "is not a usable price.\n"
            "- Volume discounts are graduated and never touch overage, so adding a unit never lowers the price."
        )
        st.markdown("#### What the checks show and what they do not")
        st.markdown(
            f"On {ce['sdk_buyers'] + ce['document_buyers']:,.0f} random buyers and {ce['quotes']:,.0f} random "
            f"quotes, {iso}, every quote "
            f"matched a plain-arithmetic recomputation, no buyer was offered a tier its fences exclude "
            f"({ev['fence_violations']} cases) and adding a unit, an endpoint or a page never lowered a quote. That tests the "
            "code. It cannot show whether these savings hold for a real buyer. The full audit, the probes behind the seat "
            f"comparison and the AI-coding rerun are in the [README]({README})."
        )
        st.markdown("#### Where the model stops")
        st.markdown(
            "- Hours saved are not cash saved unless the buyer redeploys or stops hiring those hours. The model values "
            "them at cost, the usual basis for an ROI case.\n"
            + (
                "- The support savings rest on how many tickets typed SDKs prevent, which these inputs assume.\n"
                if s.kind == "sdk"
                else "- The savings rest on the share of pages that pass without review, which these inputs assume.\n"
            )
            + f"- {NEXT_STEP[s.kind]}"
        )

st.html(T.footer(FOOTER_NOTE, LINKS))
