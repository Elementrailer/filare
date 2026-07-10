"""Graph-native design document model (Phase 1)."""

from .document import (
    SCHEMA_VERSION,
    ConnectorNode,
    DesignGraph,
    DeviceNode,
    Net,
    PinNode,
    WireEdge,
)
from .gauge import GaugeValue
from .ids import connector_id, device_id, net_id, pin_id, wire_id
from .nets import derive_nets
from .parts import ContactPart

__all__ = [
    "SCHEMA_VERSION",
    "ConnectorNode",
    "ContactPart",
    "DesignGraph",
    "DeviceNode",
    "GaugeValue",
    "Net",
    "PinNode",
    "WireEdge",
    "connector_id",
    "derive_nets",
    "device_id",
    "net_id",
    "pin_id",
    "wire_id",
]
