"""Individual design-rule checks over a DesignGraph."""

from __future__ import annotations

from typing import Dict, List

from filare.models.graph import DesignGraph, WireEdge

from .models import Finding, Severity


def _wires_by_pin(graph: DesignGraph) -> Dict[str, List[WireEdge]]:
    result: Dict[str, List[WireEdge]] = {}
    for wire in graph.wires:
        for pin in wire.pins:
            result.setdefault(pin, []).append(wire)
    return result


def check_contact_gauge(graph: DesignGraph) -> List[Finding]:
    findings: List[Finding] = []
    wires_by_pin = _wires_by_pin(graph)
    for pin in graph.iter_pins():
        if pin.contact is None:
            continue
        part = graph.contacts.get(pin.contact)
        if part is None:
            findings.append(
                Finding(
                    check="contact-gauge",
                    severity=Severity.ERROR,
                    message=f"{pin.id}: unknown contact part {pin.contact!r}",
                    subjects=[pin.id],
                )
            )
            continue
        for wire in wires_by_pin.get(pin.id, []):
            if part.accepts(wire.gauge) is False:
                findings.append(
                    Finding(
                        check="contact-gauge",
                        severity=Severity.ERROR,
                        message=(
                            f"{wire.id} ({wire.gauge}) is outside contact "
                            f"{part.id!r} range [{part.gauge_min}, "
                            f"{part.gauge_max}] at {pin.id}"
                        ),
                        subjects=[pin.id, wire.id],
                    )
                )
    return findings


def check_unconnected_pins(graph: DesignGraph) -> List[Finding]:
    findings: List[Finding] = []
    for pin in graph.iter_pins():
        if pin.net is None:
            label = f" ({pin.label})" if pin.label else ""
            findings.append(
                Finding(
                    check="unconnected-pin",
                    severity=Severity.WARNING,
                    message=f"{pin.id}{label} has no connection",
                    subjects=[pin.id],
                )
            )
    return findings


def check_multi_wire_pins(graph: DesignGraph) -> List[Finding]:
    findings: List[Finding] = []
    wires_by_pin = _wires_by_pin(graph)
    for pin in graph.iter_pins():
        wires = wires_by_pin.get(pin.id, [])
        if len(wires) > 1:
            wire_ids = ", ".join(wire.id for wire in wires)
            findings.append(
                Finding(
                    check="multi-wire-pin",
                    severity=Severity.INFO,
                    message=f"{pin.id} terminates {len(wires)} wires: {wire_ids}",
                    subjects=[pin.id] + [wire.id for wire in wires],
                )
            )
    return findings


def check_signal_conflicts(graph: DesignGraph) -> List[Finding]:
    findings: List[Finding] = []
    for net in graph.nets:
        if len(net.signals) > 1:
            findings.append(
                Finding(
                    check="signal-conflict",
                    severity=Severity.WARNING,
                    message=(
                        f"{net.id} carries conflicting signal names: "
                        f"{', '.join(net.signals)}"
                    ),
                    subjects=[net.id] + net.pins,
                )
            )
    return findings


def check_signal_split(graph: DesignGraph) -> List[Finding]:
    findings: List[Finding] = []
    nets_by_signal: Dict[str, List[str]] = {}
    for net in graph.nets:
        for signal in net.signals:
            nets_by_signal.setdefault(signal, []).append(net.id)
    for signal, net_ids in sorted(nets_by_signal.items()):
        if len(net_ids) > 1:
            findings.append(
                Finding(
                    check="signal-split",
                    severity=Severity.WARNING,
                    message=(
                        f"signal {signal!r} appears on {len(net_ids)} "
                        f"disconnected nets: {', '.join(net_ids)}"
                    ),
                    subjects=net_ids,
                )
            )
    return findings


def check_device_references(graph: DesignGraph) -> List[Finding]:
    findings: List[Finding] = []
    known = {connector.designator for connector in graph.connectors}
    claimed: Dict[str, str] = {}
    for device in graph.devices:
        for designator in device.connectors:
            if designator not in known:
                findings.append(
                    Finding(
                        check="device-reference",
                        severity=Severity.ERROR,
                        message=(
                            f"device {device.name!r} references unknown "
                            f"connector {designator!r}"
                        ),
                        subjects=[device.id],
                    )
                )
            elif designator in claimed and claimed[designator] != device.name:
                findings.append(
                    Finding(
                        check="device-reference",
                        severity=Severity.ERROR,
                        message=(
                            f"connector {designator!r} assigned to both "
                            f"{claimed[designator]!r} and {device.name!r}"
                        ),
                        subjects=[device.id, f"connector:{designator}"],
                    )
                )
            else:
                claimed.setdefault(designator, device.name)
    return findings
