from filare.models.graph import (
    ConnectorNode,
    ContactPart,
    DesignGraph,
    DeviceNode,
    GaugeValue,
    PinNode,
    WireEdge,
)
from filare.models.graph.nets import derive_nets
from filare.checks import Severity, run_checks


def _pin(connector, pin, index, signal=None, contact=None):
    return PinNode(
        id=f"pin:{connector}.{pin}",
        connector=connector,
        pin=str(pin),
        index=index,
        signal=signal,
        contact=contact,
    )


def _graph(wire_gauge=0.34, contact="CR", contacts=None, devices=None):
    graph = DesignGraph(
        name="t",
        devices=devices or [],
        contacts=(
            contacts
            if contacts is not None
            else {
                "CR": ContactPart(
                    id="CR",
                    gauge_min=GaugeValue(value=0.25, unit="mm2"),
                    gauge_max=GaugeValue(value=0.5, unit="mm2"),
                )
            }
        ),
        connectors=[
            ConnectorNode(
                id="connector:X1",
                designator="X1",
                pincount=2,
                pins=[
                    _pin("X1", 1, 0, signal="GND", contact=contact),
                    _pin("X1", 2, 1),
                ],
            ),
            ConnectorNode(
                id="connector:X2",
                designator="X2",
                pincount=1,
                pins=[_pin("X2", 1, 0, signal="GND")],
            ),
        ],
        wires=[
            WireEdge(
                id="wire:W1.w1",
                cable="W1",
                key="w1",
                gauge=GaugeValue(value=wire_gauge, unit="mm2"),
                pins=["pin:X1.1", "pin:X2.1"],
            )
        ],
    )
    derive_nets(graph)
    return graph


def _messages(report, check):
    return [f.message for f in report.findings if f.check == check]


def test_contact_gauge_pass_and_fail():
    ok_report = run_checks(_graph(wire_gauge=0.34), include=["contact-gauge"])
    assert ok_report.ok
    assert _messages(ok_report, "contact-gauge") == []

    bad_report = run_checks(_graph(wire_gauge=0.75), include=["contact-gauge"])
    assert not bad_report.ok
    assert "wire:W1.w1" in _messages(bad_report, "contact-gauge")[0]


def test_contact_gauge_unknown_part():
    report = run_checks(_graph(contacts={}), include=["contact-gauge"])
    assert not report.ok
    assert "unknown contact part" in _messages(report, "contact-gauge")[0]


def test_unconnected_pin_warning():
    report = run_checks(_graph(), include=["unconnected-pin"])
    assert report.count(Severity.WARNING) == 1
    assert "pin:X1.2" in _messages(report, "unconnected-pin")[0]


def test_multi_wire_pin_info():
    graph = _graph()
    graph.wires.append(
        WireEdge(
            id="wire:W1.w2",
            cable="W1",
            key="w2",
            pins=["pin:X1.1", "pin:X2.1"],
        )
    )
    derive_nets(graph)
    report = run_checks(graph, include=["multi-wire-pin"])
    assert report.count(Severity.INFO) == 2  # both daisy-chained pins flagged


def test_signal_conflict_warning():
    graph = _graph()
    pin = graph.pin("pin:X2.1")
    assert pin is not None
    pin.signal = "GROUND"
    derive_nets(graph)
    report = run_checks(graph, include=["signal-conflict"])
    assert report.count(Severity.WARNING) == 1


def test_signal_split_warning():
    graph = _graph()
    # X1.2 is unconnected; give it the same signal on a separate (non-)net —
    # instead build a second wired net with a duplicate signal name
    graph.connectors[0].pins[1].signal = "GND"
    graph.wires.append(
        WireEdge(id="wire:W2.w1", cable="W2", key="w1", pins=["pin:X1.2"])
    )
    derive_nets(graph)
    report = run_checks(graph, include=["signal-split"])
    assert report.count(Severity.WARNING) == 1
    assert "GND" in report.findings[0].message


def test_device_reference_errors():
    devices = [
        DeviceNode(id="device:M", name="M", connectors=["X1", "NOPE"]),
        DeviceNode(id="device:N", name="N", connectors=["X1"]),
    ]
    report = run_checks(_graph(devices=devices), include=["device-reference"])
    messages = _messages(report, "device-reference")
    assert any("NOPE" in message for message in messages)
    assert any("assigned to both" in message for message in messages)


def test_report_ordering_errors_first():
    report = run_checks(_graph(wire_gauge=0.75))
    severities = [finding.severity for finding in report.findings]
    assert severities == sorted(
        severities, key=lambda s: {"error": 0, "warning": 1, "info": 2}[s.value]
    )
