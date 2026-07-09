from pathlib import Path

from filare.flows.design_graph import _text, load_design_graph_from_files
from filare.models.hypertext import MultilineHypertext

FIXTURE = Path(__file__).parent.parent / "fixtures" / "graph" / "motor_demo.yml"


def _graph():
    return load_design_graph_from_files([FIXTURE])


def test_devices_and_ownership():
    graph = _graph()
    assert sorted(device.name for device in graph.devices) == ["CONTROLLER", "MOTOR"]
    connector = graph.connector("X1")
    assert connector is not None and connector.device == "MOTOR"
    x2 = graph.connector("X2")
    assert x2 is not None and x2.device == "CONTROLLER"


def test_contacts_library_parsed():
    graph = _graph()
    part = graph.contacts["CR-S"]
    assert part.pn == "1822-PWS"
    assert part.gauge_min is not None and part.gauge_min.value == 0.25


def test_pin_signals_and_contacts_list_and_dict_forms():
    graph = _graph()
    x1_pin1 = graph.pin("pin:X1.1")
    assert x1_pin1 is not None
    assert x1_pin1.signal == "PHASE_U"
    assert x1_pin1.contact == "CR-S"  # scalar applies to all pins
    x2_pin3 = graph.pin("pin:X2.3")
    assert x2_pin3 is not None
    assert x2_pin3.signal == "TEMP_SIG"  # dict keyed by pin id
    assert x2_pin3.contact == "CR-S"
    x2_pin4 = graph.pin("pin:X2.4")
    assert x2_pin4 is not None
    assert x2_pin4.signal is None
    assert x2_pin4.contact is None


def test_wires_with_endpoints_and_gauge():
    graph = _graph()
    assert len(graph.wires) == 3
    wire = [w for w in graph.wires if w.id == "wire:W1.w1"][0]
    assert wire.pins == ["pin:X1.1", "pin:X2.1"]
    assert wire.gauge is not None and wire.gauge.unit == "mm2"
    assert wire.gauge.value == 0.34
    assert wire.color == "RD"


def test_nets_derived_and_named():
    graph = _graph()
    assert len(graph.nets) == 3
    names = sorted(net.name for net in graph.nets)
    assert names == ["PHASE_U", "PHASE_V", "TEMP_SIG"]
    x1_pin1 = graph.pin("pin:X1.1")
    x2_pin1 = graph.pin("pin:X2.1")
    assert x1_pin1 is not None and x2_pin1 is not None
    assert x1_pin1.net == x2_pin1.net
    nc_pin = graph.pin("pin:X2.4")
    assert nc_pin is not None and nc_pin.net is None


def test_graph_name_defaults_to_file_stem():
    graph = _graph()
    assert graph.name == "motor_demo"


def test_text_normalizes_empty_hypertext_raw_to_none():
    # An empty MultilineHypertext.raw ("") must normalize to None like the
    # str(value) fallback below it does, so bare connectors get type=None
    # rather than type="".
    assert _text(MultilineHypertext(raw="")) is None
    assert _text(MultilineHypertext(raw="motor")) == "motor"
    assert _text(None) is None
