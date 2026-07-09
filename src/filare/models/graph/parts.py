"""Part-library models for the design graph (Phase 1: contacts/crimps)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict

from filare.errors import FilareModelException

from .gauge import GaugeValue

_EPSILON = 1e-9


class ContactPart(BaseModel):
    """A crimp/contact part with an accepted wire-gauge range.

    gauge_min is the smallest accepted conductor cross-section and gauge_max
    the largest; both are normalized to mm2 for comparison, so AWG and mm2
    limits can be mixed freely.
    """

    id: str
    type: Optional[str] = None
    gender: Optional[str] = None
    pn: Optional[str] = None
    manufacturer: Optional[str] = None
    mpn: Optional[str] = None
    supplier: Optional[str] = None
    spn: Optional[str] = None
    gauge_min: Optional[GaugeValue] = None
    gauge_max: Optional[GaugeValue] = None

    model_config = ConfigDict(extra="forbid")

    @classmethod
    def from_yaml_entry(cls, key: str, entry: Dict[str, Any]) -> "ContactPart":
        data = dict(entry or {})
        raw_gauge_min = data.pop("gauge_min", None)
        raw_gauge_max = data.pop("gauge_max", None)
        gauge_min = GaugeValue.from_any(raw_gauge_min)
        gauge_max = GaugeValue.from_any(raw_gauge_max)
        for field, raw, parsed in (
            ("gauge_min", raw_gauge_min, gauge_min),
            ("gauge_max", raw_gauge_max, gauge_max),
        ):
            if raw is not None and parsed is None:
                raise FilareModelException(
                    f"contact {key!r} {field} {raw!r} has an unrecognized "
                    "gauge unit; use mm2 or AWG"
                )
        return cls(id=key, gauge_min=gauge_min, gauge_max=gauge_max, **data)

    def accepts(self, gauge: Optional[GaugeValue]) -> Optional[bool]:
        """True/False when comparable; None when either side lacks gauge data."""
        if gauge is None or (self.gauge_min is None and self.gauge_max is None):
            return None
        mm2 = gauge.to_mm2()
        if self.gauge_min is not None and mm2 < self.gauge_min.to_mm2() - _EPSILON:
            return False
        if self.gauge_max is not None and mm2 > self.gauge_max.to_mm2() + _EPSILON:
            return False
        return True
