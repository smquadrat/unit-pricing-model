import pytest

from unitpricing.compare import (BASE, Population, compare, crossover, gini, make_buyers, probes, seed_ranges,
                                 spearman, sweep, traffic_per_sdk_link)
from unitpricing.scenario import load_scenario

SDK = load_scenario("sdk_generator")


def test_spearman():
    assert spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1)
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1)


def test_gini():
    assert gini([1, 1, 1, 1]) == pytest.approx(0)
    assert gini([0, 0, 0, 1]) == pytest.approx(0.75)


def test_buyers_are_reproducible():
    a = make_buyers(SDK.buyer, n=50, seed=7)
    b = make_buyers(SDK.buyer, n=50, seed=7)
    assert [x.annual_verifiable for x in a] == [x.annual_verifiable for x in b]


def test_traffic_is_the_scale_factor_by_default():
    assert BASE.traffic_noise == 0
    a = make_buyers(SDK.buyer, n=50, seed=3)
    b = make_buyers(SDK.buyer, n=50, seed=3, pop=Population(traffic_noise=0.35))
    assert [x.inputs.api_calls_per_month for x in a] != [x.inputs.api_calls_per_month for x in b]


def test_schemes_raise_the_same_revenue():
    r = compare(SDK)
    totals = [sum(x.prices) for x in r["schemes"].values()]
    assert totals == pytest.approx([totals[0]] * 3)


def test_readme_comparison_figures():
    runs = sweep(SDK)
    at = {r["headcount_link"]: r["schemes"] for r in runs}
    assert at[0.6]["seat"].out_of_line == pytest.approx(0.413, abs=0.0005)
    assert at[0.6]["per_sdk"].out_of_line == pytest.approx(0.305, abs=0.0005)
    assert at[0.6]["layered"].out_of_line == pytest.approx(0.214, abs=0.0005)
    assert at[0.0]["seat"].out_of_line == pytest.approx(0.551, abs=0.0005)
    assert at[1.0]["seat"].out_of_line == pytest.approx(0.185, abs=0.0005)
    assert crossover(runs) == 0.8
    six = at[0.6]
    assert [round(six[k].median_price_share, 3) for k in ("seat", "per_sdk", "layered")] == [0.070, 0.064, 0.061]
    assert [round(six[k].gini, 3) for k in ("seat", "per_sdk", "layered")] == [0.426, 0.356, 0.304]
    assert [round(six[k].rank_correlation, 2) for k in ("seat", "per_sdk", "layered")] == [0.55, 0.74, 0.83]
    assert six["seat"].share_over_max == pytest.approx(0.007)
    assert six["per_sdk"].share_over_max == 0 and six["layered"].share_over_max == 0


def test_traffic_per_sdk_explains_the_miss():
    assert traffic_per_sdk_link(SDK) == pytest.approx(-0.59, abs=0.005)


def test_probe_table():
    rows = {r["probe"]: r for r in probes(SDK)}
    expect = {
        "As built": (0.413, 0.305, 0.214, 0.8),
        "Traffic gets noise of its own (0.35)": (0.438, 0.339, 0.232, 0.9),
        "Endpoints do not follow API scale": (0.413, 0.450, 0.329, 0.6),
        "SDK count follows API scale twice as closely": (0.433, 0.265, 0.179, 1.0),
        "Headcount varies half as much": (0.429, 0.305, 0.214, None),
        "A fifth of value replaced by a team-size term": (0.230, 0.230, 0.141, 0.6),
        "Traffic layer raises 15% of revenue": (0.413, 0.305, 0.254, 0.8),
        "Traffic layer raises 50% of revenue": (0.413, 0.305, 0.159, 0.8),
        "Traffic reported in bands four times wide": (0.413, 0.305, 0.212, 0.8),
        "Every buyer on the Business tier": (0.413, 0.336, 0.237, 0.8),
        "Cost per hour varies by buyer (spread 0.25)": (0.424, 0.336, 0.245, 0.9),
    }
    for name, (seat, sdk, layered, cross) in expect.items():
        r = rows[name]
        assert (round(r["seat"], 3), round(r["per_sdk"], 3), round(r["layered"], 3)) == (seat, sdk, layered), name
        assert r["crossover"] == cross, name


def test_fifty_seed_ranges():
    sr = seed_ranges(SDK)
    rng = {k: (round(lo, 3), round(hi, 3)) for k, (lo, hi) in sr["out_of_line"].items()}
    assert rng == {"seat": (0.369, 0.447), "per_sdk": (0.289, 0.357), "layered": (0.198, 0.259)}
    assert set(sr["crossovers"]) == {0.8, 0.9}


def test_cost_probe_keeps_other_draws():
    a = make_buyers(SDK.buyer, n=20, seed=5)
    b = make_buyers(SDK.buyer, n=20, seed=5, pop=Population(cost_sd=0.25))
    assert [x.inputs.api_calls_per_month for x in a] == [x.inputs.api_calls_per_month for x in b]
    assert [x.inputs.cost_per_hour for x in a] != [x.inputs.cost_per_hour for x in b]
