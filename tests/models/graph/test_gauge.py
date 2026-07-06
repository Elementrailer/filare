import pytest

from filare.models.graph.gauge import GaugeValue
from filare.models.numbers import NumberAndUnit


def test_from_any_parses_plain_number_as_mm2():
    gauge = GaugeValue.from_any(0.34)
    assert gauge is not None
    assert gauge.unit == "mm2"
    assert gauge.value == 0.34


def test_from_any_parses_awg_string():
    gauge = GaugeValue.from_any("22 AWG")
    assert gauge is not None
    assert gauge.unit == "AWG"
    assert gauge.value == 22


def test_from_any_parses_number_and_unit():
    gauge = GaugeValue.from_any(NumberAndUnit(number=0.5, unit="mm2"))
    assert gauge is not None
    assert gauge.unit == "mm2"
    assert gauge.value == 0.5


def test_from_any_none_and_unknown_unit():
    assert GaugeValue.from_any(None) is None
    assert GaugeValue.from_any(NumberAndUnit(number=1, unit="furlong")) is None


def test_to_mm2_identity_for_mm2():
    assert GaugeValue(value=0.34, unit="mm2").to_mm2() == 0.34


def test_to_mm2_converts_awg():
    # 22 AWG is ~0.326 mm² per the standard formula
    mm2 = GaugeValue(value=22, unit="AWG").to_mm2()
    assert 0.30 < mm2 < 0.35
    # sanity: larger AWG number = smaller wire
    assert GaugeValue(value=28, unit="AWG").to_mm2() < mm2


def test_str_formats():
    assert str(GaugeValue(value=22, unit="AWG")) == "22 AWG"
    assert str(GaugeValue(value=0.34, unit="mm2")) == "0.34 mm2"
