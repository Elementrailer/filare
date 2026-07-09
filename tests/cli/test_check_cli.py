import json
import textwrap
from pathlib import Path

from typer.testing import CliRunner

from filare.cli import cli

FIXTURE = Path(__file__).parent.parent / "fixtures" / "graph" / "motor_demo.yml"

runner = CliRunner()


def _bad_gauge_yaml(tmp_path):
    path = tmp_path / "bad.yml"
    path.write_text(
        textwrap.dedent(
            """\
            contacts:
              CR-S:
                gauge_min: 0.25 mm2
                gauge_max: 0.5 mm2

            connectors:
              X1:
                pinlabels: [A, B]
                contacts: CR-S
              X2:
                pinlabels: [A, B]

            cables:
              W1:
                wirecount: 2
                gauge: 0.75

            connections:
              -
                - X1: [1, 2]
                - W1: [1, 2]
                - X2: [1, 2]
            """
        )
    )
    return path


def test_check_passes_on_fixture():
    result = runner.invoke(cli, ["check", str(FIXTURE)])
    assert result.exit_code == 0, result.output
    assert "0 error(s)" in result.output


def test_check_fails_on_bad_gauge(tmp_path):
    result = runner.invoke(cli, ["check", str(_bad_gauge_yaml(tmp_path))])
    assert result.exit_code == 1
    assert "contact-gauge" in result.output


def test_check_fail_on_warning_promotes_exit_code():
    # fixture has one unconnected pin (X2.4) => warning
    result = runner.invoke(cli, ["check", str(FIXTURE), "--fail-on", "warning"])
    assert result.exit_code == 1


def test_check_fail_on_never_always_zero(tmp_path):
    result = runner.invoke(
        cli, ["check", str(_bad_gauge_yaml(tmp_path)), "--fail-on", "never"]
    )
    assert result.exit_code == 0


def test_check_fail_on_rejects_unknown_value():
    result = runner.invoke(cli, ["check", str(FIXTURE), "--fail-on", "bogus"])
    assert result.exit_code == 2
    assert result.exit_code != 0


def test_check_json_output(tmp_path):
    result = runner.invoke(
        cli, ["check", str(_bad_gauge_yaml(tmp_path)), "--json", "--fail-on", "never"]
    )
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert any(f["check"] == "contact-gauge" for f in payload["findings"])
