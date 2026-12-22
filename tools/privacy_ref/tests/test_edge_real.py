"""Hand-made cases on the real bundle (W04 review finding 1, F2 above a tunnel): the
rider who left the train, or walks above a tunnel, is never published."""

import pytest

from gen import edge_real
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version
from privacy_ref.properties import check_invariants

GEOM = latest_geom_version()
BUNDLE = Bundle.load(bundle_path(GEOM))


@pytest.mark.parametrize("c", edge_real.CASES, ids=[c["id"] for c in edge_real.CASES])
def test_real_case(c, params):
    rec, check = edge_real.build(c, BUNDLE, GEOM)
    r = filter_recording(rec, BUNDLE, params)
    assert r["status"] == "ok"
    assert check(r), ([(x["from_station"], x["to_station"]) for x in r["rides"]], r["legs"])
    assert check_invariants(rec, BUNDLE, params, r) == []


def test_reviewer_walk_trace_ends_at_paatei_modiin(params):
    c = next(c for c in edge_real.CASES if c["id"] == "real-pm-walk-900m")
    rec, _ = edge_real.build(c, BUNDLE, GEOM)
    r = filter_recording(rec, BUNDLE, params)
    assert [(x["from_station"], x["to_station"]) for x in r["rides"]] == [("tel-aviv-hahagana", "paatei-modiin")]
    assert all("f7_end" not in leg for leg in r["legs"])
