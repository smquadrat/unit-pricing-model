"""Write docs/sample_buyer_summary.pdf: what a buyer receives for one synthetic deal.

    python scripts/build_sample_summary.py   # needs playwright and Chrome or Chromium (CHROME_PATH)
"""
from __future__ import annotations

import os
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unitpricing.analysis import ASSUMED_ONLY, INPUT_LABELS, break_even, sensitivity  # noqa: E402
from unitpricing.scenario import load_scenario  # noqa: E402
from unitpricing.summary import check_numbers, summary  # noqa: E402
from unitpricing.value import BASES, BASIS_PHRASES, LABELS, price_test  # noqa: E402

ASSUMED = {
    "extra_user_growth_per_month": "Extra user growth a month",
    "revenue_per_call": "Revenue per API call",
    "calls_per_user_per_month": "Calls per user a month",
    "assumed_value_per_page": "Value per page from faster processing",
}

FONTS = ROOT / "docs" / "diagrams" / "fonts"


def money(x: float) -> str:
    return f"${x:,.0f}"


def fmt_input(name: str, x: float) -> str:
    if name in {"user_growth_per_month", "discount_rate_per_month", "page_growth_per_month",
                "straight_through_rate", "extra_user_growth_per_month"}:
        return f"{x:.1%}"
    if name in {"revenue_per_call", "assumed_value_per_page"}:
        return f"${x:.2f}"
    if name == "cost_per_hour":
        return money(x)
    return f"{x:,.4g}" if x < 1000 else f"{x:,.0f}"


def html(key: str = "sdk_generator") -> str:
    s = load_scenario(key)
    q, v = s.quote(), s.value()
    be = break_even(s)
    text = summary(q, v, s)
    bad = check_numbers(text, q, v, s)
    swings = sensitivity(s.buyer)[:3]
    inputs = "".join(
        f"<tr><td>{escape(INPUT_LABELS.get(f, f))}</td><td class=n>{fmt_input(f, getattr(s.buyer, f))}</td></tr>"
        for f in s.buyer.__dataclass_fields__ if f not in ASSUMED_ONLY)
    step_rows, prev = [], 0.0
    for ln in q.lines:
        if ln.step == 2:
            change = f"× {q.units}"
        elif ln.step == 5:
            change = "× 12"
        elif ln.step == 1:
            change = money(ln.amount)
        else:
            d = ln.amount - prev
            change = f"{'+' if d >= 0 else '−'}{money(abs(d))}"
        label = ln.label.replace(" (monthly)", "").replace(" (annual quote)", "").replace(" per unit", "")
        step_rows.append(f"<tr><td class=k>{ln.step}</td><td>{escape(label)}</td><td class=n>{change}</td>"
                         f"<td class=n>{money(ln.amount)}</td></tr>")
        prev = ln.amount
    steps = ("<tr><td></td><td class=h></td><td class='n h'>Change</td><td class='n h'>Running total</td></tr>"
             + "".join(step_rows))
    tier = s.price_book.tier(q.tier)
    per = "shared across all units" if s.units.pooled else f"per {s.units.primary}"
    deal = (f"<tr><td>Tier</td><td class=n>{escape(q.tier)}</td></tr>"
            f"<tr><td>{escape(s.units.secondary_plural.capitalize())}</td><td class=n>{q.secondary:,.4g}</td></tr>"
            f"<tr><td>Included {escape(s.units.secondary_plural)}, {escape(per)}</td>"
            f"<td class=n>{tier.included_secondary:,.4g}</td></tr>"
            f"<tr><td>Overage per extra {escape(s.units.secondary)}, a month</td>"
            f"<td class=n>{money(tier.overage_per_secondary)}</td></tr>")
    assumed = "".join(
        f"<tr><td>{escape(ASSUMED.get(f, f))}</td><td class=n>{fmt_input(f, getattr(s.buyer, f))}</td></tr>"
        for f in s.buyer.__dataclass_fields__ if f in ASSUMED)
    hours = "".join(f"<tr><td>{escape(LABELS[k])}</td><td class=n>{h:,.0f}</td><td class=n>{v.share(k):.0%}</td></tr>"
                    for k, h in v.hours.items())
    hours += "".join(f"<tr><td>Less {escape(LABELS[k].lower())}</td><td class=n>{h:,.0f}</td><td></td></tr>"
                     for k, h in v.offsets.items())
    names = [w.label[0].lower() + w.label[1:] if not w.label.startswith("API") else w.label for w in swings]
    confirm = escape(", ".join(names[:-1]) + " and " + names[-1])
    tests = {b: price_test(q.annual, v, b, be["max_share"]) for b in BASES}
    first = tests["first_year"]
    status = "passes" if first["passes"] else "fails"
    others = " and ".join(f"{t['share']:.1%} of {BASIS_PHRASES[b]}" for b, t in tests.items() if b != "first_year")
    check = "every number above matches a model output" if not bad else "numbers that match no model output: " + ", ".join(bad)
    face = "".join(
        f"@font-face{{font-family:Newsreader;font-weight:{w};font-style:{st};"
        f"src:url('{(FONTS / f'newsreader-latin-{w}-{st}.woff2').as_uri()}')}}"
        for w, st in ((400, "normal"), (500, "normal"), (400, "italic")))
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{face}
@page {{ size: Letter; margin: 0.55in 0.7in; }}
body {{ font-family: Inter, Helvetica, Arial, sans-serif; color: #1D1B18; font-size: 10pt; line-height: 1.45; }}
h1 {{ font-family: Newsreader, Georgia, serif; font-weight: 500; font-size: 22pt; margin: 0; }}
.sub {{ font-family: Newsreader, Georgia, serif; font-style: italic; color: #6E675E; font-size: 12pt; margin: 4px 0 12px; }}
hr {{ border: 0; border-top: 1.2px solid #1D1B18; margin: 0 0 14px; }}
h2 {{ font-size: 9.5pt; font-weight: 600; margin: 12px 0 4px; color: #121417; }}
table {{ border-collapse: collapse; width: 100%; }}
td {{ padding: 2px 0; border-bottom: 1px solid #E6E0D6; vertical-align: top; }}
td.n {{ text-align: right; font-variant-numeric: tabular-nums; padding-left: 14px; }}
td.k {{ width: 18px; color: #6E675E; }}
td.h {{ color: #6E675E; font-size: 8.5pt; }}
.cols {{ display: flex; gap: 28px; }} .cols > div {{ flex: 1; }}
.box {{ background: #f4f5f6; padding: 10px 12px; margin-top: 8px; }}
.note {{ color: #6E675E; font-size: 8.5pt; }}
</style></head><body>
<h1>Value check for your team</h1>
<div class="sub">{escape(s.name)}: {q.units} {escape(s.units.primary_plural)} on the {escape(q.tier)} tier.
Synthetic example.</div>
<hr>
<div class="box">{escape(text)}<br><span class="note">Number check: {check}.</span></div>
<div class="cols">
<div><h2>Deal</h2><table>{deal}</table>
<h2>Buyer inputs (synthetic example)</h2><table>{inputs}</table>
<p class="note">Change any input and the figures here change with it. The three inputs that move your savings most
are {confirm}, so those are worth checking first.</p>
<h2>Assumed inputs, kept out of the price rule</h2><table>{assumed}</table></div>
<div><h2>How the price is built</h2><table>{steps}</table>
<h2>Hours you would not spend over {s.buyer.months} months</h2><table>{hours}
<tr><td><b>Net hours saved</b></td><td class=n><b>{v.net_hours:,.0f}</b></td><td></td></tr></table>
<h2>Price rule</h2>
<p>The annual price is {first["share"]:.1%} of your first-year modeled savings ({money(first["savings"])}),
so it {status} the {be["max_share"]:.0%} rule. On the other {"basis" if len(tests) == 2 else "bases"} it is {others}.
The rule allows {money(first["allowed_price"])} a year on first-year savings.</p>
<p class="note">Assumed revenue from faster growth ({money(v.assumed_revenue_npv)} in present value) is not part of
the price rule, because it rests on growth you would have to accept on trust.</p>
</div></div>
</body></html>"""


def main() -> None:
    from playwright.sync_api import sync_playwright

    out = ROOT / "docs" / "sample_buyer_summary.pdf"
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
        page = browser.new_page()
        tmp = FONTS / "_summary.html"
        tmp.write_text(html())
        page.goto(tmp.as_uri())
        page.evaluate("document.fonts.ready")
        page.pdf(path=str(out), format="Letter", print_background=True)
        browser.close()
        tmp.unlink()
    print("wrote", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
