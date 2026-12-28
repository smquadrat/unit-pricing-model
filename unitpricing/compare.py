"""Seat pricing against per-SDK pricing on a population of synthetic buyers.

Each buyer gets a modeled value from the value check and a price under each
scheme. A price that follows value is easier to defend. The main measure is the
share of buyers whose price is out of line: their price takes more than double
the share of savings that the typical (median) buyer pays or less than half of it.
Those buyers are either overcharged next to their peers or paying a sliver of
what the product is worth to them. A Gini coefficient of the price-to-savings
shares gives a measure with no threshold.

Every scheme raises the same total revenue across the population, so the
comparison is about who pays what, not about how much the vendor earns.

The result depends on how the synthetic buyers are drawn. Three choices tilt it.
The value check has no term for headcount, so seats follow value only through
the assumed link between headcount and API traffic (headcount_link). Traffic has
no noise of its own. It is the shared scale factor and drives support work,
most of the value. Endpoints load on the same factor and feed per-SDK overage.
`probes` reruns the comparison with each of these changed.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace
from functools import lru_cache

from .quote import build_quote, cheapest_tier
from .value import BuyerInputs, value_check

USAGE_SHARE = 0.3  # share of revenue from the traffic layer in the layered scheme
LINKS = (0.0, 0.2, 0.4, 0.6, 0.8, 0.9, 1.0)


@dataclass(frozen=True)
class Population:
    """How the synthetic buyers are drawn. Loadings are on the log scale."""
    traffic_noise: float = 0.0     # traffic's own noise. At 0, traffic is the scale factor
    endpoint_loading: float = 0.35
    sdk_loading: float = 0.3
    engineer_sd: float = 0.6       # spread of engineering headcount
    headcount_value_share: float = 0.0  # share of value replaced by a term that scales with API team size
    cost_sd: float = 0.0           # spread of cost per hour across buyers. At 0, every buyer pays the base cost


BASE = Population()


@dataclass(frozen=True)
class SyntheticBuyer:
    engineers: float          # engineers on the buyer's API team, the seat count
    endpoints: int
    inputs: BuyerInputs
    annual_modeled: float  # from the value check


@lru_cache(maxsize=200_000)
def _annual(inputs: BuyerInputs) -> float:
    """Average yearly modeled savings. Cached: a sweep redraws the same buyers at every link."""
    return value_check(inputs).annual_modeled


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def make_buyers(base: BuyerInputs, n: int = 1000, seed: int = 42, headcount_link: float = 0.6,
                base_endpoints: int = 180, base_engineers: float = 30,
                pop: Population = BASE) -> list[SyntheticBuyer]:
    """Draw n buyers around the base buyer.

    One shared factor, the scale of the buyer's API, sets traffic and moves users,
    endpoints and the number of SDKs, which also have noise of their own.
    Engineers follow the factor with correlation headcount_link on the log scale.
    Build hours, issue rates and API change rates vary independently.
    """
    if not 0 <= headcount_link <= 1:
        raise ValueError("headcount_link must be between 0 and 1")
    rng = random.Random(seed)
    g = rng.gauss
    cost_rng = random.Random(seed * 7919 + 1)  # its own stream, so the cost probe leaves every other draw alone
    out = []
    calls_per_user = base.api_calls_per_month / base.users
    for _ in range(n):
        z = g(0, 1)
        own = pop.traffic_noise * g(0, 1) if pop.traffic_noise else 0.0  # no draw when off, so seeds stay comparable
        calls = base.api_calls_per_month * math.exp(1.0 * z + own)
        users = calls / calls_per_user * math.exp(0.25 * g(0, 1))
        endpoints = int(round(_clip(base_endpoints * math.exp(pop.endpoint_loading * z + 0.35 * g(0, 1)),
                                    20, 1000)))
        sdks = int(round(_clip(base.new_units * math.exp(pop.sdk_loading * z + 0.35 * g(0, 1)), 1, 10)))
        noise = g(0, 1)
        engineers = base_engineers * math.exp(pop.engineer_sd * (headcount_link * z
                                                                 + math.sqrt(1 - headcount_link ** 2) * noise))
        inputs = replace(
            base,
            new_units=sdks, existing_units=0,
            api_calls_per_month=calls, users=users,
            hours_to_build_unit=base.hours_to_build_unit * math.exp(0.2 * g(0, 1)),
            issues_per_million_calls=base.issues_per_million_calls * math.exp(0.4 * g(0, 1)),
            hours_per_issue=base.hours_per_issue * math.exp(0.3 * g(0, 1)),
            spec_changes_per_year=base.spec_changes_per_year * math.exp(0.4 * g(0, 1)),
            user_growth_per_month=rng.uniform(0.005, 0.035),
        )
        if pop.cost_sd:
            inputs = replace(inputs, cost_per_hour=base.cost_per_hour * math.exp(pop.cost_sd * cost_rng.gauss(0, 1)))
        out.append(SyntheticBuyer(engineers, endpoints, inputs, _annual(inputs)))
    h = pop.headcount_value_share
    if h:
        mean_v = sum(b.annual_modeled for b in out) / n
        mean_e = sum(b.engineers for b in out) / n
        out = [replace(b, annual_modeled=(1 - h) * b.annual_modeled + h * mean_v * b.engineers / mean_e)
               for b in out]
    return out


def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def spearman(xs: list[float], ys: list[float]) -> float:
    """Rank correlation, ties averaged."""
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    return cov / math.sqrt(vx * vy)


def median(xs: list[float]) -> float:
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def gini(xs: list[float]) -> float:
    """Gini coefficient: 0 when every value is equal, near 1 when one value holds everything."""
    s = sorted(xs)
    n = len(s)
    total = sum(s)
    return sum((2 * (i + 1) - n - 1) * x for i, x in enumerate(s)) / (n * total)


@dataclass(frozen=True)
class SchemeResult:
    scheme: str
    prices: tuple[float, ...]
    rank_correlation: float     # price against modeled value
    out_of_line: float          # buyers paying over double or under half the median share of savings
    share_over_max: float       # buyers whose price takes more than max_share of modeled savings
    share_under_min: float      # buyers whose price takes less than min_share
    median_price_share: float
    gini: float                 # spread of price as a share of savings, no threshold


def score(name: str, prices: list[float], buyers: list[SyntheticBuyer],
          max_share: float, min_share: float) -> SchemeResult:
    values = [b.annual_modeled for b in buyers]
    shares = [p / v for p, v in zip(prices, values)]
    n = len(buyers)
    mid = median(shares)
    return SchemeResult(
        name, tuple(prices), spearman(prices, values),
        sum(s > 2 * mid or s < mid / 2 for s in shares) / n,
        sum(s > max_share for s in shares) / n,
        sum(s < min_share for s in shares) / n,
        mid,
        gini(shares),
    )


def _band(x: float, factor: float) -> float:
    """The geometric middle of the band, factor wide, that x falls in."""
    k = math.floor(math.log(x) / math.log(factor))
    return factor ** (k + 0.5)


def compare(scenario, n: int = 1000, seed: int = 42, headcount_link: float = 0.6,
            min_share: float = 0.05, usage_share: float = USAGE_SHARE, pop: Population = BASE,
            tier: str | None = None, band_factor: float | None = None) -> dict:
    """Price the population per engineer seat, per SDK and per SDK plus a traffic layer.

    Per-SDK pricing uses each buyer's cheapest tier unless tier names one. The traffic
    layer charges on exact traffic unless band_factor sets reporting bands that wide.
    """
    pb = scenario.price_book
    buyers = make_buyers(scenario.buyer, n, seed, headcount_link,
                         base_endpoints=int(scenario.deal.secondary), pop=pop)
    if tier is None:
        per_sdk = [cheapest_tier(list(pb.tiers), b.inputs.new_units, b.endpoints,
                                 list(pb.discount_bands)).annual for b in buyers]
    else:
        t = pb.tier(tier)
        per_sdk = [build_quote(t, b.inputs.new_units, b.endpoints, list(pb.discount_bands)).annual
                   for b in buyers]
    total = sum(per_sdk)

    seat_price = total / sum(b.engineers * 12 for b in buyers)  # monthly price per engineer
    seats = [b.engineers * 12 * seat_price for b in buyers]

    calls = [b.inputs.api_calls_per_month * 12 / 1e6 for b in buyers]  # millions of calls a year
    if band_factor:
        calls = [_band(c, band_factor) for c in calls]
    usage_price = usage_share * total / sum(calls)                    # per million calls
    layered = [(1 - usage_share) * p + usage_price * c for p, c in zip(per_sdk, calls)]

    max_share = pb.max_price_share
    return {
        "buyers": buyers,
        "headcount_link": headcount_link,
        "seat_price_per_month": seat_price,
        "usage_price_per_million_calls": usage_price,
        "max_share": max_share,
        "min_share": min_share,
        "schemes": {
            "seat": score("Per engineer seat", seats, buyers, max_share, min_share),
            "per_sdk": score("Per SDK", per_sdk, buyers, max_share, min_share),
            "layered": score(f"Per SDK plus traffic ({usage_share:.0%} of revenue)", layered, buyers,
                             max_share, min_share),
        },
    }


def crossover(results: list[dict]) -> float | None:
    """The lowest headcount_link at which seats leave no more buyers out of line than per SDK."""
    for r in results:
        if r["schemes"]["seat"].out_of_line <= r["schemes"]["per_sdk"].out_of_line:
            return r["headcount_link"]
    return None


def _at_link(runs: list[dict], link: float) -> dict | None:
    """The sweep run at this correlation, if the sweep has one. Callers can ask for points between sweep points
    such as 0.1, 0.3, 0.5, 0.7 and the crossover the app marks, so they compute those directly."""
    at = min(runs, key=lambda r: abs(r["headcount_link"] - link))
    return at if abs(at["headcount_link"] - link) < 1e-6 else None


def sweep(scenario, links: tuple[float, ...] = LINKS, **kw) -> list[dict]:
    """Run the comparison across values of headcount_link."""
    return [compare(scenario, headcount_link=h, **kw) for h in links]


def traffic_per_sdk_link(scenario, **kw) -> float:
    """Rank correlation between traffic per SDK and per-SDK price as a share of savings."""
    r = compare(scenario, **kw)
    b = r["buyers"]
    shares = [p / x.annual_modeled for p, x in zip(r["schemes"]["per_sdk"].prices, b)]
    per_sdk_traffic = [x.inputs.api_calls_per_month / x.inputs.new_units for x in b]
    return spearman(per_sdk_traffic, shares)


def seed_ranges(scenario, seeds: range = range(1, 51), link: float = 0.6, n: int = 1000) -> dict:
    """Out-of-line ranges across seeds at one link, the crossover for each seed and how often the
    ranking (traffic layer, then per SDK, then seats) holds within a seed."""
    ool: dict[str, list[float]] = {"seat": [], "per_sdk": [], "layered": []}
    crosses = []
    ranked = 0
    for sd in seeds:
        runs = sweep(scenario, n=n, seed=sd)
        crosses.append(crossover(runs))
        at = _at_link(runs, link) or compare(scenario, seed=sd, n=n, headcount_link=link)
        x = {k: at["schemes"][k].out_of_line for k in ool}
        for k in ool:
            ool[k].append(x[k])
        ranked += x["layered"] < x["per_sdk"] < x["seat"]
    return {"out_of_line": {k: (min(v), max(v)) for k, v in ool.items()}, "crossovers": crosses,
            "seeds": len(seeds), "ranking_holds": ranked}


@dataclass(frozen=True)
class Probe:
    name: str
    pop: Population = BASE
    usage_share: float = USAGE_SHARE
    tier: str | None = None
    band_factor: float | None = None


PROBES = [
    Probe("As built"),
    Probe("Traffic gets noise of its own (0.35)", Population(traffic_noise=0.35)),
    Probe("Endpoints do not follow API scale", Population(endpoint_loading=0.0)),
    Probe("SDK count follows API scale twice as closely", Population(sdk_loading=0.6)),
    Probe("Headcount varies half as much", Population(engineer_sd=0.3)),
    Probe("A fifth of value replaced by a team-size term", Population(headcount_value_share=0.2)),
    Probe("Traffic layer raises 15% of revenue", usage_share=0.15),
    Probe("Traffic layer raises 50% of revenue", usage_share=0.5),
    Probe("Traffic reported in bands four times wide", band_factor=4.0),
    Probe("Every buyer on the Premium tier, which has no fences", tier="Premium"),
    Probe("Cost per hour varies by buyer (spread 0.25)", Population(cost_sd=0.25)),
]


def probes(scenario, link: float = 0.6, seed: int = 42, n: int = 1000) -> list[dict]:
    """Rerun the comparison with each tilting assumption changed, one at a time."""
    rows = []
    for p in PROBES:
        runs = sweep(scenario, seed=seed, n=n, pop=p.pop, usage_share=p.usage_share, tier=p.tier,
                     band_factor=p.band_factor)
        at = _at_link(runs, link) or compare(scenario, seed=seed, n=n, headcount_link=link, pop=p.pop, usage_share=p.usage_share,
                         tier=p.tier, band_factor=p.band_factor)
        rows.append({"probe": p.name, "crossover": crossover(runs),
                     **{k: at["schemes"][k].out_of_line for k in ("seat", "per_sdk", "layered")}})
    return rows
