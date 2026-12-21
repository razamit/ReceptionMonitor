"""Chainage along one line: kilometre positions measured from the line start."""

from __future__ import annotations

import bisect
import math

from shapely.geometry import LineString, Point
from shapely.ops import substring


class LineRef:
    """A line centreline in ITM metres with cumulative distance at each vertex."""

    def __init__(self, line_id: str, coords_itm: list[tuple[float, float]]) -> None:
        if len(coords_itm) < 2:
            raise ValueError(f"line {line_id} has fewer than 2 vertices")
        self.line_id = line_id
        self.coords = [(float(x), float(y)) for x, y in coords_itm]
        self.geom = LineString(self.coords)
        self.cum = [0.0]
        for (x0, y0), (x1, y1) in zip(self.coords, self.coords[1:]):
            self.cum.append(self.cum[-1] + math.hypot(x1 - x0, y1 - y0))

    @property
    def length_m(self) -> float:
        return self.cum[-1]

    def project(self, x: float, y: float) -> tuple[float, float]:
        """Return (chainage in metres, perpendicular distance in metres)."""
        p = Point(x, y)
        return self.geom.project(p), self.geom.distance(p)

    def point_at(self, m: float) -> tuple[float, float]:
        m = min(max(m, 0.0), self.length_m)
        p = self.geom.interpolate(m)
        return p.x, p.y

    def piece(self, m0: float, m1: float) -> LineString:
        return substring(self.geom, max(m0, 0.0), min(m1, self.length_m))

    def vertex_index_at(self, m: float) -> int:
        """Index of the vertex that starts the edge containing chainage m."""
        i = bisect.bisect_right(self.cum, m) - 1
        return min(max(i, 0), len(self.coords) - 2)
