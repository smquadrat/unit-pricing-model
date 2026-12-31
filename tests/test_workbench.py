"""The workbench: savings bases, fences, generated copy, random-buyer checks, registry and a headless run.

Generated copy is checked number by number against the model, so the first screen cannot drift
from what the model computes.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from unitpricing.checks import plain_savings, run_checks
from unitpricing.narrative import (
    CHECK_EVIDENCE,
    flip_line,
    flip_savings,
    money,
    pct0,
    pct1,
    result_line,
)
from unitpricing.scenario import from_dict, load_scenario, read_json
from unitpricing.value import BASES, check_value, payment_factor, price_test, savings, savings_by_source

ROOT = Path(__file__).resolve().parents[1]
SDK = load_scenario("sdk_generator")
DOC = load_scenario("document_api")


# ---------------------------------------------------------------- bases


def test_bases_for_the_sdk_scenario():
    v = SDK.value()
    assert savings(v, "first_year") == pytest.approx(345_183, abs=1)
    assert savings(v, "average_year") == pytest.approx(387_962, abs=1)
    assert savings(v, "present_value") == pytest.approx(963_907, abs=1)
    # One-time build hours land in the first year in full and spread over three years on average.
    assert savings_by_source(v, "first_year")["build"] == pytest.approx(54_000)
    assert savings_by_source(v, "average_year")["build"] == pytest.approx(18_000)


def test_bases_match_a_separate_loop_and_sources_sum():
    for s in (SDK, DOC):
        v = s.value()
        plain = plain_savings(s.effective_buyer)
        for basis in BASES:
            assert savings(v, basis) == pytest.approx(plain[basis])
            assert sum(savings_by_source(v, basis).values()) == pytest.approx(savings(v, basis))


def test_present_value_discounts_the_quote_too():
    v, q = SDK.value(), SDK.quote()
    factor = payment_factor(v, "present_value")
    assert factor == pytest.approx(1 + 1.01**-12 + 1.01**-24)
    t = price_test(q.annual, v, "present_value", 0.5)
    assert t["quote_on_basis"] == pytest.approx(q.annual * factor)
    assert t["share"] == pytest.approx(0.0761, abs=0.0001)


def test_rule_price_meets_the_rule_on_every_basis():
    for s in (SDK, DOC):
        v = s.value()
        for basis in BASES:
            allowed = price_test(s.quote().annual, v, basis, 0.5)["allowed_price"]
            assert price_test(allowed, v, basis, 0.5)["share"] == pytest.approx(0.5)


# ---------------------------------------------------------------- copy


def _copy(s, basis="first_year", rule=None):
    rule = s.price_book.max_price_share if rule is None else rule
    q, v = s.quote(), s.value()
    return q, v, result_line(s, q, v, basis, rule), flip_line(s, q, v, basis, rule)


def test_result_line_numbers_match_the_model():
    q, v, line, flip = _copy(SDK)
    t = price_test(q.annual, v, "first_year", 0.5)
    assert line.chip == "Within the price rule" and line.tone == "ok"
    assert f"The quote takes {pct1(t['share'])} of first-year savings, far under the 50% rule." in line.sentence
    assert pct1(price_test(q.annual, v, "present_value", 0.5)["share"]) in line.detail
    assert "average" not in line.detail  # two bases are offered: first year and present value
    needed, change = flip_savings(q.annual, v, "first_year", 0.5)
    assert f"fall {pct0(-change)}, to {money(needed)}" in flip


def test_flip_point_is_true():
    # Scale staff cost so savings land exactly on the flip point: the quote then meets the rule.
    q, v, _, _ = _copy(SDK)
    for basis in BASES:
        needed, _ = flip_savings(q.annual, v, basis, 0.5)
        k = needed / savings(v, basis)
        moved = check_value(replace(SDK.buyer, cost_per_hour=SDK.buyer.cost_per_hour * k))
        assert price_test(q.annual, moved, basis, 0.5)["share"] == pytest.approx(0.5)


def test_headroom_and_over_the_rule():
    mid = load_scenario("sdk_generator", ["price_book.tiers.1.base_per_unit=3000"])
    _, _, line, _ = _copy(mid)
    assert line.chip == "Within the price rule" and "of headroom under the 50% rule" in line.sentence
    over = load_scenario("sdk_generator", ["price_book.tiers.1.base_per_unit=9000"])
    q, v, line, flip = _copy(over)
    assert line.chip == "Over the price rule" and line.tone == "breach"
    assert f"The rule allows {money(price_test(q.annual, v, 'first_year', 0.5)['allowed_price'])}" in line.sentence
    assert "would have to rise" in flip


def test_fence_is_named_with_the_cheapest_allowed_tier():
    s = load_scenario("sdk_generator", ["deal.tier=Basic"])
    _, _, line, flip = _copy(s)
    assert line.chip == "Tier not allowed"
    assert line.sentence.startswith("Basic allows up to 2 SDKs. This buyer needs 3 SDKs")
    assert "The cheapest tier it may buy is Standard at $27,432 a year" in line.sentence
    assert flip.startswith("What would change the result: none until the tier changes")


def test_quote_that_passes_on_one_basis_only_says_so():
    small = load_scenario(
        "sdk_generator",
        ["buyer.new_units=1", "buyer.users=2000", "buyer.api_calls_per_month=500000", "buyer.issues_per_million_calls=0.2"],
    )
    _, _, line, _ = _copy(small)
    # The rule is judged on first-year savings, so the quote passes. The sentence says where the longer view disagrees.
    assert line.chip == "Within the price rule" and line.tone == "edge"
    assert "with savings discounted to today, it takes" in line.sentence and "above the rule" in line.sentence
    assert "One-time build hours make the first year the high basis" in line.sentence


def test_no_savings():
    none = load_scenario(
        "sdk_generator",
        [
            "buyer.new_units=0",
            "buyer.existing_units=1",
            "buyer.issues_per_million_calls=0",
            "buyer.onboarding_hours_per_new_user=0",
            "buyer.spec_changes_per_year=0",
        ],
    )
    _, _, line, flip = _copy(none)
    assert line.chip == "No savings to price against"
    assert flip.startswith("What would change the result: modeled savings would have to reach $")


def test_generated_copy_follows_voice_rules():
    cases = [
        SDK,
        DOC,
        load_scenario("sdk_generator", ["deal.tier=Basic"]),
        load_scenario("sdk_generator", ["price_book.tiers.1.base_per_unit=9000"]),
    ]
    for s in cases:
        for basis in BASES:
            q, v, line, flip = _copy(s, basis)
            for text in (line.sentence, line.detail, flip):
                assert "—" not in text and ";" not in text, text
                assert ", and " not in text and ", or " not in text, text
                assert "?" not in text and "'" not in text, text


# ---------------------------------------------------------------- random-buyer checks


def _assert_properties(r) -> None:
    assert r.isolation_max_change == 0
    assert r.basis_identity_max_error < 1e-9
    assert r.rule_identity_max_error < 1e-9
    assert r.quote_recompute_max_error < 1e-6
    assert r.quote_secondary_decreases == 0
    assert r.unit_count_decreases == 0
    assert r.fence_violations == 0
    assert r.document_monotonic_violations == 0


def test_random_checks_match_quoted_figures():
    r = run_checks()
    _assert_properties(r)
    assert r.sdk_buyers == CHECK_EVIDENCE["sdk_buyers"]
    assert r.document_buyers == CHECK_EVIDENCE["document_buyers"]
    assert r.quotes_checked == CHECK_EVIDENCE["quotes"]
    assert r.document_steps_checked == CHECK_EVIDENCE["document_steps"]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_random_checks_hold_for_other_seeds(seed):
    _assert_properties(run_checks(n=150, seed=seed))


# ---------------------------------------------------------------- registry and app


def test_registry_round_trips_both_products():
    pytest.importorskip("streamlit")  # the registry is app code; the model-only CI job has no Streamlit
    from ui.unit_fields import PRODUCTS, build_data, defaults_for

    for key, name in PRODUCTS.items():
        assert build_data(key, defaults_for(key)) == read_json(name)
        assert from_dict(build_data(key, defaults_for(key))).quote().annual == load_scenario(name).quote().annual


def _res(at) -> str:
    return " ".join(h.proto.body for h in at.html if "wb-res" in h.proto.body)


def text_all(at) -> str:
    return _all(at)


def _all(at) -> str:
    return " ".join([h.proto.body for h in at.html] + [m.proto.body for m in at.markdown] + [c.proto.body for c in at.caption])


def test_app_runs_headless_on_both_products():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180).run()
    assert not at.exception
    first = _res(at)
    # First-year savings carry the rule. The verdict gives the present-value share by its horizon.
    assert "7.9% of first-year savings" in first
    assert "Over 36 months, with savings discounted to today, it takes 7.6% of the present value of savings" in first
    # The rule is spelled out before the verdict, and the quote is built up in its own waterfall.
    assert "The price rule" in text_all(at) and "How the quote is built" in text_all(at)
    text = _all(at)
    # The question, the endpoints read as the API's size, the largest source in the chart subtitle.
    assert "what share of the buyer’s savings does this quote take?" in text
    assert "3 SDKs, each covering the API’s 180 endpoints" in text
    assert "Handling support issues is 59% of the total" in text
    # Each control carries its explanation. The values set elsewhere point to the Assumptions tab.
    assert "Issues an engineer handles today that typed SDKs would prevent. Each one counts as saved." in text
    assert "Set for this example: 25M API calls a month, 1 hour per support issue, 40,000 developer users" in text
    # Synthetic is said twice: in the header and in the footer line on where the structure comes from.
    assert text.lower().count("synthetic") == 2
    # The support chain is one bar, marked as partly set on the Assumptions tab. Rows set there say so.
    swing = next(h.proto.body for h in at.html if "wb-swing" in h.proto.body)
    assert "Support work: calls × issue rate × hours per issue · calls and hours on Assumptions tab" in swing
    assert "User growth a month · Assumptions tab" in swing and "Staff cost an hour" in swing
    # No basis switch.
    assert "basis" not in [w.key for w in at.segmented_control]
    # Reset returns to the first load.
    at.number_input(key="new").set_value(4).run()
    next(b for b in at.button if b.label == "Reset").click().run()
    assert _res(at) == first
    # A tier the buyer's fences exclude is named in words.
    at.selectbox(key="tier").set_value("Basic").run()
    assert "Basic allows up to 2 SDKs" in _res(at)
    at.segmented_control(key="p").set_value("Document extraction API").run()
    text = _all(at)
    assert not at.exception and "Document extraction API: priced per document type" in text
    # The editable minutes per page is not listed as set for the example, and the waterfall names costs as costs.
    assert "Set for this example: 0.75 minutes to review a flagged page." in text
    assert "Review cost" in str([c.proto.spec for c in at.get("plotly_chart")])
    assert "113%" not in text


def test_assumptions_tab_changes_the_verdict_and_resets():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180).run()
    at.session_state["tab"] = "Assumptions"
    at.run()
    assert not at.exception
    text = _all(at)
    for heading in ("Buyer’s work", "Assumed value, kept apart", "Horizon and rule"):
        assert heading in text
    # A tighter rule moves the verdict and the settings line counts the change.
    at.number_input(key="tab_rule").set_value(5.0).run()
    assert not at.exception and "5% price rule" in _res(at) and "1 assumption changed" in _res(at)
    next(b for b in at.button if b.label == "Reset these assumptions").click().run()
    assert "assumption changed" not in _res(at) and "50% rule" in _res(at)
    # A float that drifts by rounding after + then - is not a changed assumption.
    from ui.unit_fields import defaults_for

    at.session_state["v_onb"] = defaults_for("sdk")["onb"] + 1e-12
    at.run()
    assert "changed" not in _res(at)


def test_other_tabs_render_and_name_the_client_only_in_the_footer():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180).run()
    for tab, text in (("Seats", "Per SDK against per engineer seat"), ("Method", "Choices built in")):
        at.session_state["tab"] = tab
        at.run()
        assert not at.exception and text in _all(at), tab
        assert _all(at).count("Stainless") == 1 and "built as a consultant to Stainless" in _all(at)
    at.session_state["tab"] = "Seats"
    at.run()
    # No slider: the table shows the default correlation and the point where seats catch up.
    assert not at.slider and "Out of line at 0.6" in _all(at) and "At 0.8" in _all(at)
    assert "seed" not in _all(at).lower()
    at.session_state["tab"] = "Method"
    at.run()
    assert "Every tier for this buyer" in _all(at) and "No: Basic allows up to 2 SDKs" in _all(at)
    assert "AI support agent" not in _all(at) and "AI coding" not in _all(at)
    assert "Fixed for this example" not in _all(at)
    # Every fence a buyer can hit is on screen, endpoint limits included.
    assert "Up to 2 SDKs and 120 endpoints" in _all(at) and "Up to 6 SDKs and 600 endpoints" in _all(at)
    # The document buyer has no SDK support savings, so Method does not mention them.
    at.session_state["tab"] = "Value check"
    at.run()
    at.segmented_control(key="p").set_value("Document extraction API").run()
    at.session_state["tab"] = "Method"
    at.run()
    assert not at.exception and "tickets typed SDKs prevent" not in _all(at)
    assert "pass without review, which these inputs assume" in _all(at)


def test_seat_comparison_shows_on_both_products():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180).run()
    at.segmented_control(key="p").set_value("Document extraction API").run()
    at.session_state["tab"] = "Seats"
    at.run()
    assert not at.exception and "uses the SDK generator example" in _all(at) and "Out of line at 0.6" in _all(at)


def test_no_tab_is_blank_when_inputs_cannot_be_priced():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    for tab in ("Value check", "Assumptions", "Seats", "Method"):
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180).run()
        at.number_input(key="new").set_value(0).run()
        at.session_state["v_existing"] = 0
        at.session_state["tab"] = tab
        at.run()
        page = _all(at)
        assert not at.exception and "Set at least one SDK, new or already maintained." in page, tab
        assert "come back as soon as" in page or "This tab shows once" in page, tab


def test_quote_waterfall_leaves_room_for_its_labels():
    # The exact-dollar label sits past the longest bar, so the axis runs well beyond it (a phone clipped $75,560).
    pytest.importorskip("streamlit")
    import json

    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180).run()
    at.session_state["p"] = "Document extraction API"
    at.run()
    spec = next(json.loads(c.proto.spec) for c in at.get("plotly_chart") if "quote_build" in c.proto.id)
    xmax = spec["layout"]["xaxis"]["range"][1]
    assert xmax >= 1.6 * max(spec["data"][0]["x"])
