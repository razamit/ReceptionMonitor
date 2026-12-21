"""Rider-facing routes as ordered parts of infrastructure lines."""

from __future__ import annotations

from .chainage import LineRef
from .line_router import route_stops
from .snap import Snapper
from .track_graph import EdgeLocator

# Runs shorter than this are crossings or the vertex that touches a junction.
MIN_PART_M = 300.0


def junction_index(junctions: list[dict]) -> dict[tuple[str, str], tuple[float, float]]:
    """(line a, line b) -> (km on a, km on b) for every junction, both ways round."""
    idx = {}
    for j in junctions:
        a, b = j["line_id"], j["other_line_id"]
        idx.setdefault((a, b), (j["km"], j["other_km"]))
        idx.setdefault((b, a), (j["other_km"], j["km"]))
    return idx


def bridge_parts(parts: list[dict], idx) -> list[dict]:
    """Where two consecutive parts share no junction but both join a third line, put
    the stretch of that third line between them. Sticky snapping can drop such a short
    connecting stretch (lod to rehovot runs over south km 0 to 0.755)."""
    out: list[dict] = []
    for p in parts:
        if out and (out[-1]["line_id"], p["line_id"]) not in idx:
            a, b = out[-1]["line_id"], p["line_id"]
            via = [c for c in {k[1] for k in idx if k[0] == a} if (c, b) in idx]
            if len(via) == 1:
                c = via[0]
                out.append({"line_id": c, "m_from": idx[(c, a)][0] * 1000,
                            "m_to": idx[(c, b)][0] * 1000})
        out.append(p)
    return out


def route_parts(g, routes: list[dict], placed: dict, refs: dict[str, LineRef],
                junctions: list[dict] | None = None) -> list[dict]:
    idx = junction_index(junctions or [])
    locator = EdgeLocator(g)
    snapper = Snapper(refs)
    out = []
    for route in routes:
        path = route_stops(g, locator, route["stops"], placed, extend_ends=False)
        prev = None
        hits = []
        off = 0
        for n in path:
            lon, lat = g.nodes[n]["lon"], g.nodes[n]["lat"]
            s = snapper.snap(lon, lat, prev_line=prev, max_m=50)
            if s is None:
                off += 1
                continue
            prev = s["line_id"]
            hits.append((s["line_id"], s["km"] * 1000))
        parts: list[dict] = []
        for lid, m in hits:
            if parts and parts[-1]["line_id"] == lid:
                parts[-1]["m_to"] = m
            else:
                parts.append({"line_id": lid, "m_from": m, "m_to": m})
        parts = [p for p in parts if abs(p["m_to"] - p["m_from"]) >= MIN_PART_M]
        merged: list[dict] = []
        for p in parts:
            if merged and merged[-1]["line_id"] == p["line_id"]:
                merged[-1]["m_to"] = p["m_to"]
            else:
                merged.append(p)
        merged = bridge_parts(merged, idx)
        out.append({
            **route,
            "parts": [{"line_id": p["line_id"], "km_from": round(p["m_from"] / 1000, 3),
                       "km_to": round(p["m_to"] / 1000, 3)} for p in merged],
            "nodes_off_lines": off,
            "length_km": round(sum(abs(p["m_to"] - p["m_from"]) for p in merged) / 1000, 2),
        })
    return out
