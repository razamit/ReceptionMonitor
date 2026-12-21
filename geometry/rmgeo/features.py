"""Per-line features: tunnel and bridge ranges with portals, 1 km segments,
junctions between lines."""

from __future__ import annotations

import math

from .chainage import LineRef
from .projection import to_wgs

SEGMENT_M = 1000.0
# OSM splits a tunnel into several ways; gaps shorter than this are joined.
RANGE_JOIN_GAP_M = 30.0
# A line end joins another line when it lies this close to it. The widest real
# junction is a1 km 0 on a HaHagana platform track, 34.1 m from the ayalon centreline
# (2026-12-20 extract); no line end lies 35 m to 120 m from a line it does not join.
JUNCTION_MAX_M = 45.0


def edge_flags(g, nodes: list, key: str) -> list[bool]:
    return [bool(g.edges[a, b][key]) for a, b in zip(nodes, nodes[1:])]


def flag_ranges(ref: LineRef, flags: list[bool]) -> list[tuple[float, float]]:
    """Chainage ranges (metres) where consecutive edges carry the flag."""
    ranges: list[list[float]] = []
    for i, flag in enumerate(flags):
        if not flag:
            continue
        a, b = ref.cum[i], ref.cum[i + 1]
        if ranges and a - ranges[-1][1] <= RANGE_JOIN_GAP_M:
            ranges[-1][1] = b
        else:
            ranges.append([a, b])
    return [(a, b) for a, b in ranges]


def _lonlat(ref: LineRef, m: float) -> list[float]:
    lon, lat = to_wgs(*ref.point_at(m))
    return [round(lon, 6), round(lat, 6)]


def range_records(ref: LineRef, ranges, kind: str) -> list[dict]:
    out = []
    for i, (a, b) in enumerate(ranges):
        rec = {
            "id": f"{ref.line_id}-{kind}-{i + 1}",
            "km_start": round(a / 1000, 3),
            "km_end": round(b / 1000, 3),
            "length_m": round(b - a, 1),
        }
        if kind == "tunnel":
            rec["portals"] = [
                {"km": round(a / 1000, 3), "lonlat": _lonlat(ref, a)},
                {"km": round(b / 1000, 3), "lonlat": _lonlat(ref, b)},
            ]
        out.append(rec)
    return out


def overlap(a0: float, a1: float, ranges) -> float:
    return sum(max(0.0, min(a1, b1) - max(a0, b0)) for b0, b1 in ranges)


def segments(ref: LineRef, tunnels) -> list[dict]:
    out = []
    n = math.ceil(ref.length_m / SEGMENT_M)
    for k in range(n):
        a = k * SEGMENT_M
        b = min((k + 1) * SEGMENT_M, ref.length_m)
        if b - a <= 0:
            continue
        out.append({
            "segment_id": f"{ref.line_id}-{k}",
            "line_id": ref.line_id,
            "km_start": float(k),
            "km_end": round(b / 1000, 3),
            "length_m": round(b - a, 1),
            "tunnel_share": round(overlap(a, b, tunnels) / (b - a), 3),
            "geom_itm": list(ref.piece(a, b).coords),
        })
    return out


def junctions(refs: dict[str, LineRef]) -> list[dict]:
    """Where a line end touches another line. Used for path distance through the
    graph (F4) and the route parts."""
    out = []
    for lid, ref in refs.items():
        for end_m in (0.0, ref.length_m):
            x, y = ref.point_at(end_m)
            for oid, other in refs.items():
                if oid == lid:
                    continue
                om, dist = other.project(x, y)
                if dist <= JUNCTION_MAX_M:
                    out.append({
                        "line_id": lid,
                        "km": round(end_m / 1000, 3),
                        "other_line_id": oid,
                        "other_km": round(om / 1000, 3),
                        "gap_m": round(dist, 1),
                    })
    return out
