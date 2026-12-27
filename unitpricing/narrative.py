"""Generated copy for the app: the result line, the nearest flip, Try this and the evidence figures.

Every number in these strings comes from the model results passed in. Tests check each figure
against the model, check that the copy changes with the inputs and check the voice rules.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import ROUND_HALF_UP, Decimal

from .value import BASES, BASIS_PHRASES, ValueResult, check_value, price_test, savings, savings_by_source

LOW_SHARE = 0.15  # under this, the result also says the price may be too low or the savings too generous


def money(x: float) -> str:
    """$53K, $1.05M: rounded for the first screen."""
    sign = "-" if x < 0 else ""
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
    lead = "On the other basis" if len(others) == 1 else "On the other bases"
    return f"{lead} it takes {join_and(parts)}."


def result_line(s, quote, v: ValueResult, basis: str, rule: float) -> ResultLine:
    """The first-screen sentence for the current inputs."""
    unit = s.units.primary_plural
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
        return ResultLine(chip="No modeled savings", tone="breach",
                          sentence="These inputs leave no modeled savings, so any price fails the rule.")
    share = t["share"]
    detail = _other_bases(quote.annual, v, basis, rule)
    fails_elsewhere = [b for b in BASES if b != basis
                       and not price_test(quote.annual, v, b, rule)["passes"]]
    if share > rule:
        return ResultLine(
            chip="Over the rule",
            tone="breach",
            sentence=(f"The quote takes {pct1(share)} of {phrase}, over the {pct0(rule)} rule. The rule allows "
                      f"{dollars(t['allowed_price'])} a year on this basis."),
            detail=detail,
        )
    if fails_elsewhere:
        others = join_and([f"{BASIS_PHRASES[b]} ({pct1(price_test(quote.annual, v, b, rule)['share'])})"
                           for b in fails_elsewhere])
        cause = (" One-time build hours make the first year the high basis." if basis == "first_year"
                 and v.flows and sum(v.flows[0].values()) > 0 else "")
        return ResultLine(
            chip="Passes on this basis only",
            tone="edge",
            sentence=(f"The quote takes {pct1(share)} of {phrase}, under the {pct0(rule)} rule, but fails it on "
                      f"{others}.{cause}"),
        )
    if share < LOW_SHARE and share < rule:
        return ResultLine(
            chip="Under the rule",
            tone="ok",
            sentence=(f"The quote takes {pct1(share)} of {phrase}, far under the {pct0(rule)} rule. A share this "
                      "low can mean the price is too low or the savings inputs too generous."),
            detail=detail,
        )
    return ResultLine(
        chip="Under the rule",
        tone="ok",
        sentence=(f"The quote takes {pct1(share)} of {phrase}, leaving {dollars(t['allowed_price'] - quote.annual)} "
                  f"a year of headroom under the {pct0(rule)} rule."),
        detail=detail,
    )


def flip_savings(annual: float, v: ValueResult, basis: str, rule: float) -> tuple[float, float] | None:
    """Savings on this basis at which the quote meets the rule, and the change from today as a share."""
    t = price_test(annual, v, basis, rule)
    if not t["has_savings"]:
        return None
    needed = t["quote_on_basis"] / rule
    return needed, needed / t["savings"] - 1


def flip_line(s, quote, v: ValueResult, basis: str, rule: float) -> str:
    if s.fence(quote.tier):
        return "Nearest flip: none until the tier changes. Every test below uses the tier as chosen."
    f = flip_savings(quote.annual, v, basis, rule)
    if f is None:
        return "Nearest flip: any modeled savings above zero, which needs more hours saved or a higher staff cost."
    needed, change = f
    if change <= 0:
        return (f"Nearest flip: modeled savings would have to fall {pct0(-change)}, to {money(needed)}, before "
                "this quote reaches the rule.")
    return (f"Nearest flip: modeled savings would have to rise {pct0(change)}, to {money(needed)}, before this "
            "quote passes the rule.")


@dataclass(frozen=True)
class TryThis:
    label: str
    field: str         # registry key of the bench input it changes
    value: float       # the value it sets, in the field's own units
    explains: str


def try_this(s, quote, basis: str, rule: float, field_values: dict) -> TryThis:
    """One change that shows the model pushing back, with its effect computed before it is applied."""
    b = s.effective_buyer
    v = check_value(b)
    phrase = BASIS_PHRASES[basis]
    if s.kind == "document":
        if b.straight_through_rate > 0.4:
            target, label = 0.40, "Try this: cut pages passing without review to 40%"
        else:
            target, label = 0.90, "Try this: raise pages passing without review to 90%"
        after = check_value(replace(b, straight_through_rate=target))
        t = price_test(quote.annual, after, basis, rule)
        share = pct1(t["share"]) if t["has_savings"] else "no share"
        return TryThis(label, "stp", round(target * 100),
                       f"More pages need a person to check them, so {phrase} move from {money(savings(v, basis))} to "
                       f"{money(savings(after, basis))} and the quote’s share becomes {share}.")
    if b.issues_per_million_calls > 0:
        target = b.issues_per_million_calls / 2
        src = savings_by_source(v, basis)
        support_share = src.get("maintenance", 0.0) / savings(v, basis) if savings(v, basis) else 0.0
        after = check_value(replace(b, issues_per_million_calls=target))
        t = price_test(quote.annual, after, basis, rule)
        share = pct1(t["share"]) if t["has_savings"] else "no share"
        return TryThis(
            "Try this: halve support issues",
            "issues",
            round(field_values.get("issues", b.issues_per_million_calls) / 2, 2),
            f"Support is {pct0(support_share)} of {phrase}, so halving issues per million calls moves savings from "
            f"{money(savings(v, basis))} to {money(savings(after, basis))} and the quote’s share to {share}.",
        )
    target = b.cost_per_hour / 2
    after = check_value(replace(b, cost_per_hour=target))
    t = price_test(quote.annual, after, basis, rule)
    share = pct1(t["share"]) if t["has_savings"] else "no share"
    return TryThis("Try this: halve the staff cost an hour", "cost", round(target),
                   f"Savings move from {money(savings(v, basis))} to {money(savings(after, basis))} and the quote’s "
                   f"share to {share}.")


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
