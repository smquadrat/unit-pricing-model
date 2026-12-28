"""Generated copy for the app: the result line, the change that would flip the verdict and the evidence figures.

Every number in these strings comes from the model results passed in. Tests check each figure
against the model, check that the copy changes with the inputs and check the voice rules.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .value import BASES, BASIS_PHRASES, ValueResult, price_test

FLIP = "What would change the result:"
WITHIN, OVER, NO_SAVINGS = "Within the price rule", "Over the price rule", "No savings to price against"
LOW_SHARE = 0.15  # under this, the result also says the price may be too low or the savings too generous


def money(x: float) -> str:
    """$53K, $1.05M: rounded for the first screen."""
    sign = "−" if x < 0 else ""  # a true minus, as in the other apps
    v = abs(x)
    if v >= 1_000_000:
        return f"{sign}${v / 1_000_000:.2f}M"
    if v >= 1_000:
        return f"{sign}${v / 1_000:,.0f}K"
    return f"{sign}${v:,.0f}"


def dollars(x: float) -> str:
    return f"${x:,.0f}"


def pct1(x: float) -> str:
    return f"{x * 100:.1f}%"


def pct0(x: float) -> str:
    # Halves round up (0.205 shows as 21%), the way a reader rounds.
    return f"{Decimal(repr(x * 100)).quantize(Decimal('1'), rounding=ROUND_HALF_UP)}%"


def join_and(items: list[str]) -> str:
    """a, b and c (no comma before 'and')."""
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


@dataclass(frozen=True)
class ResultLine:
    chip: str
    tone: str  # "ok", "breach" or "edge"
    sentence: str
    detail: str = ""  # a further sentence shown on wider screens

    @property
    def full(self) -> str:
        return f"{self.sentence} {self.detail}".strip()


def _other_bases(annual: float, v: ValueResult, basis: str, rule: float) -> str:
    others = [b for b in BASES if b != basis]
    parts = []
    for b in others:
        t = price_test(annual, v, b, rule)
        if t["has_savings"]:
            parts.append(f"{pct1(t['share'])} of {BASIS_PHRASES[b]}")
    if not parts:
        return ""
    if others == ["present_value"] and v.flows:
        # The app shows first-year savings only, so name the second figure by its horizon and say what it means.
        lead = f"Over {len(v.flows) - 1} months, with savings discounted to today,"
    else:
        lead = "On the other basis" if len(others) == 1 else "On the other bases"
    return f"{lead} it takes {join_and(parts)}."


def result_line(s, quote, v: ValueResult, basis: str, rule: float) -> ResultLine:
    """The first-screen sentence for the current inputs."""
    unit = s.units.primary_plural if s.units_needed != 1 else s.units.primary
    fence = s.fence(quote.tier)
    if fence:
        allowed = s.allowed_tiers()
        best = min((s.quote(t, add_ons=()) for t in allowed), key=lambda q: q.annual)
        t = price_test(best.annual, v, basis, rule)
        share = f", which takes {pct1(t['share'])} of {BASIS_PHRASES[basis]}" if t["has_savings"] else ""
        return ResultLine(
            chip="Tier not allowed",
            tone="breach",
            sentence=(f"{fence}. This buyer needs {s.units_needed} {unit} with {s.secondary_used:,.4g} "
                      f"{s.units.secondary_plural}. The cheapest tier it may buy is {best.tier} at "
                      f"{dollars(best.annual)} a year{share}."),
        )
    t = price_test(quote.annual, v, basis, rule)
    phrase = BASIS_PHRASES[basis]
    if not t["has_savings"]:
        return ResultLine(chip=NO_SAVINGS, tone="breach",
                          sentence="These inputs leave no modeled savings, so any price fails the rule.")
    share = t["share"]
    detail = _other_bases(quote.annual, v, basis, rule)
    fails_elsewhere = [b for b in BASES if b != basis
                       and not price_test(quote.annual, v, b, rule)["passes"]]
    if share > rule:
        return ResultLine(
            chip=OVER,
            tone="breach",
            sentence=(f"The quote takes {_over(share, rule)} of {phrase}, over the {pct0(rule)} price rule. The rule "
                      f"allows {money(t['allowed_price'])} a year."),
            detail=detail,
        )
    if fails_elsewhere:
        # The rule is judged on first-year savings, so the quote passes. Say plainly where a longer view disagrees.
        cause = (" One-time build hours make the first year the high basis." if basis == "first_year"
                 and v.flows and sum(v.flows[0].values()) > 0 else "")
        return ResultLine(
            chip=WITHIN,
            tone="edge",
            sentence=(f"The quote takes {pct1(share)} of {phrase}, within the {pct0(rule)} rule. {detail[:-1]}, above "
                      f"the rule.{cause}"),
        )
    if share < LOW_SHARE and share < rule:
        return ResultLine(
            chip=WITHIN,
            tone="ok",
            sentence=(f"The quote takes {pct1(share)} of {phrase}, far under the {pct0(rule)} rule. A share this "
                      "low can mean the price is too low or the savings inputs too generous."),
            detail=detail,
        )
    return ResultLine(
        chip=WITHIN,
        tone="ok",
        sentence=(f"The quote takes {pct1(share)} of {phrase}, leaving {money(t['allowed_price'] - quote.annual)} "
                  f"a year of headroom under the {pct0(rule)} rule."),
        detail=detail,
    )


def _over(share: float, rule: float) -> str:
    """Share over the rule, with two decimals when one decimal would read as exactly the rule."""
    shown = pct1(share)
    return shown if shown != pct1(rule) else f"{share * 100:.2f}%"


def flip_savings(annual: float, v: ValueResult, basis: str, rule: float) -> tuple[float, float] | None:
    """Savings on this basis at which the quote meets the rule, and the change from today as a share."""
    t = price_test(annual, v, basis, rule)
    if not t["has_savings"]:
        return None
    needed = t["quote_on_basis"] / rule
    return needed, needed / t["savings"] - 1


def flip_line(s, quote, v: ValueResult, basis: str, rule: float) -> str:
    if s.fence(quote.tier):
        return f"{FLIP} none until the tier changes. Every test below uses the tier as chosen."
    f = flip_savings(quote.annual, v, basis, rule)
    if f is None:
        needed = price_test(quote.annual, v, basis, rule)["quote_on_basis"] / rule
        return f"{FLIP} modeled savings would have to reach {money(needed)} before this quote passes the rule."
    needed, change = f
    if change <= 0:
        return (f"{FLIP} modeled savings would have to fall {pct0(-change)}, to {money(needed)}, before "
                "this quote reaches the rule.")
    return (f"{FLIP} modeled savings would have to rise {pct0(change)}, to {money(needed)}, before this "
            "quote passes the rule.")


def hours_on_basis(v: ValueResult, basis: str) -> float:
    """Net hours behind the savings on one basis (undiscounted hours for present value)."""
    if basis == "first_year":
        return sum(sum(f.values()) for f in v.flows[:13])
    total = sum(sum(f.values()) for f in v.flows)
    return total / (v.months / 12) if basis == "average_year" else total


# Figures from unitpricing.checks (random buyers and quotes) and unitpricing.compare (50 seeds),
# quoted in the app and README. Tests recompute every figure here. Update this block and the README
# together if they move.
CHECK_EVIDENCE: dict[str, float] = {
    "sdk_buyers": 500,
    "document_buyers": 500,
    "quotes": 2000,
    "document_steps": 15000,
}
SEED_EVIDENCE: dict[str, float] = {
    "seeds": 50,
    "buyers": 1000,
    "ranking_holds": 50,
    "per_sdk_low": 0.311,
    "per_sdk_high": 0.384,
    "seat_low": 0.369,
    "seat_high": 0.447,
    "layered_low": 0.205,
    "layered_high": 0.29,
    "crossover_low": 0.8,
    "crossover_high": 0.9,
}
