"""Coordinate transforms between WGS84 and Israel TM Grid (EPSG:2039)."""

from __future__ import annotations

from pyproj import Transformer

_TO_ITM = Transformer.from_crs("EPSG:4326", "EPSG:2039", always_xy=True)
_TO_WGS = Transformer.from_crs("EPSG:2039", "EPSG:4326", always_xy=True)


def to_itm(lon: float, lat: float) -> tuple[float, float]:
    return _TO_ITM.transform(lon, lat)


def to_wgs(x: float, y: float) -> tuple[float, float]:
    """Return (lon, lat)."""
    return _TO_WGS.transform(x, y)


def coords_to_itm(coords):
    xs, ys = _TO_ITM.transform([c[0] for c in coords], [c[1] for c in coords])
    return list(zip(xs, ys))


def coords_to_wgs(coords):
    lons, lats = _TO_WGS.transform([c[0] for c in coords], [c[1] for c in coords])
    return list(zip(lons, lats))
