"""Typer CLI for exporting the design graph."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

import typer

from filare.flows.design_graph import load_design_graph_from_files
from filare.settings import typer_kwargs

graph_app = typer.Typer(
    help="Export the graph-native design model.",
    context_settings={
        "help_option_names": ["-h", "--help"],
    },
    **typer_kwargs(),
)

_FILES_ARGUMENT = typer.Argument(
    ...,
    exists=True,
    readable=True,
    dir_okay=False,
    help="Harness YAML files (concatenated in order).",
)


@graph_app.command("export", context_settings={"allow_interspersed_args": True})
def export(
    files: List[Path] = _FILES_ARGUMENT,
    output: Optional[Path] = typer.Option(
        None, "-o", "--output", help="Write JSON here instead of stdout."
    ),
) -> None:
    """Export the DesignGraph (devices, connectors, wires, nets) as JSON."""
    graph = load_design_graph_from_files(files)
    payload = graph.model_dump_json(indent=2)
    if output is not None:
        output.write_text(payload)
        typer.echo(f"Wrote {output}")
    else:
        typer.echo(payload)


cli = graph_app
app = graph_app
