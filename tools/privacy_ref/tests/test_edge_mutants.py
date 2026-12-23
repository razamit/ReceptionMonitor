"""The rides of gen/edge_mutants.py, and the tie rule of the track graph (SPEC.md, "Track
graph"): of two paths of equal length the one that goes over a junction first."""

import random

import pytest

from gen import edge_mutants
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version
from privacy_ref.properties import check_invariants, ni4

GEOM = latest_geom_version()
BUNDLE = Bundle.load(bundle_path(GEOM))


@pytest.mark.parametrize("c", edge_mutants.CASES, ids=[c["id"] for c in edge_mutants.CASES])
def test_mutant_case(c, params):
    rec, _, check = c["build"](BUNDLE, GEOM)
    debug = []
    r = filter_recording(rec, BUNDLE, params, None, debug)
    assert check(r), ([(x["from_station"], x["to_station"]) for x in r["rides"]], r["legs"])
    assert check_invariants(rec, BUNDLE, params, r) == []
    assert ni4(rec, BUNDLE, params, r, debug) == []


def _double_junctions():
    """[(line, first m, second m, other line, first m, second m)]: pairs of lines joined at
    two places the same distance apart on both, so the way between them has two shortest paths."""
    js = BUNDLE.junctions
    return [(a, m1, m2, b, n1, n2) for a, m1, b, n1 in js for a2, m2, b2, n2 in js + [(y, n, x, m) for x, m, y, n in js]
            if (a, b) == (a2, b2) and m1 < m2 and m2 - m1 == n2 - n1]


def _both_ways():
    out = set(_double_junctions())
    out |= {(a, m1, m2, b, n1, n2) for b, n1, n2, a, m1, m2 in out}
    return sorted(out)


def test_the_bundle_has_two_double_junctions():
    assert _both_ways() == [
        ("ayalon", 54218.0, 54222.0, "negev-west", 0.0, 4.0), ("east", 42398.0, 42466.0, "petah-tikva", 0.0, 68.0),
        ("negev-west", 0.0, 4.0, "ayalon", 54218.0, 54222.0), ("petah-tikva", 0.0, 68.0, "east", 42398.0, 42466.0)]


@pytest.mark.parametrize("a,m1,m2,b,n1,n2", _both_ways(), ids=lambda x: str(x))
def test_of_two_equal_paths_the_first_junction_wins(a, m1, m2, b, n1, n2):
    """The step comes along line a from the side where the two lines part, and leaves on b past
    the second junction: the change is at the junction it meets first."""
    rng = random.Random(1)
    from_above = a in ("petah-tikva", "negev-west")  # these two come down in chainage
    near = m2 if from_above else m1
    for _ in range(300):
        start = (a, m2 + rng.uniform(1, 2000) if from_above else m1 - rng.uniform(1, 2000))
        end = (b, n1 - rng.uniform(1, 2000) if from_above else n2 + rng.uniform(1, 2000))
        length, _, visits = BUNDLE.step(start, end)
        assert [v[0] for v in visits] == [a, b] and visits[0][2] == near
        assert length == pytest.approx(abs(start[1] - near) + abs(end[1] - visits[1][1]), abs=1e-6)
