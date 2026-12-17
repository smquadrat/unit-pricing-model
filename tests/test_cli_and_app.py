from pathlib import Path

import pytest

from unitpricing.__main__ import COMMANDS, main

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("cmd", [c for c in COMMANDS if c not in ("ai", "compare", "support")])
@pytest.mark.parametrize("scenario", ["sdk_generator", "document_api"])
def test_commands_run(cmd, scenario, capsys):
    args = [cmd] if cmd == "list" else [cmd, "--scenario", scenario]
    assert main(args) == 0
    assert capsys.readouterr().out


@pytest.mark.parametrize("args", [["ai"], ["support"], ["compare", "--link", "0.6", "--n", "200"]])
def test_sdk_and_support_commands(args, capsys):
    assert main(args) == 0
    assert capsys.readouterr().out


def test_bad_input_exits_with_message(capsys):
    assert main(["value", "--set", "buyer.cost_per_hour=-1"]) == 2
    assert "buyer.cost_per_hour" in capsys.readouterr().err


def test_quote_cannot_split_from_buyer(capsys):
    assert main(["quote", "--add-on", "streaming", "--add-on", "streaming", "--tier", "Enterprise"]) == 2
    assert main(["quote", "--scenario", "document_api", "--endpoints", "10"]) == 2
    with pytest.raises(SystemExit):
        main(["quote", "--units", "10"])


def test_ai_assumption_in_summary(capsys):
    assert main(["summary", "--set", '{"study":"metr_2025","applies_to":"all"}'.join(["ai_coding=", ""])]) == 0
    out = capsys.readouterr().out
    assert "AI coding tools" in out and "matching no model output: none" in out


def test_wrong_scenario_kind(capsys):
    assert main(["ai", "--scenario", "document_api"]) == 2


def test_app_runs_both_scenarios():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    for name in ["SDK generator", "Document extraction API"]:
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
        at.run()
        at.sidebar.radio[0].set_value(name).run()
        assert not at.exception
        assert not at.error
        assert at.success  # buyer summary passes the number check


@pytest.mark.parametrize("scenario,field", [("sdk_generator", "new_units"), ("document_api", "document_types")])
def test_quote_hint_works(scenario, field, capsys):
    assert main(["quote", "--scenario", scenario]) == 0
    hint = f"buyer.{field}=5"
    assert hint in capsys.readouterr().out
    assert main(["quote", "--scenario", scenario, "--set", hint]) == 0
