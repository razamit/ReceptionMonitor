"""Write freshly generated property cases for the platform filters (plan section 4,
"Property tests on each platform"; SPEC.md section 5, "Generated cases").

  python -m gen.emit_cases --count 500 --seed-base 7000000 --out /tmp/privacy-cases

Same generator, margin redraw and corruptions as gen.make_fixtures, but with a chosen
seed base, so CI can draw new traces on every run (500 per run, 10,000 nightly). The
reference model writes the expected result; the platforms only run their own filter
and compare. Files use the fixture format (schema/fixtures/privacy/README.md)."""

from __future__ import annotations

import argparse
import pathlib
import random
import sys

from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version, load_params

from .codec import encode_case
from .make_fixtures import CORRUPTIONS, corrupt, dumps, shifted
from .scenarios import World, build_trace


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=500)
    ap.add_argument("--seed-base", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--geom", default=None)
    a = ap.parse_args(argv)
    geom = a.geom or latest_geom_version()
    params = load_params()
    bundle = Bundle.load(bundle_path(geom))
    world = World(bundle, geom)
    loose, strict = shifted(params, 1), shifted(params, -1)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for i in range(a.count):
        for attempt in range(10):
            seed = a.seed_base + 1000 * i + attempt
            rec, parts = build_trace(world, seed, long=(i % 100 == 7))
            if i % 25 == 11:
                kind = CORRUPTIONS[(i // 25) % len(CORRUPTIONS)]
                corrupt(rec, random.Random(seed), kind)
                parts.append(f"corrupt:{kind}")
            res = filter_recording(rec, bundle, params)
            base = dumps(res)
            if dumps(filter_recording(rec, bundle, loose)) == base and \
                    dumps(filter_recording(rec, bundle, strict)) == base:
                break
        else:
            print(f"case {i}: no trace clear of the margins after 10 draws, skipped", file=sys.stderr)
            continue
        case = {"case_id": f"p{i:05d}", "kind": "generated", "seed": seed, "parts": parts,
                "geometry": geom, "recording": rec, "expected": res}
        (out / f"p{i:05d}.json").write_text(encode_case(case) + "\n")
        if i % 100 == 0:
            print(f"  {i}/{a.count}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
