import pytest

from filare.errors import FilareModelException
from filare.models.graph import (
    ConnectorNode,
    ContactPart,
    DesignGraph,
    DeviceNode,
    GaugeValue,
    Net,
    PinNode,
    WireEdge,
)
from filare.models.graph.ids import connector_id, device_id, net_id, pin_id, wire_id


def test_id_builders():
    assert device_id("MOTOR") == "device:MOTOR"
    assert connector_id("X1") == "connector:X1"
    assert pin_id("X1", 1) == "pin:X1.1"
    assert wire_id("W1", "w2") == "wire:W1.w2"
    assert net_id(0) == "net:0"


def test_contact_part_from_yaml_entry_and_accepts():
    part = ContactPart.from_yaml_entry(
        "CR-S",
        {
            "type": "crimp",
            "gender": "socket",
            "pn": "1822-PWS",
            "gauge_min": "0.25 mm2",
            "gauge_max": "0.5 mm2",
        },
    )
    assert part.id == "CR-S"
    assert part.gauge_min is not None and part.gauge_min.unit == "mm2"
    assert part.accepts(GaugeValue(value=0.34, unit="mm2")) is True
    assert part.accepts(GaugeValue(value=0.75, unit="mm2")) is False
    assert part.accepts(GaugeValue(value=0.14, unit="mm2")) is False
    # 22 AWG ≈ 0.326 mm2, inside [0.25, 0.5]
    assert part.accepts(GaugeValue(value=22, unit="AWG")) is True
    assert part.accepts(None) is None


def test_contact_part_accepts_without_limits_is_none():
    part = ContactPart.from_yaml_entry("X", {})
    assert part.accepts(GaugeValue(value=0.34, unit="mm2")) is None


def test_contact_part_accepts_boundary_equal():
    part = ContactPart.from_yaml_entry(
        "B", {"gauge_min": "22 AWG", "gauge_max": "16 AWG"}
    )
    assert part.accepts(GaugeValue(value=22, unit="AWG")) is True
    assert part.accepts(GaugeValue(value=16, unit="AWG")) is True
    assert part.accepts(GaugeValue(value=24, unit="AWG")) is False


def test_contact_part_from_yaml_entry_rejects_unrecognized_gauge_unit():
    with pytest.raises(FilareModelException):
        ContactPart.from_yaml_entry("X", {"gauge_min": "0.25 furlong"})


def test_contact_part_from_yaml_entry_rejects_unrecognized_gauge_max_unit():
    with pytest.raises(FilareModelException):
        ContactPart.from_yaml_entry("X", {"gauge_max": "0.25 furlong"})


def test_contact_part_from_yaml_entry_accepts_valid_units():
    mm2_part = ContactPart.from_yaml_entry("X", {"gauge_min": "0.25 mm2"})
    assert mm2_part.gauge_min is not None and mm2_part.gauge_min.unit == "mm2"

    awg_part = ContactPart.from_yaml_entry("Y", {"gauge_max": "22 AWG"})
    assert awg_part.gauge_max is not None and awg_part.gauge_max.unit == "AWG"


def _small_graph() -> DesignGraph:
    pin1 = PinNode(id="pin:X1.1", connector="X1", pin="1", index=0, label="GND")
    pin2 = PinNode(id="pin:X2.1", connector="X2", pin="1", index=0)
    return DesignGraph(
        name="demo",
        devices=[DeviceNode(id="device:M", name="M", connectors=["X1"])],
        contacts={"CR": ContactPart(id="CR")},
        connectors=[
            ConnectorNode(
                id="connector:X1", designator="X1", device="M", pincount=1, pins=[pin1]
            ),
            ConnectorNode(id="connector:X2", designator="X2", pincount=1, pins=[pin2]),
        ],
        wires=[
            WireEdge(
                id="wire:W1.w1",
                cable="W1",
                key="w1",
                pins=["pin:X1.1", "pin:X2.1"],
            )
        ],
        nets=[Net(id="net:0", pins=["pin:X1.1", "pin:X2.1"], wires=["wire:W1.w1"])],
    )


def test_design_graph_helpers():
    graph = _small_graph()
    connector = graph.connector("X1")
    assert connector is not None and connector.device == "M"
    assert graph.connector("nope") is None
    pin = graph.pin("pin:X2.1")
    assert pin is not None and pin.connector == "X2"
    assert graph.pin("pin:zz.9") is None
    assert [p.id for p in graph.iter_pins()] == ["pin:X1.1", "pin:X2.1"]


def test_design_graph_json_round_trip():
    graph = _small_graph()
    restored = DesignGraph.model_validate_json(graph.model_dump_json())
    assert restored == graph
