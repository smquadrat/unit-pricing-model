"""Which buyer inputs matter most and the highest price that passes the price check."""
from __future__ import annotations

from dataclasses import dataclass, fields, replace

from .value import BuyerInputs, DocumentBuyer, check_value, savings

# Inputs that only feed assumed revenue or set the horizon are left out of the sensitivity.
ASSUMED_ONLY = {"extra_user_growth_per_month", "revenue_per_call", "calls_per_user_per_month",
                  "assumed_value_per_page", "months"}
SHARE_FIELDS = {"user_growth_per_month", "page_growth_per_month", "straight_through_rate",
                "discount_rate_per_month"}

INPUT_LABELS = {
    "new_units": "New SDKs",
    "existing_units": "SDKs already maintained",
    "hours_to_build_unit": "Hours to build one SDK",
    "api_calls_per_month": "API calls a month",
    "issues_per_million_calls": "Support issues per million calls",
    "hours_per_issue": "Hours per support issue",
    "users": "Developer users today",
    "user_growth_per_month": "User growth a month",
    "onboarding_hours_per_new_user": "Onboarding hours per new user",
    "spec_changes_per_year": "API changes a year",
    "hours_per_spec_change_per_unit": "Hours per API change, per SDK",
    "cost_per_hour": "Cost per hour of staff time",
    "discount_rate_per_month": "Discount rate a month",
    "document_types": "Document types",
    "setup_hours_per_document_type": "Setup hours per document type",
    "pages_per_month": "Pages a month",
    "page_growth_per_month": "Page growth a month",
    "minutes_per_page_manual": "Minutes to key a page by hand",
    "straight_through_rate": "Share of pages no one touches",
    "review_minutes_per_exception": "Minutes to review a flagged page",
}


@dataclass(frozen=True)
class Swing:
    field: str
    label: str
    low_input: float
    high_input: float
    low_npv: float
    high_npv: float
    base_npv: float

    @property
    def width(self) -> float:
        return abs(self.high_npv - self.low_npv)

    @property
    def low_change(self) -> float:
        """Change in modeled savings when the input moves down, as a share of the base."""
        return (self.low_npv - self.base_npv) / self.base_npv if self.base_npv else 0.0

    @property
    def high_change(self) -> float:
        return (self.high_npv - self.base_npv) / self.base_npv if self.base_npv else 0.0


def sensitivity(buyer: BuyerInputs | DocumentBuyer, step: float = 0.25, basis: str = "present_value") -> list[Swing]:
    """Move each modeled input down and up by step (counts by one) and rerun the value check.

    Savings are measured on one basis (present value by default; the app passes the chosen one).

    Returned widest swing first. Inputs at zero are skipped, since a percentage
    change leaves them at zero. A count that cannot go lower (one document type,
    one SDK with none already maintained) is moved up only.
    """
    def total(b: BuyerInputs | DocumentBuyer) -> float:
        return savings(check_value(b), basis)

    base = total(buyer)
    out = []
    for f in fields(buyer):
        if f.name in ASSUMED_ONLY:
            continue
        x = getattr(buyer, f.name)
        if not x:
            continue
        if isinstance(x, int):
            floor = 1
            if f.name == "existing_units":
                floor = 0 if getattr(buyer, "new_units", 0) >= 1 else 1
            elif f.name == "new_units":
                floor = 0 if getattr(buyer, "existing_units", 0) >= 1 else 1
            lo, hi = max(floor, x - 1), x + 1
        else:
            lo, hi = x * (1 - step), x * (1 + step)
            if f.name in SHARE_FIELDS:
                hi = min(hi, 1.0)
        lo_npv = base if lo == x else total(replace(buyer, **{f.name: lo}))
        hi_npv = total(replace(buyer, **{f.name: hi}))
        out.append(Swing(f.name, INPUT_LABELS.get(f.name, f.name), lo, hi, lo_npv, hi_npv, base))
    return sorted(out, key=lambda s: s.width, reverse=True)


def break_even(scenario, max_share: float | None = None) -> dict:
    """The highest annual price that passes the price check and each tier's quote against it."""
    v = scenario.value()
    share = scenario.price_book.max_price_share if max_share is None else max_share
    ceiling = max(0.0, v.annual_modeled * share)
    tiers = {}
    for t in scenario.price_book.tiers:
        q = scenario.quote(tier=t.name, add_ons=())
        tiers[t.name] = {"annual": q.annual, "headroom": ceiling - q.annual, "passes": q.annual <= ceiling,
                         "allowed": not scenario.fence(t.name)}
    return {"ceiling": ceiling, "max_share": share, "annual_modeled": v.annual_modeled, "tiers": tiers}
