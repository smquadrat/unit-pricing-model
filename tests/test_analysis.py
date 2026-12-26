import pytest

from unitpricing.analysis import break_even, sensitivity
from unitpricing.scenario import load_scenario
from unitpricing.summary import check_numbers, summary
from unitpricing.value import document_value_check, price_check

SDK = load_scenario("sdk_generator")
DOC = load_scenario("document_api")


def test_document_value_figures():
    v = DOC.value()
    assert v.hours["entry"] == pytest.approx(95_970, abs=1)
    assert v.offsets["review"] == pytest.approx(10_797, abs=1)
    assert v.offsets["setup"] == 160
    assert v.net_hours == pytest.approx(85_014, abs=1)
    assert v.modeled_npv == pytest.approx(3_147_522, abs=1)
    assert v.assumed_revenue_npv == pytest.approx(118_487, abs=1)
    assert price_check(DOC.quote().annual, v)["price_share_of_modeled"] == pytest.approx(0.059, abs=0.001)


def test_full_straight_through_removes_review():
    from dataclasses import replace
    v = document_value_check(replace(DOC.buyer, straight_through_rate=1.0))
    assert v.offsets["review"] == 0


def test_break_even():
    be = break_even(SDK)
    assert be["ceiling"] == pytest.approx(193_981, abs=1)
    assert all(t["passes"] for t in be["tiers"].values())
    assert not break_even(SDK, max_share=0.1)["tiers"]["Premium"]["passes"]
    assert not be["tiers"]["Basic"]["allowed"] and be["tiers"]["Standard"]["allowed"]


def test_sensitivity_order_sdk():
    top = [w.field for w in sensitivity(SDK.buyer)[:4]]
    assert top[0] == "cost_per_hour"
    assert set(top[1:]) == {"api_calls_per_month", "issues_per_million_calls", "hours_per_issue"}
    build = next(w for w in sensitivity(SDK.buyer) if w.field == "hours_to_build_unit")
    assert build.width / build.base_npv < 0.05


def test_sensitivity_document():
    s = {w.field: w for w in sensitivity(DOC.buyer)}
    assert sensitivity(DOC.buyer)[0].field == "minutes_per_page_manual"
    stp = s["straight_through_rate"]
    assert (stp.high_npv - stp.base_npv) / stp.base_npv == pytest.approx(0.074, abs=0.002)


def test_document_summary_passes_number_check():
    q, v = DOC.quote(), DOC.value()
    text = summary(q, v, DOC)
    assert "faster processing" not in text  # assumed value stays out of the buyer summary
    assert "7.2% of first-year savings" in text
    assert check_numbers(text, q, v, DOC) == []


def test_sensitivity_count_at_one_moves_up_only():
    one = load_scenario("document_api", ["buyer.document_types=1"])
    sw = next(w for w in sensitivity(one.buyer) if w.field == "document_types")
    assert sw.low_input == 1 and sw.high_input == 2
    assert sw.low_change == 0


def test_sdk_figures_in_readme():
    v = SDK.value()
    assert v.modeled_npv == pytest.approx(963_907, abs=1)
    assert v.assumed_revenue_npv == pytest.approx(2_349_550, abs=1)
    top = {w.field: w for w in sensitivity(SDK.buyer)}
    assert top["api_calls_per_month"].high_change == pytest.approx(0.169, abs=0.001)


def test_ai_effect_leaves_onboarding_alone():
    from unitpricing.value import AI_EFFECTS, value_check, with_ai_in_house
    b = with_ai_in_house(SDK.buyer, AI_EFFECTS["copilot_2023"], "all")
    assert b.onboarding_hours_per_new_user == SDK.buyer.onboarding_hours_per_new_user
    kept = {k: value_check(with_ai_in_house(SDK.buyer, e, "all")).modeled_npv / SDK.value().modeled_npv
            for k, e in AI_EFFECTS.items()}
    assert [round(x, 2) for x in kept.values()] == [0.56, 0.83, 1.15]


def test_no_savings_means_flag_not_crash():
    from unitpricing.value import ValueResult
    empty = ValueResult({"entry": 0.0}, 0.0, 0.0, 0.0, {"review": 0.0})
    pc = price_check(1000, empty)
    assert pc["flag"] and pc["highest_passing_price"] == 0 and not pc["has_modeled_savings"]


def test_number_check_accepts_other_model_figures():
    q, v = SDK.quote(), SDK.value()
    text = f"That is 7.1% of yearly savings of ${v.annual_modeled:,.0f}. The most that passes is $193,981."
    assert check_numbers(text, q, v, SDK) == []
