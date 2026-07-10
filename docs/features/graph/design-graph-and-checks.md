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
