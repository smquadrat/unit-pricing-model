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
    try_this,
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
    assert factor == pytest.approx(1 + 1.01 ** -12 + 1.01 ** -24)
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
    assert line.chip == "Under the rule" and line.tone == "ok"
    assert f"The quote takes {pct1(t['share'])} of first-year savings, far under the 50% rule." in line.sentence
    for b in ("average_year", "present_value"):
        assert pct1(price_test(q.annual, v, b, 0.5)["share"]) in line.detail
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
    assert line.chip == "Under the rule" and "of headroom under the 50% rule" in line.sentence
    over = load_scenario("sdk_generator", ["price_book.tiers.1.base_per_unit=9000"])
    q, v, line, flip = _copy(over)
    assert line.chip == "Over the rule" and line.tone == "breach"
    assert f"The rule allows ${price_test(q.annual, v, 'first_year', 0.5)['allowed_price']:,.0f}" in line.sentence
    assert "would have to rise" in flip


def test_fence_is_named_with_the_cheapest_allowed_tier():
    s = load_scenario("sdk_generator", ["deal.tier=Basic"])
    _, _, line, flip = _copy(s)
    assert line.chip == "Tier not allowed"
    assert line.sentence.startswith("Basic allows up to 2 SDKs. This buyer needs 3 SDKs")
    assert "The cheapest tier it may buy is Standard at $27,432 a year" in line.sentence
    assert flip.startswith("Nearest flip: none until the tier changes")


def test_quote_that_passes_on_one_basis_only_says_so():
    small = load_scenario("sdk_generator", ["buyer.new_units=1", "buyer.users=2000", "buyer.api_calls_per_month=500000",
                                            "buyer.issues_per_million_calls=0.2"])
    _, _, line, _ = _copy(small)
    assert line.chip == "Passes on this basis only" and line.tone == "edge"
    assert "but fails it on average yearly savings" in line.sentence
    assert "One-time build hours make the first year the high basis" in line.sentence


def test_no_savings():
    none = load_scenario("sdk_generator", ["buyer.new_units=0", "buyer.existing_units=1", "buyer.issues_per_million_calls=0",
                                           "buyer.onboarding_hours_per_new_user=0", "buyer.spec_changes_per_year=0"])
    _, _, line, flip = _copy(none)
    assert line.chip == "No modeled savings"
    assert flip.startswith("Nearest flip: any modeled savings above zero")


def test_try_this_states_its_effect():
    q = SDK.quote()
    tt = try_this(SDK, q, "first_year", 0.5, {"issues": 4.0})
    assert tt.field == "issues" and tt.value == 2.0
    after = check_value(replace(SDK.buyer, issues_per_million_calls=2.0))
    assert money(savings(after, "first_year")) in tt.explains
    assert pct1(price_test(q.annual, after, "first_year", 0.5)["share"]) in tt.explains
    td = try_this(DOC, DOC.quote(), "first_year", 0.5, {})
    assert td.field == "stp" and td.value == 40
    low = load_scenario("document_api", ["buyer.straight_through_rate=0.3"])
    assert try_this(low, low.quote(), "first_year", 0.5, {}).value == 90


def test_generated_copy_follows_voice_rules():
    cases = [SDK, DOC, load_scenario("sdk_generator", ["deal.tier=Basic"]),
             load_scenario("sdk_generator", ["price_book.tiers.1.base_per_unit=9000"])]
    for s in cases:
        for basis in BASES:
            q, v, line, flip = _copy(s, basis)
            tt = try_this(s, q, basis, s.price_book.max_price_share, {})
            for text in (line.sentence, line.detail, flip, tt.label, tt.explains):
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


def test_app_runs_headless_with_try_this_undo_product_and_basis():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180).run()
    assert not at.exception
    before = _res(at)
    assert "7.9% of first-year savings" in before
    next(b for b in at.button if b.label.startswith("Try this")).click().run()
    assert not at.exception
    assert "11.3% of first-year savings" in _res(at)
    next(b for b in at.button if b.label == "Undo").click().run()
    assert _res(at) == before
    at.segmented_control(key="basis").set_value("Present value").run()
    assert "7.6% of the present value of savings" in _res(at)
    at.segmented_control(key="p").set_value("Document extraction API").run()
    assert not at.exception
    assert "Try this: cut pages passing without review to 40%" in [b.label for b in at.button]
    # The app names the consulting client only by its product.
    shown = " ".join([h.proto.body for h in at.html] + [m.proto.body for m in at.markdown] + [c.proto.body for c in at.caption])
    assert "Stainless" not in shown


def test_reset_restores_defaults_and_page_address_opens_the_case():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180).run()
    default = _res(at)
    at.number_input(key="issues").set_value(6.0).run()
    at.number_input(key="cost").set_value(120.0).run()
    at.segmented_control(key="basis").set_value("Average year").run()
    changed = _res(at)
    assert changed != default and not at.exception
    # A new session opened with those inputs in the page address shows the same case. The browser check
    # (Playwright, in the review pack) confirms that editing the inputs writes them to the address.
    fresh = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
    for k, v in {"issues": "6.0", "cost": "120.0", "basis": "Average year"}.items():
        fresh.query_params[k] = v
    fresh.run()
    assert not fresh.exception and _res(fresh) == changed
    # Reset puts every input back to the product's defaults. The basis is a view setting and stays.
    next(b for b in at.button if b.label == "Reset").click().run()
    at.segmented_control(key="basis").set_value("First year").run()
    assert _res(at) == default
