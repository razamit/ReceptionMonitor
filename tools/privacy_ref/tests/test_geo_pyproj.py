"""The SPEC distance formula against pyproj's WGS84 geodesic over the whole bundle."""

import math
import random

from pyproj import Geod

from privacy_ref.geo import Bundle, project_on_segment, scales
from privacy_ref.paths import bundle_path

GEOD = Geod(ellps="WGS84")


def _segments():
    b = Bundle.load(bundle_path())
    for line in b.lines:
        for a, c in zip(line.verts, line.verts[1:]):
            yield line, a, c


def test_segment_lengths_match_geodesic():
    worst = 0.0
    n = 0
    for _, a, c in _segments():
        kx, ky = scales((a[1] + c[1]) / 2)
        plane = math.hypot((c[0] - a[0]) * kx, (c[1] - a[1]) * ky)
        _, _, geo = GEOD.inv(a[0], a[1], c[0], c[1])
        worst = max(worst, abs(plane - geo))
        assert abs(plane - geo) <= 1e-5 * geo + 0.001
        n += 1
    assert n > 1500
    print(f"segments {n}, worst length difference {worst:.4f} m")


def test_point_distances_match_geodesic():
    rng = random.Random(4)
    segs = list(_segments())
    worst = 0.0
    for _ in range(5000):
        _, a, c = rng.choice(segs)
        lat = a[1] + rng.uniform(-0.006, 0.006)
        lon = a[0] + rng.uniform(-0.006, 0.006)
        d, t = project_on_segment(lat, lon, a[1], a[0], c[1], c[0])
        qlat, qlon = a[1] + t * (c[1] - a[1]), a[0] + t * (c[0] - a[0])
        _, _, geo = GEOD.inv(lon, lat, qlon, qlat)
        worst = max(worst, abs(d - geo))
        assert abs(d - geo) <= 2e-4 * geo + 0.01
    print(f"worst point distance difference {worst:.4f} m")


def test_one_flat_projection_would_not_do():
    """Why the formula is per segment: one plane for all of Israel is off by percents."""
    kx_mid, ky_mid = scales(31.5)
    worst = 0.0
    for _, a, c in _segments():
        plane = math.hypot((c[0] - a[0]) * kx_mid, (c[1] - a[1]) * ky_mid)
        _, _, geo = GEOD.inv(a[0], a[1], c[0], c[1])
        if geo > 100:
            worst = max(worst, abs(plane - geo) / geo)
    assert worst > 0.01


def test_bundle_chainage_close_to_formula():
    """Chainage comes from the full resolution track in EPSG:2039 and the bundle is
    simplified at 3 m, so a segment's chainage span is its chord plus the bulge of the
    track it replaced (about 24 / L m for a 3 m bulge over L m), never much less."""
    worst = 0.0
    for _, a, c in _segments():
        kx, ky = scales((a[1] + c[1]) / 2)
        plane = math.hypot((c[0] - a[0]) * kx, (c[1] - a[1]) * ky)
        if plane > 50:
            excess = (c[2] - a[2]) - plane
            worst = max(worst, abs(excess))
            assert -0.001 * plane - 0.2 <= excess <= 24 / plane + 0.002 * plane + 0.5
    print(f"worst chainage minus chord {worst:.3f} m")
