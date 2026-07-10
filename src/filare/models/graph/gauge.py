"""Gauge normalization and comparison for the design graph."""

from __future__ import annotations

import math
from typing import Any, Literal, Optional

from pydantic import BaseModel

from filare.models.numbers import NumberAndUnit

_MM2_ALIASES = {"mm2", "mm²", "mm^2"}
_AWG_ALIASES = {"awg"}


class GaugeValue(BaseModel):
    """A wire gauge normalized to either mm2 or AWG, comparable via mm2."""

    value: float
    unit: Literal["mm2", "AWG"]

    @classmethod
    def from_any(cls, inp: Any, default_unit: str = "mm2") -> Optional["GaugeValue"]:
        """Build from NumberAndUnit, number, or 'value unit' string.

        Returns None when the input is missing or the unit is not a gauge unit.
        """
        if inp is None:
            return None
        if isinstance(inp, GaugeValue):
            return inp
        if isinstance(inp, NumberAndUnit):
            nau = inp
        else:
            nau = NumberAndUnit.to_number_and_unit(inp, default_unit=default_unit)
        if nau is None:
            return None
        unit = (nau.unit or default_unit).strip().lower()
        if unit in _MM2_ALIASES:
            return cls(value=nau.number, unit="mm2")
        if unit in _AWG_ALIASES:
            return cls(value=nau.number, unit="AWG")
        return None

    def to_mm2(self) -> float:
        """Return the cross-sectional area in mm2 (exact AWG formula)."""
        if self.unit == "mm2":
            return self.value
        diameter_mm = 0.127 * 92 ** ((36.0 - self.value) / 39.0)
        return math.pi / 4.0 * diameter_mm**2

    def __str__(self) -> str:
        return f"{self.value:g} {self.unit}"
