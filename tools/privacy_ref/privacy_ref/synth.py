"""Helpers shared by the unit tests and the generator: a synthetic straight-track
bundle, points beside a line, and a tick builder."""

from __future__ import annotations

import math

from .geo import scales

T0_WALL_MS = 1797919200000  # 2026-12-22 08:00 Israel time (UTC+2)


def straight_bundle(geom_version="synthetic.1", tunnel_from=50000.0, length_km=60):
    """One straight line 's' going north from 31.0 N along 35.0 E, vertices every
    0.009 degrees, chainage by the SPEC formula. A short tunnel at km 25 to 26 and one
    from tunnel_from to the line end; stations A (km 1), D (km 7), B (km 30), C (km 40)
    and the underground terminus U (km 58).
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
        "stations": [st("A", "s", 1000.0), st("D", "s", 7000.0), st("B", "s", 30000.0), st("C", "s", 40000.0),
                     st("U", "s", 58000.0, True), st("T", "t", 15000.0)],
        "junctions": [{"a": "s", "a_m": 20000.0, "b": "t", "b_m": 0.0},
                      {"a": "t", "a_m": 0.0, "b": "s", "b_m": 20000.0}],
    }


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
