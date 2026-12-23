"""Common kit of the review of the F7 profile fix and the F5 rule 1 tie fix
(docs/reviews/W04-f7-tie-review.md).

The reference model of this tree is the thing under test. The kit loads it, the stored cases
and the 4,000 generated cases of /tmp/rm-seeds, and can swap in the rules as they were before
the diff f9c498d..ea62b52 (old profile, old tie rule) or a port mistake, in the process only.

Run every script from the repo root:
  PYTHONDONTWRITEBYTECODE=1 flock /tmp/rm-heavy.lock <venv python> docs/reviews/W04-f7-tie-tests/<script>.py
"""
from __future__ import annotations

import contextlib
import inspect
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools" / "privacy_ref"))
sys.path.insert(0, str(REPO / "docs" / "reviews" / "W04-round3-tests"))

import privacy_ref  # noqa: E402
from gen.codec import decode_case  # noqa: E402
from privacy_ref import edge_cases, ends, legs, model  # noqa: E402
from privacy_ref.geo import Bundle  # noqa: E402
from privacy_ref.model import filter_recording  # noqa: E402
from replay_fixtures import port_equal  # noqa: E402,F401

assert str(REPO) in privacy_ref.__file__, privacy_ref.__file__

SCHEMA = REPO / "schema"
FIXTURES = SCHEMA / "fixtures" / "privacy"
PARAMS = json.loads((SCHEMA / "params.json").read_text())
P = PARAMS["filter"]
GEOM = (SCHEMA / "geometry" / "LATEST").read_text().strip()
SEEDS = pathlib.Path("/tmp/rm-seeds")
_SYN = set(edge_cases.bundle_names())
_BUNDLES = {}


def bundle(name=GEOM):
    if name not in _BUNDLES:
        path = FIXTURES / "geometry" / f"{name}.json" if name in _SYN else SCHEMA / "geometry" / name / "phone_bundle.json"
        _BUNDLES[name] = Bundle.load(path)
    return _BUNDLES[name]


def stored_ids():
    return json.loads((FIXTURES / "manifest.json").read_text())["cases"]


def stored(case_id):
    return decode_case((FIXTURES / "cases" / f"{case_id}.json").read_text())


def seed_paths():
    return sorted(p for d in sorted(SEEDS.iterdir()) if (d / "cases").is_dir() for p in (d / "cases").glob("*.json"))


def run(rec, geom=GEOM, debug=None):
    return filter_recording(rec, bundle(geom), PARAMS, None, debug)


# ---- the rules before the diff -------------------------------------------------------------
def old_profile(tau, dist, v, a, D):
    """F7 step 6 as f9c498d had it: the lesser of the two formulas, clamped to 0..dist."""
    return min(max(min(v * tau, dist - (a / 2) * (D - tau) ** 2), 0.0), dist)


def split_legs_variant(edit):
    """legs.split_legs with its source changed by edit(source) -> source."""
    src = edit(inspect.getsource(legs.split_legs))
    ns = dict(vars(legs))
    exec(compile(src, "split_legs_variant", "exec"), ns)
    return ns["split_legs"]


TIE_LINE = "            best = max(best, g.fixes[-1])\n"


def _no_tie(src):
    assert src.count(TIE_LINE) == 1
    return src.replace(TIE_LINE, "")


OLD_SPLIT = split_legs_variant(_no_tie)


@contextlib.contextmanager
def patched(profile=None, split=None):
    """Run the model with another profile function and/or another split_legs."""
    keep = ends.profile_s, model.split_legs
    try:
        if profile is not None:
            ends.profile_s = profile
        if split is not None:
            model.split_legs = split
        yield
    finally:
        ends.profile_s, model.split_legs = keep


def pairs(res):
    return [(r["from_station"], r["to_station"], r["sample_count"]) for r in res["rides"]]


def published(res):
    """{tick: (loc_source, line, m)} over all rides."""
    return {s["tick"]: (s["loc_source"], s["line"], s["m"]) for r in res["rides"] for s in r["samples"]}
