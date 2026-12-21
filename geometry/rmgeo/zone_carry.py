"""Carry station zones across junctions onto the adjoining line (finding 2 of the W02
review). A zone is the platform plus 300 m of track. Where a line ends inside a
station's zone on another line, or a platform runs past a line end, the zone goes on
along the line that continues from the junction."""

from __future__ import annotations

import math

from .chainage import LineRef
from .stations import PLATFORM_LINE_MAX_M, ZONE_MARGIN_M, _nearest_station, _platform_points

JUNCTION_KM_SLACK_M = 1.0  # junction km values carry 3 decimals


def _platform_reach_on(ref: LineRef, end_m: float, pts_by_station: dict, sid: str) -> float:
    """How far the station's platforms run along `ref` from the line end `end_m`."""
    reach = 0.0
    for pts in pts_by_station.get(sid, []):
        for x, y in pts:
            m, d = ref.project(x, y)
            if d <= PLATFORM_LINE_MAX_M:
                reach = max(reach, abs(m - end_m))
    return reach


def _gap(rec: dict, m: float) -> float:
    lo, hi = rec["platform_m"]
    return max(lo - m, m - hi, 0.0)


def carry_zones(on_lines: list[dict], refs: dict[str, LineRef], junctions: list[dict],
                placed: dict, platforms) -> list[str]:
    """Adds or widens records on the line whose end is at a junction. Carried records
    have platform_source "carried" and name the line they came from. A carried zone
    never enters another station's zone on the same line. Returns notes."""
    plats = _platform_points(platforms)
    pts_by_station: dict[str, list] = {}
    for p in plats:
        pts_by_station.setdefault(_nearest_station(p["centroid"], placed), []).append(p["pts"])
    notes = []
    for j in junctions:
        lid, oid = j["line_id"], j["other_line_id"]
        ref = refs[lid]
        end_m = 0.0 if j["km"] == 0 else ref.length_m
        other_m = j["other_km"] * 1000
        for rec in [r for r in on_lines if r["line_id"] == oid]:
            lo, hi = rec["zone_m"]
            if not (lo - JUNCTION_KM_SLACK_M <= other_m <= hi + JUNCTION_KM_SLACK_M):
                continue
            sid = rec["station_id"]
            gap = _gap(rec, other_m)
            if gap > JUNCTION_KM_SLACK_M:  # junction km values are rounded to 1 m
                reach = ZONE_MARGIN_M - gap
            else:
                # The junction is on the platform: platforms may run on along this line.
                reach = _platform_reach_on(ref, end_m, pts_by_station, sid) + ZONE_MARGIN_M
            reach = min(reach, ref.length_m)
            if reach <= 0:
                continue
            zone = [0.0, reach] if end_m == 0 else [ref.length_m - reach, ref.length_m]
            st = placed[sid]
            offset = math.hypot(*(a - b for a, b in zip(ref.point_at(end_m), (st["x"], st["y"]))))
            _apply(on_lines, lid, sid, oid, end_m, offset, zone, notes)
    return notes


def _apply(on_lines, lid, sid, oid, end_m, offset, zone, notes) -> None:
    others = [r for r in on_lines if r["line_id"] == lid and r["station_id"] != sid]
    for r in others:
        olo, ohi = r["zone_m"]
        if end_m == 0 and olo < zone[1] and ohi > zone[0]:
            zone[1] = max(zone[0], olo)
        elif end_m > 0 and ohi > zone[0] and olo < zone[1]:
            zone[0] = min(zone[1], ohi)
    if zone[1] - zone[0] <= 0:
        return
    own = [r for r in on_lines if r["line_id"] == lid and r["station_id"] == sid]
    if own:
        r = own[0]
        new = [min(r["zone_m"][0], zone[0]), max(r["zone_m"][1], zone[1])]
        if new != r["zone_m"]:
            r["zone_m"] = new
            r.setdefault("carried_from", oid)
            notes.append(f"{lid}: zone of {sid} widened from {oid} to "
                         f"km {new[0] / 1000:.3f} to {new[1] / 1000:.3f}")
        return
    on_lines.append({
        "station_id": sid, "line_id": lid, "km": end_m, "offset_m": offset,
        "platform_m": [end_m, end_m], "platform_source": "carried",
        "platform_count": 0, "zone_m": zone, "zone_clipped": False, "carried_from": oid,
    })
    notes.append(f"{lid}: zone of {sid} carried from {oid}, "
                 f"km {zone[0] / 1000:.3f} to {zone[1] / 1000:.3f}")
