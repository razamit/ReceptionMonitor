"""Question 3: readings of SPEC.md that a port author could take and the model does not,
replayed over every stored case the way a platform is judged (the pass rules of
docs/reviews/W04-round3-tests/replay_fixtures.py, `port_equal`).

  flock /tmp/rm-heavy.lock <python> q3_port_readings.py <variant> [processes]

Variants (each patches the model in this process only, nothing on disk):
  base            the model as it is (must fail 0 cases)
  fix_time_rule2  F5 rule 2 takes t(s1), t(s2) as the fix times (fix_t_ms), not the ticks' t_ms
  fix_time_all    every "time between two fixes" is taken from fix_t_ms (F3, F4, F5, F8)
  no_clamp        "Position to coordinates" as written: a chainage outside the line is a
                  failure (F11), but for the junction sign, whose text asks for the clamp
  junction_clamp  a junction end past the line's end is moved to the line's end at load
  count_ages      no patch: how many cases have a usable fix with fix_t_ms != t_ms
Prints the cases a port with that reading would fail.

To keep the run short only the cases that can tell are replayed: for the two time variants
the cases with a usable-looking fix whose fix_t_ms differs from t_ms, for the two chainage
variants the cases with a fix within 2 km of a junction end that lies past its line's end
(every synthetic bundle is looked at for such an end too). `all` as third argument replays
every case. A worker stops at its third failing case.
"""
from __future__ import annotations

import json
import multiprocessing
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools" / "privacy_ref"))
sys.path.insert(0, str(ROOT / "docs" / "reviews" / "W04-round3-tests"))

from replay_fixtures import port_equal  # noqa: E402
from gen.codec import decode_case  # noqa: E402
from privacy_ref import classify as classify_mod, edge_cases, geo, legs, model  # noqa: E402
from privacy_ref.geo import Bundle  # noqa: E402

SCHEMA = ROOT / "schema"
FIX = SCHEMA / "fixtures" / "privacy"
PARAMS = json.loads((SCHEMA / "params.json").read_text())
SYNTH = set(edge_cases.bundle_names())
_bundles = {}


def bundle(name):
    if name not in _bundles:
        path = FIX / "geometry" / f"{name}.json" if name in SYNTH else SCHEMA / "geometry" / name / "phone_bundle.json"
        _bundles[name] = Bundle.load(path)
    return _bundles[name]


def patch(variant):
    if variant in ("base", "count_ages"):
        return
    if variant == "fix_time_rule2":
        def station_stop(run, g, h, infos, bundle, p):
            spans = {}
            for k in run.fixes:
                if g.fixes[-1] <= k <= h.fixes[0]:
                    st = legs.station_at(bundle, infos[k].pos)
                    if st is not None:
                        spans.setdefault(st, [k, k])[1] = k
            for s1, s2 in spans.values():
                t1, t2 = infos[s1].fix["fix_t_ms"], infos[s2].fix["fix_t_ms"]
                if t2 - t1 > p["f5_station_stop_split_s"] * 1000:
                    return min(range(s1, s2 + 1), key=lambda k: (abs(2 * infos[k].t_ms - (t1 + t2)), k))
            return None
        legs._station_stop = station_stop
    elif variant == "fix_time_all":
        orig = classify_mod.classify

        def classify(rec, bundle, p, hits):
            out = orig(rec, bundle, p, hits)
            for info in out:
                if info.f1_ok:
                    info.t_ms = info.fix["fix_t_ms"]
            return out
        model.classify = classify
    elif variant == "no_clamp":
        orig_point = geo.Line.point_at
        state = {"sign": 0}

        def point_at(self, m):
            if not state["sign"] and not (self.verts[0][2] <= m <= self.verts[-1][2]):
                raise ValueError("chainage outside line")
            return orig_point(self, m)
        orig_sign = geo.Bundle.junction_sign

        def junction_sign(self, *a):
            state["sign"] += 1
            try:
                return orig_sign(self, *a)
            finally:
                state["sign"] -= 1
        geo.Line.point_at = point_at
        geo.Bundle.junction_sign = junction_sign
    elif variant == "junction_clamp":
        orig_from = geo.Bundle.from_json

        def from_json(b):
            b = json.loads(json.dumps(b))
            ends = {l["id"]: l["v"][-1][2] for l in b["lines"]}
            for j in b["junctions"]:
                j["a_m"] = min(j["a_m"], ends[j["a"]])
                j["b_m"] = min(j["b_m"], ends[j["b"]])
            return orig_from(b)
        geo.Bundle.from_json = staticmethod(from_json)
    else:
        raise SystemExit("unknown variant " + variant)


def past_ends(b):
    """The points (lat, lon) of the junction ends that lie past their line's end."""
    out = []
    for a, am, bb, bm in b.junctions:
        for line, m in ((a, am), (bb, bm)):
            if m > b.by_id[line].verts[-1][2] or m < b.by_id[line].verts[0][2]:
                out.append(b.latlon((line, m)))
    return out


def can_tell(variant, c, everything):
    if everything or variant == "base":
        return True
    ticks = c["recording"].get("ticks")
    if not isinstance(ticks, list):
        return False
    fixes = [t["fix"] for t in ticks if isinstance(t, dict) and isinstance(t.get("fix"), dict)]
    if variant.startswith("fix_time"):
        return any(t.get("fix") and t["fix"].get("fix_t_ms") != t.get("t_ms") for t in ticks if isinstance(t, dict))
    try:
        pts = past_ends(bundle(c["case"]["geometry"]))
        return any(geo.point_distance((fx["lat"], fx["lon"]), q) < 2000 for q in pts for fx in fixes)
    except Exception:
        return True


def work(args):
    variant, ids, everything = args
    fail, aged, ran = [], [], 0
    cases = []
    for case_id in ids:
        c = decode_case((FIX / "cases" / f"{case_id}.json").read_text())
        if variant == "count_ages" or can_tell(variant, c, everything):
            cases.append((case_id, c))
    patch(variant)
    _bundles.clear()
    for case_id, c in cases:
        if len(fail) >= 3:
            break
        ran += 1
        if variant == "count_ages":
            n = sum(1 for t in c["recording"]["ticks"] if t.get("fix") and t["fix"]["fix_t_ms"] != t["t_ms"])
            if n:
                aged.append((case_id, n))
            continue
        got = model.filter_recording(c["recording"], bundle(c["case"]["geometry"]), PARAMS)
        if not port_equal(got, c["expected"]):
            fail.append((case_id, got.get("status"), got.get("error")))
    return fail, aged, ran


def main(argv):
    variant = argv[0]
    n = int(argv[1]) if len(argv) > 1 else 4
    everything = len(argv) > 2 and argv[2] == "all"
    ids = json.loads((FIX / "manifest.json").read_text())["cases"]
    shards = [(variant, ids[i::n], everything) for i in range(n)]
    with multiprocessing.Pool(n) as pool:
        res = pool.map(work, shards)
    fail = sorted(x for r in res for x in r[0])
    aged = sorted(x for r in res for x in r[1])
    print(json.dumps({"variant": variant, "cases": len(ids), "replayed": sum(r[2] for r in res), "port_fail": len(fail),
                      "which": fail[:40], "cases_with_aged_fixes": len(aged), "aged_sample": aged[:8]}))


if __name__ == "__main__":
    main(sys.argv[1:])
