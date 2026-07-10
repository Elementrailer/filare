"""Build a DesignGraph from a built Harness plus raw YAML sections."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from filare.models.dataclasses import WireClass
from filare.models.graph import (
    ConnectorNode,
    ContactPart,
    DesignGraph,
    DeviceNode,
    GaugeValue,
    PinNode,
    WireEdge,
    connector_id,
    derive_nets,
    device_id,
    pin_id,
    wire_id,
)
from filare.models.harness import Harness
from filare.parser import parse_concat_merge_files

from .build_harness import _build_metadata, build_harness_from_yaml_data


def _text(value: Any) -> Optional[str]:
    """Render MultilineHypertext/str-ish values to plain text (or None)."""
    if value is None:
        return None
    raw = getattr(value, "raw", None)
    if raw is not None:
        return str(raw) or None
    text = str(value)
    return text or None


def _pin_attr(value: Any, pin: Any) -> Optional[str]:
    """Resolve a per-pin annotation from list (by index), dict (by pin id or
    label), or scalar (applies to every pin)."""
    if value is None:
        return None
    if isinstance(value, dict):
        for key, entry in value.items():
            if entry is None:
                continue
            if str(key) == str(pin.id) or (pin.label and str(key) == str(pin.label)):
                return str(entry)
        return None
    if isinstance(value, (list, tuple)):
        if (
            pin.index is not None
            and pin.index < len(value)
            and value[pin.index] is not None
        ):
            return str(value[pin.index])
        return None
    return str(value)


def build_design_graph(
    harness: Harness,
    yaml_data: Optional[Dict[str, Any]] = None,
    name: str = "",
) -> DesignGraph:
    yaml_data = yaml_data or {}
    graph = DesignGraph(
        name=name or getattr(harness.metadata, "output_name", "") or ""
    )

    for key, entry in (yaml_data.get("contacts") or {}).items():
        graph.contacts[str(key)] = ContactPart.from_yaml_entry(str(key), entry or {})

    connector_devices: Dict[str, str] = {}
    for device_name, entry in (yaml_data.get("devices") or {}).items():
        entry = entry or {}
        designators = [str(d) for d in (entry.get("connectors") or [])]
        graph.devices.append(
            DeviceNode(
                id=device_id(device_name),
                name=str(device_name),
                label=entry.get("label"),
                connectors=designators,
            )
        )
        for designator in designators:
            connector_devices.setdefault(designator, str(device_name))

    loop_links: List[Tuple[str, str]] = []
    for designator, connector in harness.connectors.items():
        pins: List[PinNode] = []
        for pin in connector.pin_objects.values():
            pins.append(
                PinNode(
                    id=pin_id(designator, pin.id),
                    connector=str(designator),
                    pin=str(pin.id),
                    index=pin.index if pin.index is not None else 0,
                    label=pin.label or None,
                    signal=_pin_attr(getattr(connector, "signals", None), pin),
                    contact=_pin_attr(getattr(connector, "contacts", None), pin),
                )
            )
        graph.connectors.append(
            ConnectorNode(
                id=connector_id(designator),
                designator=str(designator),
                device=connector_devices.get(str(designator)),
                type=_text(connector.type),
                subtype=_text(connector.subtype),
                pn=getattr(connector, "pn", None),
                manufacturer=getattr(connector, "manufacturer", None),
                pincount=connector.pincount or len(pins),
                pins=pins,
            )
        )
        for loop in connector.loops or []:
            first = getattr(loop, "first", None)
            second = getattr(loop, "second", None)
            if first is not None and second is not None:
                loop_links.append(
                    (pin_id(designator, first.id), pin_id(designator, second.id))
                )

    for cable_designator, cable in harness.cables.items():
        endpoint_map: Dict[int, List[str]] = {}
        via_objects: Dict[int, Any] = {}
        for connection in cable._connections:
            via = connection.via
            if via is None or not isinstance(via, WireClass):
                continue
            via_objects[id(via)] = via
            attached = endpoint_map.setdefault(id(via), [])
            for endpoint in (connection.from_, connection.to):
                if endpoint is None or endpoint.parent is None:
                    continue
                endpoint_id = pin_id(endpoint.parent, endpoint.id)
                if endpoint_id not in attached:
                    attached.append(endpoint_id)

        wire_entries: List[Any] = list(cable.wire_objects.values())
        for via in via_objects.values():
            if all(via is not wire for wire in wire_entries):
                wire_entries.append(via)

        for wire in wire_entries:
            is_shield = bool(getattr(wire, "is_shield", False))
            if is_shield:
                key = "shield"
            else:
                key = getattr(wire, "port", "") or f"w{(wire.index or 0) + 1}"
            graph.wires.append(
                WireEdge(
                    id=wire_id(cable_designator, key),
                    cable=str(cable_designator),
                    key=str(key),
                    is_shield=is_shield,
                    color=str(wire.color) if wire.color else None,
                    gauge=GaugeValue.from_any(getattr(wire, "gauge", None)),
                    length=(
                        str(wire.length)
                        if getattr(wire, "length", None) is not None
                        else None
                    ),
                    pins=endpoint_map.get(id(wire), []),
                )
            )

    derive_nets(graph, extra_links=loop_links)
    return graph


def load_design_graph_from_files(files: Sequence[Path]) -> DesignGraph:
    """Parse YAML input files and build a DesignGraph without rendering."""
    file_list = [Path(f) for f in files]
    yaml_data = parse_concat_merge_files(file_list, [])
    output_name = file_list[-1].stem
    # Metadata has required render-oriented fields with no defaults
    # (output_dir, sheet_*, titlepage, ...). Analysis commands don't render,
    # so fill placeholders for anything the YAML metadata doesn't provide.
    yaml_metadata = yaml_data.get("metadata", {}) or {}
    analysis_defaults = {
        "output_dir": file_list[-1].parent,
        "output_names": [output_name],
        "titlepage": file_list[-1].parent / "titlepage",
        "sheet_total": 1,
        "sheet_current": 1,
        "sheet_name": output_name,
        "files": [],
        "use_qty_multipliers": False,
        "multiplier_file_name": "quantity_multipliers.txt",
    }
    extra_metadata = {
        key: value
        for key, value in analysis_defaults.items()
        if key not in yaml_metadata
    }
    metadata = _build_metadata(file_list[-1], yaml_data, extra_metadata, output_name)
    image_paths = sorted({f.parent for f in file_list if f.parent.is_dir()})
    harness = build_harness_from_yaml_data(
        yaml_data, metadata, output_name, image_paths=image_paths
    )
    return build_design_graph(harness, yaml_data, name=output_name)
