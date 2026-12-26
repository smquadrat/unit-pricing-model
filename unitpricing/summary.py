"""Buyer-facing summary and a check on the numbers in it.

The summary here is filled from a template. If a person or a language model
writes or edits it instead, run check_numbers on the draft before anyone sends
it. The check lists every number in the text that does not match a model output
in the form the summary prints it. It catches a wrong or invented figure. It does
not catch a correct figure attached to the wrong claim, so a person still reads
the text.
"""
from __future__ import annotations

import re

from .quote import Quote
from .value import AI_SCOPES, AI_STUDY_PHRASES, BASIS_PHRASES, ValueResult, price_test, savings

NUMBER = re.compile(r"\$?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)")


PHRASES = {
    "build": "building the SDKs",
    "maintenance": "handling support issues",
    "onboarding": "onboarding new users",
    "spec_changes": "updating SDKs after API changes",
    "entry": "keying pages in by hand",
    "review": "reviewing flagged pages",
    "setup": "setting up document types",
}


def money(x: float) -> str:
    return f"${x:,.0f}"


def _years(months: int) -> str:
    return {12: "one year", 24: "two years", 36: "three years", 48: "four years", 60: "five years"}.get(
        months, f"{months} months")


def summary(quote: Quote, value: ValueResult, scenario=None, basis: str = "first_year") -> str:
    """A short summary for the buyer, in plain sentences. Assumed value is left out on purpose."""
    units = scenario.units if scenario else None
    plural = units.primary_plural if units else "SDKs"
    months = scenario.buyer.months if scenario else 36
    rule = scenario.price_book.max_price_share if scenario else 0.5
    who = "your team" if scenario and scenario.kind == "document" else "your engineers"
    text = (
        f"Annual price: {money(quote.annual)} for {quote.units} {plural} on the {quote.tier} tier. "
        f"Hours {who} would not spend over {_years(months)}: {value.net_hours:,.0f}, "
        f"worth {money(value.modeled_npv)} in present value. "
    )
    biggest = sorted(value.hours, key=value.hours.get, reverse=True)
    if value.offsets:
        offset_words = " and ".join(f"{PHRASES[k]} ({value.offsets[k]:,.0f} hours)"
                                    for k in value.offsets if value.offsets[k])
        text += (f"That is {PHRASES[biggest[0]]} ({value.hours[biggest[0]]:,.0f} hours) "
                 f"less {offset_words}. ")
    else:
        parts = [f"{PHRASES[k]} is {value.share(k):.0%}" for k in biggest]
        text += "Of those hours, " + ", ".join(parts[:-1]) + f" and {parts[-1]}. "
    t = price_test(quote.annual, value, basis, rule)
    if t["has_savings"]:
        text += (f"The price is {t['share'] * 100:.1f}% of {BASIS_PHRASES[basis]} "
                 f"({money(savings(value, basis))}). ")
    if scenario is not None and scenario.ai_coding:
        study, scope = scenario.ai_coding
        text += (f"These hours assume your engineers use AI coding tools, with the effect on task time "
                 f"found in {AI_STUDY_PHRASES[study]} applied to {AI_SCOPES[scope]}. ")
    text += "Every figure comes from your own inputs. You can change any of them."
    return text.strip()


def allowed_numbers(quote: Quote, value: ValueResult, scenario=None) -> set[str]:
    """Every number the summary may state, in the forms it may be written."""
    max_share = scenario.price_book.max_price_share if scenario else 0.5
    nums = [quote.annual, value.total_hours, value.net_hours, value.modeled_npv,
            value.assumed_revenue_npv, value.annual_modeled, value.annual_modeled * max_share,
            quote.units, quote.secondary, *value.hours.values(), *value.offsets.values(),
            *(line.amount for line in quote.lines)]
    out = {f"{n:,.0f}" for n in nums}
    for cat in value.hours:
        out.add(f"{round(value.share(cat) * 100):d}")
    if value.annual_modeled > 0:
        share = quote.annual / value.annual_modeled * 100
        out.update({f"{share:.0f}", f"{share:.1f}"})
    out.add(f"{round(max_share * 100):d}")
    from .value import BASES
    for basis in BASES:
        t = price_test(quote.annual, value, basis, max_share)
        out.add(f"{savings(value, basis):,.0f}")
        if t["has_savings"]:
            out.update({f"{t['share'] * 100:.1f}", f"{t['share'] * 100:.0f}"})
    months = scenario.buyer.months if scenario else 36
    out.update({str(months), str(months // 12)})
    return out


def check_numbers(text: str, quote: Quote, value: ValueResult, scenario=None) -> list[str]:
    """Numbers in text that the model did not produce. Empty means the text passes."""
    allowed = allowed_numbers(quote, value, scenario)
    return [m.group(1) for m in NUMBER.finditer(text) if m.group(1) not in allowed]
