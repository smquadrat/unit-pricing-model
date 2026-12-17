import pytest

from unitpricing import AI_EFFECTS, DiscountBand, Tier, build_quote, cheapest_tier, discount_rate, price_check, value_check, with_ai_in_house
from unitpricing.agent import monthly_revenue, path
from unitpricing.scenario import load_scenario

SDK = load_scenario("sdk_generator")
SUP = load_scenario("support_agent")
TIERS = list(SDK.price_book.tiers)
BANDS = list(SDK.price_book.discount_bands)
BUYER = SDK.buyer
SUPPORT = SUP.team
RATES = list(SUP.rates)
from unitpricing.summary import check_numbers, summary

ENT = TIERS[2]


def test_quote_matches_hand_calculation():
    # 3 SDKs, 300 endpoints on Enterprise: 50 extra endpoints at $4 = $200 overage per SDK
    q = build_quote(ENT, 3, 300, BANDS, add_ons=("streaming",))
    per_unit = 900 + 50 * 4
    expected = per_unit * 3 * (1 - 0.10) * 12 + 40_000 + 8_000 * 3
    assert q.annual == pytest.approx(expected)
    assert [l.step for l in q.lines] == list(range(1, 8))


def test_no_overage_within_allowance():
    q = build_quote(TIERS[1], 1, 150, BANDS)
    assert q.lines[1].amount == q.lines[0].amount


@pytest.mark.parametrize("units,rate", [(1, 0), (2, 0), (3, 0.10), (4, 0.10), (5, 0.25), (9, 0.25), (10, 0.40), (40, 0.40)])
def test_discount_bands(units, rate):
    assert discount_rate(units, BANDS) == rate


def test_platform_fee_only_on_enterprise():
    for t in TIERS[:2]:
        q = build_quote(t, 2, 10, BANDS)
        assert q.lines[5].amount == q.lines[4].amount


def test_unknown_add_on_rejected():
    with pytest.raises(ValueError):
        build_quote(TIERS[0], 1, 10, BANDS, add_ons=("streaming",))


def test_invalid_inputs_rejected():
    with pytest.raises(ValueError):
        build_quote(ENT, 0, 10, BANDS)
    with pytest.raises(ValueError):
        build_quote(ENT, 1, -1, BANDS)


def test_cheapest_tier_depends_on_api_size():
    assert cheapest_tier(TIERS, 1, 20, BANDS).tier == "Starter"
    assert cheapest_tier(TIERS, 3, 180, BANDS).tier == "Business"


def test_value_categories_add_up_and_build_is_small():
    v = value_check(BUYER)
    assert sum(v.share(c) for c in v.hours) == pytest.approx(1.0)
    assert v.share("build") < 0.10
    assert v.share("maintenance") > v.share("build")


def test_assumed_revenue_kept_separate():
    v = value_check(BUYER)
    no_growth = value_check(BUYER.__class__(**{**BUYER.__dict__, "extra_user_growth_per_month": 0.0}))
    assert no_growth.assumed_revenue_npv == 0
    assert no_growth.verifiable_npv == pytest.approx(v.verifiable_npv)


def test_price_check_flags_expensive_quote():
    v = value_check(BUYER)
    assert not price_check(10_000, v)["flag"]
    assert price_check(v.annual_verifiable * 0.6, v)["flag"]


def test_ai_in_house_build_only_barely_moves_value():
    base = value_check(BUYER).verifiable_npv
    faster = value_check(with_ai_in_house(BUYER, AI_EFFECTS["copilot_2023"], "build")).verifiable_npv
    assert 0.9 < faster / base < 1.0


def test_ai_in_house_all_work_moves_value_both_ways():
    base = value_check(BUYER).verifiable_npv
    assert value_check(with_ai_in_house(BUYER, AI_EFFECTS["copilot_2023"], "all")).verifiable_npv < base
    assert value_check(with_ai_in_house(BUYER, AI_EFFECTS["metr_2025"], "all")).verifiable_npv > base
    with pytest.raises(ValueError):
        with_ai_in_house(BUYER, 0.1, "some")


def test_seat_revenue_falls_as_agent_resolves_more():
    rows = path(SUPPORT, RATES)
    seat = [r["seat_pricing"] for r in rows]
    work = [r["seats_plus_resolutions"] for r in rows]
    assert seat == sorted(seat, reverse=True)
    assert work == sorted(work)


def test_confirmed_resolutions_below_billed():
    r = monthly_revenue(SUPPORT, 0.6)
    assert r["confirmed_resolutions"] == pytest.approx(r["billed_resolutions"] * 0.7)


def test_summary_numbers_come_from_model():
    q = build_quote(TIERS[1], 3, 180, BANDS)
    v = value_check(BUYER)
    text = summary(q, v)
    assert check_numbers(text, q, v) == []
    assert check_numbers(text.replace(f"{v.total_hours:,.0f}", "9,999"), q, v) == ["9,999"]
