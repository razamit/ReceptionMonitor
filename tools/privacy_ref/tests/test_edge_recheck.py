"""The W04 re-check traces on the real bundle (R1 to R3): nothing the rider did off the
train is published, and each ride ends at the station the rider really left from."""

import pytest

from gen import edge_recheck
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version
from privacy_ref.properties import check_invariants, ni4

GEOM = latest_geom_version()
BUNDLE = Bundle.load(bundle_path(GEOM))


@pytest.mark.parametrize("c", edge_recheck.CASES, ids=[c["id"] for c in edge_recheck.CASES])
def test_recheck_case(c, params):
    rec, _, check = edge_recheck.build(c, BUNDLE, GEOM)
    debug = []
    r = filter_recording(rec, BUNDLE, params, None, debug)
    assert check(r), ([(x["from_station"], x["to_station"]) for x in r["rides"]], r["legs"])
    assert check_invariants(rec, BUNDLE, params, r) == []
    assert ni4(rec, BUNDLE, params, r, debug) == []
