"""Seven-step quote for a product priced per unit.

A quote has a primary unit (an SDK, a document type) and a secondary unit that
sets overage (API endpoints, thousands of pages). The allowance of secondary
units is either per primary unit, as with endpoints that every SDK covers, or
pooled across all primary units, as with pages. All prices in the scenario
files are synthetic.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Tier:
    name: str
    base_per_unit: float          # monthly price per unit, before overage
    included_secondary: float     # secondary units included per primary unit
    overage_per_secondary: float  # monthly price per secondary unit beyond the allowance
    platform_fee: float = 0.0     # annual flat fee (Enterprise only in the example)
    add_ons: dict[str, float] = field(default_factory=dict)  # annual price per primary unit


@dataclass(frozen=True)
class DiscountBand:
    min_units: int
    rate: float


@dataclass(frozen=True)
class QuoteLine:
    step: int
    label: str
    amount: float


@dataclass(frozen=True)
class Quote:
    tier: str
    units: int
    secondary: float
    lines: tuple[QuoteLine, ...]

    @property
    def annual(self) -> float:
        return self.lines[-1].amount


def discount_rate(units: int, bands: list[DiscountBand]) -> float:
    """Highest band whose threshold the unit count reaches."""
    rate = 0.0
    for band in sorted(bands, key=lambda b: b.min_units):
        if units >= band.min_units:
            rate = band.rate
    return rate


def overage_per_unit(tier: Tier, units: int, secondary: float, pooled: bool = False) -> float:
    """Monthly overage for one primary unit.

    Per unit: every unit covers all the secondary units (an SDK covers every
    endpoint), so overage is charged on each unit. Pooled: the allowance is
    shared, so the total overage is spread evenly across the units.
    """
    if pooled:
        extra = max(0.0, secondary - tier.included_secondary * units)
        return extra * tier.overage_per_secondary / units
    return max(0.0, secondary - tier.included_secondary) * tier.overage_per_secondary


def build_quote(tier: Tier, units: int, secondary: float, bands: list[DiscountBand],
                add_ons: tuple[str, ...] = (), pooled: bool = False) -> Quote:
    """Build an annual quote in seven steps.

    1. Base price per unit for the tier (monthly)
    2. Plus overage for secondary units beyond the tier's allowance (monthly, per unit)
    3. Times the number of units
    4. Minus the volume discount for that number of units
    5. Times 12 months
    6. Plus the platform fee
    7. Plus add-ons, each priced per unit per year
    """
    if units < 1:
        raise ValueError("a quote needs at least one unit")
    if secondary < 0:
        raise ValueError("secondary units cannot be negative")
    if len(set(add_ons)) != len(add_ons):
        raise ValueError("each add-on can be listed only once")
    unknown = [a for a in add_ons if a not in tier.add_ons]
    if unknown:
        raise ValueError(f"{tier.name} does not offer: {', '.join(unknown)}")

    lines = []
    per_unit = tier.base_per_unit
    lines.append(QuoteLine(1, "Base price per unit (monthly)", per_unit))
    per_unit += overage_per_unit(tier, units, secondary, pooled)
    lines.append(QuoteLine(2, "Plus overage per unit (monthly)", per_unit))
    monthly = per_unit * units
    lines.append(QuoteLine(3, "Times number of units (monthly)", monthly))
    monthly *= 1 - discount_rate(units, bands)
    lines.append(QuoteLine(4, "Minus volume discount (monthly)", monthly))
    annual = monthly * 12
    lines.append(QuoteLine(5, "Times 12 months", annual))
    annual += tier.platform_fee
    lines.append(QuoteLine(6, "Plus platform fee", annual))
    annual += sum(tier.add_ons[a] for a in add_ons) * units
    lines.append(QuoteLine(7, "Plus add-ons (annual quote)", annual))
    return Quote(tier.name, units, secondary, tuple(lines))


def cheapest_tier(tiers: list[Tier], units: int, secondary: float,
                  bands: list[DiscountBand], pooled: bool = False) -> Quote:
    """The lowest annual quote across tiers, without add-ons."""
    quotes = [build_quote(t, units, secondary, bands, pooled=pooled) for t in tiers]
    return min(quotes, key=lambda q: q.annual)
