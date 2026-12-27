"""Value checks: what a buyer saves by buying the work instead of doing it in-house.

Modeled savings (hours of the buyer's own staff) are kept separate from
assumed revenue, which is larger in many value cases and much harder to check.

Two buyers are modeled. An SDK buyer would otherwise build and maintain SDKs
with its own engineers. A document buyer would otherwise key pages in by hand.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class BuyerInputs:
    """Inputs an SDK buyer can enter themselves. Every default in the scenarios is synthetic."""
    new_units: int                     # SDKs the buyer would otherwise build from scratch
    existing_units: int                # SDKs the buyer already maintains and would migrate
    hours_to_build_unit: float         # one-time engineering hours per new SDK
    api_calls_per_month: float         # current monthly calls through the buyer's API
    issues_per_million_calls: float    # support issues per million calls that need an engineer
    hours_per_issue: float
    users: float                       # developer users of the buyer's API today
    user_growth_per_month: float       # organic monthly growth in users
    onboarding_hours_per_new_user: float
    spec_changes_per_year: float
    hours_per_spec_change_per_unit: float
    cost_per_hour: float
    months: int = 36
    discount_rate_per_month: float = 0.01
    # Assumed revenue growth: kept separate on purpose
    extra_user_growth_per_month: float = 0.0
    revenue_per_call: float = 0.0
    calls_per_user_per_month: float = 0.0


@dataclass(frozen=True)
class DocumentBuyer:
    """Inputs a buyer of a document extraction API can enter themselves. Synthetic in the scenarios."""
    document_types: int                    # invoices, receipts, purchase orders and so on
    setup_hours_per_document_type: float   # the buyer's own one-time work to set up each type
    pages_per_month: float
    page_growth_per_month: float
    minutes_per_page_manual: float         # keying a page in by hand today
    straight_through_rate: float           # share of pages no one touches, from the buyer's own pilot
    review_minutes_per_exception: float    # checking a page the API flags, with fields filled in
    cost_per_hour: float
    months: int = 36
    discount_rate_per_month: float = 0.01
    # Assumed value, kept separate: for example early-payment discounts from faster processing
    assumed_value_per_page: float = 0.0


@dataclass(frozen=True)
class ValueResult:
    hours: dict[str, float]               # hours saved by category over the horizon
    modeled_npv: float                    # present value of net hours saved
    assumed_revenue_npv: float            # present value of assumed extra revenue or value
    annual_modeled: float                 # average yearly value of net hours saved, undiscounted
    offsets: dict[str, float] = field(default_factory=dict)  # hours the buyer still spends
    # Net hours by category for month 0 (one-time work) and each month after. Offsets are negative.
    flows: tuple[dict[str, float], ...] = ()
    cost_per_hour: float = 0.0
    discount_rate_per_month: float = 0.0

    @property
    def total_hours(self) -> float:
        """Gross hours saved, before offsets."""
        return sum(self.hours.values())

    @property
    def net_hours(self) -> float:
        return self.total_hours - sum(self.offsets.values())

    @property
    def months(self) -> int:
        return len(self.flows) - 1

    def share(self, category: str) -> float:
        """A category's share of gross hours saved."""
        return self.hours[category] / self.total_hours if self.total_hours else 0.0


LABELS = {
    "build": "Building the SDKs",
    "maintenance": "Handling support issues",
    "onboarding": "Onboarding new users",
    "spec_changes": "Updating SDKs after API changes",
    "entry": "Keying pages in by hand",
    "review": "Reviewing flagged pages",
    "setup": "Setting up document types",
}

# --------------------------------------------------------------------------- savings bases
#
# The same monthly hours give three bases. First year: month 0 (one-time work) plus months 1 to 12.
# Average year: every month, divided by the number of years. Present value: every month discounted
# at the monthly rate, month 0 undiscounted. The quote is compared on the same basis: the annual quote
# for the first two, and the present value of one payment at the start of each year for the third.

# The two bases a seller quotes against. Average year is still computed (annual_modeled, the README
# tables) but is no longer offered as a basis: its shares sit within a point of first year's.
BASES = ("first_year", "present_value")
ALL_BASES = ("first_year", "average_year", "present_value")
BASIS_LABELS = {"first_year": "First year", "average_year": "Average year", "present_value": "Present value"}
BASIS_PHRASES = {"first_year": "first-year savings", "average_year": "average yearly savings",
                 "present_value": "the present value of savings"}


def savings_by_source(r: ValueResult, basis: str) -> dict[str, float]:
    """Dollar savings by category on one basis. Offsets (review, setup) are negative."""
    if basis not in ALL_BASES:
        raise ValueError(f"basis must be one of {', '.join(ALL_BASES)}")
    out: dict[str, float] = {}
    for month, flow in enumerate(r.flows):
        if basis == "first_year" and month > 12:
            break
        weight = r.cost_per_hour
        if basis == "average_year":
            weight /= r.months / 12
        elif basis == "present_value":
            weight *= (1 + r.discount_rate_per_month) ** -month
        for cat, h in flow.items():
            out[cat] = out.get(cat, 0.0) + h * weight
    return out


def savings(r: ValueResult, basis: str) -> float:
    """Total modeled savings on one basis. The sources always sum to this."""
    return sum(savings_by_source(r, basis).values())


def payment_factor(r: ValueResult, basis: str) -> float:
    """What one year's quote counts for on this basis: 1, or the present value of a payment each year."""
    if basis != "present_value":
        return 1.0
    years = r.months // 12
    return sum((1 + r.discount_rate_per_month) ** -(12 * y) for y in range(years))


def price_test(annual_price: float, r: ValueResult, basis: str, max_share: float = 0.5) -> dict:
    """The quote as a share of modeled savings on one basis, and the annual price the rule allows."""
    total = savings(r, basis)
    factor = payment_factor(r, basis)
    has_value = total > 0
    share = annual_price * factor / total if has_value else float("inf")
    allowed = max_share * total / factor if has_value else 0.0
    return {"basis": basis, "savings": total, "quote_on_basis": annual_price * factor, "share": share,
            "passes": share <= max_share, "allowed_price": allowed, "max_share": max_share,
            "has_savings": has_value}


def _result(flows: list[dict[str, float]], b, assumed_npv: float, offset_keys: tuple[str, ...] = ()) -> ValueResult:
    hours: dict[str, float] = {}
    offsets: dict[str, float] = {}
    for flow in flows:
        for cat, h in flow.items():
            if cat in offset_keys:
                offsets[cat] = offsets.get(cat, 0.0) - h
            else:
                hours[cat] = hours.get(cat, 0.0) + h
    proto = ValueResult(hours, 0.0, assumed_npv, 0.0, offsets, tuple(flows), b.cost_per_hour,
                        b.discount_rate_per_month)
    return replace(proto, modeled_npv=savings(proto, "present_value"), annual_modeled=savings(proto, "average_year"))


def value_check(b: BuyerInputs) -> ValueResult:
    units = b.new_units + b.existing_units
    flows: list[dict[str, float]] = [{"build": b.hours_to_build_unit * b.new_units, "maintenance": 0.0,
                                      "onboarding": 0.0, "spec_changes": 0.0}]
    assumed_npv = 0.0
    users = b.users
    calls_per_user = b.api_calls_per_month / b.users if b.users else 0.0
    for month in range(1, b.months + 1):
        new_users = users * b.user_growth_per_month
        users += new_users
        calls = users * calls_per_user
        flows.append({
            "build": 0.0,
            "maintenance": calls / 1e6 * b.issues_per_million_calls * b.hours_per_issue,
            "onboarding": new_users * b.onboarding_hours_per_new_user,
            "spec_changes": b.spec_changes_per_year * b.hours_per_spec_change_per_unit * units / 12,
        })
        factor = (1 + b.discount_rate_per_month) ** -month
        extra_users = b.users * ((1 + b.user_growth_per_month + b.extra_user_growth_per_month) ** month
                                 - (1 + b.user_growth_per_month) ** month)
        assumed_npv += extra_users * b.calls_per_user_per_month * b.revenue_per_call * factor
    return _result(flows, b, assumed_npv)


def document_value_check(b: DocumentBuyer) -> ValueResult:
    """Hours of manual entry the API removes, less review of flagged pages and setup."""
    flows: list[dict[str, float]] = [{"entry": 0.0, "review": 0.0,
                                      "setup": -b.setup_hours_per_document_type * b.document_types}]
    assumed_npv = 0.0
    pages = b.pages_per_month
    for month in range(1, b.months + 1):
        pages *= 1 + b.page_growth_per_month  # grows from today's volume, as users do in value_check
        flows.append({
            "entry": pages * b.minutes_per_page_manual / 60,
            "review": -pages * (1 - b.straight_through_rate) * b.review_minutes_per_exception / 60,
            "setup": 0.0,
        })
        assumed_npv += pages * b.assumed_value_per_page * (1 + b.discount_rate_per_month) ** -month
    return _result(flows, b, assumed_npv, offset_keys=("review", "setup"))


def check_value(buyer: BuyerInputs | DocumentBuyer) -> ValueResult:
    """Run the value check that fits the buyer."""
    if isinstance(buyer, DocumentBuyer):
        return document_value_check(buyer)
    return value_check(buyer)


def price_check(annual_price: float, result: ValueResult, max_share: float = 0.5) -> dict:
    """Flag a price that takes more than max_share of the buyer's modeled yearly savings (average year).

    Kept for the command line. price_test covers every basis.
    With no modeled savings, any price is flagged.
    """
    t = price_test(annual_price, result, "average_year", max_share)
    return {"price_share_of_modeled": t["share"], "flag": not t["passes"], "max_share": max_share,
            "highest_passing_price": t["allowed_price"], "has_modeled_savings": t["has_savings"]}


# Published estimates of how AI coding tools change task time (negative = less time).
# Peng et al. 2023, Paradis et al. 2024, Becker et al. 2025 (METR). See docs/ASSUMPTIONS.md.
AI_EFFECTS = {"copilot_2023": -0.558, "google_2024": -0.21, "metr_2025": 0.19}
AI_STUDY_PHRASES = {
    "copilot_2023": "the GitHub Copilot experiment",
    "google_2024": "Google's experiment",
    "metr_2025": "METR's experiment",
}
AI_SCOPES = {"build": "building only", "all": "building, support issues and API updates"}
AI_STUDY_LABELS = {
    "copilot_2023": "GitHub Copilot experiment, 2023",
    "google_2024": "Google experiment, 2024",
    "metr_2025": "METR experiment, 2025",
}


def with_ai_in_house(b: BuyerInputs, effect: float, applies_to: str = "build") -> BuyerInputs:
    """Buyer inputs if the buyer's own engineers used AI tools with the given effect on time.

    applies_to="build" changes only the one-time build hours. "all" also changes
    the hours to handle support issues and to update SDKs after API changes.
    Onboarding new developer users is mostly not coding work, so it is left alone.
    """
    k = 1 + effect
    if applies_to == "build":
        return replace(b, hours_to_build_unit=b.hours_to_build_unit * k)
    if applies_to == "all":
        return replace(b,
                       hours_to_build_unit=b.hours_to_build_unit * k,
                       hours_per_issue=b.hours_per_issue * k,
                       hours_per_spec_change_per_unit=b.hours_per_spec_change_per_unit * k)
    raise ValueError("applies_to must be 'build' or 'all'")
