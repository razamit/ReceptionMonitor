"""Helpers shared by the unit tests and the generator: a synthetic straight-track
bundle, points beside a line, and a tick builder."""

from __future__ import annotations

import math

from .geo import point_distance, scales

T0_WALL_MS = 1797919200000  # 2026-12-22 08:00 Israel time (UTC+2)


def straight_bundle(geom_version="synthetic.1", tunnel_from=50000.0, length_km=60, c_m=40000.0):
    """One straight line 's' going north from 31.0 N along 35.0 E, vertices every
    0.009 degrees, chainage by the SPEC formula. A short tunnel at km 25 to 26 and one
    from tunnel_from to the line end; stations A (km 1), D (km 7), B (km 30), C (km 40)
    and the underground terminus U (km 58). c_m moves C (synthetic.2 has it at km 37, so
    that F7 from km 38 does not pass another station's zone).
    A second line 't' leaves 's' at km 20 going east for 20 km (junction at its 0)."""
    verts, lat, m = [], 31.0, 0.0
    while True:
        verts.append([35.0, round(lat, 9), round(m, 6)])
        if m >= length_km * 1000:
            break
        nxt = lat + 0.009
        m += (nxt - lat) * scales((lat + nxt) / 2)[1]
        lat = nxt
    length = verts[-1][2]
    j_lat = None
    for k in range(len(verts) - 1):
        if verts[k][2] <= 20000 <= verts[k + 1][2]:
            t = (20000 - verts[k][2]) / (verts[k + 1][2] - verts[k][2])
            j_lat = verts[k][1] + t * (verts[k + 1][1] - verts[k][1])
    tverts, lon, mt = [], 35.0, 0.0
    kx = scales(j_lat)[0]
    while mt <= 20000:
        tverts.append([round(lon, 9), j_lat, round(mt, 6)])
        lon += 0.01
        mt += 0.01 * kx
    tlen = tverts[-1][2]

    def st(sid, line, mm, under=False):
        return {"id": sid, "he": sid, "en": sid, "underground": under,
                "on": [{"line": line, "m": mm, "zone_m": [mm - 400, min(mm + 400, length)]}]}

    return {
        "format": 1, "geom_version": geom_version, "crs": "EPSG:4326",
        "lines": [
            {"id": "s", "length_m": length, "v": verts, "tunnels_m": [[25000.0, 26000.0], [tunnel_from, length]]},
            {"id": "t", "length_m": tlen, "v": tverts, "tunnels_m": []},
        ],
        "stations": [st("A", "s", 1000.0), st("D", "s", 7000.0), st("B", "s", 30000.0), st("C", "s", c_m),
                     st("U", "s", 58000.0, True), st("T", "t", 15000.0)],
        "junctions": [{"a": "s", "a_m": 20000.0, "b": "t", "b_m": 0.0},
                      {"a": "t", "a_m": 0.0, "b": "s", "b_m": 20000.0}],
    }


def junction_bundle(geom_version):
    """straight_bundle with an underground station V on 't', 4 km past the junction, and a tunnel
    on 't' from 800 m to its end: a run of F7 from 's' to V goes over the junction, from either
    side. On the real bundle no F7 path crosses one."""
    b = straight_bundle(geom_version)
    t = next(x for x in b["lines"] if x["id"] == "t")
    t["tunnels_m"] = [[800.0, t["length_m"]]]
    b["stations"].append({"id": "V", "he": "V", "en": "V", "underground": True,
                          "on": [{"line": "t", "m": 4000.0, "zone_m": [3600.0, 4400.0]}]})
    return b


def many_tunnels_bundle(geom_version):
    """An equator line with the underground station W at km 1.5, C at km 40 and five tunnels between W
    and km 12.5. They cover 8,000.0 m of that way, so it is 3,000 m open. In doubles that depends on how
    the five lengths are added: from left to right the open length comes out just above 3,000."""
    b = equator_bundle(geom_version)
    b["lines"][0]["tunnels_m"] = [[1500.0, 2638.9], [3316.7, 5753.3], [6092.3, 7273.7], [7863.2, 9236.9],
                                  [10630.6, 12500.0]]
    b["stations"] = [{"id": sid, "he": sid, "en": sid, "underground": under,
                      "on": [{"line": "s", "m": mm, "zone_m": [mm - 400, mm + 400]}]}
                     for sid, mm, under in (("W", 1500.0, True), ("B", 30000.0, False), ("C", 40000.0, False))]
    return b


def square_junction_bundle(geom_version):
    """Two lines that meet at a right angle, for the latitude of the junction sign: 's' runs north-east,
    't' south-east from a point 100 m north of the junction's point on 's'. The sign is +1 at the latitude
    of the point on 's', and would be -1 at the one on 't'. No real junction is like this."""
    lat0, lon0, step = 31.0, 35.0, 0.01
    kx, ky = scales(lat0)
    t_lat = lat0 + 100.0 / ky
    kx_t, ky_t = scales(t_lat)
    slope = ky / kx  # degrees east per degree north on 's'
    # degrees south per degree east on 't': halfway between those at a right angle by either latitude
    down = slope * ((kx / ky) ** 2 + (kx_t / ky_t) ** 2) / 2

    def line(lid, points):
        out, m = [], 0.0
        for i, (lon, lat) in enumerate(points):
            if i:
                m += point_distance((points[i - 1][1], points[i - 1][0]), (lat, lon))
            out.append([round(lon, 9), round(lat, 9), round(m, 6)])
        return {"id": lid, "length_m": out[-1][2], "v": out, "tunnels_m": []}

    s = line("s", [(lon0 + k * step * slope, lat0 + k * step) for k in range(-14, 21)])
    t = line("t", [(lon0 + k * step, t_lat - k * step * down) for k in range(21)])

    def st(sid, lid, mm):
        return {"id": sid, "he": sid, "en": sid, "underground": False,
                "on": [{"line": lid, "m": mm, "zone_m": [mm - 400, mm + 400]}]}
    return {"format": 1, "geom_version": geom_version, "crs": "EPSG:4326", "lines": [s, t],
            "stations": [st("A", "s", 8000.0), st("T", "t", 12000.0)],
            "junctions": [{"a": "s", "a_m": s["v"][14][2], "b": "t", "b_m": 0.0}]}


def beside(bundle, line_id, m, lateral_m):
    """Point at chainage m on a line, moved lateral_m to the left of the direction of
    increasing m, measured in the SPEC plane of that segment."""
    line = bundle.by_id[line_id]
    v = line.verts
    k = max(i for i in range(len(v) - 1) if v[i][2] <= m) if m > v[0][2] else 0
    k = min(k, len(v) - 2)
    a, b = v[k], v[k + 1]
    kx, ky = scales((a[1] + b[1]) / 2)
    bx, by = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
    norm = math.hypot(bx, by)
    t = (m - a[2]) / (b[2] - a[2])
    x, y = t * bx - by / norm * lateral_m, t * by + bx / norm * lateral_m
    return a[1] + y / ky, a[0] + x / kx


class Ticks:
    """Builds a tick list. Every tick is 5 s after the previous one unless told."""

    def __init__(self, bundle, step_ms=5000):
        self.bundle = bundle
        self.step_ms = step_ms
        self.ticks = []
        self.t = 0

    def _next_t(self, gap_ms=None):
        if self.ticks:
            self.t += self.step_ms if gap_ms is None else gap_ms
        return self.t

    def fix(self, lat, lon, acc=8.0, speed=None, age_ms=0, mock=False, gap_ms=None, fix_t=None):
        t = self._next_t(gap_ms)
        fx = {"lat": lat, "lon": lon, "acc_m": acc,
              "fix_t_ms": t - age_ms if fix_t is None else fix_t, "mock": mock}
        if speed is not None:
            fx["speed_mps"] = speed
        self.ticks.append({"t_ms": t, "fix": fx})
        return len(self.ticks) - 1

    def on(self, line, m, lateral=0.0, **kw):
        lat, lon = beside(self.bundle, line, m, lateral)
        return self.fix(lat, lon, **kw)

    def none(self, n=1, gap_ms=None):
        for _ in range(n):
            self.ticks.append({"t_ms": self._next_t(gap_ms)})
        return len(self.ticks) - 1

    def ride(self, line, m_from, m_to, speed, lateral=0.0, **kw):
        """Fixes every tick moving at constant speed from m_from to m_to."""
        d = 1 if m_to >= m_from else -1
        m = m_from
        while (m_to - m) * d >= 0:
            self.on(line, m, lateral, speed=speed, **kw)
            m += d * speed * self.step_ms / 1000.0
        return m - d * speed * self.step_ms / 1000.0

    def dwell(self, line, m, n, lateral=0.0, speed=0.0, **kw):
        for _ in range(n):
            self.on(line, m, lateral, speed=speed, **kw)

    def recording(self, geom_version, wall=T0_WALL_MS):
        return {"filter_version": 1, "geom_version": geom_version,
                "wall_ms_at_t0": wall, "ticks": self.ticks}


# ---- exact boundary bundles ---------------------------------------------------------
# On the equator every segment's middle latitude is 0, so sin and cos in the SPEC
# formula are exactly 0 and 1 on every platform. A fix placed exactly at a vertex, moved
# only in latitude, then has d equal to its offset and m equal to the vertex chainage,
# both exact in IEEE doubles. Vertices sit every 20 m at whole chainages, so differences
# of positions are exact too. Cases on these bundles sit exactly on a threshold.

EQ_STEP_M = 20


def equator_bundle(geom_version, tunnel_from=50000.0, c_m=40000.0, length_km=60, extra=()):
    """Line 's' going east along the equator from 35.0 E with stations A, D, E, F, B, C
    and the underground terminus U (km 58). E and F are clipped zones that meet at
    km 10.5, nearer to F's m (meeting point rule). extra: more (id, m, underground)
    stations with 400 m zones, listed after U."""
    kx = scales(0.0)[0]
    n = length_km * 1000 // EQ_STEP_M
    verts = [[35.0 + (k * EQ_STEP_M) / kx, 0.0, float(k * EQ_STEP_M)] for k in range(n + 1)]
    length = verts[-1][2]

    def st(sid, mm, zone=None, under=False):
        z = zone or [mm - 400, min(mm + 400, length)]
        return {"id": sid, "he": sid, "en": sid, "underground": under,
                "on": [{"line": "s", "m": mm, "zone_m": z}]}

    return {
        "format": 1, "geom_version": geom_version, "crs": "EPSG:4326",
        "lines": [{"id": "s", "length_m": length, "v": verts,
                   "tunnels_m": [[25010.0, 26000.0], [tunnel_from, length]]}],
        "stations": [st("A", 1000.0), st("D", 7000.0), st("E", 10000.0, [9600.0, 10500.0]),
                     st("F", 10900.0, [10500.0, 11300.0]), st("B", 30000.0), st("C", c_m),
                     st("U", 58000.0, under=True)] + [st(sid, mm, under=u) for sid, mm, u in extra],
        "junctions": [],
    }


def exact_lat(offset_m):
    """A latitude whose offset from the equator, by the SPEC formula, is exactly
    offset_m metres."""
    ky = scales(0.0)[1]
    lat = offset_m / ky
    for _ in range(64):
        got = (lat - 0.0) * ky
        if got == offset_m:
            return lat
        lat = math.nextafter(lat, math.inf if got < offset_m else -math.inf)
    raise ValueError(f"no exact latitude for {offset_m} m")


def offset_near(offset_m):
    """The latitude next to offset_m / ky and its exact SPEC offset (a double that may
    differ from offset_m in the last bits). For thresholds no latitude hits exactly."""
    ky = scales(0.0)[1]
    lat = offset_m / ky
    return lat, (lat - 0.0) * ky


class EqTicks(Ticks):
    """Ticks on an equator bundle: a fix at a vertex chainage is placed exactly."""

    def on(self, line, m, lateral=0.0, lat=None, **kw):
        """lat, when given, is the latitude to use at the vertex (see offset_near)."""
        if float(m) == round(m) and round(m) % EQ_STEP_M == 0 and lateral >= 0:
            v = self.bundle.by_id[line].verts[int(round(m)) // EQ_STEP_M]
            return self.fix(exact_lat(lateral) if lat is None else lat, v[0], **kw)
        return super().on(line, m, lateral, **kw)
