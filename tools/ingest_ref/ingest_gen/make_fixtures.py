"""Write the shared fixture set schema/fixtures/ingest/ (see its README).

  python -m ingest_gen.make_fixtures [--check]

--check regenerates in memory and compares with the files on disk."""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys

from ingest_ref import checks
from ingest_ref.config import load_config, with_values
from ingest_ref.paths import FIXTURES, latest_geom_version

from . import cases, histories, limits, scripts, sequences

SEED = 30
COUNTS = {"validation": 66, "sequences": 30, "limits": 12, "publication": 6, "client": 40,
          "concurrency": 20}


def base_config(g):
    return with_values(load_config(), accepted_geom_versions=[g.geom_version])


def build():
    g = checks.bundle(latest_geom_version())
    cfg = base_config(g)
    rng = random.Random(SEED)
    files, coverage = {}, {}
    vs, coverage["validation"] = cases.make_validation_set(rng, g, cfg, COUNTS["validation"])
    for k, c in enumerate(vs):
        files[f"validation/v{k:03d}.json"] = c
    named = random.Random(27)  # its own generator, so the seeded cases stay as they are
    for name, outcome in (("partial_radio", "hard"), ("radio_stretches", "accept"), ("no_radio", "accept"),
                          ("data_unread", "accept")):
        for k in range(3):
            c = cases.make_validation_case(named, g, cfg, name)
            assert c["outcome"] == outcome, (name, k, c["outcome"], c["check"], c["quarantine"])
            files[f"validation/named-{name.replace('_', '-')}-{k}.json"] = c
    edges = random.Random(50)  # ticket 0050, likewise
    for name in ("edge_way", "edge_end"):
        c = cases.make_validation_case(edges, g, cfg, name)
        assert (c["outcome"], c["check"]) == ("hard", "C3"), (name, c["outcome"], c["check"], c["quarantine"])
        files[f"validation/named-{name.replace('_', '-')}.json"] = c
    seqs, coverage["sequences"] = sequences.make_set(rng, g, cfg, COUNTS["sequences"])
    for k, s in enumerate(seqs):
        files[f"sequences/s{k:03d}.json"] = s
    ls, coverage["limits"] = limits.make_set(rng, g, cfg, COUNTS["limits"])
    for k, s in enumerate(ls):
        files[f"limits/l{k:03d}.json"] = s
    files["limits/named-fill-unattested-share.json"] = limits.fill_unattested_share(g, cfg, rng)
    for k in range(COUNTS["publication"]):
        h, _, _ = histories.make_history(rng, g, cfg)
        files[f"publication/p{k:03d}.json"] = h
    sc, coverage["client"], redrawn = scripts.make_set(rng, g, cfg, COUNTS["client"])
    for k, s in enumerate(sc):
        files[f"client/c{k:03d}.json"] = s
    for k in range(COUNTS["concurrency"]):
        files[f"concurrency/k{k:03d}.json"] = cases.make_concurrency_group(rng, g, cfg)
    manifest = {"seed": SEED, "geom_version": g.geom_version, "config": cfg,
                "counts": {k: sum(1 for f in files if f.startswith(k + "/")) for k in COUNTS},
                "client_redrawn_for_margin": redrawn, "coverage": coverage,
                "files": sorted(files)}
    files["manifest.json"] = manifest
    return files


def dumps(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    files = build()
    if args.check:
        bad = [n for n, x in files.items()
               if not (FIXTURES / n).exists() or (FIXTURES / n).read_text() != dumps(x)]
        extra = [str(p.relative_to(FIXTURES)) for p in FIXTURES.rglob("*.json")
                 if str(p.relative_to(FIXTURES)) not in files]
        if bad or extra:
            print(f"differs: {bad[:10]} extra: {extra[:10]}")
            return 1
        print(f"ok: {len(files)} files")
        return 0
    for sub in ("validation", "sequences", "limits", "publication", "client", "concurrency"):
        shutil.rmtree(FIXTURES / sub, ignore_errors=True)
    for name, x in files.items():
        path = FIXTURES / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dumps(x))
    print(f"wrote {len(files)} files to {FIXTURES}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
