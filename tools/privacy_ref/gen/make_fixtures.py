"""Write the shared fixture set schema/fixtures/privacy/ (SPEC.md section 5).

  python -m gen.make_fixtures [--count 300] [--geom VERSION] [--check]

Generated cases: seeded traces on the real phone bundle. A trace whose result changes
when every threshold moves by a small margin is redrawn, so floating point cannot flip
a result; the exact boundaries are the edge cases. Every generated case is checked
against the invariants and the generator's ground truth (no sample from a tick labelled
walk, home or indoors), every case with a ride against NI-1 to NI-4, and the set must
hit every rule F1 to F11 on both outcomes in at least 10 traces. Every 20th case (from
case 3) is the "left the train near an underground station" part, every 10th (from case
5) has a stop on open track. After the --count cases come LONG_RUNS more, journeys to or from
Navon with a long F7 run (gen/long_run.py). The 5,940 traces of gen/edge_grid.py, the 888 of
gen/edge_grid_more.py and the walks along the track of gen/edge_track_walk.py run every
time; every 67th, 20th and 23rd are stored as edge cases. --check
regenerates in memory and compares with the files on disk."""

from __future__ import annotations

import argparse
import copy
import json
import random
import sys

from privacy_ref import edge_cases
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import SCHEMA, bundle_path, latest_geom_version, load_params
from privacy_ref.properties import check_invariants, f7_failures, ground_truth, ni1, ni2, ni3, ni4

from . import edge_f7_run, edge_grid, edge_grid_more, edge_junction, edge_line_end, edge_mutants, edge_real
from . import edge_recheck, edge_station_clip, edge_station_stay, edge_track_stop, edge_track_walk, edge_turn_tie
from .codec import encode_case
from .scenarios import World, build_trace

OUT = SCHEMA / "fixtures" / "privacy"
LONG_RUNS = 20
MARGINS = {"f1_max_accuracy_m": 0.05, "f1_max_fix_age_s": 0.002, "f2_corridor_m": 0.05,
           "f2_tunnel_portal_m": 0.05, "f3_max_on_gap_s": 0.002, "f4_max_fix_gap_s": 0.002,
           "f4_min_speed_mps": 0.002, "f4_min_advance_m": 0.05, "f5_station_stop_split_s": 0.002,
           "f5_track_stop_max_s": 0.002, "f5_track_stop_d_m": 0.05, "f5_track_stop_max_d_m": 0.05,
           "f5_min_progress_m": 0.05, "f5_min_peak_speed_mps": 0.002, "f6_max_overshoot_m": 0.05,
           "f7_max_track_m": 0.05, "f7_max_open_m": 0.05, "f7_max_extension_s": 0.002,
           "f7_max_fit_speed_mps": 0.002, "f8_line_switch_m": 0.05, "f10_min_length_m": 0.05}
COVERAGE = {
    "F1": ({"F1+"}, {"F1-"}), "F2": ({"F2+"}, {"F2-", "F2-band", "F2-tunnel"}),
    "F3": ({"F3+"}, {"F3-off", "F3-gap", "F3-nopath"}), "F4": ({"F4+"}, {"F4-", "F4-slow"}),
    "F5": ({"F5+"}, {"F5-"}), "F6": ({"F6+"}, {"F6-"}), "F7": ({"F7+"}, {"F7-reach", "F7-time", "F7-moving"}),
    "F8": ({"F8-interp"}, {"F8-drop"}), "F9": ({"F9+"}, {"F9-"}), "F10": ({"F10+"}, {"F10-"}),
    "F11": ({"F11+"}, {"F11-"}),
}
CORRUPTIONS = ["tick_order", "bad_fix", "geom_version", "filter_version", "too_long_recording",
               "bad_tick"]


def shifted(params, sign):
    p = copy.deepcopy(params)
    for k, d in MARGINS.items():
        p["filter"][k] = p["filter"][k] + sign * d
    return p


def dumps(x):
    return json.dumps(x, sort_keys=True)


def corrupt(rec, rng, kind):
    t = rec["ticks"]
    if kind == "tick_order":
        i = rng.randrange(1, len(t))
        t[i]["t_ms"] = t[i - 1]["t_ms"]
    elif kind == "bad_fix":
        fx = [x["fix"] for x in t if "fix" in x]
        (rng.choice(fx) if fx else t[0].setdefault("fix", {}))["lat"] = None
    elif kind == "geom_version":
        rec["geom_version"] = "1999-01-01.1"
    elif kind == "filter_version":
        rec["filter_version"] = 99
    elif kind == "too_long_recording":
        t.append({"t_ms": t[0]["t_ms"] + 18000001})
    elif kind == "bad_tick":
        t[rng.randrange(len(t))]["t_ms"] = 12.5


def generated(world, bundle, params, count, log):
    loose, strict = shifted(params, 1), shifted(params, -1)
    cases, coverage, redrawn = [], {r: [0, 0] for r in COVERAGE}, 0
    for i in range(count + LONG_RUNS):
        far = i >= count  # added after the others, so that those stay as they were
        for attempt in range(10):
            seed = 1000 * i + attempt
            truth = {}
            if far:
                rec, parts = build_trace(world, seed, truth=truth, long_run=True)
            else:
                rec, parts = build_trace(world, seed, long=(i % 100 == 7), truth=truth, special=(i % 20 == 3),
                                         signal=(i % 10 == 5))
            if not far and i % 25 == 11:
                kind = CORRUPTIONS[(i // 25) % len(CORRUPTIONS)]
                corrupt(rec, random.Random(seed), kind)
                parts.append(f"corrupt:{kind}")
            hits, debug = set(), []
            res = filter_recording(rec, bundle, params, hits, debug)
            base = dumps(res)
            if dumps(filter_recording(rec, bundle, loose)) == base and \
                    dumps(filter_recording(rec, bundle, strict)) == base:
                break
            redrawn += 1
        else:
            raise SystemExit(f"case {i}: no trace clear of the margins after 10 draws")
        if res["status"] != "ok" and not any(x.startswith("corrupt:") for x in parts):
            raise SystemExit(f"case {i} seed {seed}: model error {res.get('error')} on a clean trace")
        bad = check_invariants(rec, bundle, params, res) + ground_truth(res, truth) + f7_failures(debug)
        if bad:
            raise SystemExit(f"case {i} seed {seed}: invariants {bad[:5]}")
        if res["rides"]:
            bad = ni4(rec, bundle, params, res, debug)
            if bad:
                raise SystemExit(f"case {i} seed {seed}: {bad}")
            rng = random.Random(seed)
            for name, var in (("NI-1", ni1(rec, bundle, params, res, rng)),
                              ("NI-2", ni2(rec, bundle, params, rng)),
                              ("NI-3", ni3(rec, bundle, params, rng))):
                got = filter_recording(var, bundle, params)
                same = dumps(got["rides"]) == dumps(res["rides"]) if name == "NI-1" else dumps(got) == base
                if not same:
                    raise SystemExit(f"case {i} seed {seed}: {name} changed the result")
        for rule, (yes, no) in COVERAGE.items():
            coverage[rule][0] += bool(hits & yes)
            coverage[rule][1] += bool(hits & no)
        cases.append({"case_id": f"g{i:04d}", "kind": "generated", "seed": seed, "parts": parts,
                      "geometry": world.geom_version, "recording": rec, "expected": res,
                      "rules_hit": sorted(hits)})
        if log and i % 25 == 0:
            print(f"  {i}/{count}", file=sys.stderr, flush=True)
    return cases, coverage, redrawn


def edge(params, bundle, geom):
    out = []
    for c in edge_real.CASES:
        rec, check = edge_real.build(c, bundle, geom)
        res = filter_recording(rec, bundle, params)
        assert check(res), c["id"]
        out.append({"case_id": f"e-{c['id']}", "kind": "edge", "rule": c["rule"], "side": "real",
                    "geometry": geom, "recording": rec, "expected": res})
    for c in (edge_recheck.CASES + edge_track_stop.CASES + edge_junction.CASES + edge_station_stay.CASES
              + edge_mutants.CASES + edge_f7_run.CASES + edge_turn_tie.CASES + edge_line_end.CASES
              + edge_station_clip.CASES):
        rec, labels, check = c["build"](bundle, geom)
        debug = []
        res = filter_recording(rec, bundle, params, None, debug)
        assert check(res), c["id"]
        bad = check_invariants(rec, bundle, params, res) + (ni4(rec, bundle, params, res, debug) if res["rides"] else []) \
            + f7_failures(debug)
        if bad:
            raise SystemExit(f"edge case {c['id']}: {bad[:5]}")
        out.append({"case_id": f"e-{c['id']}", "kind": "edge", "rule": c["rule"], "side": "real",
                    "geometry": geom, "recording": rec, "expected": res})
    fails, _ = edge_grid.check_all(geom, params)
    if fails:
        raise SystemExit(f"grid: {len(fails)} of {len(edge_grid.points())} traces fail, first {fails[:3]}")
    for i, pt in edge_grid.fixture_points():
        rec, labels = edge_grid.build(pt, bundle, geom)
        debug = []
        res = filter_recording(rec, bundle, params, None, debug)
        bad = edge_grid.check(rec, labels, res, bundle, params, debug)
        if bad:
            raise SystemExit(f"edge case {edge_grid.name(i, pt)}: {bad[:5]}")
        out.append({"case_id": f"e-{edge_grid.name(i, pt)}", "kind": "edge", "rule": "F7", "side": "real",
                    "geometry": geom, "recording": rec, "expected": res})
    fails, _ = edge_grid_more.check_all(geom, params)
    if fails:
        raise SystemExit(f"grids: {len(fails)} of {len(edge_grid_more.points())} traces fail, first {fails[:3]}")
    for g, i, pt in edge_grid_more.fixture_points():
        rec, labels, journey = edge_grid_more.build(g, pt, bundle, geom)
        debug = []
        res = filter_recording(rec, bundle, params, None, debug)
        bad = edge_grid_more.check(rec, labels, journey, res, bundle, params, debug)
        if bad:
            raise SystemExit(f"edge case {edge_grid_more.name(g, i, pt)}: {bad[:5]}")
        out.append({"case_id": f"e-{edge_grid_more.name(g, i, pt)}", "kind": "edge", "rule": "F6", "side": "real",
                    "geometry": geom, "recording": rec, "expected": res})
    fails, _ = edge_track_walk.check_all(geom, params)
    if fails:
        raise SystemExit(f"walks: {len(fails)} of {len(edge_track_walk.points())} traces fail, first {fails[:3]}")
    for i, pt in edge_track_walk.fixture_points():
        rec, labels, journey = edge_track_walk.build(pt, bundle, geom)
        debug = []
        res = filter_recording(rec, bundle, params, None, debug)
        bad = edge_track_walk.check(rec, labels, journey, res, bundle, params, debug)
        if bad:
            raise SystemExit(f"edge case {edge_track_walk.name(i, pt)}: {bad[:5]}")
        out.append({"case_id": f"e-{edge_track_walk.name(i, pt)}", "kind": "edge", "rule": "F5", "side": "real",
                    "geometry": geom, "recording": rec, "expected": res})
    for c in edge_cases.CASES:
        rec, b, check = edge_cases.build(c)
        res = filter_recording(rec, b, params)
        assert check(res), c["id"]
        out.append({"case_id": f"e-{c['id']}", "kind": "edge", "rule": c["rule"], "side": c["side"],
                    "geometry": c["variant"], "recording": rec, "expected": res})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=300)
    ap.add_argument("--geom", default=None)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    geom = a.geom or latest_geom_version()
    params = load_params()
    bundle = Bundle.load(bundle_path(geom))
    world = World(bundle, geom)
    gen_cases, coverage, redrawn = generated(world, bundle, params, a.count, True)
    short = [r for r, (y, n) in coverage.items() if y < 10 or n < 10]
    if short:
        raise SystemExit(f"coverage below 10 traces on both outcomes: {short} {coverage}")
    cases = gen_cases + edge(params, bundle, geom)
    files = {f"cases/{c['case_id']}.json": encode_case(c) for c in cases}
    for name in edge_cases.bundle_names():
        files[f"geometry/{name}.json"] = json.dumps(edge_cases.bundle_json(name), separators=(",", ":"))
    manifest = {"filter_version": params["filter"]["filter_version"],
                "params_version": params["params_version"], "geom_version": geom,
                "generated": len(gen_cases), "edge": len(cases) - len(gen_cases),
                "redrawn_for_margin": redrawn,
                "coverage": {r: {"pass": y, "fail": n} for r, (y, n) in coverage.items()},
                "cases": [c["case_id"] for c in cases]}
    files["manifest.json"] = json.dumps(manifest, indent=1)
    if a.check:
        diff = [n for n, body in files.items() if not (OUT / n).exists() or (OUT / n).read_text() != body + "\n"]
        if diff:
            raise SystemExit(f"{len(diff)} fixture files differ, first: {diff[:5]}")
        print(f"fixtures match: {len(files)} files")
        return
    for sub in ("cases", "geometry"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)
        for old in (OUT / sub).glob("*.json"):
            old.unlink()
    for n, body in files.items():
        (OUT / n).write_text(body + "\n")
    print(json.dumps({k: v for k, v in manifest.items() if k != "cases"}, indent=1))


if __name__ == "__main__":
    main()
