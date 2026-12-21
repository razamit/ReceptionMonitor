"""Snap a position to the nearest line centreline (plan F2 and F8)."""

from __future__ import annotations

from shapely.geometry import Point
from shapely.strtree import STRtree

from .chainage import LineRef
from .projection import to_itm, to_wgs

STICKY_M = 15.0


class Snapper:
    def __init__(self, refs: dict[str, LineRef]) -> None:
        self.refs = refs
        self.ids = list(refs)
        self.tree = STRtree([refs[i].geom for i in self.ids])

    def candidates(self, x: float, y: float, within_m: float) -> list[tuple[float, str]]:
        idx = self.tree.query(Point(x, y), predicate="dwithin", distance=within_m)
        out = [(self.refs[self.ids[i]].geom.distance(Point(x, y)), self.ids[i]) for i in idx]
        return sorted(out)

    def snap(self, lon: float, lat: float, prev_line: str | None = None,
             max_m: float = 1000.0) -> dict | None:
        """Return line_id, km, distance and the snapped lon/lat, or None when no line
        lies within max_m. Stays on prev_line unless another line is 15 m closer."""
        x, y = to_itm(lon, lat)
        cands = self.candidates(x, y, max_m)
        if not cands:
            return None
        best_d, best = cands[0]
        if prev_line is not None:
            for d, lid in cands:
                if lid == prev_line and d - best_d < STICKY_M:
                    best_d, best = d, lid
                    break
        ref = self.refs[best]
        m, dist = ref.project(x, y)
        slon, slat = to_wgs(*ref.point_at(m))
        return {"line_id": best, "km": m / 1000, "dist_m": dist,
                "lon": slon, "lat": slat, "segment_id": f"{best}-{int(m // 1000)}"}
