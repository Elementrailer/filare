"""Design-graph document model: nodes, edges, nets, and the container."""

from __future__ import annotations

from typing import Dict, Iterator, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from .gauge import GaugeValue
from .parts import ContactPart

SCHEMA_VERSION = "1"


class DeviceNode(BaseModel):
    """The physical thing a connector belongs to (motor, controller, ...)."""

    id: str
    name: str
    label: Optional[str] = None
    connectors: List[str] = Field(default_factory=list)  # connector designators


class PinNode(BaseModel):
    """One cavity/position of a connector."""

    id: str
    connector: str  # parent connector designator
    pin: str  # pin id within the connector, as string (e.g. "1")
    index: int
    label: Optional[str] = None
    signal: Optional[str] = None
    contact: Optional[str] = None  # ContactPart library key
    net: Optional[str] = None  # net id, stamped by net derivation


class ConnectorNode(BaseModel):
    id: str
    designator: str
    device: Optional[str] = None  # owning device name
    type: Optional[str] = None
    subtype: Optional[str] = None
    pn: Optional[str] = None
    manufacturer: Optional[str] = None
    pincount: int = 0
    pins: List[PinNode] = Field(default_factory=list)


class WireEdge(BaseModel):
    """One conductor (wire, cable core, or shield) and the pins it lands on."""

    id: str
    cable: str  # parent cable/bundle designator
    key: str  # conductor key within the cable (e.g. "w1", "shield")
    is_shield: bool = False
    color: Optional[str] = None
    gauge: Optional[GaugeValue] = None
    length: Optional[str] = None
    pins: List[str] = Field(default_factory=list)  # attached pin ids
    net: Optional[str] = None


class Net(BaseModel):
    """An electrically-connected group of pins and the wires joining them."""

    id: str
    name: Optional[str] = None
    signals: List[str] = Field(default_factory=list)
    pins: List[str] = Field(default_factory=list)
    wires: List[str] = Field(default_factory=list)


class DesignGraph(BaseModel):
    """Graph-native snapshot of a harness: entities, parts, connectivity, nets."""

    schema_version: str = SCHEMA_VERSION
    name: str = ""
    devices: List[DeviceNode] = Field(default_factory=list)
    contacts: Dict[str, ContactPart] = Field(default_factory=dict)
    connectors: List[ConnectorNode] = Field(default_factory=list)
    wires: List[WireEdge] = Field(default_factory=list)
    nets: List[Net] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid")

    def connector(self, designator: str) -> Optional[ConnectorNode]:
        for node in self.connectors:
            if node.designator == designator:
                return node
        return None

    def pin(self, pin_id_value: str) -> Optional[PinNode]:
        for node in self.connectors:
            for pin in node.pins:
                if pin.id == pin_id_value:
                    return pin
        return None

    def iter_pins(self) -> Iterator[PinNode]:
        for node in self.connectors:
            for pin in node.pins:
                yield pin
