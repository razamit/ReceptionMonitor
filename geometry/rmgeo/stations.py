"""Stations on lines: chainage, platform range and zone (plan section 6 and F6)."""

from __future__ import annotations

import math

from .chainage import LineRef
from .line_router import feature_point

ON_LINE_MAX_M = 150.0
# A station that is not a listed stop of a line is placed on it only when this close,
# so a station on a parallel line nearby does not get a zone on the wrong line.
NOT_A_STOP_MAX_M = 40.0
END_OFFSET_MAX_M = 40.0
PLATFORM_SEARCH_M = 400.0
PLATFORM_LINE_MAX_M = 30.0
NO_PLATFORM_HALF_M = 150.0
ZONE_MARGIN_M = 300.0
# Platforms longer than this belong to more than one station or are mapped badly.
MAX_PLATFORM_RANGE_M = 600.0


def _platform_points(platforms) -> list[dict]:
    from .projection import to_itm

    out = []
    for p in platforms:
        pts = [to_itm(lon, lat) for lon, lat in p["coords"]]
        out.append({"id": p["id"], "centroid": feature_point(p), "pts": pts})
    return out


def _nearest_station(point, placed) -> str:
    return min(placed, key=lambda s: math.hypot(placed[s]["x"] - point[0],
                                                 placed[s]["y"] - point[1]))


def place_on_lines(placed: dict, refs: dict[str, LineRef], platforms,
                   stops: dict[str, set] | None = None) -> list[dict]:
    """One record per (station, line) pair where the station lies within 150 m and is
    a listed stop of the line, or lies within 40 m of it."""
    plats = _platform_points(platforms)
    owner = {p["id"]: _nearest_station(p["centroid"], placed) for p in plats}
    out = []
    for sid, st in placed.items():
        for lid, ref in refs.items():
            m, dist = ref.project(st["x"], st["y"])
            if dist > ON_LINE_MAX_M:
                continue
            is_stop = stops is None or sid in stops.get(lid, ())
            if not is_stop and dist > NOT_A_STOP_MAX_M:
                continue
            at_end = m <= 1.0 or m >= ref.length_m - 1.0
            if at_end and dist > END_OFFSET_MAX_M:
                # The station lies beyond the end of this line, on the line it joins.
                continue
            lo, hi, used = m, m, 0
            for p in plats:
                if owner[p["id"]] != sid:
                    continue
                if math.hypot(p["centroid"][0] - st["x"], p["centroid"][1] - st["y"]) > PLATFORM_SEARCH_M:
                    continue
                proj = [ref.project(x, y) for x, y in p["pts"]]
                if min(d for _, d in proj) > PLATFORM_LINE_MAX_M:
                    continue
                used += 1
                lo = min(lo, min(k for k, _ in proj))
                hi = max(hi, max(k for k, _ in proj))
            source = "platforms"
            if used == 0 or hi - lo > MAX_PLATFORM_RANGE_M:
                lo, hi, source = m - NO_PLATFORM_HALF_M, m + NO_PLATFORM_HALF_M, "default_150m"
            lo, hi = max(lo, 0.0), min(hi, ref.length_m)
            out.append({
                "station_id": sid,
                "line_id": lid,
                "km": m,
                "offset_m": dist,
                "platform_m": [lo, hi],
                "platform_source": source,
                "platform_count": used,
            })
    return out


def assign_zones(on_lines: list[dict], refs: dict[str, LineRef]) -> list[str]:
    """Zone = platform range plus 300 m each side, clipped to the line. Where two
    zones on one line would overlap, both stop at the midpoint between the platform
    ranges. Returns notes about every clipped pair."""
    notes = []
    by_line: dict[str, list[dict]] = {}
    for rec in on_lines:
        by_line.setdefault(rec["line_id"], []).append(rec)
    for lid, recs in by_line.items():
        recs.sort(key=lambda r: r["km"])
        length = refs[lid].length_m
        for r in recs:
            r["zone_m"] = [max(0.0, r["platform_m"][0] - ZONE_MARGIN_M),
                           min(length, r["platform_m"][1] + ZONE_MARGIN_M)]
            r["zone_clipped"] = False
        for a, b in zip(recs, recs[1:]):
            if a["zone_m"][1] > b["zone_m"][0]:
                mid = (a["platform_m"][1] + b["platform_m"][0]) / 2
                a["zone_m"][1] = mid
                b["zone_m"][0] = mid
                a["zone_clipped"] = b["zone_clipped"] = True
                notes.append(f"{lid}: zones of {a['station_id']} and {b['station_id']} "
                             f"meet at km {mid / 1000:.3f}")
    return notes


def in_ranges(m: float, ranges) -> bool:
    return any(a <= m <= b for a, b in ranges)


def underground_reach(ref: LineRef, station_m: float, tunnels, max_total_m=20000.0,
                      max_open_m=3000.0, step_m=10.0) -> list[dict]:
    """F7 reach from an underground station, in each direction the line goes.

    Walks outward and reports the first portal (where open track starts), the open and
    tunnel length met, and the reach: the farthest point within max_total_m whose
    track back to the station holds at most max_open_m of open track."""
    out = []
    for sign in (-1, 1):
        limit = station_m if sign < 0 else ref.length_m - station_m
        if limit < step_m:
            continue
        open_m, first_portal, reach = 0.0, None, 0.0
        d = 0.0
        while d + step_m <= min(limit, max_total_m):
            mid = station_m + sign * (d + step_m / 2)
            if not in_ranges(mid, tunnels):
                if first_portal is None:
                    first_portal = d
                open_m += step_m
            if open_m > max_open_m:
                break
            d += step_m
            reach = d
        out.append({
            "direction": "down" if sign < 0 else "up",
            "first_portal_m": None if first_portal is None else round(first_portal),
            "reach_m": round(reach),
            "open_m_within_reach": round(min(open_m, max_open_m)),
            "available_m": round(min(limit, max_total_m)),
        })
    return out
