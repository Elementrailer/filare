from filare.models.graph import ConnectorNode, DesignGraph, PinNode, WireEdge
from filare.models.graph.nets import derive_nets


def _pin(connector, pin, index, signal=None, label=None):
    return PinNode(
        id=f"pin:{connector}.{pin}",
        connector=connector,
        pin=str(pin),
        index=index,
        signal=signal,
        label=label,
    )


def _graph():
    x1 = ConnectorNode(
        id="connector:X1",
        designator="X1",
        pincount=3,
        pins=[
            _pin("X1", 1, 0, signal="GND"),
            _pin("X1", 2, 1, signal="P5V"),
            _pin("X1", 3, 2),  # isolated
        ],
    )
    x2 = ConnectorNode(
        id="connector:X2",
        designator="X2",
        pincount=3,
        pins=[
            _pin("X2", 1, 0, signal="GND"),
            _pin("X2", 2, 1),
            _pin("X2", 3, 2),
        ],
    )
    wires = [
        WireEdge(id="wire:W1.w1", cable="W1", key="w1", pins=["pin:X1.1", "pin:X2.1"]),
        WireEdge(id="wire:W1.w2", cable="W1", key="w2", pins=["pin:X1.2", "pin:X2.2"]),
    ]
    return DesignGraph(name="t", connectors=[x1, x2], wires=wires)


def test_derive_nets_groups_and_names():
    graph = _graph()
    nets = derive_nets(graph)
    assert len(nets) == 2
    by_name = {net.name: net for net in nets}
    assert sorted(by_name["GND"].pins) == ["pin:X1.1", "pin:X2.1"]
    assert by_name["GND"].signals == ["GND"]
    assert by_name["GND"].wires == ["wire:W1.w1"]
    assert by_name["P5V"].signals == ["P5V"]


def test_derive_nets_stamps_pins_and_wires():
    graph = _graph()
    derive_nets(graph)
    gnd_pin = graph.pin("pin:X1.1")
    assert gnd_pin is not None and gnd_pin.net is not None
    other = graph.pin("pin:X2.1")
    assert other is not None and other.net == gnd_pin.net
    isolated = graph.pin("pin:X1.3")
    assert isolated is not None and isolated.net is None
    assert graph.wires[0].net == gnd_pin.net


def test_extra_links_merge_nets():
    graph = _graph()
    # a loop jumpering X2.2 to X2.3 pulls X2.3 into the P5V net
    nets = derive_nets(graph, extra_links=[("pin:X2.2", "pin:X2.3")])
    p5v = [net for net in nets if net.name == "P5V"][0]
    assert "pin:X2.3" in p5v.pins


def test_conflicting_signals_kept_sorted():
    graph = _graph()
    pin = graph.pin("pin:X2.1")
    assert pin is not None
    pin.signal = "GROUND"
    nets = derive_nets(graph)
    conflicted = [net for net in nets if "GND" in net.signals][0]
    assert conflicted.signals == ["GND", "GROUND"]
    assert conflicted.name == "GND"


def test_determinism():
    first = derive_nets(_graph())
    second = derive_nets(_graph())
    assert [net.model_dump() for net in first] == [net.model_dump() for net in second]
