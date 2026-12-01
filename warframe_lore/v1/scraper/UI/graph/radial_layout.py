"""Radial sector hub layout for semantic knowledge graphs (zero overlap)."""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

_SECTOR_ORDER = ("Person", "Location", "Faction", "Timeline", "Concept")


def radial_hub_positions(graph: dict[str, Any]) -> dict[str, tuple[float, float]]:
    """Place semantic nodes in angular sectors with high-degree hubs near center."""
    nodes = list(graph.get("nodes", []))
    if not nodes:
        return {}
    if len(nodes) == 1:
        return {str(nodes[0]["id"]): (0.0, 0.0)}

    by_kind: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for node in nodes:
        by_kind[str(node.get("kind", "Concept"))].append(node)

    ordered_kinds = [k for k in _SECTOR_ORDER if k in by_kind]
    ordered_kinds.extend(k for k in sorted(by_kind) if k not in ordered_kinds)

    total = len(nodes)
    positions: dict[str, tuple[float, float]] = {}
    angle_cursor = -math.pi / 2.0

    for kind in ordered_kinds:
        group = sorted(
            by_kind[kind],
            key=lambda n: (
                -int(n.get("degree", 0)),
                -int((n.get("attrs") or {}).get("mentions", 0)),
                str(n.get("label", "")),
            ),
        )
        share = max(0.14, len(group) / total)
        span = share * 2.0 * math.pi
        pad = min(0.12, span * 0.1)
        start_angle = angle_cursor + pad
        usable_span = max(0.1, span - 2.0 * pad)
        angle_cursor += span

        idx = 0
        ring = 0
        while idx < len(group):
            radius = 155.0 + ring * 145.0
            arc_len = radius * usable_span
            capacity = max(1, int(arc_len // 150.0))
            chunk = group[idx : idx + capacity]
            count = len(chunk)
            for slot, node in enumerate(chunk):
                frac = (slot + 0.5) / count
                theta = start_angle + frac * usable_span
                positions[str(node["id"])] = (
                    round(math.cos(theta) * radius, 2),
                    round(math.sin(theta) * radius, 2),
                )
            idx += count
            ring += 1
    return positions
