"""Check registry and runner."""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence

from filare.models.graph import DesignGraph

from .checks import (
    check_contact_gauge,
    check_device_references,
    check_multi_wire_pins,
    check_signal_conflicts,
    check_signal_split,
    check_unconnected_pins,
)
from .models import CheckReport, Finding, Severity

ALL_CHECKS: Dict[str, Callable[[DesignGraph], List[Finding]]] = {
    "contact-gauge": check_contact_gauge,
    "unconnected-pin": check_unconnected_pins,
    "multi-wire-pin": check_multi_wire_pins,
    "signal-conflict": check_signal_conflicts,
    "signal-split": check_signal_split,
    "device-reference": check_device_references,
}

_SEVERITY_ORDER = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}


def run_checks(
    graph: DesignGraph, include: Optional[Sequence[str]] = None
) -> CheckReport:
    findings: List[Finding] = []
    for name, check in ALL_CHECKS.items():
        if include is not None and name not in include:
            continue
        findings.extend(check(graph))
    findings.sort(key=lambda f: (_SEVERITY_ORDER[f.severity], f.check, f.message))
    return CheckReport(findings=findings)
