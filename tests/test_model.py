import pytest

from unitpricing import (
    AI_EFFECTS,
    build_quote,
    cheapest_tier,
    discount_rate,
    price_check,
    value_check,
    with_ai_in_house,
)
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

PREMIUM = TIERS[2]


def test_quote_matches_hand_calculation():
    # 4 SDKs, 500 endpoints on Premium: 100 extra endpoints at $1 = $100 overage per SDK, not discounted.
    # Graduated discount: SDK 1 at list, SDKs 2-4 at 4% off.
    q = build_quote(PREMIUM, 4, 500, BANDS, add_ons=("docs_site",))
    base = 1000 * (1 + 3 * 0.96)
    expected = (base + 100 * 4) * 12 + 18_000 + 2_500 * 4
    assert q.annual == pytest.approx(expected)
    assert [l.step for l in q.lines] == list(range(1, 8))


def test_no_overage_within_allowance():
    q = build_quote(TIERS[1], 1, 150, BANDS)
    assert q.lines[3].amount == q.lines[2].amount


@pytest.mark.parametrize("units,rate", [(1, 0), (2, 0.04), (5, 0.04), (6, 0.1), (11, 0.1), (12, 0.18), (40, 0.18)])
def test_discount_band_for_each_position(units, rate):
    assert discount_rate(units, BANDS) == rate


def test_graduated_discount_has_no_cliff():
    from unitpricing.quote import effective_discount
    assert effective_discount(3, BANDS) == pytest.approx(0.08 / 3)
    totals = [n * (1 - effective_discount(n, BANDS)) for n in range(1, 41)]
    assert all(b > a for a, b in zip(totals, totals[1:]))


def test_platform_fee_only_above_basic():
    q = build_quote(TIERS[0], 2, 10, BANDS)
    assert q.lines[5].amount == q.lines[4].amount
    for t in TIERS[1:]:
        q = build_quote(t, 2, 10, BANDS)
        assert q.lines[5].amount > q.lines[4].amount


def test_unknown_add_on_rejected():
    with pytest.raises(ValueError):
        build_quote(TIERS[0], 1, 10, BANDS, add_ons=("docs_site",))


def test_invalid_inputs_rejected():
    with pytest.raises(ValueError):
        build_quote(PREMIUM, 0, 10, BANDS)
    with pytest.raises(ValueError):
        build_quote(PREMIUM, 1, -1, BANDS)


def test_cheapest_tier_respects_fences():
    assert cheapest_tier(TIERS, 1, 20, BANDS).tier == "Basic"
    # Basic would be cheaper for 3 SDKs, but its fence stops at 2.
    assert build_quote(TIERS[0], 3, 100, BANDS).annual < build_quote(TIERS[1], 3, 100, BANDS).annual
    assert cheapest_tier(TIERS, 3, 100, BANDS).tier == "Standard"
    assert cheapest_tier(TIERS, 8, 180, BANDS).tier == "Premium"
    assert TIERS[0].fence(3, 100, "SDKs") == "Basic allows up to 2 SDKs"
    assert TIERS[1].fence(2, 700, "SDKs", "endpoints") == "Standard allows up to 600 endpoints"


def test_value_categories_add_up_and_build_is_small():
    v = value_check(BUYER)
    assert sum(v.share(c) for c in v.hours) == pytest.approx(1.0)
    assert v.share("build") < 0.10
    assert v.share("maintenance") > v.share("build")


def test_assumed_revenue_kept_separate():
    v = value_check(BUYER)
    no_growth = value_check(BUYER.__class__(**{**BUYER.__dict__, "extra_user_growth_per_month": 0.0}))
    assert no_growth.assumed_revenue_npv == 0
    assert no_growth.modeled_npv == pytest.approx(v.modeled_npv)


def test_price_check_flags_expensive_quote():
    v = value_check(BUYER)
    assert not price_check(10_000, v)["flag"]
    assert price_check(v.annual_modeled * 0.6, v)["flag"]


def test_ai_in_house_build_only_barely_moves_value():
    base = value_check(BUYER).modeled_npv
    faster = value_check(with_ai_in_house(BUYER, AI_EFFECTS["copilot_2023"], "build")).modeled_npv
    assert 0.9 < faster / base < 1.0


def test_ai_in_house_all_work_moves_value_both_ways():
    base = value_check(BUYER).modeled_npv
    assert value_check(with_ai_in_house(BUYER, AI_EFFECTS["copilot_2023"], "all")).modeled_npv < base
    assert value_check(with_ai_in_house(BUYER, AI_EFFECTS["metr_2025"], "all")).modeled_npv > base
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
