"""Deterministic identifiers for design-graph entities."""

from __future__ import annotations

from typing import Any


def device_id(name: Any) -> str:
    return f"device:{name}"


def connector_id(designator: Any) -> str:
    return f"connector:{designator}"


def pin_id(designator: Any, pin: Any) -> str:
    return f"pin:{designator}.{pin}"


def wire_id(cable_designator: Any, wire_key: Any) -> str:
    return f"wire:{cable_designator}.{wire_key}"


def net_id(index: int) -> str:
    return f"net:{index}"
