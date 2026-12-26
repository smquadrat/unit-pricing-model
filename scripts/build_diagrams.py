"""Draw the README diagrams as SVG from the model's own results.

    python scripts/build_diagrams.py          # SVG only
    python scripts/build_diagrams.py --png    # also PNG at 2x (needs playwright and Chrome or Chromium)

Set CHROME_PATH to use an installed Chrome. Headlines use Newsreader, which is
in docs/diagrams/fonts under the SIL Open Font License. Viewed on their own,
the SVGs fall back to Georgia.
"""
from __future__ import annotations

import os
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unitpricing.agent import path as support_path  # noqa: E402
from unitpricing.compare import crossover, sweep  # noqa: E402
from unitpricing.scenario import load_scenario  # noqa: E402

OUT = ROOT / "docs" / "diagrams"

PAPER, CARD = "#FBF9F5", "#FFFFFF"
INK, BODY, MUTED, FAINT, RULE = "#1D1B18", "#3D3934", "#6E675E", "#B9B1A5", "#E6E0D6"
ACCENT, SECOND = "#B1221A", "#3E6B73"
SERIF = "Newsreader, Georgia, serif"
FONT_FACES = "".join(
    f"@font-face{{font-family:'Newsreader';font-style:{style};font-weight:{weight};"
    f"src:url('fonts/newsreader-latin-{weight}-{style}.woff2') format('woff2');}}"
    for weight, style in ((400, "normal"), (500, "normal"), (400, "italic")))
SANS = "Inter, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"


def t(x, y, s, size=15, color=BODY, weight=400, font=SANS, anchor="start", italic=False):
    style = ' font-style="italic"' if italic else ""
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" '
            f'fill="{color}" text-anchor="{anchor}"{style}>{escape(str(s))}</text>')


def line(x1, y1, x2, y2, color=RULE, w=1, dash=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{w}"{d}/>'


def box(x, y, w, h, fill=CARD, stroke=RULE, r=4, dash=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}"{d}/>'


def link(x1, y, x2, color=FAINT):
    """A hairline connector ending in an open chevron."""
    return (line(x1, y, x2 - 2, y, color, 1.5)
            + f'<polyline points="{x2 - 9},{y - 6} {x2},{y} {x2 - 9},{y + 6}" fill="none" '
              f'stroke="{color}" stroke-width="1.5"/>')


def path(points, color, w=3, dash=""):
    d = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(points))
    da = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linejoin="round"{da}/>'


def dot(x, y, color, r=4.5):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}" stroke="{PAPER}" stroke-width="1.5"/>'


def svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f"<style>{FONT_FACES}</style>"
            f'<rect width="{w}" height="{h}" fill="{PAPER}"/>' + "".join(body) + "</svg>\n")


def header(body, title, sub, x=64, size=38):
    body.append(t(x, 84, title, size, INK, 500, SERIF))
    body.append(t(x, 120, sub, 19, MUTED, 400, SERIF, italic=True))
    body.append(line(x, 146, 1336, 146, INK, 1.2))


# --------------------------------------------------------------------------- overview


def overview() -> str:
    b: list[str] = []
    header(b, "Price the work, then let the buyer check it",
           "How the model turns a seller's price book and a buyer's own inputs into a checked quote")

    def column(x, n, name):
        b.append(t(x, 196, n, 15, ACCENT, 600))
        b.append(t(x + 22, 197, name, 23, INK, 500, SERIF))

    def card(x, y, w, h, title, lines, dash=""):
        b.append(box(x, y, w, h, dash=dash))
        b.append(t(x + 20, y + 34, title, 17, INK, 600))
        for i, s in enumerate(lines):
            b.append(t(x + 20, y + 62 + i * 24, s, 15, BODY))

    # 1 Inputs
    column(64, "1", "Inputs")
    card(64, 224, 270, 168, "Seller's price book", ["Tiers, fences, allowances", "Graduated discounts", "Add-ons",
                                                         "Price rule"])
    card(64, 412, 270, 168, "Buyer's own inputs", ["Units it needs", "Hours its staff spend today",
                                                    "API traffic or page volume", "Cost per hour"])
    # 2 Calculations
    column(392, "2", "Calculate")
    b.append(box(392, 224, 330, 168))
    b.append(t(412, 258, "Quote in seven steps", 17, INK, 600))
    steps = ["Base price per unit", "× units", "− graduated discount", "+ overage", "× 12 months",
             "+ platform fee", "+ add-ons"]
    for i, s in enumerate(steps):
        col, row = divmod(i, 4)
        b.append(t(412 + col * 160, 288 + row * 24, s, 15, BODY))
    b.append(box(392, 412, 330, 168))
    b.append(t(412, 446, "Value check", 17, INK, 600))
    b.append(t(412, 474, "Hours the buyer's staff would", 15, BODY))
    b.append(t(412, 498, "otherwise spend, on three bases", 15, BODY))
    b.append(box(412, 514, 290, 50, fill=PAPER, stroke=FAINT, dash="4 4"))
    b.append(t(428, 544, "Assumed revenue: kept apart", 15, MUTED, italic=True))

    for y in (308, 496):
        b.append(link(342, y, 384))

    # 3 Check
    column(780, "3", "Check")
    b.append(box(780, 224, 280, 356))
    b.append(t(800, 258, "Price check", 17, INK, 600))
    b.append(t(920, 330, "Annual quote", 17, BODY, anchor="middle"))
    b.append(line(830, 346, 1010, 346, INK, 1.5))
    b.append(t(920, 374, "Modeled savings, same basis", 17, BODY, anchor="middle"))
    b.append(t(920, 438, "Flag above 50%", 26, ACCENT, 500, SERIF, anchor="middle"))
    b.append(t(920, 470, "and show the price", 15, MUTED, anchor="middle"))
    b.append(t(920, 492, "the rule allows", 15, MUTED, anchor="middle"))
    b.append(link(730, 308, 772))
    b.append(link(730, 496, 772))

    # 4 Hand over
    column(1118, "4", "Hand over")
    card(1118, 224, 218, 168, "Buyer summary", ["Numbers checked", "against model", "outputs before", "it is sent"])
    card(1118, 412, 218, 168, "Sensitivity", ["Which inputs to", "confirm with the", "buyer first"])
    b.append(link(1068, 402, 1110))

    b.append(line(64, 640, 1336, 640, RULE))
    b.append(t(64, 680, "Three synthetic products: an SDK generator priced per SDK, a document API priced per",
               18, MUTED))
    b.append(t(64, 708, "document type with pooled pages and a support agent priced per resolution.", 18, MUTED))
    return svg(1400, 760, b)


# --------------------------------------------------------------------------- quote ledger


def quote_ledger() -> str:
    s = load_scenario("sdk_generator")
    q = s.quote()
    tier = s.price_book.tier(q.tier)
    b: list[str] = []
    header(b, "A quote built in seven steps",
           f"Synthetic {q.tier} quote: {q.units} SDKs, {q.secondary:,.0f} endpoints, no add-ons")
    ops = ["", "×", "−", "+", "×", "+", "+"]
    labels = ["Base price per SDK", "Number of SDKs", "Graduated volume discount, base only",
              "Overage on endpoints past the allowance", "Twelve months", "Platform fee", "Add-ons"]
    y = 200
    b.append(t(900, y, "Change", 15, MUTED, 600, anchor="end"))
    b.append(t(1180, y, "Running total", 15, MUTED, 600, anchor="end"))
    prev = 0.0
    for i, ln in enumerate(q.lines):
        if i in (0, 4):
            b.append(t(64, y + 30, "Monthly" if i == 0 else "Annual", 15, MUTED, 600))
            b.append(line(64, y + 42, 1336, y + 42))
            y += 82 if i == 0 else 76
        if ln.step == 2:
            change = f"× {q.units}"
        elif ln.step == 5:
            change = "× 12"
        elif ln.step == 1:
            change = f"${ln.amount:,.0f}"
        else:
            d = ln.amount - prev
            change = f"{'+' if d >= 0 else '−'}${abs(d):,.0f}"
        last = i == len(q.lines) - 1
        b.append(t(64, y, ln.step, 17, ACCENT, 600))
        b.append(t(96, y, ops[i], 20, INK, 500, SERIF))
        b.append(t(124, y, labels[i], 18, BODY))
        b.append(t(900, y, change, 18, MUTED if change in ("+$0", "−$0") else BODY, anchor="end"))
        b.append(t(1180, y, f"${ln.amount:,.0f}", 18, ACCENT if last else INK, 600, anchor="end"))
        prev = ln.amount
        y += 44
    b.append(line(64, y - 14, 1336, y - 14, INK, 1.2))
    b.append(t(124, y + 22, "Annual quote", 19, INK, 600))
    b.append(t(1180, y + 22, f"${q.annual:,.0f}", 24, ACCENT, 600, anchor="end"))
    extra = q.secondary - tier.included_secondary
    b.append(t(124, y + 60, f"{q.tier} covers {tier.included_secondary:,.0f} endpoints per SDK, so {extra:,.0f} extra "
               f"endpoints cost ${tier.overage_per_secondary:,.0f} each per SDK a month. Basic is cheaper but stops at "
               "2 SDKs.", 15, MUTED, italic=True, font=SERIF))
    return svg(1400, y + 96, b)


# --------------------------------------------------------------------------- seats or units


def seat_chart() -> str:
    s = load_scenario("sdk_generator")
    runs = sweep(s)
    cross = crossover(runs)
    b: list[str] = []
    header(b, "Per-SDK pricing fits these synthetic buyers better than seats unless headcount tracks traffic",
           "Share of 1,000 synthetic buyers whose price is out of line with their savings. "
           "Every scheme raises the same revenue.", size=33)
    x0, x1, y0, y1 = 120, 1080, 210, 640
    ymax = 0.7

    def px(v):
        return x0 + (x1 - x0) * v

    def py(v):
        return y1 - (y1 - y0) * v / ymax

    for k in range(0, 8):
        v = k / 10
        b.append(line(x0, py(v), x1, py(v), RULE))
        b.append(t(x0 - 14, py(v) + 5, f"{v:.0%}", 14, MUTED, anchor="end"))
    for v in (0, 0.2, 0.4, 0.6, 0.8, 1.0):
        b.append(t(px(v), y1 + 28, f"{v:.1f}", 14, MUTED, anchor="middle"))
    b.append(t((x0 + x1) / 2, y1 + 60, "How closely the buyer's engineering headcount follows its API traffic "
                                       "(correlation, an assumption)", 15, BODY, anchor="middle"))
    if cross is not None:
        b.append(line(px(cross), y0 - 4, px(cross), y1, INK, 1, "3 4"))
        b.append(t(px(cross) - 10, y0 + 10, f"Seats catch up at {cross}", 15, INK, 500, anchor="end"))
    series = [("seat", ACCENT, "Per engineer seat"), ("per_sdk", SECOND, "Per SDK"),
              ("layered", INK, "Per SDK plus a traffic layer")]
    for key, color, name in series:
        pts = [(px(r["headcount_link"]), py(r["schemes"][key].out_of_line)) for r in runs]
        b.append(path(pts, color))
        for x, y in pts:
            b.append(dot(x, y, color))
        end = runs[-1]["schemes"][key].out_of_line
        start = runs[0]["schemes"][key].out_of_line
        if key == "seat":
            b.append(t(x0 + 16, py(start) - 40, name, 16, color, 600))
            b.append(t(x0 + 16, py(start) - 18, f"{start:.1%} out of line at 0, {end:.1%} at 1", 14, MUTED))
        else:
            b.append(t(x1 + 22, py(end) - 4, name, 16, color, 600))
            b.append(t(x1 + 22, py(end) + 18, f"{end:.1%} at any value", 14, MUTED))
    b.append(t(64, 740, "Out of line: the price takes more than double the median buyer's share of savings "
                        "or less than half of it. The traffic layer raises 30% of revenue.", 15, MUTED))
    b.append(t(64, 764, "Seed 42. Value has no headcount term, traffic has no noise of its own and endpoints follow "
                        "API scale. The ranking can flip when these change (see the README).", 15, MUTED))
    return svg(1400, 790, b)


# --------------------------------------------------------------------------- support agent


def support_chart() -> str:
    s = load_scenario("support_agent")
    team = s.team
    rates = [i / 100 for i in range(10, 91, 5)]
    rows = support_path(team, rates)
    b: list[str] = []
    header(b, "Seat revenue falls as the agent resolves more",
           f"Synthetic support team: {team.conversations_per_month:,.0f} conversations a month, "
           f"${team.seat_price_per_month:,.0f} a seat, ${team.price_per_resolution:.2f} per resolution")
    x0, x1, y0, y1 = 130, 1040, 200, 600
    top = max(r["seats_plus_resolutions"] for r in rows) * 1.1

    def px(v):
        return x0 + (x1 - x0) * (v - 0.1) / 0.8

    def py(v):
        return y1 - (y1 - y0) * v / top

    step = 5000
    for k in range(0, int(top // step) + 1):
        v = k * step
        b.append(line(x0, py(v), x1, py(v), RULE))
        b.append(t(x0 - 14, py(v) + 5, f"${v:,.0f}", 14, MUTED, anchor="end"))
    for v in (0.1, 0.3, 0.5, 0.7, 0.9):
        b.append(t(px(v), y1 + 28, f"{v:.0%}", 14, MUTED, anchor="middle"))
    b.append(t((x0 + x1) / 2, y1 + 60, "Share of conversations the agent resolves", 15, BODY, anchor="middle"))
    confirmed = [r["seat_pricing"] + r["confirmed_resolutions"] * team.price_per_resolution for r in rows]
    lines = [
        ([r["seats_plus_resolutions"] for r in rows], SECOND, "", "Seats plus resolutions"),
        (confirmed, SECOND, "6 6", "If only confirmed resolutions were billed"),
        ([r["seat_pricing"] for r in rows], ACCENT, "", "Seat pricing"),
    ]
    for ys, color, dash, name in lines:
        pts = [(px(x), py(y)) for x, y in zip(rates, ys)]
        b.append(path(pts, color, 3, dash))
        b.append(dot(*pts[-1], color))
        words = name.split(" if ") if False else [name]
        b.append(t(x1 + 20, pts[-1][1] - 2, words[0] if len(name) < 26 else name[:name.rfind(" ", 0, 26)],
                   15, color, 600))
        if len(name) >= 26:
            b.append(t(x1 + 20, pts[-1][1] + 18, name[name.rfind(" ", 0, 26) + 1:], 15, color, 600))
        b.append(t(x1 + 20, pts[-1][1] + (38 if len(name) >= 26 else 18), f"${ys[-1]:,.0f} a month at 90%",
                   14, MUTED))
    b.append(t(64, 712, f"{team.assumed_share:.0%} of billed resolutions are assumed to be customers who left "
                        "without confirming the answer helped.", 15, MUTED))
    return svg(1400, 740, b)


# --------------------------------------------------------------------------- social preview


def social_preview() -> str:
    b: list[str] = []
    b.append(line(80, 96, 1200, 96, INK, 1.2))
    b.append(t(80, 214, "Unit pricing and value check", 64, INK, 500, SERIF))
    b.append(t(80, 272, "Price the work in a unit the buyer counts, then let the buyer check it.", 28, MUTED,
               400, SERIF, italic=True))
    items = ["Quote in seven steps", "Value check on modeled savings", "Seats against per-SDK pricing",
             "Streamlit app for your own inputs"]
    for i, s in enumerate(items):
        y = 372 + i * 50
        b.append(f'<rect x="80" y="{y - 16}" width="10" height="10" fill="{ACCENT}"/>')
        b.append(t(108, y - 6, s, 24, BODY))
    b.append(line(80, 580, 1200, 580, RULE))
    b.append(t(80, 612, "Synthetic data. Python, MIT license.", 18, MUTED))
    return svg(1280, 640, b)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    files = {
        "overview.svg": overview(),
        "quote_steps.svg": quote_ledger(),
        "seats_vs_units.svg": seat_chart(),
        "support_revenue.svg": support_chart(),
        "social_preview.svg": social_preview(),
    }
    for name, content in files.items():
        (OUT / name).write_text(content)
    if "--png" in sys.argv:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
            for name in files:
                f = OUT / name
                w, h = (int(float(v)) for v in f.read_text().split('viewBox="0 0 ')[1].split('"')[0].split())
                page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
                page.goto(f.as_uri())
                page.evaluate("document.fonts.ready")
                page.wait_for_timeout(200)
                page.screenshot(path=str(f.with_suffix(".png")))
                page.close()
            browser.close()
    print("wrote", ", ".join(files))


if __name__ == "__main__":
    main()
