"""Value checks: what a buyer saves by buying the work instead of doing it in-house.

Savings the buyer can verify (hours of their own staff) are kept separate from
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
    verifiable_npv: float                 # present value of net hours saved
    assumed_revenue_npv: float            # present value of assumed extra revenue or value
    annual_verifiable: float              # average yearly value of net hours saved, undiscounted
    offsets: dict[str, float] = field(default_factory=dict)  # hours the buyer still spends

    @property
    def total_hours(self) -> float:
        """Gross hours saved, before offsets."""
        return sum(self.hours.values())

    @property
    def net_hours(self) -> float:
        return self.total_hours - sum(self.offsets.values())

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


def value_check(b: BuyerInputs) -> ValueResult:
    units = b.new_units + b.existing_units
    hours = {"build": 0.0, "maintenance": 0.0, "onboarding": 0.0, "spec_changes": 0.0}
    verifiable_npv = 0.0
    assumed_npv = 0.0

    build = b.hours_to_build_unit * b.new_units
    hours["build"] += build
    verifiable_npv += build * b.cost_per_hour  # month 0, undiscounted

    users = b.users
    calls_per_user = b.api_calls_per_month / b.users if b.users else 0.0
    for month in range(1, b.months + 1):
        new_users = users * b.user_growth_per_month
        users += new_users
        calls = users * calls_per_user
        maintenance = calls / 1e6 * b.issues_per_million_calls * b.hours_per_issue
        onboarding = new_users * b.onboarding_hours_per_new_user
        spec = b.spec_changes_per_year * b.hours_per_spec_change_per_unit * units / 12
        hours["maintenance"] += maintenance
        hours["onboarding"] += onboarding
        hours["spec_changes"] += spec
        factor = (1 + b.discount_rate_per_month) ** -month
        verifiable_npv += (maintenance + onboarding + spec) * b.cost_per_hour * factor
        extra_users = b.users * ((1 + b.user_growth_per_month + b.extra_user_growth_per_month) ** month
                                 - (1 + b.user_growth_per_month) ** month)
        assumed_npv += extra_users * b.calls_per_user_per_month * b.revenue_per_call * factor

    annual = sum(hours.values()) * b.cost_per_hour / (b.months / 12)
    return ValueResult(hours, verifiable_npv, assumed_npv, annual)


def document_value_check(b: DocumentBuyer) -> ValueResult:
    """Hours of manual entry the API removes, less review of flagged pages and setup."""
    hours = {"entry": 0.0}
    offsets = {"review": 0.0, "setup": b.setup_hours_per_document_type * b.document_types}
    verifiable_npv = -offsets["setup"] * b.cost_per_hour  # month 0, undiscounted
    assumed_npv = 0.0
    pages = b.pages_per_month
    for month in range(1, b.months + 1):
        pages *= 1 + b.page_growth_per_month  # grows from today's volume, as users do in value_check
        entry = pages * b.minutes_per_page_manual / 60
        review = pages * (1 - b.straight_through_rate) * b.review_minutes_per_exception / 60
        hours["entry"] += entry
        offsets["review"] += review
        factor = (1 + b.discount_rate_per_month) ** -month
        verifiable_npv += (entry - review) * b.cost_per_hour * factor
        assumed_npv += pages * b.assumed_value_per_page * factor
    net = hours["entry"] - sum(offsets.values())
    annual = net * b.cost_per_hour / (b.months / 12)
    return ValueResult(hours, verifiable_npv, assumed_npv, annual, offsets)


def check_value(buyer: BuyerInputs | DocumentBuyer) -> ValueResult:
    """Run the value check that fits the buyer."""
    if isinstance(buyer, DocumentBuyer):
        return document_value_check(buyer)
    return value_check(buyer)


def price_check(annual_price: float, result: ValueResult, max_share: float = 0.5) -> dict:
    """Flag a price that takes more than max_share of the buyer's verifiable yearly savings.

    Yearly savings are the undiscounted average over the horizon. The quote is an
    annual price paid each year, so it is compared with what the buyer saves in an
    average year. Present value is reported separately for the buyer's case.
    With no verifiable savings, any price is flagged.
    """
    has_value = result.annual_verifiable > 0
    share = annual_price / result.annual_verifiable if has_value else float("inf")
    return {"price_share_of_verifiable": share, "flag": share > max_share, "max_share": max_share,
            "highest_passing_price": result.annual_verifiable * max_share if has_value else 0.0,
            "has_verifiable_savings": has_value}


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
