# Design Graph Phase 1 (graph spine, parts, signals/nets, `filare check` + `filare trace`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a graph-native design model (devices → connectors → cavities → wires + crimps + signals) derived from existing harness YAML, plus two new CLI commands: `filare check` (design-rule validation) and `filare trace` (net/signal tracing), and a `filare graph export` JSON dump that becomes the contract for the future interactive viewer.

**Architecture:** A new read-only `DesignGraph` Pydantic model (`src/filare/models/graph/`) is built *from* the existing dataclass `Harness` plus new optional YAML sections (`devices:`, `contacts:`) and new optional per-connector fields (`signals:`, `contacts:`). Nets are derived by union-find over pins via wires and loops. A checks package (`src/filare/checks/`) runs rules over the graph. Nothing in the GraphViz/HTML render path changes; all new YAML surface is optional, so every existing input file keeps working and all golden outputs stay identical. One surgical refactor extracts a pure `build_harness_from_yaml_data()` from `build_harness_from_files()` so check/trace can build a harness without writing `.document.yaml`/hash-registry side effects.

**Tech Stack:** Python (Pydantic v2 models, dataclasses), Typer CLI, pytest + typer CliRunner, uv for all Python invocations.

## Global Constraints

- All Python commands run through uv: `uv run pytest ...` (AGENTS.md mandate).
- Backward compatibility is mandatory: YAML schema, CLI, GraphViz/HTML/BOM outputs must not change for existing inputs. All new YAML sections/fields are optional.
- Do not modify anything under `src/filare/render/` or `src/filare/templates/`.
- pytest config uses `--maxfail=1` and coverage (pyproject.toml:94); run targeted test paths per task, full suite at the end.
- Use `from __future__ import annotations` and `typing.Optional/Union/List/Dict` (no `X | Y` syntax) to match the codebase.
- New exception types, if any, derive from `FilareBaseException` (src/filare/errors.py). Phase 1 needs none — checks report findings instead of raising.
- Commit message style follows repo history: `feat(graph): ...`, `feat(cli): ...`, `refactor(flows): ...`, `docs(graph): ...`.
- Work on branch `feat/design-graph-phase1` created from the current worktree HEAD (which is at the `beta` tip, commit 31748a8).
- Gauge semantics: `gauge_min` = smallest accepted conductor cross-section, `gauge_max` = largest, regardless of unit. (`gauge_min: 28 AWG` is a *smaller* wire than `gauge_max: 22 AWG`; both orders of magnitude are normalized to mm² before comparing.)

## New YAML surface (locked for Phase 1)

```yaml
devices:                       # optional, top-level
  MOTOR:
    label: Drive Motor         # optional
    connectors: [X1]           # connector designators owned by this device

contacts:                      # optional, top-level: contact/crimp part library
  CR-S:
    type: crimp                # optional free text
    gender: socket             # optional free text
    pn: 1822-PWS               # optional
    manufacturer: Power Link Ltd.   # optional (also mpn/supplier/spn)
    gauge_min: 0.25 mm2        # optional; "22 AWG" also accepted
    gauge_max: 0.5 mm2

connectors:
  X1:
    pinlabels: [GND, 5V, SIG]
    signals: [GND, P5V, THROTTLE]   # optional; list aligned with pins, OR dict {pin_id: signal}
    contacts: CR-S                  # optional; single key for all pins, OR list aligned, OR dict {pin_id: key}
```

Old filare versions ignore unknown top-level sections (`_collect_templates` in `src/filare/flows/build_harness.py:208` only reads `connectors`/`cables`/`connections`), and the new per-connector fields are added as optional model fields, so this surface is fully backward- and forward-safe.

---

### Task 0: Branch

**Files:** none

- [ ] **Step 1: Create the feature branch**

```bash
git checkout -b feat/design-graph-phase1
```

Expected: `Switched to a new branch 'feat/design-graph-phase1'` (branching from current HEAD 31748a8, the beta tip).

---

### Task 1: Gauge normalization (`GaugeValue`)

**Files:**
- Create: `src/filare/models/graph/__init__.py`
- Create: `src/filare/models/graph/gauge.py`
- Test: `tests/models/graph/__init__.py` (empty), `tests/models/graph/test_gauge.py`

**Interfaces:**
- Consumes: `filare.models.numbers.NumberAndUnit` (existing; `NumberAndUnit.to_number_and_unit(inp, default_unit=...)` parses `0.34`, `"22 AWG"`, `"0.5 mm2"`).
- Produces: `GaugeValue(value: float, unit: str)` with `GaugeValue.from_any(inp, default_unit="mm2") -> Optional[GaugeValue]`, `.to_mm2() -> float`, `str(GaugeValue)` like `"22 AWG"` / `"0.34 mm2"`. Used by Tasks 2, 6, 7.

- [ ] **Step 1: Write the failing tests**

Create `tests/models/graph/__init__.py` (empty file) and `tests/models/graph/test_gauge.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/models/graph/test_gauge.py -v --no-cov`
Expected: FAIL with `ModuleNotFoundError: No module named 'filare.models.graph'`

- [ ] **Step 3: Write the implementation**

Create `src/filare/models/graph/gauge.py`:

```python
"""Gauge normalization and comparison for the design graph."""

from __future__ import annotations

import math
from typing import Any, Optional

from pydantic import BaseModel

from filare.models.numbers import NumberAndUnit

_MM2_ALIASES = {"mm2", "mm²", "mm^2"}
_AWG_ALIASES = {"awg"}


class GaugeValue(BaseModel):
    """A wire gauge normalized to either mm2 or AWG, comparable via mm2."""

    value: float
    unit: str  # "mm2" or "AWG"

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
```

Create `src/filare/models/graph/__init__.py`:

```python
"""Graph-native design document model (Phase 1)."""

from .gauge import GaugeValue

__all__ = ["GaugeValue"]
```

Create empty `tests/models/graph/__init__.py`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/models/graph/test_gauge.py -v --no-cov`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add src/filare/models/graph tests/models/graph
git commit -m "feat(graph): add GaugeValue normalization (mm2/AWG)"
```

---

### Task 2: Graph document model (ids, parts, nodes, container)

**Files:**
- Create: `src/filare/models/graph/ids.py`
- Create: `src/filare/models/graph/parts.py`
- Create: `src/filare/models/graph/document.py`
- Modify: `src/filare/models/graph/__init__.py`
- Test: `tests/models/graph/test_document.py`

**Interfaces:**
- Consumes: `GaugeValue` from Task 1.
- Produces (used by Tasks 5–10):
  - `ids.py`: `device_id(name)->str` (`"device:MOTOR"`), `connector_id(designator)` (`"connector:X1"`), `pin_id(designator, pin)` (`"pin:X1.1"`), `wire_id(cable, key)` (`"wire:W1.w1"`), `net_id(index)` (`"net:0"`).
  - `parts.py`: `ContactPart(id, type, gender, pn, manufacturer, mpn, supplier, spn, gauge_min, gauge_max)` with `ContactPart.from_yaml_entry(key, entry_dict)` and `accepts(gauge: Optional[GaugeValue]) -> Optional[bool]` (None = not comparable).
  - `document.py`: `DeviceNode(id, name, label, connectors)`, `PinNode(id, connector, pin, index, label, signal, contact, net)`, `ConnectorNode(id, designator, device, type, subtype, pn, manufacturer, pincount, pins)`, `WireEdge(id, cable, key, is_shield, color, gauge, length, pins, net)`, `Net(id, name, signals, pins, wires)`, `DesignGraph(schema_version, name, devices, contacts, connectors, wires, nets)` with helpers `.connector(designator)`, `.pin(pin_id)`, `.iter_pins()`.

- [ ] **Step 1: Write the failing tests**

Create `tests/models/graph/test_document.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/models/graph/test_document.py -v --no-cov`
Expected: FAIL with `ImportError` (cannot import `ConnectorNode` etc. from `filare.models.graph`)

- [ ] **Step 3: Write the implementation**

Create `src/filare/models/graph/ids.py`:

```python
"""Deterministic identifiers for design-graph entities."""

from __future__ import annotations

from typing import Any


def device_id(name: Any) -> str:
    return f"device:{name}"


def connector_id(designator: Any) -> str:
    return f"connector:{designator}"


def pin_id(designator: Any, pin: Any) -> str:
    return f"pin:{designator}.{pin}"


def wire_id(cable_designator: Any, wire_key: Any) -> str:
    return f"wire:{cable_designator}.{wire_key}"


def net_id(index: int) -> str:
    return f"net:{index}"
```

Create `src/filare/models/graph/parts.py`:

```python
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
```

Create `src/filare/models/graph/document.py`:

```python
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
```

Replace `src/filare/models/graph/__init__.py` with:

```python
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
    "device_id",
    "net_id",
    "pin_id",
    "wire_id",
]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/models/graph -v --no-cov`
Expected: all passed (Task 1 + Task 2 tests)

- [ ] **Step 5: Commit**

```bash
git add src/filare/models/graph tests/models/graph
git commit -m "feat(graph): add design-graph document model, ids, and contact parts"
```

---

### Task 3: Extract pure `build_harness_from_yaml_data()` (no filesystem side effects)

**Files:**
- Modify: `src/filare/flows/build_harness.py` (extract lines 389–513 of the current file — the block in `build_harness_from_files` from `harness = Harness(...)` through `harness.populate_bom()` — into a new function)
- Test: `tests/flows/test_build_harness_from_yaml_data.py`

**Interfaces:**
- Consumes: existing private helpers `_resolve_diagram_svg`, `_collect_templates`, `_normalize_connection_set`, `get_page_options`, `get_page_notes` (all already in `build_harness.py`).
- Produces: `build_harness_from_yaml_data(yaml_data: Dict[str, Any], metadata: Metadata, output_name: str, image_paths: Optional[Sequence[Path]] = None, shared_bom: Optional[Dict] = None, connector_view: str = "detailed") -> Harness` — used by Task 6's loader. `build_harness_from_files` behavior must be unchanged.

- [ ] **Step 1: Write the failing test**

Create `tests/flows/test_build_harness_from_yaml_data.py`:

```python
from filare.flows.build_harness import _build_metadata, build_harness_from_yaml_data


def _yaml_data():
    return {
        "connectors": {"J1": {"pincount": 2}, "J2": {"pincount": 2}},
        "cables": {"W1": {"wirecount": 2}},
        "connections": [[{"J1": [1, 2]}, {"W1": [1, 2]}, {"J2": [1, 2]}]],
    }


def test_builds_harness_without_touching_filesystem(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    yaml_data = _yaml_data()
    metadata = _build_metadata(tmp_path / "h.yml", yaml_data, {}, "h")

    harness = build_harness_from_yaml_data(yaml_data, metadata, "h")

    assert set(harness.connectors) == {"J1", "J2"}
    assert set(harness.cables) == {"W1"}
    assert len(harness.cables["W1"]._connections) == 2
    assert harness.bom  # populate_bom() ran
    # pure build: no .document.yaml / document_hashes.yaml side effects
    assert list(tmp_path.iterdir()) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/flows/test_build_harness_from_yaml_data.py -v --no-cov`
Expected: FAIL with `ImportError: cannot import name 'build_harness_from_yaml_data'`

- [ ] **Step 3: Extract the function**

In `src/filare/flows/build_harness.py`, insert this new function directly after `_collect_templates` (after current line 238). Its body is the code currently at lines 389–513 inside `build_harness_from_files`, moved verbatim except: `image_paths` becomes the parameter, `get_page_options(yaml_data, output_name)` uses the `output_name` parameter, and it ends by returning the harness:

```python
def build_harness_from_yaml_data(
    yaml_data: Dict[str, Any],
    metadata: Metadata,
    output_name: str,
    image_paths: Optional[Sequence[Path]] = None,
    shared_bom: Optional[Dict] = None,
    connector_view: str = "detailed",
) -> Harness:
    """Build a Harness purely from parsed YAML data. No filesystem side effects."""
    image_path_set = set(image_paths or [])
    harness = Harness(
        metadata=metadata,
        options=get_page_options(yaml_data, output_name),
        notes=get_page_notes(yaml_data, output_name),
        shared_bom=shared_bom if shared_bom is not None else {},
    )
    _resolve_diagram_svg(harness.options, list(image_path_set))
    designators_and_templates: Dict[str, str] = {}
    autogenerated_designators: Dict[str, int] = {}

    template_connectors, template_cables, connection_sets = _collect_templates(
        yaml_data, image_path_set
    )

    alternating_types = ["connector", "cable"]
    expected_type: Optional[str] = None

    def check_type(designator, template, actual_type):
        nonlocal expected_type
        if expected_type is None:
            expected_type = actual_type
            return
        if actual_type != expected_type:
            raise ComponentTypeMismatch(
                expected_type, designator, template, actual_type
            )

    def alternate_type():
        nonlocal expected_type
        if expected_type is None:
            expected_type = alternating_types[0]
            return
        expected_type = alternating_types[1 - alternating_types.index(expected_type)]

    template_separator_char = harness.options.template_separator

    for connection_set in connection_sets:
        connection_set, connectioncount = _normalize_connection_set(
            connection_set,
            template_separator_char,
            designators_and_templates,
            autogenerated_designators,
        )

        expected_type = None

        for entry in connection_set:
            for item in entry:
                designator = list(item.keys())[0]
                template = designators_and_templates[designator]

                if designator in harness.connectors:
                    check_type(designator, template, "connector")
                elif template in template_connectors.keys():
                    check_type(designator, template, "connector")
                    harness.add_connector(
                        designator=designator, **template_connectors[template]
                    )

                elif designator in harness.cables:
                    check_type(designator, template, "cable")
                elif template in template_cables.keys():
                    check_type(designator, template, "cable")
                    harness.add_cable(
                        designator=designator, **template_cables[template]
                    )
                else:
                    known_connectors = ", ".join(sorted(template_connectors))
                    known_cables = ", ".join(sorted(template_cables))
                    raise UnknownTemplateDesignator(
                        template,
                        known_connectors=known_connectors,
                        known_cables=known_cables,
                    )

            alternate_type()

        connection_set = list(map(list, zip(*connection_set)))

        for index_entry, entry in enumerate(connection_set):
            for index_item, item in enumerate(entry):
                designator = list(item.keys())[0]

                if designator in harness.cables:
                    if index_item == 0:
                        from_name, from_pin = (None, None)
                    else:
                        from_name, from_pin = get_single_key_and_value(
                            entry[index_item - 1]
                        )
                    via_name, via_pin = (designator, item[designator])
                    if index_item == len(entry) - 1:
                        to_name, to_pin = (None, None)
                    else:
                        to_name, to_pin = get_single_key_and_value(
                            entry[index_item + 1]
                        )
                    harness.connect(
                        str(from_name or ""),
                        str(from_pin or ""),
                        str(via_name or ""),
                        str(via_pin or ""),
                        str(to_name or ""),
                        str(to_pin or ""),
                    )

    if "additional_bom_items" in yaml_data:
        for line in yaml_data["additional_bom_items"]:
            try:
                harness.add_additional_bom_item(line)
            except TypeError:
                logging.error(f"Failed to add line {line} as an additional bom item")
                raise

    if connector_view == "overview":
        harness.orient_connectors_overview()

    if connector_view == "overview":
        for connector in harness.connectors.values():
            if getattr(connector, "style", None) != "simple":
                setattr(connector, "style", "overview")
        for cable in harness.cables.values():
            setattr(cable, "style", "overview")

    harness.populate_bom()
    return harness
```

Then, inside `build_harness_from_files`, replace everything from `harness = Harness(` (current line 389) through `harness.populate_bom()` (current line 513) with:

```python
    harness = build_harness_from_yaml_data(
        yaml_data,
        metadata,
        output_name,
        image_paths=sorted(image_paths),
        shared_bom=shared_bom,
        connector_view=connector_view,
    )
```

Note: `image_paths` in `build_harness_from_files` is the existing `{f.parent for f in inp if f.parent.is_dir()}` set (current line 368) — keep that line where it is.

- [ ] **Step 4: Run the new test and the regression suites**

Run: `uv run pytest tests/flows tests/cli/test_cli_commands.py -v --no-cov`
Expected: all pass (new test + all existing flow/CLI tests unchanged)

- [ ] **Step 5: Commit**

```bash
git add src/filare/flows/build_harness.py tests/flows/test_build_harness_from_yaml_data.py
git commit -m "refactor(flows): extract pure build_harness_from_yaml_data"
```

---

### Task 4: `signals`/`contacts` fields on ConnectorModel and Connector dataclass

**Files:**
- Modify: `src/filare/models/connector.py` (`ConnectorModel`, ~line 216–222 field block and `to_connector()` ~line 291)
- Modify: `src/filare/models/dataclasses.py` (`Connector` dataclass, after `hide_disconnected_pins` at line 288)
- Test: `tests/models/test_connector_signals_contacts.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: `ConnectorModel.signals: Optional[Union[List[Any], Dict[Any, Any]]]`, `ConnectorModel.contacts: Optional[Union[str, List[Any], Dict[Any, Any]]]`, threaded into the `Connector` dataclass as same-named raw fields (`connector.signals`, `connector.contacts`) — read by the Task 6 builder. YAML connectors defined with these keys must build through BOTH paths: the template-dict path (`harness.add_connector(designator=..., **attribs)` → `Connector(**kwargs)`) and the model path (`ConnectorModel(...).to_connector()`).

- [ ] **Step 1: Write the failing tests**

Create `tests/models/test_connector_signals_contacts.py`:

```python
from filare.flows.build_harness import _build_metadata, build_harness_from_yaml_data
from filare.models.connector import ConnectorModel


def test_connector_model_carries_signals_and_contacts():
    model = ConnectorModel(
        designator="X1",
        pinlabels=["GND", "5V"],
        signals=["GND", "P5V"],
        contacts="CR-S",
    )
    connector = model.to_connector()
    assert connector.signals == ["GND", "P5V"]
    assert connector.contacts == "CR-S"


def test_connector_model_defaults_are_none():
    connector = ConnectorModel(designator="X1", pincount=2).to_connector()
    assert connector.signals is None
    assert connector.contacts is None


def test_yaml_template_path_accepts_signals_and_contacts(tmp_path):
    yaml_data = {
        "connectors": {
            "X1": {
                "pinlabels": ["GND", "5V"],
                "signals": {"1": "GND", "2": "P5V"},
                "contacts": {"1": "CR-A", "2": "CR-B"},
            },
            "X2": {"pincount": 2},
        },
        "cables": {"W1": {"wirecount": 2}},
        "connections": [[{"X1": [1, 2]}, {"W1": [1, 2]}, {"X2": [1, 2]}]],
    }
    metadata = _build_metadata(tmp_path / "h.yml", yaml_data, {}, "h")
    harness = build_harness_from_yaml_data(yaml_data, metadata, "h")
    assert harness.connectors["X1"].signals == {"1": "GND", "2": "P5V"}
    assert harness.connectors["X1"].contacts == {"1": "CR-A", "2": "CR-B"}
    assert harness.connectors["X2"].signals is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/models/test_connector_signals_contacts.py -v --no-cov`
Expected: FAIL — `to_connector()` result has no attribute `signals` on the first test, and the YAML path raises `TypeError: __init__() got an unexpected keyword argument 'signals'` on the third.

- [ ] **Step 3: Add the fields**

In `src/filare/models/dataclasses.py`, inside `class Connector` directly after `hide_disconnected_pins: bool = False` (line 288), add:

```python
    # per-pin semantic annotations (design graph, Phase 1); raw YAML shapes,
    # normalized in flows/design_graph.py
    signals: Optional[Union[list, dict]] = None
    contacts: Optional[Union[str, list, dict]] = None
```

In `src/filare/models/connector.py`, inside `class ConnectorModel` after `hide_disconnected_pins: bool = False` (line 222), add:

```python
    signals: Optional[Union[List[Any], Dict[Any, Any]]] = None
    contacts: Optional[Union[str, List[Any], Dict[Any, Any]]] = None
```

And in `ConnectorModel.to_connector()`, in the `return ConnectorDC(...)` call (line 291), add two arguments after `hide_disconnected_pins=self.hide_disconnected_pins,`:

```python
            signals=self.signals,
            contacts=self.contacts,
```

- [ ] **Step 4: Run tests to verify they pass, plus model regression**

Run: `uv run pytest tests/models/test_connector_signals_contacts.py tests/models/test_connector.py tests/models/test_component_model.py -v --no-cov`
(If `tests/models/test_connector.py` doesn't exist under that exact name, run `uv run pytest tests/models -k connector --no-cov` instead.)
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add src/filare/models/connector.py src/filare/models/dataclasses.py tests/models/test_connector_signals_contacts.py
git commit -m "feat(models): optional per-pin signals/contacts on connectors"
```

---

### Task 5: Net derivation (`nets.py`)

**Files:**
- Create: `src/filare/models/graph/nets.py`
- Modify: `src/filare/models/graph/__init__.py` (export `derive_nets`)
- Test: `tests/models/graph/test_nets.py`

**Interfaces:**
- Consumes: `DesignGraph`, `Net`, `net_id` from Task 2.
- Produces: `derive_nets(graph: DesignGraph, extra_links: Sequence[Tuple[str, str]] = ()) -> List[Net]` — unions pins across each `WireEdge.pins` and each `extra_links` pair (used for connector loops; later, mates), builds `Net` objects with deterministic ids/ordering, stamps `pin.net` and `wire.net`, sets `graph.nets`, and returns the nets. Pins with no wires and no links get `pin.net = None` and are not part of any net. Net `name` = the single signal name if exactly one distinct signal exists among member pins, else the alphabetically first signal, else None.

- [ ] **Step 1: Write the failing tests**

Create `tests/models/graph/test_nets.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/models/graph/test_nets.py -v --no-cov`
Expected: FAIL with `ModuleNotFoundError: No module named 'filare.models.graph.nets'`

- [ ] **Step 3: Write the implementation**

Create `src/filare/models/graph/nets.py`:

```python
"""Net derivation: connected components over pins via wires and loops."""

from __future__ import annotations

from typing import Dict, List, Sequence, Set, Tuple

from .document import DesignGraph, Net
from .ids import net_id


class _UnionFind:
    def __init__(self) -> None:
        self._parent: Dict[str, str] = {}

    def add(self, item: str) -> None:
        self._parent.setdefault(item, item)

    def find(self, item: str) -> str:
        self.add(item)
        root = item
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[item] != root:
            self._parent[item], item = root, self._parent[item]
        return root

    def union(self, first: str, second: str) -> None:
        self._parent[self.find(first)] = self.find(second)


def derive_nets(
    graph: DesignGraph, extra_links: Sequence[Tuple[str, str]] = ()
) -> List[Net]:
    """Group pins into nets; stamp net ids onto pins and wires.

    A net exists only where at least one wire or link touches its pins;
    fully isolated pins keep net=None.
    """
    union_find = _UnionFind()
    linked: Set[str] = set()

    for pin in graph.iter_pins():
        union_find.add(pin.id)
    for wire in graph.wires:
        linked.update(wire.pins)
        for first, second in zip(wire.pins, wire.pins[1:]):
            union_find.union(first, second)
    for first, second in extra_links:
        linked.update((first, second))
        union_find.union(first, second)

    groups: Dict[str, List[str]] = {}
    for pin in graph.iter_pins():
        groups.setdefault(union_find.find(pin.id), []).append(pin.id)

    pin_by_id = {pin.id: pin for pin in graph.iter_pins()}
    member_lists = sorted(
        sorted(members)
        for members in groups.values()
        if any(member in linked for member in members)
    )

    nets: List[Net] = []
    for index, members in enumerate(member_lists):
        signals = sorted(
            {
                pin_by_id[member].signal
                for member in members
                if pin_by_id[member].signal
            }
        )
        nets.append(
            Net(
                id=net_id(index),
                name=signals[0] if signals else None,
                signals=signals,
                pins=members,
            )
        )

    net_by_pin = {member: net for net in nets for member in net.pins}
    for pin in graph.iter_pins():
        pin.net = net_by_pin[pin.id].id if pin.id in net_by_pin else None
    for wire in graph.wires:
        wire.net = None
        if wire.pins:
            net = net_by_pin.get(wire.pins[0])
            if net is not None:
                wire.net = net.id
                net.wires.append(wire.id)

    graph.nets = nets
    return nets
```

In `src/filare/models/graph/__init__.py`, add to the imports and `__all__`:

```python
from .nets import derive_nets
```

and `"derive_nets",` in `__all__`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/models/graph -v --no-cov`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add src/filare/models/graph tests/models/graph
git commit -m "feat(graph): derive nets via union-find over wires and loops"
```

---

### Task 6: Graph builder flow (`flows/design_graph.py`) + shared fixture

**Files:**
- Create: `src/filare/flows/design_graph.py`
- Create: `tests/fixtures/graph/motor_demo.yml`
- Test: `tests/flows/test_design_graph.py`

**Interfaces:**
- Consumes: `build_harness_from_yaml_data`, `_build_metadata` (Task 3), `DesignGraph` family (Task 2), `derive_nets` (Task 5), `connector.signals`/`connector.contacts` (Task 4), existing `parse_concat_merge_files` from `filare.parser` and `WireClass` from `filare.models.dataclasses`.
- Produces:
  - `build_design_graph(harness: Harness, yaml_data: Optional[Dict[str, Any]] = None, name: str = "") -> DesignGraph`
  - `load_design_graph_from_files(files: Sequence[Path]) -> DesignGraph`
  - Fixture `tests/fixtures/graph/motor_demo.yml` (used by CLI tests in Tasks 8–10).

- [ ] **Step 1: Create the fixture**

Create `tests/fixtures/graph/motor_demo.yml`:

```yaml
devices:
  MOTOR:
    label: Drive Motor
    connectors: [X1]
  CONTROLLER:
    label: Motor Controller
    connectors: [X2]

contacts:
  CR-S:
    type: crimp
    gender: socket
    pn: 1822-PWS
    manufacturer: Power Link Ltd.
    gauge_min: 0.25 mm2
    gauge_max: 0.5 mm2

connectors:
  X1:
    type: Molex KK 254
    pinlabels: [PHASE_U, PHASE_V, TEMP]
    signals: [PHASE_U, PHASE_V, TEMP_SIG]
    contacts: CR-S
  X2:
    type: DW-09
    pinlabels: [U, V, T, NC]
    signals:
      1: PHASE_U
      2: PHASE_V
      3: TEMP_SIG
    contacts:
      1: CR-S
      2: CR-S
      3: CR-S

cables:
  W1:
    wirecount: 3
    gauge: 0.34
    colors: [RD, BU, GN]

connections:
  -
    - X1: [1-3]
    - W1: [1-3]
    - X2: [1-3]
```

- [ ] **Step 2: Write the failing tests**

Create `tests/flows/test_design_graph.py`:

```python
from pathlib import Path

from filare.flows.design_graph import load_design_graph_from_files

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
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `uv run pytest tests/flows/test_design_graph.py -v --no-cov`
Expected: FAIL with `ModuleNotFoundError: No module named 'filare.flows.design_graph'`

- [ ] **Step 4: Write the implementation**

Create `src/filare/flows/design_graph.py`:

```python
"""Build a DesignGraph from a built Harness plus raw YAML sections."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from filare.models.dataclasses import WireClass
from filare.models.graph import (
    ConnectorNode,
    ContactPart,
    DesignGraph,
    DeviceNode,
    GaugeValue,
    PinNode,
    WireEdge,
    connector_id,
    derive_nets,
    device_id,
    pin_id,
    wire_id,
)
from filare.models.harness import Harness
from filare.parser import parse_concat_merge_files

from .build_harness import _build_metadata, build_harness_from_yaml_data


def _text(value: Any) -> Optional[str]:
    """Render MultilineHypertext/str-ish values to plain text (or None)."""
    if value is None:
        return None
    raw = getattr(value, "raw", None)
    if raw is not None:
        return str(raw)
    text = str(value)
    return text or None


def _pin_attr(value: Any, pin: Any) -> Optional[str]:
    """Resolve a per-pin annotation from list (by index), dict (by pin id or
    label), or scalar (applies to every pin)."""
    if value is None:
        return None
    if isinstance(value, dict):
        for key, entry in value.items():
            if entry is None:
                continue
            if str(key) == str(pin.id) or (pin.label and str(key) == str(pin.label)):
                return str(entry)
        return None
    if isinstance(value, (list, tuple)):
        if (
            pin.index is not None
            and pin.index < len(value)
            and value[pin.index] is not None
        ):
            return str(value[pin.index])
        return None
    return str(value)


def build_design_graph(
    harness: Harness,
    yaml_data: Optional[Dict[str, Any]] = None,
    name: str = "",
) -> DesignGraph:
    yaml_data = yaml_data or {}
    graph = DesignGraph(
        name=name or getattr(harness.metadata, "output_name", "") or ""
    )

    for key, entry in (yaml_data.get("contacts") or {}).items():
        graph.contacts[str(key)] = ContactPart.from_yaml_entry(str(key), entry or {})

    connector_devices: Dict[str, str] = {}
    for device_name, entry in (yaml_data.get("devices") or {}).items():
        entry = entry or {}
        designators = [str(d) for d in (entry.get("connectors") or [])]
        graph.devices.append(
            DeviceNode(
                id=device_id(device_name),
                name=str(device_name),
                label=entry.get("label"),
                connectors=designators,
            )
        )
        for designator in designators:
            connector_devices.setdefault(designator, str(device_name))

    loop_links: List[Tuple[str, str]] = []
    for designator, connector in harness.connectors.items():
        pins: List[PinNode] = []
        for pin in connector.pin_objects.values():
            pins.append(
                PinNode(
                    id=pin_id(designator, pin.id),
                    connector=str(designator),
                    pin=str(pin.id),
                    index=pin.index if pin.index is not None else 0,
                    label=pin.label or None,
                    signal=_pin_attr(getattr(connector, "signals", None), pin),
                    contact=_pin_attr(getattr(connector, "contacts", None), pin),
                )
            )
        graph.connectors.append(
            ConnectorNode(
                id=connector_id(designator),
                designator=str(designator),
                device=connector_devices.get(str(designator)),
                type=_text(connector.type),
                subtype=_text(connector.subtype),
                pn=getattr(connector, "pn", None),
                manufacturer=getattr(connector, "manufacturer", None),
                pincount=connector.pincount or len(pins),
                pins=pins,
            )
        )
        for loop in connector.loops or []:
            first = getattr(loop, "first", None)
            second = getattr(loop, "second", None)
            if first is not None and second is not None:
                loop_links.append(
                    (pin_id(designator, first.id), pin_id(designator, second.id))
                )

    for cable_designator, cable in harness.cables.items():
        endpoint_map: Dict[int, List[str]] = {}
        via_objects: Dict[int, Any] = {}
        for connection in cable._connections:
            via = connection.via
            if via is None or not isinstance(via, WireClass):
                continue
            via_objects[id(via)] = via
            attached = endpoint_map.setdefault(id(via), [])
            for endpoint in (connection.from_, connection.to):
                if endpoint is None or endpoint.parent is None:
                    continue
                endpoint_id = pin_id(endpoint.parent, endpoint.id)
                if endpoint_id not in attached:
                    attached.append(endpoint_id)

        wire_entries: List[Any] = list(cable.wire_objects.values())
        for via in via_objects.values():
            if all(via is not wire for wire in wire_entries):
                wire_entries.append(via)

        for wire in wire_entries:
            is_shield = bool(getattr(wire, "is_shield", False))
            if is_shield:
                key = "shield"
            else:
                key = getattr(wire, "port", "") or f"w{(wire.index or 0) + 1}"
            graph.wires.append(
                WireEdge(
                    id=wire_id(cable_designator, key),
                    cable=str(cable_designator),
                    key=str(key),
                    is_shield=is_shield,
                    color=str(wire.color) if wire.color else None,
                    gauge=GaugeValue.from_any(getattr(wire, "gauge", None)),
                    length=(
                        str(wire.length)
                        if getattr(wire, "length", None) is not None
                        else None
                    ),
                    pins=endpoint_map.get(id(wire), []),
                )
            )

    derive_nets(graph, extra_links=loop_links)
    return graph


def load_design_graph_from_files(files: Sequence[Path]) -> DesignGraph:
    """Parse YAML input files and build a DesignGraph without rendering."""
    file_list = [Path(f) for f in files]
    yaml_data = parse_concat_merge_files(file_list, [])
    output_name = file_list[-1].stem
    # Metadata has required render-oriented fields with no defaults
    # (output_dir, sheet_*, titlepage, ...). Analysis commands don't render,
    # so fill placeholders for anything the YAML metadata doesn't provide.
    yaml_metadata = yaml_data.get("metadata", {}) or {}
    analysis_defaults = {
        "output_dir": file_list[-1].parent,
        "output_names": [output_name],
        "titlepage": file_list[-1].parent / "titlepage",
        "sheet_total": 1,
        "sheet_current": 1,
        "sheet_name": output_name,
        "files": [],
        "use_qty_multipliers": False,
        "multiplier_file_name": "quantity_multipliers.txt",
    }
    extra_metadata = {
        key: value
        for key, value in analysis_defaults.items()
        if key not in yaml_metadata
    }
    metadata = _build_metadata(file_list[-1], yaml_data, extra_metadata, output_name)
    image_paths = sorted({f.parent for f in file_list if f.parent.is_dir()})
    harness = build_harness_from_yaml_data(
        yaml_data, metadata, output_name, image_paths=image_paths
    )
    return build_design_graph(harness, yaml_data, name=output_name)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/flows/test_design_graph.py -v --no-cov`
Expected: 6 passed. If `wire.color` renders differently than `"RD"` (MultiColor stringification), inspect with `uv run python -c "from filare.flows.design_graph import load_design_graph_from_files; g = load_design_graph_from_files([__import__('pathlib').Path('tests/fixtures/graph/motor_demo.yml')]); print([w.color for w in g.wires])"` and adjust the assertion in the test to the actual stable string (e.g. `"RD"` vs `"red"`), keeping the assertion exact.

- [ ] **Step 6: Commit**

```bash
git add src/filare/flows/design_graph.py tests/flows/test_design_graph.py tests/fixtures/graph
git commit -m "feat(flows): build DesignGraph from harness + devices/contacts YAML"
```

---

### Task 7: Checks package (`src/filare/checks/`)

**Files:**
- Create: `src/filare/checks/__init__.py`
- Create: `src/filare/checks/models.py`
- Create: `src/filare/checks/checks.py`
- Create: `src/filare/checks/runner.py`
- Test: `tests/checks/__init__.py` (empty), `tests/checks/test_checks.py`

**Interfaces:**
- Consumes: `DesignGraph`, `ContactPart`, `GaugeValue`, `derive_nets` from Tasks 2/5.
- Produces (used by Task 8):
  - `Severity` (str enum: `ERROR`/`WARNING`/`INFO` with values `"error"`/`"warning"`/`"info"`), `Finding(check, severity, message, subjects)`, `CheckReport(findings)` with `.count(severity) -> int` and `.ok -> bool` (no errors).
  - `run_checks(graph: DesignGraph, include: Optional[Sequence[str]] = None) -> CheckReport`; check names: `contact-gauge`, `unconnected-pin`, `multi-wire-pin`, `signal-conflict`, `signal-split`, `device-reference`.

- [ ] **Step 1: Write the failing tests**

Create empty `tests/checks/__init__.py` and `tests/checks/test_checks.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/checks -v --no-cov`
Expected: FAIL with `ModuleNotFoundError: No module named 'filare.checks'`

- [ ] **Step 3: Write the implementation**

Create `src/filare/checks/models.py`:

```python
"""Finding and report models for design-graph checks."""

from __future__ import annotations

from enum import Enum
from typing import List

from pydantic import BaseModel, Field


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class Finding(BaseModel):
    check: str
    severity: Severity
    message: str
    subjects: List[str] = Field(default_factory=list)


class CheckReport(BaseModel):
    findings: List[Finding] = Field(default_factory=list)

    def count(self, severity: Severity) -> int:
        return sum(1 for finding in self.findings if finding.severity == severity)

    @property
    def ok(self) -> bool:
        return self.count(Severity.ERROR) == 0
```

Create `src/filare/checks/checks.py`:

```python
"""Individual design-rule checks over a DesignGraph."""

from __future__ import annotations

from typing import Dict, List

from filare.models.graph import DesignGraph, WireEdge

from .models import Finding, Severity


def _wires_by_pin(graph: DesignGraph) -> Dict[str, List[WireEdge]]:
    result: Dict[str, List[WireEdge]] = {}
    for wire in graph.wires:
        for pin in wire.pins:
            result.setdefault(pin, []).append(wire)
    return result


def check_contact_gauge(graph: DesignGraph) -> List[Finding]:
    findings: List[Finding] = []
    wires_by_pin = _wires_by_pin(graph)
    for pin in graph.iter_pins():
        if pin.contact is None:
            continue
        part = graph.contacts.get(pin.contact)
        if part is None:
            findings.append(
                Finding(
                    check="contact-gauge",
                    severity=Severity.ERROR,
                    message=f"{pin.id}: unknown contact part {pin.contact!r}",
                    subjects=[pin.id],
                )
            )
            continue
        for wire in wires_by_pin.get(pin.id, []):
            if part.accepts(wire.gauge) is False:
                findings.append(
                    Finding(
                        check="contact-gauge",
                        severity=Severity.ERROR,
                        message=(
                            f"{wire.id} ({wire.gauge}) is outside contact "
                            f"{part.id!r} range [{part.gauge_min}, "
                            f"{part.gauge_max}] at {pin.id}"
                        ),
                        subjects=[pin.id, wire.id],
                    )
                )
    return findings


def check_unconnected_pins(graph: DesignGraph) -> List[Finding]:
    findings: List[Finding] = []
    for pin in graph.iter_pins():
        if pin.net is None:
            label = f" ({pin.label})" if pin.label else ""
            findings.append(
                Finding(
                    check="unconnected-pin",
                    severity=Severity.WARNING,
                    message=f"{pin.id}{label} has no connection",
                    subjects=[pin.id],
                )
            )
    return findings


def check_multi_wire_pins(graph: DesignGraph) -> List[Finding]:
    findings: List[Finding] = []
    wires_by_pin = _wires_by_pin(graph)
    for pin in graph.iter_pins():
        wires = wires_by_pin.get(pin.id, [])
        if len(wires) > 1:
            wire_ids = ", ".join(wire.id for wire in wires)
            findings.append(
                Finding(
                    check="multi-wire-pin",
                    severity=Severity.INFO,
                    message=f"{pin.id} terminates {len(wires)} wires: {wire_ids}",
                    subjects=[pin.id] + [wire.id for wire in wires],
                )
            )
    return findings


def check_signal_conflicts(graph: DesignGraph) -> List[Finding]:
    findings: List[Finding] = []
    for net in graph.nets:
        if len(net.signals) > 1:
            findings.append(
                Finding(
                    check="signal-conflict",
                    severity=Severity.WARNING,
                    message=(
                        f"{net.id} carries conflicting signal names: "
                        f"{', '.join(net.signals)}"
                    ),
                    subjects=[net.id] + net.pins,
                )
            )
    return findings


def check_signal_split(graph: DesignGraph) -> List[Finding]:
    findings: List[Finding] = []
    nets_by_signal: Dict[str, List[str]] = {}
    for net in graph.nets:
        for signal in net.signals:
            nets_by_signal.setdefault(signal, []).append(net.id)
    for signal, net_ids in sorted(nets_by_signal.items()):
        if len(net_ids) > 1:
            findings.append(
                Finding(
                    check="signal-split",
                    severity=Severity.WARNING,
                    message=(
                        f"signal {signal!r} appears on {len(net_ids)} "
                        f"disconnected nets: {', '.join(net_ids)}"
                    ),
                    subjects=net_ids,
                )
            )
    return findings


def check_device_references(graph: DesignGraph) -> List[Finding]:
    findings: List[Finding] = []
    known = {connector.designator for connector in graph.connectors}
    claimed: Dict[str, str] = {}
    for device in graph.devices:
        for designator in device.connectors:
            if designator not in known:
                findings.append(
                    Finding(
                        check="device-reference",
                        severity=Severity.ERROR,
                        message=(
                            f"device {device.name!r} references unknown "
                            f"connector {designator!r}"
                        ),
                        subjects=[device.id],
                    )
                )
            elif designator in claimed and claimed[designator] != device.name:
                findings.append(
                    Finding(
                        check="device-reference",
                        severity=Severity.ERROR,
                        message=(
                            f"connector {designator!r} assigned to both "
                            f"{claimed[designator]!r} and {device.name!r}"
                        ),
                        subjects=[device.id, f"connector:{designator}"],
                    )
                )
            else:
                claimed.setdefault(designator, device.name)
    return findings
```

Create `src/filare/checks/runner.py`:

```python
"""Check registry and runner."""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence

from filare.models.graph import DesignGraph

from .checks import (
    check_contact_gauge,
    check_device_references,
    check_multi_wire_pins,
    check_signal_conflicts,
    check_signal_split,
    check_unconnected_pins,
)
from .models import CheckReport, Finding, Severity

ALL_CHECKS: Dict[str, Callable[[DesignGraph], List[Finding]]] = {
    "contact-gauge": check_contact_gauge,
    "unconnected-pin": check_unconnected_pins,
    "multi-wire-pin": check_multi_wire_pins,
    "signal-conflict": check_signal_conflicts,
    "signal-split": check_signal_split,
    "device-reference": check_device_references,
}

_SEVERITY_ORDER = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}


def run_checks(
    graph: DesignGraph, include: Optional[Sequence[str]] = None
) -> CheckReport:
    findings: List[Finding] = []
    for name, check in ALL_CHECKS.items():
        if include is not None and name not in include:
            continue
        findings.extend(check(graph))
    findings.sort(key=lambda f: (_SEVERITY_ORDER[f.severity], f.check, f.message))
    return CheckReport(findings=findings)
```

Create `src/filare/checks/__init__.py`:

```python
"""Design-rule checks over the design graph."""

from .models import CheckReport, Finding, Severity
from .runner import ALL_CHECKS, run_checks

__all__ = ["ALL_CHECKS", "CheckReport", "Finding", "Severity", "run_checks"]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/checks -v --no-cov`
Expected: 9 passed

- [ ] **Step 5: Commit**

```bash
git add src/filare/checks tests/checks
git commit -m "feat(checks): design-rule checks and runner over the design graph"
```

---

### Task 8: `filare check` CLI

**Files:**
- Create: `src/filare/cli/check.py`
- Modify: `src/filare/cli/main.py` (import + `add_typer` + module attribute, following the existing pattern at lines 10–19, 46–67, 69–82)
- Test: `tests/cli/test_check_cli.py`

**Interfaces:**
- Consumes: `load_design_graph_from_files` (Task 6), `run_checks`/`Severity` (Task 7), `typer_kwargs` from `filare.settings`.
- Produces: `filare check FILES... [--json] [--fail-on error|warning|info|never]`. Text mode prints one line per finding (`ERROR    [contact-gauge] message`) plus a summary line; exit code 1 when findings at or above `--fail-on` severity exist (default `error`). `--json` prints the `CheckReport` as JSON.

- [ ] **Step 1: Write the failing tests**

Create `tests/cli/test_check_cli.py`:

```python
import json
import textwrap
from pathlib import Path

from typer.testing import CliRunner

from filare.cli import cli

FIXTURE = Path(__file__).parent.parent / "fixtures" / "graph" / "motor_demo.yml"

runner = CliRunner()


def _bad_gauge_yaml(tmp_path):
    path = tmp_path / "bad.yml"
    path.write_text(
        textwrap.dedent(
            """\
            contacts:
              CR-S:
                gauge_min: 0.25 mm2
                gauge_max: 0.5 mm2

            connectors:
              X1:
                pinlabels: [A, B]
                contacts: CR-S
              X2:
                pinlabels: [A, B]

            cables:
              W1:
                wirecount: 2
                gauge: 0.75

            connections:
              -
                - X1: [1, 2]
                - W1: [1, 2]
                - X2: [1, 2]
            """
        )
    )
    return path


def test_check_passes_on_fixture():
    result = runner.invoke(cli, ["check", str(FIXTURE)])
    assert result.exit_code == 0, result.output
    assert "0 error(s)" in result.output


def test_check_fails_on_bad_gauge(tmp_path):
    result = runner.invoke(cli, ["check", str(_bad_gauge_yaml(tmp_path))])
    assert result.exit_code == 1
    assert "contact-gauge" in result.output


def test_check_fail_on_warning_promotes_exit_code():
    # fixture has one unconnected pin (X2.4) => warning
    result = runner.invoke(cli, ["check", str(FIXTURE), "--fail-on", "warning"])
    assert result.exit_code == 1


def test_check_fail_on_never_always_zero(tmp_path):
    result = runner.invoke(
        cli, ["check", str(_bad_gauge_yaml(tmp_path)), "--fail-on", "never"]
    )
    assert result.exit_code == 0


def test_check_json_output(tmp_path):
    result = runner.invoke(
        cli, ["check", str(_bad_gauge_yaml(tmp_path)), "--json", "--fail-on", "never"]
    )
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert any(f["check"] == "contact-gauge" for f in payload["findings"])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/cli/test_check_cli.py -v --no-cov`
Expected: FAIL — exit code 2 / "No such command 'check'"

- [ ] **Step 3: Write the implementation**

Create `src/filare/cli/check.py`:

```python
"""Typer CLI for design-rule checks over harness YAML files."""

from __future__ import annotations

from pathlib import Path
from typing import List

import typer

from filare.checks import Severity, run_checks
from filare.flows.design_graph import load_design_graph_from_files
from filare.settings import typer_kwargs

check_app = typer.Typer(
    help="Run design-rule checks (contacts, gauges, connectivity) on harness YAML.",
    context_settings={"help_option_names": ["-h", "--help"]},
    **typer_kwargs(),
)

_SEVERITY_RANK = {"error": 0, "warning": 1, "info": 2}


@check_app.callback(invoke_without_command=True)
def check(
    files: List[Path] = typer.Argument(
        ...,
        exists=True,
        readable=True,
        dir_okay=False,
        help="Harness YAML files (concatenated in order).",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit findings as JSON."),
    fail_on: str = typer.Option(
        "error",
        "--fail-on",
        help="Exit non-zero when findings at or above this severity exist "
        "(error, warning, info, never).",
    ),
) -> None:
    """Build the design graph and report rule findings."""
    graph = load_design_graph_from_files(files)
    report = run_checks(graph)

    if as_json:
        typer.echo(report.model_dump_json(indent=2))
    else:
        for finding in report.findings:
            severity = finding.severity.value.upper()
            typer.echo(f"{severity:8} [{finding.check}] {finding.message}")
        typer.echo(
            f"{report.count(Severity.ERROR)} error(s), "
            f"{report.count(Severity.WARNING)} warning(s), "
            f"{report.count(Severity.INFO)} info"
        )

    if fail_on != "never":
        threshold = _SEVERITY_RANK.get(fail_on, 0)
        if any(
            _SEVERITY_RANK[finding.severity.value] <= threshold
            for finding in report.findings
        ):
            raise typer.Exit(code=1)


cli = check_app
app = check_app
```

In `src/filare/cli/main.py`:
- add the import after line 10 (`import filare.cli.drawio as drawio_module`):

```python
import filare.cli.check as check_module
```

- add after the `overlap` add_typer (line 67):

```python
app.add_typer(check_module.check_app, name="check")
```

- add a module attribute after `page = render.page_app` (line 82):

```python
check = check_module.check_app
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/cli/test_check_cli.py tests/cli/test_cli_commands.py -v --no-cov`
Expected: all pass (new tests + existing CLI regression)

- [ ] **Step 5: Commit**

```bash
git add src/filare/cli/check.py src/filare/cli/main.py tests/cli/test_check_cli.py
git commit -m "feat(cli): add filare check design-rule command"
```

---

### Task 9: `filare trace` CLI

**Files:**
- Create: `src/filare/cli/trace.py`
- Modify: `src/filare/cli/main.py` (same pattern as Task 8)
- Test: `tests/cli/test_trace_cli.py`

**Interfaces:**
- Consumes: `load_design_graph_from_files` (Task 6), graph model (Task 2).
- Produces:
  - `filare trace net QUERY FILES... [--json]` — QUERY matches a net name, any signal name, a member pin's label, a `CONNECTOR.PIN` reference (e.g. `X1.3`), or a full pin id. Prints each matching net with device-qualified pins and traversed wires. Exit 1 when nothing matches.
  - `filare trace nets FILES... [--json]` — lists every net with its name and member count.

- [ ] **Step 1: Write the failing tests**

Create `tests/cli/test_trace_cli.py`:

```python
import json
from pathlib import Path

from typer.testing import CliRunner

from filare.cli import cli

FIXTURE = Path(__file__).parent.parent / "fixtures" / "graph" / "motor_demo.yml"

runner = CliRunner()


def test_trace_net_by_signal_name():
    result = runner.invoke(cli, ["trace", "net", "PHASE_U", str(FIXTURE)])
    assert result.exit_code == 0, result.output
    assert "MOTOR" in result.output
    assert "X1" in result.output and "X2" in result.output
    assert "W1" in result.output


def test_trace_net_by_pin_reference():
    result = runner.invoke(cli, ["trace", "net", "X2.3", str(FIXTURE)])
    assert result.exit_code == 0, result.output
    assert "TEMP_SIG" in result.output


def test_trace_net_by_pin_label():
    result = runner.invoke(cli, ["trace", "net", "TEMP", str(FIXTURE)])
    assert result.exit_code == 0, result.output
    assert "TEMP_SIG" in result.output


def test_trace_net_no_match_exits_nonzero():
    result = runner.invoke(cli, ["trace", "net", "DOES_NOT_EXIST", str(FIXTURE)])
    assert result.exit_code == 1


def test_trace_nets_lists_all():
    result = runner.invoke(cli, ["trace", "nets", str(FIXTURE)])
    assert result.exit_code == 0, result.output
    for name in ("PHASE_U", "PHASE_V", "TEMP_SIG"):
        assert name in result.output


def test_trace_net_json():
    result = runner.invoke(cli, ["trace", "net", "PHASE_U", str(FIXTURE), "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload[0]["name"] == "PHASE_U"
    assert "pin:X1.1" in payload[0]["pins"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/cli/test_trace_cli.py -v --no-cov`
Expected: FAIL — "No such command 'trace'"

- [ ] **Step 3: Write the implementation**

Create `src/filare/cli/trace.py`:

```python
"""Typer CLI for tracing nets/signals through a harness."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

import typer

from filare.flows.design_graph import load_design_graph_from_files
from filare.models.graph import DesignGraph, Net
from filare.settings import typer_kwargs

trace_app = typer.Typer(
    help="Trace nets and signals through harness YAML files.",
    context_settings={
        "help_option_names": ["-h", "--help"],
        "allow_interspersed_args": True,
    },
    **typer_kwargs(),
)

_FILES_ARGUMENT = typer.Argument(
    ...,
    exists=True,
    readable=True,
    dir_okay=False,
    help="Harness YAML files (concatenated in order).",
)


def _matches(graph: DesignGraph, net: Net, query: str) -> bool:
    if net.name == query or query in net.signals or net.id == query:
        return True
    for pin_ref in net.pins:
        pin = graph.pin(pin_ref)
        if pin is None:
            continue
        if (
            pin.id == query
            or f"{pin.connector}.{pin.pin}" == query
            or (pin.label and pin.label == query)
        ):
            return True
    return False


def _print_net(graph: DesignGraph, net: Net) -> None:
    title = net.name or "(unnamed)"
    if len(net.signals) > 1:
        title += f" [conflicting signals: {', '.join(net.signals)}]"
    typer.echo(f"{net.id} — {title}")
    for pin_ref in net.pins:
        pin = graph.pin(pin_ref)
        if pin is None:
            continue
        connector = graph.connector(pin.connector)
        device = f"{connector.device} / " if connector and connector.device else ""
        label = f" ({pin.label})" if pin.label else ""
        contact = f" [contact {pin.contact}]" if pin.contact else ""
        typer.echo(f"  {device}{pin.connector} pin {pin.pin}{label}{contact}")
    for wire_ref in net.wires:
        wire = next((w for w in graph.wires if w.id == wire_ref), None)
        if wire is None:
            continue
        details = ", ".join(
            part
            for part in (wire.color, str(wire.gauge) if wire.gauge else None)
            if part
        )
        suffix = f" ({details})" if details else ""
        typer.echo(f"  via {wire.cable}.{wire.key}{suffix}")


@trace_app.command("net")
def trace_net(
    query: str = typer.Argument(
        ..., help="Signal name, net name, pin label, or pin reference like X1.3."
    ),
    files: List[Path] = _FILES_ARGUMENT,
    as_json: bool = typer.Option(False, "--json", help="Emit matching nets as JSON."),
) -> None:
    """Show every net matching QUERY, with member pins and wires."""
    graph = load_design_graph_from_files(files)
    matches = [net for net in graph.nets if _matches(graph, net, query)]
    if not matches:
        typer.echo(f"No net matches {query!r}")
        raise typer.Exit(code=1)
    if as_json:
        typer.echo(json.dumps([net.model_dump() for net in matches], indent=2))
        return
    for net in matches:
        _print_net(graph, net)


@trace_app.command("nets")
def trace_nets(
    files: List[Path] = _FILES_ARGUMENT,
    as_json: bool = typer.Option(False, "--json", help="Emit all nets as JSON."),
) -> None:
    """List every net in the harness."""
    graph = load_design_graph_from_files(files)
    if as_json:
        typer.echo(json.dumps([net.model_dump() for net in graph.nets], indent=2))
        return
    for net in graph.nets:
        name = net.name or "(unnamed)"
        typer.echo(f"{net.id}  {name}  ({len(net.pins)} pins, {len(net.wires)} wires)")


cli = trace_app
app = trace_app
```

In `src/filare/cli/main.py`, mirror Task 8: add `import filare.cli.trace as trace_module`, `app.add_typer(trace_module.trace_app, name="trace")`, and module attribute `trace = trace_module.trace_app`.

Also update `src/filare/cli/__init__.py` to match the sibling-command pattern (this also retrofits Task 8's `check`, which missed it): add preload imports `import filare.cli.check as _check  # noqa: F401` and `import filare.cli.trace as _trace  # noqa: F401` to the pre-load block, add `check` and `trace` to the `from filare.cli.main import (...)` list (alphabetical position), and add `"check"` and `"trace"` to `__all__`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/cli/test_trace_cli.py -v --no-cov`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add src/filare/cli/trace.py src/filare/cli/main.py tests/cli/test_trace_cli.py
git commit -m "feat(cli): add filare trace net/nets commands"
```

---

### Task 10: `filare graph export` CLI (viewer contract)

**Files:**
- Create: `src/filare/cli/graph.py`
- Modify: `src/filare/cli/main.py` (same pattern as Task 8)
- Test: `tests/cli/test_graph_cli.py`

**Interfaces:**
- Consumes: `load_design_graph_from_files` (Task 6).
- Produces: `filare graph export FILES... [-o/--output PATH]` — dumps the full `DesignGraph` JSON (the future viewer's input contract) to stdout or a file.

- [ ] **Step 1: Write the failing tests**

Create `tests/cli/test_graph_cli.py`:

```python
import json
from pathlib import Path

from typer.testing import CliRunner

from filare.cli import cli

FIXTURE = Path(__file__).parent.parent / "fixtures" / "graph" / "motor_demo.yml"

runner = CliRunner()


def test_graph_export_stdout():
    result = runner.invoke(cli, ["graph", "export", str(FIXTURE)])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "1"
    assert {c["designator"] for c in payload["connectors"]} == {"X1", "X2"}
    assert len(payload["nets"]) == 3


def test_graph_export_to_file(tmp_path):
    out = tmp_path / "graph.json"
    result = runner.invoke(
        cli, ["graph", "export", str(FIXTURE), "--output", str(out)]
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(out.read_text())
    assert payload["name"] == "motor_demo"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/cli/test_graph_cli.py -v --no-cov`
Expected: FAIL — "No such command 'graph'"

- [ ] **Step 3: Write the implementation**

Create `src/filare/cli/graph.py`:

```python
"""Typer CLI for exporting the design graph."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

import typer

from filare.flows.design_graph import load_design_graph_from_files
from filare.settings import typer_kwargs

graph_app = typer.Typer(
    help="Export the graph-native design model.",
    context_settings={
        "help_option_names": ["-h", "--help"],
        "allow_interspersed_args": True,
    },
    **typer_kwargs(),
)


@graph_app.command("export")
def export(
    files: List[Path] = typer.Argument(
        ...,
        exists=True,
        readable=True,
        dir_okay=False,
        help="Harness YAML files (concatenated in order).",
    ),
    output: Optional[Path] = typer.Option(
        None, "-o", "--output", help="Write JSON here instead of stdout."
    ),
) -> None:
    """Export the DesignGraph (devices, connectors, wires, nets) as JSON."""
    graph = load_design_graph_from_files(files)
    payload = graph.model_dump_json(indent=2)
    if output is not None:
        output.write_text(payload)
        typer.echo(f"Wrote {output}")
    else:
        typer.echo(payload)


cli = graph_app
app = graph_app
```

In `src/filare/cli/main.py`, mirror Task 8: add `import filare.cli.graph as graph_module`, `app.add_typer(graph_module.graph_app, name="graph")`, and module attribute `graph = graph_module.graph_app`.

Also update `src/filare/cli/__init__.py` following the sibling-command pattern: add preload import `import filare.cli.graph as _graph  # noqa: F401`, add `graph` to the `from filare.cli.main import (...)` list (alphabetical position), and add `"graph"` to `__all__`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/cli/test_graph_cli.py -v --no-cov`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add src/filare/cli/graph.py src/filare/cli/main.py tests/cli/test_graph_cli.py
git commit -m "feat(cli): add filare graph export (DesignGraph JSON)"
```

---

### Task 11: Docs (feature doc, syntax docs, changelog) + full verification

**Files:**
- Create: `docs/features/graph/design-graph-and-checks.md`
- Modify: `docs/syntax.md` (append a new section at the end of the file)
- Modify: `CHANGELOG.md` (add entries under the unreleased/newest section — read the file first and match its existing heading style)

**Interfaces:** none (documentation).

- [ ] **Step 1: Write the feature doc**

Create `docs/features/graph/design-graph-and-checks.md`:

```markdown
# Design Graph, Checks, and Tracing (Phase 1)

uid: FEAT-GRAPH-0018
status: DONE
priority: high
owner_role: FEATURE
estimate: done
dependencies: [FEAT-GRAPH-0001]
risk: low
milestone: interactive-editor-phase-1

## Status

DONE

## Summary

First shipped slice of the graph-native model direction (FEAT-GRAPH-0001):
a read-only `DesignGraph` (devices → connectors → pins/cavities → wires,
plus a contact/crimp part library and derived nets) built from the existing
harness build, exposed through three CLI commands:

- `filare check FILES...` — design-rule findings (contact gauge range,
  unconnected pins, multi-wire cavities, signal conflicts/splits, device
  references) with `--json` and `--fail-on` for CI.
- `filare trace net QUERY FILES...` / `filare trace nets FILES...` — trace a
  signal/net/pin through the harness.
- `filare graph export FILES...` — dump the DesignGraph JSON; this payload is
  the input contract for the planned interactive viewer (Phase 3).

## New YAML surface (all optional, backward compatible)

- Top-level `devices:` — name → `{label?, connectors: [designators]}`.
- Top-level `contacts:` — key → `{type?, gender?, pn?, manufacturer?, mpn?,
  supplier?, spn?, gauge_min?, gauge_max?}` (gauges accept `0.5 mm2` or
  `20 AWG`; min/max are by cross-section).
- Per-connector `signals:` — list aligned with pins, or dict keyed by pin id
  or pin label.
- Per-connector `contacts:` — one key for all pins, list aligned with pins,
  or dict keyed by pin id or pin label.

## Design decisions / deviations

- IDs are deterministic path-style strings (`pin:X1.1`, `wire:W1.w1`,
  `net:0`) instead of FEAT-GRAPH-0001's UUID4s: they are stable across runs,
  diffable, and testable. The UUID requirement should be revisited when the
  graph becomes writable.
- Nets are derived (union-find over wire endpoints and loops), never
  authored. Signal names label nets; they do not merge them. Conflicts are
  reported by `filare check`.
- The graph is a read-only projection built after the harness build; the
  GraphViz/HTML render path is untouched.

## Follow-ups (later phases)

- Physical layer: bundles, branch points, segment lengths, derived cut list.
- Mates (inline connector pairing) so nets can span mated connector pairs.
- Position store (schematic/layout) per FEAT-GRAPH-0015.
- Interactive viewer consuming `filare graph export` JSON.
```

- [ ] **Step 2: Append the syntax docs section**

Append to the end of `docs/syntax.md`:

```markdown
## Devices, contacts, and signals (design graph)

These optional sections feed `filare check`, `filare trace`, and
`filare graph export`. They do not change rendered diagrams and are safely
ignored by older filare versions.

```yaml
devices:            # what each connector plugs into / belongs to
  MOTOR:
    label: Drive Motor
    connectors: [X1]

contacts:           # contact/crimp part library
  CR-S:
    type: crimp
    gender: socket
    pn: 1822-PWS
    manufacturer: Power Link Ltd.
    gauge_min: 0.25 mm2   # smallest accepted wire ("28 AWG" also works)
    gauge_max: 0.5 mm2    # largest accepted wire

connectors:
  X1:
    pinlabels: [PHASE_U, PHASE_V, TEMP]
    signals: [PHASE_U, PHASE_V, TEMP_SIG]  # or dict: {1: PHASE_U, ...}
    contacts: CR-S                          # or list/dict per pin
```

- `signals` names the electrical net a pin belongs to. Nets themselves are
  derived from the physical connections; signal names label them, and
  `filare check` warns when one net carries conflicting names or one name
  appears on disconnected nets.
- `contacts` references a `contacts:` library key per pin; `filare check`
  errors when an attached wire's gauge is outside the contact's range.
```

(Note: the fenced YAML block above nests inside the markdown snippet — when editing the real file, keep the outer fence out and paste the section content directly.)

- [ ] **Step 3: Update CHANGELOG.md**

Read `CHANGELOG.md` first; add these bullets under the current unreleased/topmost section, matching its style:

```markdown
- Add graph-native `DesignGraph` model (devices, connectors, pins, wires, contact parts, derived nets)
- Add `filare check` design-rule command (contact gauge ranges, unconnected pins, signal conflicts; `--json`, `--fail-on`)
- Add `filare trace net`/`filare trace nets` signal tracing commands
- Add `filare graph export` JSON export (contract for the future interactive viewer)
- New optional YAML: top-level `devices:`/`contacts:` sections and per-connector `signals:`/`contacts:` fields (backward compatible)
```

- [ ] **Step 4: Full verification**

Run: `uv run pytest`
Expected: full suite passes (slow example/tutorial tests included; `--maxfail=1` stops at the first failure — fix anything that surfaces before proceeding).

Run: `uv run pyright src/filare/models/graph src/filare/checks src/filare/flows/design_graph.py src/filare/cli/check.py src/filare/cli/trace.py src/filare/cli/graph.py`
Expected: 0 errors (pyright `basic` mode per pyproject).

Smoke-test the real commands end to end:

```bash
uv run filare check tests/fixtures/graph/motor_demo.yml
uv run filare trace net PHASE_U tests/fixtures/graph/motor_demo.yml
uv run filare graph export tests/fixtures/graph/motor_demo.yml | head -30
uv run filare check examples/demo01.yml --fail-on never
```

Expected: first three print findings/net/JSON for the fixture; the last one runs cleanly on an untouched legacy example (warnings about unconnected pins are fine — exit 0 with `--fail-on never`).

- [ ] **Step 5: Commit**

```bash
git add docs/features/graph/design-graph-and-checks.md docs/syntax.md CHANGELOG.md
git commit -m "docs(graph): document design graph, check/trace/export commands"
```

---

## Self-Review Checklist (run after implementation)

1. **Spec coverage:** device concept ✔ (Task 6 devices), connector/cavity/wire/crimp linkage ✔ (Tasks 2/4/6), signals + nets + tracing ✔ (Tasks 5/9), gauge-vs-contact validation ✔ (Tasks 2/7/8), viewer contract ✔ (Task 10), backward compat ✔ (optional fields; Task 3 keeps `build_harness_from_files` behavior identical; Task 11 smoke-tests demo01.yml).
2. **No golden-output drift:** nothing under `src/filare/render/` or `src/filare/templates/` was touched; `uv run pytest` (Task 11) proves it.
3. **Type consistency:** `load_design_graph_from_files` (Tasks 6/8/9/10), `run_checks`/`CheckReport` (Tasks 7/8), `derive_nets` (Tasks 5/6), `GaugeValue.from_any` (Tasks 1/2/6) — signatures match across tasks.
