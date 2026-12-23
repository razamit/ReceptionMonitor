"""Replay every stored shared fixture the way a platform port is judged.

  python replay_fixtures.py <tree root> [--first N] [--stop N]

Runs the reference model of <tree root> (a clone, possibly mutated) on the recording of
every case in <tree root>/schema/fixtures/privacy/cases and compares the result with the
stored `expected` by the rules of schema/fixtures/privacy/README.md, "Passing a case":
equal status, error, legs (first_tick, last_tick, outcome, f7_start, f7_end), ride fields
and per sample tick, t_offset_s, loc_source, accuracy_m and speed_mps; lat and lon within
0.00001 degrees; the lateral values within 0.1 m. The debug fields `line` and `m` are not
compared, as on the platforms. `exact_fail` lists the cases that differ byte for byte
(what tests/test_fixtures.py asks), so the two nets can be told apart. --stop N ends the
run at the Nth case a port would fail (edge cases run first), `ran` says how many ran.

Prints one JSON object: cases, port_fail, exact_fail, package (the privacy_ref that ran).
"""
from __future__ import annotations

import json
import pathlib
import sys

DEG_TOL = 0.00001 + 1e-12
LAT_TOL = 0.1 + 1e-9
LEG_KEYS = ("first_tick", "last_tick", "outcome", "f7_start", "f7_end")
RIDE_KEYS = ("from_station", "to_station", "started_hour", "duration_s", "sample_count")
SAMPLE_KEYS = ("tick", "t_offset_s", "loc_source", "accuracy_m", "speed_mps")


def port_equal(got, exp):
    """True when a platform result `got` passes the case with expected result `exp`."""
    if got.get("status") != exp.get("status") or got.get("error") != exp.get("error"):
        return False
    if len(got["legs"]) != len(exp["legs"]) or len(got["rides"]) != len(exp["rides"]):
        return False
    for g, e in zip(got["legs"], exp["legs"]):
        if any(g.get(k) != e.get(k) for k in LEG_KEYS):
            return False
    for g, e in zip(got["rides"], exp["rides"]):
        if any(g.get(k) != e.get(k) for k in RIDE_KEYS):
            return False
        for k in ("lateral_p50_m", "lateral_p90_m"):
            if (k in g) != (k in e) or (k in g and abs(g[k] - e[k]) > LAT_TOL):
                return False
        if len(g["samples"]) != len(e["samples"]):
            return False
        for s, t in zip(g["samples"], e["samples"]):
            if any(s.get(k) != t.get(k) for k in SAMPLE_KEYS):
                return False
            if abs(s["lat"] - t["lat"]) > DEG_TOL or abs(s["lon"] - t["lon"]) > DEG_TOL:
                return False
    return True


def main(argv):
    root = pathlib.Path(argv[0]).resolve()
    first = int(argv[argv.index("--first") + 1]) if "--first" in argv else None
    stop = int(argv[argv.index("--stop") + 1]) if "--stop" in argv else None
    sys.path.insert(0, str(root / "tools" / "privacy_ref"))
    import privacy_ref
    from gen.codec import decode_case
    from privacy_ref import edge_cases
    from privacy_ref.geo import Bundle
    from privacy_ref.model import filter_recording

    assert pathlib.Path(privacy_ref.__file__).resolve().is_relative_to(root), privacy_ref.__file__
    schema = root / "schema"
    fixtures = schema / "fixtures" / "privacy"
    params = json.loads((schema / "params.json").read_text())
    synthetic = set(edge_cases.bundle_names())
    bundles = {}

    def bundle(name):
        if name not in bundles:
            path = (fixtures / "geometry" / f"{name}.json" if name in synthetic
                    else schema / "geometry" / name / "phone_bundle.json")
            bundles[name] = Bundle.load(path)
        return bundles[name]

    ids = json.loads((fixtures / "manifest.json").read_text())["cases"]
    # edge cases first: they are small, so a caught mutant shows early in the log
    ids = [i for i in ids if i.startswith("e-")] + [i for i in ids if not i.startswith("e-")]
    port_fail, exact_fail, ran = [], [], 0
    for case_id in ids[:first]:
        if stop is not None and len(port_fail) >= stop:
            break
        ran += 1
        c = decode_case((fixtures / "cases" / f"{case_id}.json").read_text())
        got = filter_recording(c["recording"], bundle(c["case"]["geometry"]), params)
        if json.dumps(got, sort_keys=True) != json.dumps(c["expected"], sort_keys=True):
            exact_fail.append(case_id)
            if not port_equal(got, c["expected"]):
                port_fail.append(case_id)
    print(json.dumps({"cases": len(ids[:first]), "ran": ran, "port_fail": port_fail, "exact_fail": exact_fail,
                      "package": privacy_ref.__file__}))


if __name__ == "__main__":
    main(sys.argv[1:])
