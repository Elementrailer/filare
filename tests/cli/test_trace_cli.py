import json
from pathlib import Path

from typer.testing import CliRunner

from filare.cli import cli

FIXTURE = Path(__file__).parent.parent / "fixtures" / "graph" / "motor_demo.yml"

runner = CliRunner()


def test_trace_net_by_signal_name():
    result = runner.invoke(cli, ["trace", "net", "PHASE_U", str(FIXTURE)])
    assert result.exit_code == 0, result.output
    assert "MOTOR" in result.output
    assert "X1" in result.output and "X2" in result.output
    assert "W1" in result.output


def test_trace_net_by_pin_reference():
    result = runner.invoke(cli, ["trace", "net", "X2.3", str(FIXTURE)])
    assert result.exit_code == 0, result.output
    assert "TEMP_SIG" in result.output


def test_trace_net_by_pin_label():
    result = runner.invoke(cli, ["trace", "net", "TEMP", str(FIXTURE)])
    assert result.exit_code == 0, result.output
    assert "TEMP_SIG" in result.output


def test_trace_net_no_match_exits_nonzero():
    result = runner.invoke(cli, ["trace", "net", "DOES_NOT_EXIST", str(FIXTURE)])
    assert result.exit_code == 1


def test_trace_nets_lists_all():
    result = runner.invoke(cli, ["trace", "nets", str(FIXTURE)])
    assert result.exit_code == 0, result.output
    for name in ("PHASE_U", "PHASE_V", "TEMP_SIG"):
        assert name in result.output


def test_trace_net_json():
    result = runner.invoke(cli, ["trace", "net", "PHASE_U", str(FIXTURE), "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload[0]["name"] == "PHASE_U"
    assert "pin:X1.1" in payload[0]["pins"]
