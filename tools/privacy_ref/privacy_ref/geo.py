"""Geometry for the privacy reference model: the distance formula, the bundle and the
track graph (SPEC.md section 2). Written for clarity, not speed."""

from __future__ import annotations

import heapq
import json
import math
from dataclasses import dataclass, field

A_WGS84 = 6378137.0
E2_WGS84 = 0.00669437999014
JUNCTION_WAY_M = 50.0  # how far to each side a line's direction at a junction is taken


def scales(lat_mid_deg: float) -> tuple[float, float]:
    """Metres per degree of longitude (kx) and latitude (ky) at a latitude."""
    phi = math.radians(lat_mid_deg)
    w = 1.0 - E2_WGS84 * math.sin(phi) ** 2
    ky = A_WGS84 * (1.0 - E2_WGS84) / w ** 1.5 * math.pi / 180.0
    kx = A_WGS84 / math.sqrt(w) * math.cos(phi) * math.pi / 180.0
    return kx, ky


def project_on_segment(lat, lon, lat_a, lon_a, lat_b, lon_b):
    """Return (d, t) of a point against segment A-B with the SPEC formula."""
    kx, ky = scales((lat_a + lat_b) / 2.0)
    x, y = (lon - lon_a) * kx, (lat - lat_a) * ky
    bx, by = (lon_b - lon_a) * kx, (lat_b - lat_a) * ky
    bb = bx * bx + by * by
    t = 0.0 if bb == 0.0 else min(1.0, max(0.0, (x * bx + y * by) / bb))
    dx, dy = x - t * bx, y - t * by
    return math.sqrt(dx * dx + dy * dy), t


def point_distance(p, q):
    """Straight distance in metres between two points (lat, lon), by the SPEC formula."""
    kx, ky = scales((p[0] + q[0]) / 2.0)
    dx, dy = (q[1] - p[1]) * kx, (q[0] - p[0]) * ky
    return math.sqrt(dx * dx + dy * dy)


def add_up(values) -> float:
    """The plain sum in doubles, from left to right. Python's own `sum` corrects its rounding
    since 3.12, so its last bit can differ from that of a loop on the phones."""
    total = 0.0
    for v in values:
        total += v
    return total


def sign(x: float) -> int:
    return 1 if x > 0 else (-1 if x < 0 else 0)


@dataclass
class Line:
    id: str
    index: int
    length_m: float
    verts: list  # [lon, lat, m]
    tunnels: list  # [from_m, to_m]
    min_kx: float = 0.0
    min_ky: float = 0.0
    bbox: tuple = (0.0, 0.0, 0.0, 0.0)  # lat_min, lat_max, lon_min, lon_max

    def distance(self, lat, lon):
        """(d, m) of the nearest point on this line; lower segment index wins ties."""
        best = None
        v = self.verts
        for k in range(len(v) - 1):
            d, t = project_on_segment(lat, lon, v[k][1], v[k][0], v[k + 1][1], v[k + 1][0])
            if best is None or d < best[0]:
                best = (d, v[k][2] + t * (v[k + 1][2] - v[k][2]))
        return best

    def lower_bound(self, lat, lon):
        lat_min, lat_max, lon_min, lon_max = self.bbox
        dlat = max(lat_min - lat, 0.0, lat - lat_max)
        dlon = max(lon_min - lon, 0.0, lon - lon_max)
        return math.hypot(dlat * self.min_ky, dlon * self.min_kx)

    def point_at(self, m):
        """(lat, lon) of chainage m: the lowest segment with m_k <= m <= m_k+1."""
        v = self.verts
        m = min(max(m, v[0][2]), v[-1][2])
        for k in range(len(v) - 1):
            if v[k][2] <= m <= v[k + 1][2]:
                span = v[k + 1][2] - v[k][2]
                t = 0.0 if span == 0 else (m - v[k][2]) / span
                return (v[k][1] + t * (v[k + 1][1] - v[k][1]),
                        v[k][0] + t * (v[k + 1][0] - v[k][0]))
        raise ValueError("chainage outside line")

    def portals(self, rng):
        return [e for e in rng if e > 1.0 and e < self.length_m - 1.0]

    def tunnel_interior(self, m, portal_m):
        for rng in self.tunnels:
            if rng[0] <= m <= rng[1]:
                ps = self.portals(rng)
                if all(abs(m - p) > portal_m for p in ps):
                    return True
        return False

    def tunnel_lengths(self, m1, m2):
        """The length inside each tunnel range between two chainages, in bundle order."""
        lo, hi = min(m1, m2), max(m1, m2)
        return [max(0.0, min(hi, r[1]) - max(lo, r[0])) for r in self.tunnels]


@dataclass
class Station:
    id: str
    index: int
    underground: bool
    on: list  # dicts: line, m, zone_m


@dataclass
class Bundle:
    geom_version: str
    lines: list
    by_id: dict
    stations: list
    junctions: list  # (line_a, m_a, line_b, m_b)
    nodes: dict = field(default_factory=dict)  # line id -> sorted list of m

    @staticmethod
    def load(path):
        with open(path, encoding="utf-8") as f:
            return Bundle.from_json(json.load(f))

    @staticmethod
    def from_json(b):
        lines = []
        for i, l in enumerate(b["lines"]):
            line = Line(l["id"], i, float(l["length_m"]), l["v"], l.get("tunnels_m", []))
            lats = [p[1] for p in line.verts]
            lons = [p[0] for p in line.verts]
            line.bbox = (min(lats), max(lats), min(lons), max(lons))
            ks = [scales((line.verts[k][1] + line.verts[k + 1][1]) / 2)
                  for k in range(len(line.verts) - 1)]
            line.min_kx = min(k[0] for k in ks)
            line.min_ky = min(k[1] for k in ks)
            lines.append(line)
        by_id = {l.id: l for l in lines}
        stations = [Station(s["id"], i, bool(s["underground"]), s["on"])
                    for i, s in enumerate(b["stations"])]
        junctions = [(j["a"], float(j["a_m"]), j["b"], float(j["b_m"])) for j in b["junctions"]]
        bundle = Bundle(b["geom_version"], lines, by_id, stations, junctions)
        for l in lines:
            ms = {l.verts[0][2], l.verts[-1][2]}
            for a, am, bb, bm in junctions:
                if a == l.id:
                    ms.add(am)
                if bb == l.id:
                    ms.add(bm)
            bundle.nodes[l.id] = sorted(ms)
        return bundle

    def same_place(self, groups):
        """The bundle as the filter sees it (SPEC.md F6, same place): the stations of
        each group in `f6_same_place` are one station. It takes the id listed first, the
        bundle position of its earliest member and the `on` entries of all members in
        bundle order. Ids the bundle lacks are skipped, so the list is harmless once the
        geometry gives such a place one id. The view shares the track caches."""
        key = tuple(tuple(g) for g in groups)
        views = self.__dict__.setdefault("_same_place", {})
        if key in views:
            return views[key]
        alias = {}
        for g in groups:
            present = [sid for sid in g if any(st.id == sid for st in self.stations)]
            for sid in present[1:]:
                alias[sid] = present[0]
        if not alias:
            views[key] = self
            return self
        merged, order = {}, []
        for st in self.stations:
            sid = alias.get(st.id, st.id)
            if sid not in merged:
                merged[sid] = Station(sid, len(order), st.underground, [])
                order.append(sid)
            merged[sid].on.extend(dict(on) for on in st.on)
            merged[sid].underground = merged[sid].underground or st.underground
        view = Bundle(self.geom_version, self.lines, self.by_id, [merged[sid] for sid in order],
                      self.junctions, self.nodes)
        view.__dict__["_near_cache"] = self.__dict__.setdefault("_near_cache", {})
        views[key] = view
        return view

    # ---- nearest track -------------------------------------------------------
    def nearest(self, lat, lon):
        """(d, line_id, m) of the nearest track; earlier line wins ties. Results are
        cached by coordinates; the cache only saves time."""
        key = (lat, lon)
        cache = self.__dict__.setdefault("_near_cache", {})
        if key not in cache:
            if len(cache) > 500000:
                cache.clear()
            cache[key] = self._nearest(lat, lon)
        return cache[key]

    def _nearest(self, lat, lon):
        best = None
        for line in self.lines:
            if best is not None and line.lower_bound(lat, lon) > best[0]:
                continue
            d, m = line.distance(lat, lon)
            if best is None or d < best[0]:
                best = (d, line.id, m)
        return best

    def latlon(self, pos):
        return self.by_id[pos[0]].point_at(pos[1])

    # ---- track graph -----------------------------------------------------------
    def _neighbours(self, node, extra):
        line, m = node
        ms = sorted(set(self.nodes[line]) | extra.get(line, set()))
        i = ms.index(m)
        out = []
        if i > 0:
            out.append(((line, ms[i - 1]), m - ms[i - 1]))
        if i + 1 < len(ms):
            out.append(((line, ms[i + 1]), ms[i + 1] - m))
        for a, am, b, bm in self.junctions:
            if a == line and am == m:
                out.append(((b, bm), 0.0))
            if b == line and bm == m:
                out.append(((a, am), 0.0))
        return out

    def _key(self, node):
        return (self.by_id[node[0]].index, node[1])

    def shortest(self, start, targets, first_dir=0, max_len=math.inf):
        """Shortest path from start to each target position. first_dir +1 or -1 forces the
        first move along the start line. Returns {target: (length, stretches)}."""
        return {tgt: (length, _stretches(visits))
                for tgt, (length, visits) in self._paths(start, targets, first_dir, max_len).items()}

    def _paths(self, start, targets, first_dir=0, max_len=math.inf):
        """Dijkstra. Returns {target: (length, visits)}: a visit (line, from_m, to_m) for
        every line the path is on, in travel order, also one of length zero."""
        extra = {}
        for line, m in [start] + list(targets):
            extra.setdefault(line, set()).add(m)
        dist = {start: 0.0}
        prev = {}
        heap = [(0.0, self._key(start), start)]
        done = set()
        while heap:
            d, _, node = heapq.heappop(heap)
            if node in done or d > max_len:
                continue
            done.add(node)
            nbrs = self._neighbours(node, extra)
            if node == start and first_dir != 0:
                nbrs = [(n, w) for n, w in nbrs
                        if n[0] == start[0] and sign(n[1] - start[1]) == first_dir]
            for nxt, w in nbrs:
                nd = d + w
                if nd < dist.get(nxt, math.inf):
                    dist[nxt] = nd
                    prev[nxt] = node
                    heapq.heappush(heap, (nd, self._key(nxt), nxt))
        out = {}
        for tgt in targets:
            if tgt in dist and dist[tgt] <= max_len and (tgt != start or first_dir == 0):
                out[tgt] = (dist[tgt], self._visits(start, tgt, prev))
        return out

    @staticmethod
    def _visits(start, tgt, prev):
        nodes = [tgt]
        while nodes[-1] != start:
            nodes.append(prev[nodes[-1]])
        nodes.reverse()
        visits = []
        for line, m in nodes:
            if visits and visits[-1][0] == line:
                visits[-1] = (line, visits[-1][1], m)
            else:
                visits.append((line, m, m))
        return visits

    def step(self, a, b):
        """Step from position a to b: (length, stretches, visits) or None. The visits are
        the lines of the step in travel order (Progress P); the stretches are those of
        them that have a length."""
        if a[0] == b[0]:
            visits = [(a[0], a[1], b[1])]
            return abs(b[1] - a[1]), _stretches(visits), visits
        res = self._paths(a, [b]).get(b)
        if res is None:
            return None
        length, visits = res
        return length, _stretches(visits), visits

    # ---- junctions ---------------------------------------------------------------
    def junction_sign(self, line_a, m_a, line_b, m_b):
        """+1 when the chainages of two lines rise the same way through their junction,
        -1 when they rise opposite ways (SPEC.md, Progress P), for travel either way over it.
        The scales are those at the junction's `a_m` on its line a, whichever line comes first here."""
        signs = self.__dict__.setdefault("_signs", {})
        if not signs:
            for a, am, b, bm in self.junctions:  # listed twice, once each way: the later entry counts
                kx, ky = scales(self.latlon((a, am))[0])
                (ax, ay), (bx, by) = self._way(a, am, kx, ky), self._way(b, bm, kx, ky)
                signs[a, am, b, bm] = signs[b, bm, a, am] = 1 if ax * bx + ay * by >= 0 else -1
        return signs[line_a, m_a, line_b, m_b]

    def _way(self, line_id, m, kx, ky):
        """The way line_id's chainage rises at m: from 50 m before to 50 m after it."""
        line = self.by_id[line_id]
        lat1, lon1 = line.point_at(m - JUNCTION_WAY_M)
        lat2, lon2 = line.point_at(m + JUNCTION_WAY_M)
        return (lon2 - lon1) * kx, (lat2 - lat1) * ky


def _stretches(visits):
    return [v for v in visits if v[2] != v[1]]


def along(pieces, s, start=None):
    """Position at distance s along a list of pieces (start when there are none)."""
    if not pieces:
        return start
    for line, m1, m2 in pieces:
        span = abs(m2 - m1)
        if s <= span:
            return (line, m1 + sign(m2 - m1) * s)
        s -= span
    line, _, m2 = pieces[-1]
    return (line, m2)


def pieces_tunnel_length(bundle, pieces):
    return add_up(x for l, m1, m2 in pieces for x in bundle.by_id[l].tunnel_lengths(m1, m2))
