import json

import pytest

from unitpricing.quote import Tier, build_quote
from unitpricing.scenario import ScenarioError, apply_overrides, from_dict, load_all, load_scenario, read_json


def test_all_scenarios_load():
    s = load_all()
    assert set(s) == {"sdk_generator", "document_api", "support_agent"}
    assert {x.kind for x in s.values()} == {"sdk", "document", "support"}


@pytest.mark.parametrize("override,message", [
    ("buyer.cost_per_hour=-5", "buyer.cost_per_hour: must be above 0"),
    ("buyer.hours_per_issue=-1", "buyer.hours_per_issue: must be at least 0"),
    ("buyer.user_growth_per_month=1.5", "must be between 0 and 1"),
    ("buyer.new_units=2.5", "must be a whole number"),
    ("buyer.cost_per_hour=\"lots\"", "must be a number"),
    ("deal.tier=Gold", "no tier named 'Gold'"),
    ("deal.add_ons=[\"private_deployment\"]", "Standard does not offer 'private_deployment'"),
    ("buyer.months=18", "whole years"),
    ("price_book.tiers.2.max_units=10", "must have no fences"),
    ("buyer.colour=1", "unknown field 'colour'"),
    ("price_book.tiers.0.base_per_unit=-1", "price_book.tiers[0].base_per_unit"),
    ("price_book.max_price_share=0", "must be above 0"),
])
def test_bad_inputs_name_the_field(override, message):
    with pytest.raises(ScenarioError, match=message.replace("[", r"\[").replace("]", r"\]")):
        load_scenario("sdk_generator", [override])


@pytest.mark.parametrize("override,message", [
    ("buyer.cost_per_hour=NaN", "must be a finite number"),
    ("buyer.users=Infinity", "must be a finite number"),
    ("buyer.cost_per_hour=0", "must be above 0"),
    ('deal.add_ons=["docs_site","docs_site"]', "more than once"),
    ("deal.secondary=null", "deal.secondary: missing"),
])
def test_more_bad_inputs(override, message):
    with pytest.raises(ScenarioError, match=message):
        load_scenario("sdk_generator", [override] if "docs_site" not in override
                      else ["deal.tier=Premium", override])


def test_document_deal_takes_no_secondary():
    with pytest.raises(ScenarioError, match="pages come from buyer.pages_per_month"):
        load_scenario("document_api", ["deal.secondary=10"])


def test_duplicate_discount_bands_rejected():
    with pytest.raises(ScenarioError, match="same number of units"):
        load_scenario("sdk_generator", ["price_book.discount_bands.1.min_units=2"])


def test_quote_follows_buyer_inputs():
    s = load_scenario("sdk_generator", ["buyer.new_units=4", "buyer.existing_units=1"])
    assert s.quote().units == 5
    d = load_scenario("document_api", ["buyer.document_types=6", "buyer.pages_per_month=200000"])
    q = d.quote()
    assert q.units == 6 and q.secondary == pytest.approx(200)


def test_missing_field_is_reported():
    data = read_json("sdk_generator")
    del data["buyer"]["cost_per_hour"]
    with pytest.raises(ScenarioError, match="buyer.cost_per_hour: missing"):
        from_dict(data)


def test_overrides_do_not_touch_the_original():
    data = read_json("sdk_generator")
    out = apply_overrides(data, ["buyer.cost_per_hour=180", "price_book.tiers.1.base_per_unit=650"])
    assert out["buyer"]["cost_per_hour"] == 180
    assert out["price_book"]["tiers"][1]["base_per_unit"] == 650
    assert data["buyer"]["cost_per_hour"] == 150


@pytest.mark.parametrize("bad", ["buyer.nope.x=1", "price_book.tiers.9.name=x", "novalue"])
def test_bad_override_paths(bad):
    with pytest.raises(ScenarioError):
        apply_overrides(read_json("sdk_generator"), [bad])


def test_scenario_file_by_path(tmp_path):
    data = read_json("document_api")
    data["buyer"]["pages_per_month"] = 10000
    f = tmp_path / "mine.json"
    f.write_text(json.dumps(data))
    assert load_scenario(f).buyer.pages_per_month == 10000


def test_bad_json_reported(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("{ not json")
    with pytest.raises(ScenarioError, match="not valid JSON"):
        load_scenario(f)


def test_pooled_overage_spreads_across_units():
    t = Tier("T", base_per_unit=100, included_secondary=10, overage_per_secondary=5)
    # 4 units share 40 included; 60 used means 20 extra at $5 = $100 a month, $25 per unit
    q = build_quote(t, 4, 60, [], pooled=True)
    assert q.lines[3].amount - q.lines[2].amount == pytest.approx(100)
    assert q.lines[3].amount == pytest.approx(500)
    # per unit: every unit pays on 50 extra
    q2 = build_quote(t, 4, 60, [], pooled=False)
    assert q2.lines[3].amount - q2.lines[2].amount == pytest.approx(1000)


def test_document_quotes():
    s = load_scenario("document_api")
    quotes = {t.name: s.quote(tier=t.name, add_ons=()).annual for t in s.price_book.tiers}
    assert quotes == pytest.approx({"Basic": 47_616, "Standard": 75_560, "Premium": 127_896})
    assert s.allowed_tiers() == ["Standard", "Premium"]


def test_pooled_allowance_cannot_undercut_a_unit():
    with pytest.raises(ScenarioError, match="adding one could lower the price"):
        load_scenario("document_api", ["price_book.tiers.0.overage_per_secondary=90"])


def test_ai_coding_validated_and_applied():
    s = load_scenario("sdk_generator", ['ai_coding={"study":"copilot_2023","applies_to":"build"}'])
    assert s.effective_buyer.hours_to_build_unit < s.buyer.hours_to_build_unit
    with pytest.raises(ScenarioError, match="ai_coding.study"):
        load_scenario("sdk_generator", ['ai_coding={"study":"nope","applies_to":"build"}'])
    with pytest.raises(ScenarioError, match="only applies to an SDK buyer"):
        load_scenario("document_api", ['ai_coding={"study":"metr_2025","applies_to":"all"}'])


def test_build_quote_rejects_duplicate_add_ons():
    t = Tier("E", 1, 1, 1, add_ons={"x": 5})
    with pytest.raises(ValueError, match="only once"):
        build_quote(t, 1, 1, [], add_ons=("x", "x"))
