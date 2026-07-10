import json
import subprocess
import sys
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
    result = runner.invoke(cli, ["graph", "export", str(FIXTURE), "--output", str(out)])
    assert result.exit_code == 0, result.output
    payload = json.loads(out.read_text())
    assert payload["name"] == "motor_demo"


def test_graph_export_stdout_is_valid_json_in_fresh_process():
    """Regression test for a WeasyPrint import banner corrupting stdout.

    Importing filare.models.harness (transitively, via graph export) tries to
    import filare.render.pdf, which imports WeasyPrint. On machines missing
    WeasyPrint's system libs, WeasyPrint prints a multi-line banner to
    stdout during that failing import. An in-process CliRunner invocation
    would not catch this because the module is already imported by the time
    this test runs, so this must run in a fresh subprocess. Do NOT set
    DYLD_FALLBACK_LIBRARY_PATH here -- inherit the parent environment so this
    actively reproduces (and guards against) the bug on lib-less machines,
    while passing trivially where the libs are present.
    """
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from filare.cli import cli; cli()",
            "graph",
            "export",
            str(FIXTURE),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["schema_version"] == "1"
