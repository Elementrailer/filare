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
