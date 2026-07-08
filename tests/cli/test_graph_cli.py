import json
from pathlib import Path

from typer.testing import CliRunner

from filare.cli import cli

FIXTURE = Path(__file__).parent.parent / "fixtures" / "graph" / "motor_demo.yml"

runner = CliRunner()


def test_graph_export_stdout():
    result = runner.invoke(cli, ["graph", "export", str(FIXTURE)])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "1"
    assert {c["designator"] for c in payload["connectors"]} == {"X1", "X2"}
    assert len(payload["nets"]) == 3


def test_graph_export_to_file(tmp_path):
    out = tmp_path / "graph.json"
    result = runner.invoke(
        cli, ["graph", "export", str(FIXTURE), "--output", str(out)]
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(out.read_text())
    assert payload["name"] == "motor_demo"
