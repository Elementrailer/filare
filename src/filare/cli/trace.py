"""Typer CLI for tracing nets/signals through a harness."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

import typer

from filare.flows.design_graph import load_design_graph_from_files
from filare.models.graph import DesignGraph, Net
from filare.settings import typer_kwargs

trace_app = typer.Typer(
    help="Trace nets and signals through harness YAML files.",
    context_settings={
        "help_option_names": ["-h", "--help"],
        "allow_interspersed_args": True,
        "allow_extra_args": True,
        "ignore_unknown_options": True,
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


def _matches(graph: DesignGraph, net: Net, query: str) -> bool:
    if net.name == query or query in net.signals or net.id == query:
        return True
    for pin_ref in net.pins:
        pin = graph.pin(pin_ref)
        if pin is None:
            continue
        if (
            pin.id == query
            or f"{pin.connector}.{pin.pin}" == query
            or (pin.label and pin.label == query)
        ):
            return True
    return False


def _print_net(graph: DesignGraph, net: Net) -> None:
    title = net.name or "(unnamed)"
    if len(net.signals) > 1:
        title += f" [conflicting signals: {', '.join(net.signals)}]"
    typer.echo(f"{net.id} — {title}")
    for pin_ref in net.pins:
        pin = graph.pin(pin_ref)
        if pin is None:
            continue
        connector = graph.connector(pin.connector)
        device = f"{connector.device} / " if connector and connector.device else ""
        label = f" ({pin.label})" if pin.label else ""
        contact = f" [contact {pin.contact}]" if pin.contact else ""
        typer.echo(f"  {device}{pin.connector} pin {pin.pin}{label}{contact}")
    for wire_ref in net.wires:
        wire = next((w for w in graph.wires if w.id == wire_ref), None)
        if wire is None:
            continue
        details = ", ".join(
            part
            for part in (wire.color, str(wire.gauge) if wire.gauge else None)
            if part
        )
        suffix = f" ({details})" if details else ""
        typer.echo(f"  via {wire.cable}.{wire.key}{suffix}")


@trace_app.command("net", context_settings={"allow_interspersed_args": True})
def trace_net(
    query: str = typer.Argument(
        ..., help="Signal name, net name, pin label, or pin reference like X1.3."
    ),
    files: List[Path] = _FILES_ARGUMENT,
    as_json: bool = typer.Option(False, "--json", help="Emit matching nets as JSON."),
) -> None:
    """Show every net matching QUERY, with member pins and wires."""
    graph = load_design_graph_from_files(files)
    matches = [net for net in graph.nets if _matches(graph, net, query)]
    if not matches:
        typer.echo(f"No net matches {query!r}")
        raise typer.Exit(code=1)
    if as_json:
        typer.echo(json.dumps([net.model_dump() for net in matches], indent=2))
        return
    for net in matches:
        _print_net(graph, net)


@trace_app.command("nets", context_settings={"allow_interspersed_args": True})
def trace_nets(
    files: List[Path] = _FILES_ARGUMENT,
    as_json: bool = typer.Option(False, "--json", help="Emit all nets as JSON."),
) -> None:
    """List every net in the harness."""
    graph = load_design_graph_from_files(files)
    if as_json:
        typer.echo(json.dumps([net.model_dump() for net in graph.nets], indent=2))
        return
    for net in graph.nets:
        name = net.name or "(unnamed)"
        typer.echo(f"{net.id}  {name}  ({len(net.pins)} pins, {len(net.wires)} wires)")


cli = trace_app
app = trace_app
