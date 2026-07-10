"""Typer CLI for design-rule checks over harness YAML files."""

from __future__ import annotations

from pathlib import Path
from typing import List

import typer

from filare.checks import Severity, run_checks
from filare.flows.design_graph import load_design_graph_from_files
from filare.settings import typer_kwargs

check_app = typer.Typer(
    help="Run design-rule checks (contacts, gauges, connectivity) on harness YAML.",
    context_settings={
        "help_option_names": ["-h", "--help"],
        "allow_interspersed_args": True,
    },
    **typer_kwargs(),
)

_SEVERITY_RANK = {"error": 0, "warning": 1, "info": 2}
_FAIL_ON_CHOICES = {"error", "warning", "info", "never"}


@check_app.callback(invoke_without_command=True)
def check(
    files: List[Path] = typer.Argument(
        ...,
        exists=True,
        readable=True,
        dir_okay=False,
        help="Harness YAML files (concatenated in order).",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit findings as JSON."),
    fail_on: str = typer.Option(
        "error",
        "--fail-on",
        help="Exit non-zero when findings at or above this severity exist "
        "(error, warning, info, never).",
    ),
) -> None:
    """Build the design graph and report rule findings."""
    if fail_on not in _FAIL_ON_CHOICES:
        raise typer.BadParameter(
            f"{fail_on!r} is not one of {sorted(_FAIL_ON_CHOICES)}",
            param_hint="--fail-on",
        )

    graph = load_design_graph_from_files(files)
    report = run_checks(graph)

    if as_json:
        typer.echo(report.model_dump_json(indent=2))
    else:
        for finding in report.findings:
            severity = finding.severity.value.upper()
            typer.echo(f"{severity:8} [{finding.check}] {finding.message}")
        typer.echo(
            f"{report.count(Severity.ERROR)} error(s), "
            f"{report.count(Severity.WARNING)} warning(s), "
            f"{report.count(Severity.INFO)} info"
        )

    if fail_on != "never":
        threshold = _SEVERITY_RANK.get(fail_on, 0)
        if any(
            _SEVERITY_RANK[finding.severity.value] <= threshold
            for finding in report.findings
        ):
            raise typer.Exit(code=1)


cli = check_app
app = check_app
