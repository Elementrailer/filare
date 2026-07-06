"""Part-library models for the design graph (Phase 1: contacts/crimps)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict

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
        gauge_min = GaugeValue.from_any(data.pop("gauge_min", None))
        gauge_max = GaugeValue.from_any(data.pop("gauge_max", None))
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
