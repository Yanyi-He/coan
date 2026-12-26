"""Exercise the same command as make eval, without a provider or a database."""

import json
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import CommandError, call_command

from agent_runtime.career.evals import run
from agent_runtime.llm import OfflineLLM


def test_offline_command_runs_tailoring_and_writes_a_report(tmp_path):
    output = tmp_path / "eval.json"
    call_command("career_eval", cases="accountant-newcomer", tailor=True, out=str(output), stdout=StringIO())
    report = json.loads(output.read_text())
    assert report["mode"] == "offline" and set(report["models"].values()) == {"offline"}
    assert report["failed_cases"] == [] and report["stages"]["rewrite"] == "1/1"
    assert report["tailoring"]["checks"]["personal_removed"] == "1/1"
    assert report["total_cost"] == 0 and report["json_first_pass"] == 1


def test_failed_run_keeps_report_and_does_not_echo_provider_errors(tmp_path):
    output = tmp_path / "eval.json"
    with (
        patch.object(run, "execute", side_effect=RuntimeError("private text")),
        pytest.raises(CommandError, match="backend-fit"),
    ):
        call_command("career_eval", cases="backend-fit", out=str(output), stdout=StringIO())
    assert json.loads(output.read_text())["failed_cases"] == ["backend-fit"]
    assert "private text" not in output.read_text()


def test_real_mode_does_not_fall_back_to_fixtures():
    with (
        patch("apps.career.management.commands.career_eval.get_client", return_value=OfflineLLM()),
        pytest.raises(CommandError, match="configured model"),
    ):
        call_command("career_eval", real=True, stdout=StringIO())


@pytest.mark.parametrize("args", [{"repeat": -1}, {"repeat": 1}, {"repeat": 2, "tailor": True}, {"against": "x"}])
def test_invalid_options_fail_before_running(args):
    with pytest.raises(CommandError):
        call_command("career_eval", stdout=StringIO(), **args)
