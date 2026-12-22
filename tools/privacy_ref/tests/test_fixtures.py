"""The committed fixtures still match the model: every edge case and a sample of the
generated ones (the full comparison is `python -m gen.make_fixtures --check`)."""

import json
import random

import pytest

from gen.codec import decode_case
from privacy_ref import edge_cases
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import SCHEMA, bundle_path

DIR = SCHEMA / "fixtures" / "privacy"
MANIFEST = json.loads((DIR / "manifest.json").read_text()) if (DIR / "manifest.json").exists() else None
pytestmark = pytest.mark.skipif(MANIFEST is None, reason="no fixtures written yet")
_BUNDLES = {}


def _bundle(name):
    if name not in _BUNDLES:
        path = DIR / "geometry" / f"{name}.json" if name in edge_cases.bundle_names() else bundle_path(name)
        _BUNDLES[name] = Bundle.load(path)
    return _BUNDLES[name]


def _sample():
    if MANIFEST is None:
        return []
    ids = MANIFEST["cases"]
    gen = [i for i in ids if i.startswith("g")]
    return [i for i in ids if i.startswith("e-")] + random.Random(7).sample(gen, min(20, len(gen)))


def test_manifest_counts_and_coverage():
    assert MANIFEST["generated"] >= 300 and MANIFEST["edge"] >= 60
    for rule, c in MANIFEST["coverage"].items():
        assert c["pass"] >= 10 and c["fail"] >= 10, rule


@pytest.mark.parametrize("case_id", _sample())
def test_fixture_reproduces(case_id, params):
    c = decode_case((DIR / "cases" / f"{case_id}.json").read_text())
    got = filter_recording(c["recording"], _bundle(c["case"]["geometry"]), params)
    assert json.dumps(got, sort_keys=True) == json.dumps(c["expected"], sort_keys=True)
