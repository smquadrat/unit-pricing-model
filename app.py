"""Streamlit app for the unit pricing model.

    streamlit run app.py

The seller edits the price book. The buyer enters its own inputs. Every number
comes from the unitpricing package. The app only collects inputs and draws.
"""
from __future__ import annotations

import copy
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from unitpricing.agent import path as support_path
from unitpricing.analysis import INPUT_LABELS, NOT_VERIFIABLE, sensitivity
from unitpricing.compare import compare, crossover, probes, sweep
from unitpricing.scenario import ScenarioError, from_dict, read_json
from unitpricing.summary import check_numbers, summary
from unitpricing.value import AI_EFFECTS, AI_STUDY_LABELS, LABELS, price_check

INK, MUTED, FAINT, RULE, PAPER = "#1D1B18", "#6E675E", "#B9B1A5", "#E6E0D6", "#FBF9F5"
ACCENT, SECOND = "#B1221A", "#3E6B73"
FONT = dict(family="Inter, -apple-system, Segoe UI, sans-serif", color=INK, size=13)

SCENARIOS = {"SDK generator": "sdk_generator", "Document extraction API": "document_api"}
SHARE_INPUTS = {"user_growth_per_month", "page_growth_per_month", "straight_through_rate",
                "discount_rate_per_month", "extra_user_growth_per_month"}
ASSUMED_LABELS = {
    "extra_user_growth_per_month": "Extra user growth a month (assumed)",
    "revenue_per_call": "Revenue per API call, $ (assumed)",
    "calls_per_user_per_month": "Calls per user a month (assumed)",
    "assumed_value_per_page": "Value per page from faster processing, $ (assumed)",
    "months": "Months in the value check",
}

st.set_page_config(page_title="Unit pricing and value check", layout="wide")


def money(x: float) -> str:
    return f"${x:,.0f}"


def style(fig: go.Figure, height: int = 360, **kw) -> go.Figure:
    fig.update_layout(height=height, font=FONT, paper_bgcolor=PAPER, plot_bgcolor=PAPER,
                      margin=dict(l=10, r=30, t=30, b=10), showlegend=kw.pop("legend", False),
                      legend=dict(orientation="h", y=1.12, x=0), **kw)
    fig.update_xaxes(gridcolor=RULE, zerolinecolor=FAINT, linecolor=FAINT, separatethousands=True)
    fig.update_yaxes(gridcolor=RULE, zerolinecolor=FAINT, linecolor=FAINT)
    return fig


@st.cache_data
def base_data(key: str) -> dict:
    return read_json(key)


@st.cache_data
def cached_compare(data_json: str, link: float) -> dict:
    s = from_dict(json.loads(data_json))
    r = compare(s, headcount_link=link)
    return {
        "values": [b.annual_verifiable for b in r["buyers"]],
        "schemes": {k: {"name": x.scheme, "prices": list(x.prices), "out_of_line": x.out_of_line,
                        "rank": x.rank_correlation, "median": x.median_price_share, "gini": x.gini}
                    for k, x in r["schemes"].items()},
        "seat_price": r["seat_price_per_month"],
    }


@st.cache_data
def cached_sweep(data_json: str) -> tuple[list[dict], float | None]:
    s = from_dict(json.loads(data_json))
    runs = sweep(s)
    rows = [{"link": r["headcount_link"], **{k: x.out_of_line for k, x in r["schemes"].items()}} for r in runs]
    return rows, crossover(runs)


@st.cache_data
def cached_probes(data_json: str, link: float) -> list[dict]:
    return probes(from_dict(json.loads(data_json)), link=link)


# --------------------------------------------------------------------------- inputs

st.title("Unit pricing and value check")
st.caption("A seller's price book and a buyer's own inputs give a quote, a value check the buyer can verify "
           "and a price check. Every price and input starts from a synthetic scenario. Change them in the sidebar, "
           "where the AI coding setting and the seller's price book sit below the buyer's inputs.")
st.caption("By Sebastian Quadrat · [Source on GitHub](https://github.com/smquadrat/unit-pricing-model) · [The essay this model supports](https://sebastianquadrat.com/writing/when-ai-does-the-work-price-the-work/)")

with st.sidebar:
    choice = st.radio("Scenario", list(SCENARIOS))
    key = SCENARIOS[choice]
    data = copy.deepcopy(base_data(key))
    st.caption(data["description"])
    kind = data["kind"]
    units_cfg = data["units"]

    st.subheader("Deal")
    tier_names = [t["name"] for t in data["price_book"]["tiers"]]
    data["deal"]["tier"] = st.selectbox("Tier", tier_names, index=tier_names.index(data["deal"]["tier"]),
                                        key=f"{key}-tier")
    if kind == "sdk":
        data["deal"]["secondary"] = st.number_input("Endpoints in the buyer's API", min_value=0,
                                                    value=int(data["deal"]["secondary"]), step=1,
                                                    key=f"{key}-endpoints")
    tier_row = next(t for t in data["price_book"]["tiers"] if t["name"] == data["deal"]["tier"])
    offered = list(tier_row.get("add_ons", {}))
    with_add_ons = [t["name"] for t in data["price_book"]["tiers"] if t.get("add_ons")]
    data["deal"]["add_ons"] = st.multiselect(
        "Add-ons", offered, key=f"{key}-addons-{data['deal']['tier']}", disabled=not offered,
        placeholder="Choose add-ons" if offered else f"{', '.join(with_add_ons) or 'No'} tier only")
    st.caption(f"The number of {units_cfg['primary_plural']} comes from the buyer's inputs below."
               + (" Pages do too." if kind == "document" else ""))

    st.subheader("Buyer inputs")
    st.caption("What the buyer knows about its own work. Assumed inputs only feed the assumed value, "
               "which stays apart from the savings the buyer can check.")
    buyer = data["buyer"]
    for name, default in base_data(key)["buyer"].items():
        label = INPUT_LABELS.get(name) if name not in NOT_VERIFIABLE else ASSUMED_LABELS.get(name, name)
        if name in SHARE_INPUTS:
            pct = st.number_input(f"{label} (%)", min_value=0.0, max_value=100.0,
                                  value=float(default) * 100, step=0.5, key=f"{key}-{name}")
            buyer[name] = pct / 100
        elif isinstance(default, int) and not isinstance(default, bool):
            buyer[name] = st.number_input(label, min_value=0, value=default, step=1, key=f"{key}-{name}")
        else:
            buyer[name] = st.number_input(label, min_value=0.0, value=float(default), key=f"{key}-{name}",
                                          format="%g")
    ai_study, ai_scope = "No change", "build"
    if kind == "sdk":
        ai_study = st.selectbox("If the buyer's engineers use AI coding tools",
                                ["No change"] + [AI_STUDY_LABELS[k] for k in AI_EFFECTS], key=f"{key}-ai")
        scope_label = st.radio("Apply the effect to", ["Building only", "Building, support and API updates"],
                               disabled=ai_study == "No change", key=f"{key}-ai-scope")
        ai_scope = "build" if scope_label == "Building only" else "all"
        if ai_study != "No change":
            study_key = next(k for k, v_ in AI_STUDY_LABELS.items() if v_ == ai_study)
            data["ai_coding"] = {"study": study_key, "applies_to": ai_scope}

    with st.expander("Seller's price book: tiers, add-ons, discounts"):
        tiers = pd.DataFrame([{k: v for k, v in t.items() if k != "add_ons"} for t in data["price_book"]["tiers"]])
        edited = st.data_editor(tiers, hide_index=True, key=f"{key}-tiers", disabled=["name"])
        for t, row in zip(data["price_book"]["tiers"], edited.to_dict("records")):
            t.update({k: (0 if pd.isna(v) else v) for k, v in row.items()})
        add_rows = [{"tier": t["name"], "add-on": a, "annual price per unit": p}
                    for t in data["price_book"]["tiers"] for a, p in t.get("add_ons", {}).items()]
        if add_rows:
            st.caption("Add-on prices, per unit per year")
            edited_add = st.data_editor(pd.DataFrame(add_rows), hide_index=True, key=f"{key}-addon-prices",
                                        disabled=["tier", "add-on"])
            for r in edited_add.to_dict("records"):
                t = next(t for t in data["price_book"]["tiers"] if t["name"] == r["tier"])
                t["add_ons"][r["add-on"]] = 0 if pd.isna(r["annual price per unit"]) else r["annual price per unit"]
        st.caption("Volume discount bands: the rate of the highest band reached applies to the whole monthly amount")
        bands = pd.DataFrame(data["price_book"]["discount_bands"])
        edited_bands = st.data_editor(bands, hide_index=True, num_rows="dynamic", key=f"{key}-bands")
        data["price_book"]["discount_bands"] = [
            {"min_units": int(r["min_units"]), "rate": float(r["rate"])}
            for r in edited_bands.to_dict("records") if not pd.isna(r["min_units"]) and not pd.isna(r["rate"])]
        share = st.slider("Flag a price above this share of verifiable yearly savings", 5, 100,
                          int(data["price_book"]["max_price_share"] * 100), key=f"{key}-share")
        data["price_book"]["max_price_share"] = share / 100

try:
    s = from_dict(data)
except ScenarioError as e:
    st.error(f"Check this input: {e}")
    st.stop()

u = s.units
b = s.effective_buyer
ai_note = ""
if s.ai_coding:
    k = s.ai_coding[0]
    ai_note = (f"Value check rerun as if the buyer's engineers used AI coding tools ({AI_STUDY_LABELS[k]}: "
               f"{AI_EFFECTS[k]:+.1%} on task time). The studies measured different tasks and developers, "
               "so this is an illustration, not an estimate.")
v = s.value()
q = s.quote()
pc = price_check(q.annual, v, s.price_book.max_price_share)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Annual quote", money(q.annual), help=f"{q.units} {u.primary_plural} on the {q.tier} tier")
m2.metric("Verifiable savings a year", money(v.annual_verifiable),
          help=f"Average over {b.months} months, undiscounted. Present value: {money(v.verifiable_npv)}")
m3.metric("Quote as a share of savings", f"{pc['price_share_of_verifiable']:.1%}" if pc["has_verifiable_savings"] else "n/a")
m4.metric("Highest price that passes", money(pc["highest_passing_price"]))
if not pc["has_verifiable_savings"]:
    st.warning("These inputs leave no verifiable savings, so any price is flagged.")
elif pc["flag"]:
    st.warning(f"The quote takes more than {pc['max_share']:.0%} of the buyer's verifiable yearly savings.")
else:
    st.caption(f"The quote passes the price check: it takes {pc['price_share_of_verifiable']:.1%} of verifiable "
               f"yearly savings against a limit of {pc['max_share']:.0%}.")
if ai_note:
    st.caption(ai_note)

tabs = st.tabs(["Quote", "Value check", "What moves the value", "Seats or units", "AI support agent",
                "Buyer summary"])

# --------------------------------------------------------------------------- quote

with tabs[0]:
    left, right = st.columns([1, 1])
    with left:
        st.markdown(f"**{q.units} {u.primary_plural}, {q.secondary:,.4g} {u.secondary_plural}, {q.tier} tier**")
        rows, prev = [], 0.0
        for line in q.lines:
            if line.step == 3:
                change = f"× {q.units}"
            elif line.step == 5:
                change = "× 12"
            elif line.step == 1:
                change = money(line.amount)
            else:
                d = line.amount - prev
                change = f"{'+' if d >= 0 else '−'}{money(abs(d))}"
            rows.append({"Step": line.step, "": line.label, "Change": change, "Running total": money(line.amount)})
            prev = line.amount
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        allowance = "shared across all" if u.pooled else "for each of the"
        st.caption(f"Each tier includes an allowance of {u.secondary_plural} {allowance} {u.primary_plural}. "
                   "Steps 1 to 4 are monthly. Steps 6 and 7 add annual amounts.")
    with right:
        quotes = [s.quote(t.name, add_ons=()).annual for t in s.price_book.tiers]
        top = max(quotes + [pc["highest_passing_price"]]) * 1.25
        fig = go.Figure(go.Bar(y=tier_names, x=quotes, orientation="h",
                               marker_color=[ACCENT if n == q.tier else FAINT for n in tier_names],
                               text=[money(x) for x in quotes], textposition="outside", cliponaxis=False))
        if pc["has_verifiable_savings"]:
            fig.add_vline(x=pc["highest_passing_price"], line_dash="dot", line_color=INK)
            fig.add_annotation(x=pc["highest_passing_price"], y=1.08, yref="paper", showarrow=False,
                               text=f"price check limit {money(pc['highest_passing_price'])}", xanchor="right",
                               font=dict(color=MUTED, size=12))
        fig.update_xaxes(range=[0, top])
        st.markdown("**Each tier, no add-ons, against the price check**")
        st.plotly_chart(style(fig, 280, xaxis_title="Annual price"), width="stretch")
        st.caption("A tier with a lower base price can still cost more once overage on a small allowance is added.")

# --------------------------------------------------------------------------- value check

with tabs[1]:
    c1, c2, c3 = st.columns(3)
    c1.metric("Net hours saved", f"{v.net_hours:,.0f}", help=f"Over {b.months} months")
    c2.metric("Verifiable savings, present value", money(v.verifiable_npv))
    c3.metric("Assumed value, kept apart", money(v.assumed_revenue_npv))
    cats = list(v.hours) + list(v.offsets)
    vals = list(v.hours.values()) + [-h for h in v.offsets.values()]
    fig = go.Figure(go.Bar(y=[LABELS[c] for c in cats], x=vals, orientation="h",
                           marker_color=[SECOND if x >= 0 else ACCENT for x in vals],
                           text=[f"{x:,.0f}" for x in vals], textposition="outside", cliponaxis=False))
    fig.update_yaxes(autorange="reversed")
    st.markdown(f"**Hours over {b.months} months**" + (" (hours the buyer still spends are negative)"
                                                       if v.offsets else ""))
    st.plotly_chart(style(fig, 80 + 48 * len(cats), xaxis_title="Hours"), width="stretch")
    st.caption("The price check compares the annual quote with average yearly savings, undiscounted, because the "
               "quote is paid every year. Present value is shown for the buyer's three-year case.")

# --------------------------------------------------------------------------- sensitivity

with tabs[2]:
    step = st.slider("Move each input down and up by", 5, 50, 25, step=5, format="%d%%") / 100
    swings = sensitivity(b, step)
    if not swings or swings[0].base_npv == 0:
        st.info("No verifiable savings with these inputs, so there is nothing to move.")
    else:
        base = swings[0].base_npv
        labels = [w.label for w in swings][::-1]
        fig = go.Figure()
        fig.add_bar(y=labels, x=[w.low_change for w in swings][::-1], orientation="h", name="Input lower",
                    marker_color=FAINT)
        fig.add_bar(y=labels, x=[w.high_change for w in swings][::-1], orientation="h", name="Input higher",
                    marker_color=SECOND)
        fig.update_layout(barmode="overlay")
        fig.update_xaxes(tickformat="+.0%")
        st.markdown(f"**Change in verifiable savings ({money(base)} now)**")
        st.plotly_chart(style(fig, 90 + 30 * len(labels), legend=True), width="stretch")
        st.caption("Counts such as the number of SDKs move by one. Inputs at zero are left out. A higher discount "
                   "rate lowers present value, so its bars point the other way. The inputs at the top are the "
                   "ones worth confirming with the buyer first.")

# --------------------------------------------------------------------------- seats or units

with tabs[3]:
    if s.kind != "sdk":
        st.info("The seat comparison runs on the SDK generator scenario. Pick it in the sidebar.")
    else:
        st.markdown(
            "1,000 synthetic buyers around the buyer in the sidebar, each priced three ways that raise the "
            "same total revenue. A buyer is **out of line** when its price takes more than double the share of "
            "savings the median buyer pays or less than half of it. Seats count engineers on the buyer's API team. "
            "How closely that headcount follows the scale of the buyer's API is an assumption, so set it here.")
        dj = json.dumps(data)
        link = st.slider("How closely headcount follows API scale (correlation)", 0.0, 1.0, 0.6, 0.1)
        r = cached_compare(dj, link)
        c1, c2 = st.columns([1, 1.3])
        with c1:
            names = [x["name"] for x in r["schemes"].values()]
            ool = [x["out_of_line"] for x in r["schemes"].values()]
            fig = go.Figure(go.Bar(x=ool, y=names, orientation="h", marker_color=[ACCENT, SECOND, INK],
                                   text=[f"{x:.1%}" for x in ool], textposition="outside", cliponaxis=False))
            fig.update_xaxes(tickformat=".0%", range=[0, max(ool) * 1.3])
            fig.update_yaxes(autorange="reversed")
            st.markdown("**Buyers out of line**")
            st.plotly_chart(style(fig, 230), width="stretch")
        with c2:
            rows, cross = cached_sweep(dj)
            fig = go.Figure()
            for k, color, name in (("seat", ACCENT, "Per engineer seat"), ("per_sdk", SECOND, "Per SDK"),
                                   ("layered", INK, "Per SDK plus traffic")):
                fig.add_scatter(x=[r_["link"] for r_ in rows], y=[r_[k] for r_ in rows], name=name,
                                mode="lines+markers", line=dict(color=color, width=2.5))
            fig.add_vline(x=link, line_color=FAINT, line_dash="dot")
            fig.update_yaxes(tickformat=".0%", rangemode="tozero")
            st.markdown("**Out of line, across the headcount assumption**")
            st.plotly_chart(style(fig, 300, legend=True, xaxis_title="How closely headcount follows API scale"),
                            width="stretch")
            if cross is not None:
                st.caption(f"Seats leave no more buyers out of line than per-SDK pricing once the correlation "
                           f"reaches {cross}.")
        st.dataframe(pd.DataFrame([{"Scheme": x["name"], "Out of line": f"{x['out_of_line']:.1%}",
                                    "Median share": f"{x['median']:.1%}",
                                    "Gini": f"{x['gini']:.3f}",
                                    "Rank correlation with savings": f"{x['rank']:.2f}"}
                                   for x in r["schemes"].values()]),
                     hide_index=True, width="stretch")
        st.caption(f"Seat price that raises the same revenue: {money(r['seat_price'])} per engineer a month. "
                   "The traffic layer charges per million API calls a year and raises 30% of revenue. An SDK "
                   "vendor cannot see that traffic, so in practice it would be a band the buyer reports.")
        st.caption("These buyers are built on the premise that savings come from the work done for them. The "
                   "comparison shows how pricing behaves under that premise and cannot test the premise itself.")
        st.caption("Tier, add-ons, SDKs already maintained and the AI setting do not change this comparison. "
                   "It draws its buyers around the new SDKs, endpoints and usage inputs in the sidebar.")
        with st.expander("What tilts this result"):
            st.markdown(
                "Three choices in the synthetic population tilt the comparison. The value check has no term for "
                "headcount, so seats follow value only through the correlation above. Traffic has no noise of its "
                "own and drives support work, most of the value. Endpoints follow API scale and feed per-SDK "
                "overage. Each row below changes one assumption.")
            pr = cached_probes(dj, link)
            st.dataframe(pd.DataFrame([{"Change": p["probe"], "Seats": f"{p['seat']:.1%}",
                                        "Per SDK": f"{p['per_sdk']:.1%}", "Per SDK plus traffic": f"{p['layered']:.1%}",
                                        "Seats catch up at": "never" if p["crossover"] is None else f"{p['crossover']}"}
                                       for p in pr]), hide_index=True, width="stretch")

# --------------------------------------------------------------------------- support agent

with tabs[4]:
    st.caption("This example has its own inputs below. The sidebar and the strip above do not apply here.")
    sup = copy.deepcopy(base_data("support_agent"))
    t = sup["team"]
    c = st.columns(5)
    t["conversations_per_month"] = c[0].number_input("Conversations a month", 1, value=t["conversations_per_month"])
    t["conversations_per_agent_per_month"] = c[1].number_input("Handled by one person a month", 1,
                                                               value=t["conversations_per_agent_per_month"])
    t["seat_price_per_month"] = c[2].number_input("Seat price a month, $", 0.0, value=float(t["seat_price_per_month"]))
    t["price_per_resolution"] = c[3].number_input("Price per resolution, $", 0.0,
                                                  value=float(t["price_per_resolution"]), step=0.05)
    t["assumed_share"] = c[4].number_input("Billed resolutions not confirmed (%)", 0.0, 100.0,
                                           value=t["assumed_share"] * 100, step=5.0) / 100
    try:
        ss = from_dict(sup)
    except ScenarioError as e:
        st.error(f"Check this input: {e}")
        st.stop()
    rates = [i / 100 for i in range(10, 91, 5)]
    rows = support_path(ss.team, rates)
    confirmed = [r["seat_pricing"] + r["confirmed_resolutions"] * ss.team.price_per_resolution for r in rows]
    fig = go.Figure()
    fig.add_scatter(x=rates, y=[r["seat_pricing"] for r in rows], name="Seat pricing",
                    line=dict(color=ACCENT, width=2.5))
    fig.add_scatter(x=rates, y=[r["seats_plus_resolutions"] for r in rows], name="Seats plus resolutions",
                    line=dict(color=SECOND, width=2.5))
    fig.add_scatter(x=rates, y=confirmed, name="Seats plus confirmed resolutions only",
                    line=dict(color=SECOND, width=2, dash="dot"))
    fig.update_xaxes(tickformat=".0%", title="Share of conversations the agent resolves")
    fig.update_yaxes(tickprefix="$", title="Vendor revenue a month")
    st.plotly_chart(style(fig, 360, legend=True), width="stretch")
    st.caption("Under seat pricing the vendor earns less as its agent does more of the work. A resolution counted "
               "when the customer simply leaves is billed but not confirmed, so the dotted line shows revenue if "
               "only confirmed resolutions were billed.")

# --------------------------------------------------------------------------- buyer summary

with tabs[5]:
    text = summary(q, v, s)
    st.markdown("**Summary for the buyer**")
    edited_text = st.text_area("Edit before sending. The number check reruns on your edits.", text, height=150)
    bad = check_numbers(edited_text, q, v, s)
    if bad:
        st.error("Numbers that match no model output: " + ", ".join(bad))
    else:
        st.success("Every number in the text matches a model output. Check that each one is attached to the "
                   "right claim before sending.")
    d1, d2, _ = st.columns([1, 1, 2])
    d1.download_button("Download the summary", edited_text, file_name="buyer_summary.txt")
    d2.download_button("Download inputs as a scenario file", json.dumps(data, indent=2),
                       file_name=f"{key}_custom.json")
