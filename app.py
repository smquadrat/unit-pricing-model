"""Unit pricing and value check: a workbench for testing a per-unit quote against a buyer's savings.

    streamlit run app.py

All numbers come from the unitpricing package. ui/ holds the look, the field registry and
session state. The model itself needs only the standard library.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ui import theme as T
from ui.state import current, load_values, render, share_url
from ui.unit_fields import (
    BY_KEY,
    FIELDS,
    LABEL_TO_PRODUCT,
    PRODUCT_LABELS,
    PRODUCTS,
    basis_key,
    build_data,
    defaults_for,
)
from unitpricing.agent import path as support_path
from unitpricing.analysis import sensitivity
from unitpricing.checks import run_checks
from unitpricing.compare import compare, crossover, probes, sweep
from unitpricing.narrative import (
    CHECK_EVIDENCE,
    SEED_EVIDENCE,
    dollars,
    flip_line,
    flip_savings,
    hours_on_basis,
    money,
    pct0,
    pct1,
    result_line,
    try_this,
)
from unitpricing.scenario import ScenarioError, from_dict
from unitpricing.summary import check_numbers, summary
from unitpricing.value import (
    AI_EFFECTS,
    AI_STUDY_LABELS,
    BASES,
    BASIS_LABELS,
    BASIS_PHRASES,
    LABELS,
    payment_factor,
    price_test,
    savings_by_source,
)

ROOT = Path(__file__).parent
APP_NAME = "Unit pricing and value check"
SITE = "https://sebastianquadrat.com"
LINKS = [
    ("Model page", f"{SITE}/work/#unit-pricing"),
    ("Essay", f"{SITE}/writing/when-ai-does-the-work-price-the-work/"),
    ("Code on GitHub", "https://github.com/smquadrat/unit-pricing-model"),
    ("Deal review", "https://inference-cost-pricing.streamlit.app/?ref=unit-app"),
    ("Sales capacity", "https://sales-capacity-planning.streamlit.app/?ref=unit-app"),
]
SHADES = [T.MUTED, T.GREY, T.LIGHT, T.SOFT]

st.set_page_config(page_title=APP_NAME, layout="wide")
st.html(T.CSS)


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
    st.session_state.pop("undo", None)
    load_values(FIELDS, defaults_for(product_now()))


def on_reset() -> None:
    st.session_state.pop("undo", None)
    load_values(FIELDS, defaults_for(product_now()))


def on_try(key: str, value: float, old: float) -> None:
    st.session_state["undo"] = (key, old)
    load_values([BY_KEY[key]], {key: value})


def on_undo() -> None:
    key, old = st.session_state.pop("undo")
    load_values([BY_KEY[key]], {key: old})


@st.cache_data
def cached_checks() -> dict[str, Any]:
    return dict(run_checks().__dict__)


@st.cache_data
def cached_compare(data_json: str, link: float) -> dict[str, Any]:
    s = from_dict(json.loads(data_json))
    r = compare(s, headcount_link=link)
    return {
        "schemes": {k: {"name": x.scheme, "out_of_line": x.out_of_line, "rank": x.rank_correlation,
                        "median": x.median_price_share, "gini": x.gini} for k, x in r["schemes"].items()},
        "seat_price": r["seat_price_per_month"],
    }


@st.cache_data
def cached_sweep(data_json: str) -> tuple[list[dict[str, float]], float | None]:
    runs = sweep(from_dict(json.loads(data_json)))
    rows = [{"link": r["headcount_link"], **{k: x.out_of_line for k, x in r["schemes"].items()}} for r in runs]
    return rows, crossover(runs)


@st.cache_data
def cached_probes(data_json: str, link: float) -> list[dict[str, Any]]:
    return probes(from_dict(json.loads(data_json)), link=link)


# --------------------------------------------------------------------------
# Page
# --------------------------------------------------------------------------

st.html(T.header(APP_NAME, LINKS))
tabs = st.tabs(["Value check", "Quote build-up", "What moves the savings", "Seats or units", "Buyer summary",
                "Method"])

with tabs[0]:
    head_l, head_r = st.columns([2, 1], vertical_alignment="bottom")
    head_l.html(
        T.title(
            APP_NAME,
            "For a seller setting or defending a price. Quote in a unit the buyer already counts, value the hours "
            "the buyer’s staff would otherwise spend and test the quote against a rule: no more than half of "
            "modeled savings.",
        )
    )
    head_r.segmented_control(
        "Product",
        list(PRODUCT_LABELS.values()),
        default=PRODUCT_LABELS["sdk"],
        key="p",
        bind="query-params",
        on_change=on_product,
        label_visibility="collapsed",
    )
    product = product_now()
    dflt = defaults_for(product)
    b_l, b_r = st.columns([1, 2.2], vertical_alignment="center")
    b_l.segmented_control(
        "Savings basis",
        [BASIS_LABELS[x] for x in BASES],
        default=BASIS_LABELS["first_year"],
        key="basis",
        bind="query-params",
        label_visibility="collapsed",
    )
    basis = basis_key(st.session_state.get("basis"))
    result_area = st.container()
    left, right = st.columns([1, 2], gap="medium")

    with left, st.container(border=True):
        bench = [f for f in FIELDS if f.where == "bench" and f.applies(product)]
        values: dict[str, Any] = {}
        for group, tag in (("Deal", ""), ("Buyer's work", "the buyer’s own figures")):
            st.html(T.group_label(group, tag))
            fs = [f for f in bench if f.group == group]
            for i in range(0, len(fs), 2):
                cols = st.columns(2)
                for col, f in zip(cols, fs[i : i + 2]):
                    values[f.key] = render(f, dflt, col)
        bt1, bt2 = st.columns(2)
        open_dialog = bt1.button("All assumptions", width="stretch")
        bt2.button("Reset", on_click=on_reset, width="stretch")
        derived_slot = st.empty()

    for f in FIELDS:
        if f.key not in values:
            values[f.key] = current(f, dflt)

    data = build_data(product, values)
    try:
        s = from_dict(data)
    except ScenarioError as exc:
        st.error(f"Check this input: {exc}")
        st.stop()

    rule = s.price_book.max_price_share
    q = s.quote()
    v = s.value()
    test = price_test(q.annual, v, basis, rule)
    line = result_line(s, q, v, basis, rule)
    flip = flip_line(s, q, v, basis, rule)
    stress = try_this(s, q, basis, rule, values)
    unit = s.units
    b = s.effective_buyer
    phrase = BASIS_PHRASES[basis]
    # Desktop only: on phones the result label already names the basis and the rule.
    b_r.html(T.note(f"Pick the savings basis. The rule: a quote may take up to {pct0(rule)} of modeled savings. "
                    "Each product starts from its own defaults.", desk_only=True))

    settings = (
        f"Basis: {phrase} · rule {pct0(rule)} · {b.months}-month value check · "
        f"{b.discount_rate_per_month * 100:g}% a month discount rate"
    )
    settings_short = f"{BASIS_LABELS[basis]} · {pct0(rule)} rule"
    hrs = hours_on_basis(v, basis)
    if basis == "first_year":
        hours_note = f"{hrs:,.0f} hours in year one × {dollars(b.cost_per_hour)}"
    elif basis == "average_year":
        hours_note = f"{hrs:,.0f} hours a year × {dollars(b.cost_per_hour)}"
    else:
        hours_note = f"{hrs:,.0f} hours over {b.months} months, discounted"
    derived_slot.html(
        T.derived(
            f"{s.units_needed} {unit.primary_plural} with {s.secondary_used:,.4g} {unit.secondary_plural}. "
            f"Tiers this buyer may use: {', '.join(s.allowed_tiers())}."
        )
    )

    with result_area:
        st.html(T.result_block(line.chip, line.tone, line.sentence, flip, settings, line.detail, settings_short))
        undo = st.session_state.get("undo")
        if undo is not None and values.get(undo[0]) != undo[1]:
            u1, u2 = st.columns([4, 1], vertical_alignment="center")
            key, old = undo
            u1.html(
                T.note(
                    f"{BY_KEY[key].label} changed from {old:g} to {values[key]:g} for this test. "
                    f"{phrase[0].upper()}{phrase[1:]} now come to {money(test['savings'])}. Undo or Reset puts it back."
                )
            )
            u2.button("Undo", on_click=on_undo, type="tertiary")
        else:
            # The stress test and the evidence line share a row, so the chart's axis clears the fold at 1280x800.
            t1, t2 = st.columns([1, 2.6], vertical_alignment="center")
            t1.button(
                stress.label,
                on_click=on_try,
                args=(stress.field, stress.value, values[stress.field]),
                help=stress.explains,
                type="tertiary",
            )
        evidence = T.note_with_detail(
            f"Checked on {CHECK_EVIDENCE['sdk_buyers'] + CHECK_EVIDENCE['document_buyers']:,.0f} random buyers, "
            f"{CHECK_EVIDENCE['quotes']:,.0f} random quotes and {SEED_EVIDENCE['seeds']:.0f} random seeds.",
            "The Method tab has the audit.",
        )
        (t2 if undo is None or values.get(undo[0]) == undo[1] else st).html(evidence)
        fence = s.fence(q.tier)
        st.html(
            T.kpi_grid(
                [
                    ("Annual quote", dollars(q.annual), f"{q.units} {unit.primary_plural} on {q.tier}", bool(fence)),
                    (f"Savings, {BASIS_LABELS[basis].lower()}", money(test["savings"]), hours_note, False),
                    (
                        "Quote as a share",
                        pct1(test["share"]) if test["has_savings"] else "No savings",
                        f"rule {pct0(rule)}",
                        not test["passes"],
                    ),
                    ("Price the rule allows", dollars(test["allowed_price"]), "a year, on this basis", False),
                ]
            )
        )

    with right:
        src = savings_by_source(v, basis)
        quote_basis = test["quote_on_basis"]
        allowed_line = rule * test["savings"]
        if s.kind == "document":
            st.html(T.chart_title(f"Net savings, {phrase}, against the quote",
                                  "Keying time removed, less the review and setup the buyer still does."))
            steps = [(LABELS["entry"], src.get("entry", 0.0), "relative"),
                     ("Less " + LABELS["review"].lower(), src.get("review", 0.0), "relative"),
                     ("Less " + LABELS["setup"].lower(), src.get("setup", 0.0), "relative"),
                     ("Net savings", test["savings"], "total")]
            fig = go.Figure(
                go.Waterfall(
                    orientation="h",
                    y=[x[0] for x in steps],
                    x=[x[1] for x in steps],
                    measure=[x[2] for x in steps],
                    text=[money(x[1]) for x in steps],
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
                    text=[f"{money(quote_basis)}, {pct1(test['share'])}" if test["has_savings"] else money(quote_basis)],
                    textposition="outside",
                    cliponaxis=False,
                    showlegend=False,
                    hovertemplate="The quote: %{x:$,.0f}<extra></extra>",
                )
            )
            top = max(src.get("entry", 0.0), quote_basis, allowed_line) * 1.3
            T.base_layout(fig, height=280, showlegend=False)
            fig.update_yaxes(autorange="reversed", showgrid=False)
        else:
            st.html(T.chart_title(f"Savings by source, {phrase}, against the quote",
                                  "Hours the buyer’s engineers would otherwise spend, valued at their cost."))
            fig = go.Figure()
            order = sorted(src, key=lambda k: src[k], reverse=True)
            for i, k in enumerate(order):
                fig.add_trace(
                    go.Bar(
                        y=["Modeled savings"],
                        x=[src[k]],
                        orientation="h",
                        name=f"{LABELS[k]} {money(src[k])}",
                        marker_color=SHADES[i % len(SHADES)],
                        marker_line=dict(color=T.WHITE, width=1),
                        hovertemplate=f"{LABELS[k]}: %{{x:$,.0f}}<extra></extra>",
                    )
                )
            fig.add_trace(
                go.Bar(
                    y=["The quote"],
                    x=[quote_basis],
                    orientation="h",
                    name="The quote",
                    marker_color=T.INK,
                    text=[f"{money(quote_basis)}, {pct1(test['share'])}" if test["has_savings"] else money(quote_basis)],
                    textposition="outside",
                    cliponaxis=False,
                    showlegend=False,
                    hovertemplate="The quote: %{x:$,.0f}<extra></extra>",
                )
            )
            top = max(test["savings"], quote_basis) * 1.15
            T.base_layout(fig, height=250, barmode="stack",
                          legend=dict(orientation="h", y=-0.25, x=0, font=dict(size=12), traceorder="normal"))
            fig.update_yaxes(autorange="reversed", showgrid=False)
        if test["has_savings"]:
            fig.add_vline(x=allowed_line, line=dict(color=T.MUTED, width=1.2, dash="dash"))
            fig.add_annotation(x=allowed_line, y=1.0, yref="paper", text=f" {pct0(rule)} of savings",
                               showarrow=False, font=dict(color=T.MUTED, size=12), xanchor="left", yanchor="bottom")
            f_s = flip_savings(q.annual, v, basis, rule)
            if f_s is not None and not fence and f_s[0] < top:
                fig.add_vline(x=f_s[0], line=dict(color=T.RULE, width=1, dash="dot"))
                fig.add_annotation(x=f_s[0], y=1.0, yref="paper", text=f" Flip: {money(f_s[0])}",
                                   showarrow=False, font=dict(color=T.MUTED, size=12), xanchor="left", yanchor="bottom")
        fig.update_layout(margin=dict(t=30))
        fig.update_xaxes(tickprefix="$", tickformat="~s", range=[min(0.0, src.get("review", 0.0)), top])
        st.plotly_chart(fig, config=T.PLOT_CONFIG, width="stretch")
        pv_note = (f" The quote bar is the present value of {b.months // 12} yearly payments "
                   f"({payment_factor(v, basis):.2f} times the annual quote)." if basis == "present_value" else "")
        assumed_label = "faster processing" if s.kind == "document" else "faster user growth"
        st.html(
            T.note(
                f"Assumed value from {assumed_label}, kept apart and outside the rule: "
                f"{money(v.assumed_revenue_npv)} in present value.{pv_note}"
            )
        )
        with st.expander("Show as table"):
            st.dataframe(
                pd.DataFrame(
                    {"Source": [LABELS[k] for k in src] + ["Net savings", "The quote"],
                     BASIS_LABELS[basis]: [dollars(x) for x in src.values()] + [dollars(test["savings"]),
                                                                                dollars(quote_basis)]}
                ),
                hide_index=True,
                width="stretch",
            )

    st.html('<div class="wb-hr"></div>')
    s1, s2, s3 = st.columns([1.1, 1.2, 1], gap="large")
    s1.html(
        T.strip_flow(
            [
                f"Quote from the price book per {unit.primary}",
                "Count the hours the buyer’s staff would otherwise spend",
                "Value them at the buyer’s staff cost",
                "Keep assumed revenue apart",
                "Test the quote against the rule on the chosen basis",
            ]
        )
    )
    ev = cached_checks()
    se = SEED_EVIDENCE
    buyers_n = CHECK_EVIDENCE["sdk_buyers"] + CHECK_EVIDENCE["document_buyers"]
    checked = [
        f"Assumed revenue is isolated: on {buyers_n:,.0f} random buyers, changing it moved modeled savings and the "
        f"price test by ${ev['isolation_max_change']:,.0f}.",
        "First year, average year and present value come from the same monthly hours. Each is recomputed in a "
        "separate loop and matches, and the quote is compared on the same basis.",
    ]
    if s.kind == "document":
        checked.append(
            f"Net savings fall steadily as fewer pages pass without review: {CHECK_EVIDENCE['document_steps']:,.0f} "
            f"steps on random buyers, {ev['document_monotonic_violations']} exceptions."
        )
    else:
        checked.append(
            f"Seats or units: across {se['seeds']:.0f} random seeds the ranking never changes. Per-SDK pricing leaves "
            f"{pct0(se['per_sdk_low'])} to {pct0(se['per_sdk_high'])} of buyers out of line, against "
            f"{pct0(se['seat_low'])} to {pct0(se['seat_high'])} for seats."
        )
    checked.append(
        f"{CHECK_EVIDENCE['quotes']:,.0f} random quotes recomputed in plain arithmetic. Adding a unit or an endpoint "
        "never lowers a quote, and no buyer is offered a tier its fences exclude."
    )
    s2.html(T.strip_list("How it is checked", checked))
    choices = [
        "The price test counts staff time only. Revenue upside is shown apart and cannot rescue a weak price.",
        "Savings default to the first year, so later growth cannot flatter an annual quote. The result names any "
        "basis on which the quote fails.",
        "Review and setup hours are deducted from keying time, so the quote is not priced against full automation."
        if s.kind == "document"
        else "Per-SDK pricing is tested against seats because the unit has to be one both sides can see.",
        "Volume discounts are graduated and never touch overage, so adding a unit never lowers the price.",
    ]
    s3.html(T.strip_list("Choices built in", choices))
    st.html(
        T.production_line(
            "the buyer’s own pilot pass rate by document type, measured review minutes and monthly page volumes."
            if s.kind == "document"
            else "before-and-after support ticket tags to test the deflection share, measured onboarding time and "
            "real API change counts."
        )
    )

if open_dialog:

    @st.dialog("All assumptions", width="large", on_dismiss="rerun")
    def assumptions_dialog() -> None:
        bench_now = [f for f in FIELDS if f.where == "bench" and f.applies(product)]
        st.markdown("**Set on the workbench**")
        st.dataframe(
            pd.DataFrame({"Input": [f.label for f in bench_now], "Value": [str(values[f.key]) for f in bench_now]}),
            hide_index=True,
            width="stretch",
        )
        groups: list[str] = []
        for f in FIELDS:
            if f.where == "dialog" and f.applies(product) and f.group not in groups:
                groups.append(f.group)
        for group in groups:
            st.markdown(f"**{group}**")
            fs = [f for f in FIELDS if f.where == "dialog" and f.group == group and f.applies(product)]
            for i in range(0, len(fs), 3):
                cols = st.columns(3)
                for col, f in zip(cols, fs[i : i + 3]):
                    render(f, dflt, col)
        st.caption("Assumed value feeds only the assumed figure. It never moves modeled savings or the rule.")
        st.markdown("**Link to these inputs**")
        st.code(share_url(), language=None)
        st.caption("The link carries the product, the basis and the workbench inputs. Inputs set here are not in it.")
        if st.button("Done", type="primary"):
            st.rerun()

    assumptions_dialog()

# --------------------------------------------------------------------------
# Quote build-up
# --------------------------------------------------------------------------

with tabs[1]:
    st.markdown(f"#### {q.units} {unit.primary_plural} on {q.tier}, in seven steps")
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
    allowance = "shared across all" if unit.pooled else "for each of the"
    st.caption(
        f"Each tier includes an allowance of {unit.secondary_plural} {allowance} {unit.primary_plural}. Steps 1 to 4 "
        "are monthly. The volume discount is graduated, like tax brackets, and applies to the base price only."
    )
    st.markdown("#### Every tier for this buyer, cheapest first")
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
                "May this buyer use it?": "Yes" if not why else f"No: {why}",
            }
        )
    show_table(pd.DataFrame(tier_rows).set_index("Tier"))
    st.markdown("#### The price book and its fences")
    book_rows = []
    for t in s.price_book.tiers:
        fences = [x for x in (f"up to {t.max_units} {unit.primary_plural}" if t.max_units else "",
                              f"up to {t.max_secondary:,.4g} {unit.secondary_plural}" if t.max_secondary else "") if x]
        book_rows.append(
            {
                "Tier": t.name,
                f"Per {unit.primary} a month": dollars(t.base_per_unit),
                "Allowance": f"{t.included_secondary:,.4g} {unit.secondary_plural} per {unit.primary}",
                "Overage": f"{dollars(t.overage_per_secondary)} per {unit.secondary} a month",
                "Platform fee a year": dollars(t.platform_fee) if t.platform_fee else "None",
                "Fences": " and ".join(fences) or "None",
                "Add-ons, per unit a year": " · ".join(f"{k.replace('_', ' ')} {dollars(p)}" for k, p in t.add_ons.items())
                or "None",
            }
        )
    show_table(pd.DataFrame(book_rows).set_index("Tier"))
    bands = " · ".join(f"{bd.rate:.0%} from unit {bd.min_units}" for bd in s.price_book.discount_bands)
    st.caption(
        f"Volume discount: {bands}. Every price is synthetic and resembles no real price book. A fence is what "
        "forces a buyer up: past it, the lower tier is not offered. A pooled allowance is never worth more at the "
        "overage rate than the unit that brings it, so adding a unit cannot lower the price."
    )

# --------------------------------------------------------------------------
# What moves the savings
# --------------------------------------------------------------------------

with tabs[2]:
    st.markdown(f"#### Which inputs move {phrase}")
    step = st.slider("Move each input down and up by", 5, 50, 25, step=5, format="%d%%", key="step") / 100
    swings = sensitivity(b, step, basis)
    if not swings or swings[0].base_npv == 0:
        st.info("No modeled savings with these inputs, so there is nothing to move.")
    else:
        base = swings[0].base_npv
        labels = [w.label for w in swings][::-1]
        fig = go.Figure()
        fig.add_bar(y=labels, x=[w.low_change for w in swings][::-1], orientation="h", name="Input lower",
                    marker_color=T.LIGHT)
        fig.add_bar(y=labels, x=[w.high_change for w in swings][::-1], orientation="h", name="Input higher",
                    marker_color=T.MUTED)
        T.base_layout(fig, height=110 + 30 * len(labels), barmode="overlay",
                      legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0))
        fig.update_layout(margin=dict(t=40))
        fig.update_xaxes(tickformat="+.0%")
        st.plotly_chart(fig, config=T.PLOT_CONFIG, width="stretch")
        st.caption(
            f"Change in {phrase} ({money(base)} now). Counts such as the number of {unit.primary_plural} move by one. "
            "Inputs at zero are left out. The inputs at the top are the ones to confirm with the buyer first."
        )
    st.markdown("#### How far savings can fall before the quote breaks the rule")
    rows_be = []
    for bs in BASES:
        f_s = flip_savings(q.annual, v, bs, rule)
        tt = price_test(q.annual, v, bs, rule)
        rows_be.append(
            {
                "Basis": BASIS_LABELS[bs],
                "Modeled savings": money(tt["savings"]),
                "Quote on this basis": money(tt["quote_on_basis"]),
                "Share": pct1(tt["share"]) if tt["has_savings"] else "No savings",
                "Savings at which the quote meets the rule": money(f_s[0]) if f_s else "Not reached",
                "Change from today": f"{f_s[1] * 100:+.0f}%" if f_s else "",
            }
        )
    show_table(pd.DataFrame(rows_be).set_index("Basis"))
    if s.kind == "sdk":
        st.caption(
            "Support issues are most of the savings, and the deflection behind them is an assumption: typed SDKs "
            "prevent integration tickets such as authentication, retries and pagination. Try this halves that input "
            "to show how much rests on it."
        )
        if s.ai_coding:
            k = s.ai_coding[0]
            st.caption(
                f"Savings rerun as if the buyer’s engineers used AI coding tools ({AI_STUDY_LABELS[k]}: "
                f"{AI_EFFECTS[k]:+.1%} on task time). The studies measured different tasks, so this illustrates and "
                "does not estimate."
            )

# --------------------------------------------------------------------------
# Seats or units
# --------------------------------------------------------------------------

with tabs[3]:
    if s.kind != "sdk":
        st.info("The seat comparison runs on the SDK generator. Switch the product on the first tab.")
    else:
        se = SEED_EVIDENCE
        st.markdown("#### Seats against per-SDK pricing on synthetic buyers")
        st.markdown(
            f"{se['buyers']:,.0f} synthetic buyers around the buyer on the first tab, each priced three ways that raise "
            "the same total revenue. A buyer is **out of line** when its price takes more than double the share of "
            "savings the median buyer pays or less than half of it. Seats count engineers on the buyer’s API team."
        )
        show_table(
            pd.DataFrame(
                {
                    "Scheme": ["Per SDK plus traffic", "Per SDK", "Per engineer seat"],
                    f"Out of line, across {se['seeds']:.0f} seeds": [
                        f"{pct0(se['layered_low'])} to {pct0(se['layered_high'])}",
                        f"{pct0(se['per_sdk_low'])} to {pct0(se['per_sdk_high'])}",
                        f"{pct0(se['seat_low'])} to {pct0(se['seat_high'])}",
                    ],
                }
            ).set_index("Scheme")
        )
        st.caption(
            f"At a 0.6 correlation between headcount and API scale. The ranking holds in {se['ranking_holds']:.0f} of "
            f"{se['seeds']:.0f} seeds. Seats catch up at a correlation of {se['crossover_low']:g} to "
            f"{se['crossover_high']:g}. These ranges use the scenario’s buyer, so they do not move with the inputs."
        )
        dj = json.dumps(data)
        link = st.slider("How closely headcount follows API scale (correlation)", 0.0, 1.0, 0.6, 0.1, key="link")
        r = cached_compare(dj, link)
        c1, c2 = st.columns([1, 1.3], gap="large")
        with c1:
            names = [x["name"] for x in r["schemes"].values()]
            ool = [x["out_of_line"] for x in r["schemes"].values()]
            fig = go.Figure(go.Bar(x=ool, y=names, orientation="h", marker_color=[T.INK, T.GREY, T.LIGHT],
                                   text=[pct1(x) for x in ool], textposition="outside", cliponaxis=False))
            T.base_layout(fig, height=230, showlegend=False)
            fig.update_xaxes(tickformat=".0%", range=[0, max(ool) * 1.3])
            fig.update_yaxes(autorange="reversed", showgrid=False)
            st.html(T.chart_title("Buyers out of line", "For these inputs, at this correlation, seed 42."))
            st.plotly_chart(fig, config=T.PLOT_CONFIG, width="stretch")
        with c2:
            rows_s, cross = cached_sweep(dj)
            fig = go.Figure()
            for k, color, name in (("seat", T.INK, "Per engineer seat"), ("per_sdk", T.GREY, "Per SDK"),
                                   ("layered", T.LIGHT, "Per SDK plus traffic")):
                fig.add_scatter(x=[x["link"] for x in rows_s], y=[x[k] for x in rows_s], name=name,
                                mode="lines+markers", line=dict(color=color, width=2.5))
            fig.add_vline(x=link, line_color=T.LIGHT, line_dash="dot")
            T.base_layout(fig, height=280, legend=dict(orientation="h", y=-0.25, x=0))
            fig.update_yaxes(tickformat=".0%", rangemode="tozero")
            st.html(T.chart_title("Out of line, across the headcount assumption",
                                  "How closely headcount follows API scale, 0 to 1."))
            st.plotly_chart(fig, config=T.PLOT_CONFIG, width="stretch")
            if cross is not None:
                st.caption(f"Seats leave no more buyers out of line than per-SDK pricing once the correlation reaches "
                           f"{cross:g}.")
        st.caption(
            f"Seat price that raises the same revenue: {dollars(r['seat_price'])} per engineer a month. The traffic "
            "layer charges per million API calls a year and raises 30% of revenue. These buyers are built on the "
            "premise that savings come from the work, so the comparison shows how pricing behaves under that premise "
            "and cannot test it."
        )
        with st.expander("What tilts this result"):
            pr = cached_probes(dj, link)
            show_table(
                pd.DataFrame(
                    [
                        {
                            "Change": p["probe"],
                            "Seats": pct1(p["seat"]),
                            "Per SDK": pct1(p["per_sdk"]),
                            "Per SDK plus traffic": pct1(p["layered"]),
                            "Seats catch up at": "never" if p["crossover"] is None else f"{p['crossover']:g}",
                        }
                        for p in pr
                    ]
                ).set_index("Change")
            )
        st.markdown("#### Worked example: an AI support agent")
        st.caption("Its own inputs, separate from the rest of the app. Vendor revenue under seat pricing against seats "
                   "plus a price per resolution, as the agent resolves more conversations.")
        sup = json.loads((ROOT / "scenarios" / "support_agent.json").read_text())
        t_ = sup["team"]
        cc = st.columns(5)
        t_["conversations_per_month"] = cc[0].number_input("Conversations a month", 1,
                                                           value=t_["conversations_per_month"], key="sup1")
        t_["conversations_per_agent_per_month"] = cc[1].number_input(
            "Handled by one person a month", 1, value=t_["conversations_per_agent_per_month"], key="sup2")
        t_["seat_price_per_month"] = cc[2].number_input("Seat price a month, $", 0.0,
                                                        value=float(t_["seat_price_per_month"]), key="sup3")
        t_["price_per_resolution"] = cc[3].number_input("Price per resolution, $", 0.0,
                                                        value=float(t_["price_per_resolution"]), step=0.05,
                                                        key="sup4")
        t_["assumed_share"] = cc[4].number_input("Billed resolutions not confirmed, %", 0.0, 100.0,
                                                 value=t_["assumed_share"] * 100, step=5.0, key="sup5") / 100
        try:
            ss = from_dict(sup)
        except ScenarioError as exc:
            st.error(f"Check this input: {exc}")
        else:
            rates = [i / 100 for i in range(10, 91, 5)]
            path_rows = support_path(ss.team, rates)
            confirmed = [x["seat_pricing"] + x["confirmed_resolutions"] * ss.team.price_per_resolution
                         for x in path_rows]
            fig = go.Figure()
            fig.add_scatter(x=rates, y=[x["seat_pricing"] for x in path_rows], name="Seat pricing",
                            line=dict(color=T.INK, width=2.5))
            fig.add_scatter(x=rates, y=[x["seats_plus_resolutions"] for x in path_rows], name="Seats plus resolutions",
                            line=dict(color=T.GREY, width=2.5))
            fig.add_scatter(x=rates, y=confirmed, name="Seats plus confirmed resolutions only",
                            line=dict(color=T.GREY, width=2, dash="dot"))
            T.base_layout(fig, height=320, legend=dict(orientation="h", y=-0.3, x=0))
            fig.update_xaxes(tickformat=".0%", title=None)
            fig.update_yaxes(tickprefix="$", title=None)
            st.plotly_chart(fig, config=T.PLOT_CONFIG, width="stretch")
            st.caption("Under seat pricing the vendor earns less as its agent does more of the work. A resolution "
                       "counted when the customer simply leaves is billed but not confirmed.")

# --------------------------------------------------------------------------
# Buyer summary
# --------------------------------------------------------------------------

with tabs[4]:
    text = summary(q, v, s, basis)
    st.markdown("#### Summary for the buyer")
    st.html(T.note("Built from the model. Assumed value is left out. Edit before sending, and the number check "
                   "reruns on your edits."))
    edited_text = st.text_area("Summary", text, height=170, label_visibility="collapsed",
                               key=f"sum-{product}-{basis}")
    bad = check_numbers(edited_text, q, v, s)
    if bad:
        st.html(T.note("Numbers that match no model output: " + ", ".join(bad)))
    else:
        st.html(T.note("Every number matches a model output. Check that each one is attached to the right claim."))
    d1, d2, _ = st.columns([1, 1, 2])
    d1.download_button("Download the summary", edited_text, file_name="buyer_summary.txt")
    d2.download_button("Download inputs as a scenario file", json.dumps(data, indent=2),
                       file_name=f"{PRODUCTS[product]}_custom.json")

# --------------------------------------------------------------------------
# Method
# --------------------------------------------------------------------------

with tabs[5]:
    ev = cached_checks()
    ce = CHECK_EVIDENCE
    se = SEED_EVIDENCE
    st.markdown("#### What the checks show, and what they do not")
    st.markdown(
        "These are implementation and property checks on synthetic inputs. They show the code does what its formulas "
        "say for any buyer in wide ranges, so no result depends on the two scenarios. They are not validation "
        "against real buyers, which would need the production data listed below."
    )
    show_table(
        pd.DataFrame(
            {
                "Claim": [
                    "Assumed revenue is isolated",
                    "Three bases, one set of hours",
                    "The rule’s allowed price",
                    "Quotes in plain arithmetic",
                    "More units or endpoints never cost less",
                    "Fences",
                    "Review lowers net savings",
                    "Seats against per-SDK pricing",
                ],
                "Kind": ["Identity", "Identity", "Identity", "Property", "Property", "Property", "Property",
                         "Scenario result"],
                "Tested on": [
                    f"{ce['sdk_buyers']:,.0f} random SDK buyers and {ce['document_buyers']:,.0f} document buyers",
                    "The same buyers, each basis recomputed in a separate loop",
                    "The same buyers, on each basis",
                    f"{ce['quotes']:,.0f} random tiers, unit counts, allowances and discount bands",
                    "The same quotes, plus both price books from 1 to 40 units",
                    f"{ce['quotes']:,.0f} random three-tier books",
                    f"{ce['document_steps']:,.0f} steps of 10 points, on {ce['document_buyers']:,.0f} document buyers",
                    f"{se['buyers']:,.0f} synthetic buyers, {se['seeds']:.0f} seeds, at a 0.6 correlation",
                ],
                "Result": [
                    f"Modeled savings and the price test moved by ${ev['isolation_max_change']:,.0f}",
                    f"Largest relative difference {ev['basis_identity_max_error']:.0e}",
                    "Share equals the rule to rounding error",
                    "Every quote matched to within a cent",
                    f"{ev['quote_secondary_decreases'] + ev['unit_count_decreases']} decreases",
                    f"{ev['fence_violations']} buyers offered an excluded tier",
                    f"{ev['document_monotonic_violations']} exceptions",
                    f"Ranking holds in {se['ranking_holds']:.0f} of {se['seeds']:.0f}. Per SDK "
                    f"{pct0(se['per_sdk_low'])} to {pct0(se['per_sdk_high'])} out of line, seats "
                    f"{pct0(se['seat_low'])} to {pct0(se['seat_high'])}",
                ],
            }
        ).set_index("Claim")
    )
    st.caption("Random buyers draw every input from wide ranges (unitpricing/checks.py, seed 11). The seat comparison "
               "draws its buyers around the SDK scenario (unitpricing/compare.py).")
    st.markdown(
        """
#### How the numbers are built

- **Quote.** Base price per unit times units, less a graduated volume discount on the base, plus overage on
  secondary units past the tier’s allowance, times 12, plus the platform fee and any add-ons.
- **Modeled savings.** Hours the buyer’s staff would otherwise spend, month by month, valued at their cost per hour.
  SDK buyer: building SDKs (month 0), support issues, onboarding new users and updating SDKs after API changes.
  Document buyer: keying pages by hand, less reviewing flagged pages and setting up document types.
- **Bases.** First year is month 0 plus months 1 to 12. Average year is every month divided by the years. Present
  value discounts each month. The quote is compared on the same basis: the annual quote, or the present value of one
  payment at the start of each year.
- **The rule.** A quote passes when it takes no more than the rule’s share of modeled savings on the chosen basis.
  The price the rule allows is that share of savings, per year.
- **Assumed value.** Extra growth or faster processing. Shown apart, never in the rule.

#### With production data I would add

- Before-and-after support ticket tags, to test how many tickets typed SDKs actually prevent.
- Measured onboarding time and real API change counts.
- For documents, the buyer’s own pilot pass rate by document type and measured review minutes.
"""
    )
    # The app describes the source company by its product, so the doc's opening paragraph is replaced here.
    assumptions = (ROOT / "docs" / "ASSUMPTIONS.md").read_text().split("\n## ", 1)[1]
    st.markdown(
        "#### Assumptions and sources\n\nEvery price and buyer input is synthetic. The structure follows a quoting "
        "and ROI model I built while consulting for a developer-tools company that sells SDK generation. None of its "
        "prices, fences or add-ons come from that work. The only published figures are the three AI coding effects."
        "\n\n##### " + re.sub(r"(?<=[A-Za-z])'(?=[a-z])", "’", assumptions.replace("\n## ", "\n##### "))
    )

st.html(
    T.footer(
        "Structure follows a quoting and ROI model I built while consulting for a developer-tools company that sells "
        "SDK generation. Every price, buyer input and output here is synthetic.",
        LINKS[:3],
    )
)
