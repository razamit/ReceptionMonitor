"""Generated cases for the platform property tests (plan section 4, SPEC.md section 5).

  python -m gen.platform_cases --out DIR [--count 500] [--seed-base 5000000] [--ni-every 3]

Writes DIR/manifest.json and DIR/cases/*.json in the fixture format of
schema/fixtures/privacy/README.md, on the phone bundle of the latest geometry. The
traces come from the same seeded generator and margin redraw as the shared fixtures,
from another seed range, so every run can test new traces. Every 10th case (from case 9) is a
journey to or from Navon made for a long F7 run (gen/long_run.py); `long_f7_runs` in the
manifest counts the runs over 10 km that the kept rides have. For every `ni_every`-th case
with a ride it also writes the NI-1, NI-2 and NI-3 replacements of that case as
`<id>-ni1` and so on, with `case.ni` and `case.of` naming the rule and the original.
The platforms run only their own filter on these files: they compare with `expected`,
check the invariants on their own output, and check that their output on a variant
equals their output on the original (rides only for NI-1, the whole result otherwise).
Before writing a case the model's own output must pass the invariants, the generator's
ground truth (no sample from a walk, home or indoors tick) and NI-4, so a wrong expected
output stops the run instead of reaching the platforms.
CI runs it with 500 cases per run and 10,000 nightly."""

from __future__ import annotations

import argparse
import json
import pathlib
import random
import sys

from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version, load_params
from privacy_ref.properties import check_invariants, f7_failures, ground_truth, ni1, ni2, ni3, ni4

from .codec import encode_case
from .make_fixtures import CORRUPTIONS, corrupt, dumps, shifted
from .scenarios import World, build_trace


def draw(world, bundle, params, loose, strict, i, seed_base):
    """One trace clear of the threshold margins, as make_fixtures draws them."""
    for attempt in range(10):
        seed = seed_base + 1000 * i + attempt
        truth = {}
        rec, parts = build_trace(world, seed, long=(i % 100 == 7), truth=truth, special=(i % 20 == 3),
                                 signal=(i % 10 == 5), long_run=(i % 10 == 9))
        if i % 25 == 11:
            kind = CORRUPTIONS[(i // 25) % len(CORRUPTIONS)]
            corrupt(rec, random.Random(seed), kind)
            parts.append(f"corrupt:{kind}")
        debug = []
        res = filter_recording(rec, bundle, params, None, debug)
        base = dumps(res)
        if dumps(filter_recording(rec, bundle, loose)) == base and dumps(filter_recording(rec, bundle, strict)) == base:
            return seed, rec, parts, res, truth, debug
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--count", type=int, default=500)
    ap.add_argument("--seed-base", type=int, default=5_000_000)
    ap.add_argument("--ni-every", type=int, default=3)
    a = ap.parse_args(argv)
    geom = latest_geom_version()
    params = load_params()
    bundle = Bundle.load(bundle_path(geom))
    world = World(bundle, geom)
    loose, strict = shifted(params, 1), shifted(params, -1)
    out = pathlib.Path(a.out)
    (out / "cases").mkdir(parents=True, exist_ok=True)
    ids, skipped, with_rides, long_f7 = [], 0, 0, 0
    for i in range(a.count):
        drawn = draw(world, bundle, params, loose, strict, i, a.seed_base)
        if drawn is None:
            skipped += 1
            continue
        seed, rec, parts, res, truth, debug = drawn
        # the generator's ground truth and NI-4 run on every case, as in make_fixtures:
        # W04 re-check R2 found a published off-train stretch that only NI-4 showed here
        bad = check_invariants(rec, bundle, params, res) + ground_truth(res, truth) + f7_failures(debug)
        if res["rides"]:
            bad += ni4(rec, bundle, params, res, debug)
        if bad:
            raise SystemExit(f"case {i} seed {seed}: model invariants, ground truth or NI-4 {bad[:5]}")
        long_f7 += sum(run["dist"] > 10000 for cut in debug for run in cut["f7"])
        cid = f"p{i:05d}"
        case = {"case_id": cid, "kind": "generated", "seed": seed, "parts": parts, "geometry": geom,
                "recording": rec, "expected": res}
        (out / "cases" / f"{cid}.json").write_text(encode_case(case) + "\n")
        ids.append(cid)
        if not res["rides"]:
            continue
        with_rides += 1
        if with_rides % a.ni_every:
            continue
        rng = random.Random(seed)
        for name, var in (("NI-1", ni1(rec, bundle, params, res, rng)), ("NI-2", ni2(rec, bundle, params, rng)),
                          ("NI-3", ni3(rec, bundle, params, rng))):
            got = filter_recording(var, bundle, params)
            same = dumps(got["rides"]) == dumps(res["rides"]) if name == "NI-1" else dumps(got) == dumps(res)
            if not same:
                raise SystemExit(f"case {i} seed {seed}: model {name} changed the result")
            vid = f"{cid}-{name.lower().replace('-', '')}"
            var_case = {"case_id": vid, "kind": "generated", "seed": seed, "parts": parts, "geometry": geom,
                        "ni": name, "of": cid, "recording": var, "expected": got}
            (out / "cases" / f"{vid}.json").write_text(encode_case(var_case) + "\n")
            ids.append(vid)
        if i % 50 == 0:
            print(f"  {i}/{a.count}", file=sys.stderr, flush=True)
    manifest = {"geom_version": geom, "filter_version": params["filter"]["filter_version"],
                "count": a.count, "seed_base": a.seed_base, "skipped_no_clear_draw": skipped,
                "with_rides": with_rides, "long_f7_runs": long_f7, "cases": ids}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(json.dumps({k: v for k, v in manifest.items() if k != "cases"}))


if __name__ == "__main__":
    main()
