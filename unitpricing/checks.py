"""Checks on randomly drawn buyers and quotes, so the evidence does not rest on the two scenarios.

These are implementation and property checks on synthetic inputs, not validation against real
buyers. They show the model does what its formulas say for any input in wide ranges:

1. Isolation. Assumed revenue (extra user growth, revenue per call, value per page) never moves
   modeled savings or the price test, on any basis.
2. Bases. First year, average year and present value come from the same monthly hours. Each is
   recomputed from the buyer's inputs in a separate loop and must match, as must the stored figures.
3. Price rule. At the price the rule allows, the quote's share of savings equals the rule.
4. Quote. Each quote is recomputed in plain arithmetic, outside build_quote. A quote never falls
   when endpoints or pages rise, and in the scenario price books it never falls when units rise.
5. Fences. The cheapest tier a buyer is offered is always one its fences allow.
6. Document review. Net savings fall steadily as the share of pages that pass without review falls.

Uses only the standard library, like the rest of the model.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, replace

from .quote import DiscountBand, Tier, build_quote, cheapest_tier, effective_discount
from .scenario import load_scenario
from .value import ALL_BASES as BASES
from .value import BuyerInputs, DocumentBuyer, check_value, price_test, savings


def random_sdk_buyer(rng: random.Random) -> BuyerInputs:
    users = rng.uniform(500, 500_000)
    return BuyerInputs(
        new_units=rng.randint(0, 9),
        existing_units=rng.randint(1, 4),
        hours_to_build_unit=rng.uniform(20, 400),
        api_calls_per_month=rng.uniform(1e5, 5e8),
        issues_per_million_calls=rng.uniform(0, 20),
        hours_per_issue=rng.uniform(0.1, 4),
        users=users,
        user_growth_per_month=rng.uniform(0, 0.06),
        onboarding_hours_per_new_user=rng.uniform(0, 0.5),
        spec_changes_per_year=rng.uniform(0, 24),
        hours_per_spec_change_per_unit=rng.uniform(0, 40),
        cost_per_hour=rng.uniform(40, 300),
        months=rng.choice((12, 24, 36, 48, 60)),
        discount_rate_per_month=rng.uniform(0, 0.02),
        extra_user_growth_per_month=rng.uniform(0, 0.05),
        revenue_per_call=rng.uniform(0, 0.05),
        calls_per_user_per_month=rng.uniform(0, 5000),
    )


def random_document_buyer(rng: random.Random) -> DocumentBuyer:
    return DocumentBuyer(
        document_types=rng.randint(1, 15),
        setup_hours_per_document_type=rng.uniform(0, 200),
        pages_per_month=rng.uniform(1_000, 2_000_000),
        page_growth_per_month=rng.uniform(0, 0.05),
        minutes_per_page_manual=rng.uniform(0.2, 10),
        straight_through_rate=rng.uniform(0, 1),
        review_minutes_per_exception=rng.uniform(0.05, 5),
        cost_per_hour=rng.uniform(15, 120),
        months=rng.choice((12, 24, 36, 48, 60)),
        discount_rate_per_month=rng.uniform(0, 0.02),
        assumed_value_per_page=rng.uniform(0, 0.5),
    )


def random_tier(rng: random.Random, last: bool = False) -> Tier:
    return Tier(
        name="T",
        base_per_unit=rng.uniform(0, 5000),
        included_secondary=rng.uniform(0, 500),
        overage_per_secondary=rng.uniform(0, 50),
        platform_fee=rng.uniform(0, 50_000),
        add_ons={"a": rng.uniform(0, 20_000)},
        max_units=0 if last else rng.choice((0, 1, 2, 4, 8)),
        max_secondary=0.0 if last else rng.choice((0.0, 50.0, 200.0, 800.0)),
    )


def plain_quote(t: Tier, units: int, secondary: float, bands: list[DiscountBand], add_ons: tuple[str, ...],
                pooled: bool) -> float:
    """The annual quote in plain arithmetic, written apart from build_quote."""
    if pooled:
        overage_total = max(0.0, secondary - t.included_secondary * units) * t.overage_per_secondary
    else:
        overage_total = max(0.0, secondary - t.included_secondary) * t.overage_per_secondary * units
    discounted = 0.0
    for k in range(1, units + 1):  # graduated: each unit at the rate of the band its position reaches
        reached = [b for b in bands if k >= b.min_units]
        rate = max(reached, key=lambda b: b.min_units).rate if reached else 0.0
        discounted += t.base_per_unit * (1 - rate)
    monthly = discounted + overage_total
    return monthly * 12 + t.platform_fee + sum(t.add_ons[a] for a in add_ons) * units


def plain_savings(b: BuyerInputs | DocumentBuyer) -> dict[str, float]:
    """First-year, average-year and present-value savings in one separate loop over the buyer's inputs.

    Written apart from value.py's monthly flows, so the bases are checked against a second computation
    rather than against themselves.
    """
    r = b.discount_rate_per_month
    years = b.months / 12
    if isinstance(b, DocumentBuyer):
        setup = b.setup_hours_per_document_type * b.document_types * b.cost_per_hour
        first, total, pv = -setup, -setup, -setup
        pages = b.pages_per_month
        for m in range(1, b.months + 1):
            pages *= 1 + b.page_growth_per_month
            net = pages * (b.minutes_per_page_manual - (1 - b.straight_through_rate) * b.review_minutes_per_exception)
            dollars = net / 60 * b.cost_per_hour
            total += dollars
            pv += dollars / (1 + r) ** m
            if m <= 12:
                first += dollars
    else:
        build = b.hours_to_build_unit * b.new_units * b.cost_per_hour
        first, total, pv = build, build, build
        users = b.users
        per_user = b.api_calls_per_month / b.users if b.users else 0.0
        units = b.new_units + b.existing_units
        for m in range(1, b.months + 1):
            joined = users * b.user_growth_per_month
            users += joined
            h = (users * per_user / 1e6 * b.issues_per_million_calls * b.hours_per_issue
                 + joined * b.onboarding_hours_per_new_user
                 + b.spec_changes_per_year / 12 * b.hours_per_spec_change_per_unit * units)
            dollars = h * b.cost_per_hour
            total += dollars
            pv += dollars / (1 + r) ** m
            if m <= 12:
                first += dollars
    return {"first_year": first, "average_year": total / years, "present_value": pv}


@dataclass(frozen=True)
class CheckSummary:
    sdk_buyers: int
    document_buyers: int
    isolation_max_change: float          # dollars, across bases and buyers
    basis_identity_max_error: float      # relative error: each basis against a separate loop, and stored figures
    rule_identity_max_error: float       # share at the allowed price, against the rule
    quotes_checked: int
    quote_recompute_max_error: float     # dollars
    quote_secondary_decreases: int       # quotes that fell when endpoints or pages rose
    unit_count_decreases: int            # scenario price books: annual quote fell when a unit was added
    fence_violations: int                # cheapest tier offered outside its fences
    document_monotonic_violations: int   # document buyers whose net savings rose as review rose
    document_steps_checked: int


def run_checks(n: int = 500, seed: int = 11, rule: float = 0.5) -> CheckSummary:
    rng = random.Random(seed)
    iso = ident = rule_err = 0.0
    for kind in ("sdk", "document"):
        for _ in range(n):
            b = random_sdk_buyer(rng) if kind == "sdk" else random_document_buyer(rng)
            v = check_value(b)
            if kind == "sdk":
                assumed = replace(b, extra_user_growth_per_month=rng.uniform(0, 0.2),
                                  revenue_per_call=rng.uniform(0, 1), calls_per_user_per_month=rng.uniform(0, 1e4))
            else:
                assumed = replace(b, assumed_value_per_page=rng.uniform(0, 5))
            va = check_value(assumed)
            price = rng.uniform(1_000, 500_000)
            for basis in BASES:
                iso = max(iso, abs(savings(va, basis) - savings(v, basis)))
                t1, t2 = price_test(price, v, basis, rule), price_test(price, va, basis, rule)
                if t1["has_savings"]:
                    iso = max(iso, abs(t1["allowed_price"] - t2["allowed_price"]))
                total = savings(v, basis)
                plain = plain_savings(b)[basis]
                ident = max(ident, abs(total - plain) / max(1.0, abs(plain)) * 1.0)
                if t1["has_savings"]:
                    at = price_test(t1["allowed_price"], v, basis, rule)
                    rule_err = max(rule_err, abs(at["share"] - rule))
            ident = max(ident, abs(v.modeled_npv - savings(v, "present_value")),
                        abs(v.annual_modeled - savings(v, "average_year")))

    # Quotes on random tiers, against plain arithmetic, and as endpoints or pages rise.
    quotes = 0
    rec = 0.0
    sec_down = 0
    fence_bad = 0
    for _ in range(n * 4):
        t = random_tier(rng)
        bands = sorted((DiscountBand(m, r) for m, r in zip(rng.sample(range(2, 20), 3), sorted(rng.uniform(0, 0.4)
                       for _ in range(3)))), key=lambda b: b.min_units)
        pooled = rng.random() < 0.5
        units = rng.randint(1, 12)
        sec = rng.uniform(0, 1500)
        add = ("a",) if rng.random() < 0.5 else ()
        q = build_quote(t, units, sec, bands, add, pooled)
        rec = max(rec, abs(q.annual - plain_quote(t, units, sec, bands, add, pooled)))
        if build_quote(t, units, sec * 1.3 + 5, bands, add, pooled).annual < q.annual - 1e-9:
            sec_down += 1
        tiers = [random_tier(rng), random_tier(rng), random_tier(rng, last=True)]
        best = cheapest_tier(tiers, units, sec, bands, pooled)
        offered = next(x for x in tiers if build_quote(x, units, sec, bands, pooled=pooled).annual == best.annual)
        if not offered.allows(units, sec) and any(x.allows(units, sec) for x in tiers):
            fence_bad += 1
        quotes += 1

    # Scenario price books: adding a unit never lowers the annual quote (discount bands included).
    unit_down = 0
    for key in ("sdk_generator", "document_api"):
        s = load_scenario(key)
        bands = list(s.price_book.discount_bands)
        for t in s.price_book.tiers:
            for sec in (0.0, 60.0, 180.0, 600.0, 1200.0):
                prev = 0.0
                for units in range(1, 41):
                    a = build_quote(t, units, sec, bands, pooled=s.units.pooled).annual
                    if a < prev - 1e-9:
                        unit_down += 1
                    prev = a
        for units in range(2, 41):  # the band schedule alone: discounted units never fall
            if units * (1 - effective_discount(units, bands)) < (units - 1) * (1 - effective_discount(units - 1, bands)):
                unit_down += 1

    # Document review: net savings fall as the share passing without review falls.
    mono_bad = 0
    steps = 0
    for _ in range(n):
        b = random_document_buyer(rng)
        for basis in BASES:
            prev = None
            for k in range(10, -1, -1):
                x = savings(check_value(replace(b, straight_through_rate=k / 10)), basis)
                if prev is not None:
                    steps += 1
                    if x >= prev:
                        mono_bad += 1
                prev = x

    return CheckSummary(n, n, iso, ident, rule_err, quotes, rec, sec_down, unit_down, fence_bad, mono_bad, steps)
