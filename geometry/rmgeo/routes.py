"""Rider-facing routes as ordered parts of infrastructure lines."""

from __future__ import annotations

from .chainage import LineRef
from .line_router import route_stops
from .snap import Snapper
from .track_graph import EdgeLocator

# Runs shorter than this are crossings or the vertex that touches a junction.
MIN_PART_M = 300.0


def route_parts(g, routes: list[dict], placed: dict, refs: dict[str, LineRef]) -> list[dict]:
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
        out.append({
            **route,
            "parts": [{"line_id": p["line_id"], "km_from": round(p["m_from"] / 1000, 3),
                       "km_to": round(p["m_to"] / 1000, 3)} for p in merged],
            "nodes_off_lines": off,
            "length_km": round(sum(abs(p["m_to"] - p["m_from"]) for p in merged) / 1000, 2),
        })
    return out
