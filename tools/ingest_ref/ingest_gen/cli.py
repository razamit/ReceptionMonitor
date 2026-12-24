"""Stream generated cases as JSON lines, for the platform property tests (INTERFACE.md).

  python -m ingest_gen.cli <kind> --count N --seed S [--offset K] [--resolve] [--no-header]

kind: validation, sequences, limits, publication, client, concurrency, honest, recheck, broken
(the last three: recheck_cases.py).

The first line is a header: {"header": true, "kind", "seed", "offset", "count",
"geom_version", "config"}; config is the app.config the cases assume (limit and
publication cases carry their own). Then one case per line, in the fixture format of
schema/fixtures/ingest/README.md, plus "case_id": "<kind>/<seed>/<index>".

Each case has its own random generator seeded with its case_id, so a case is the same
whatever the count, and --offset splits a large run into shards (the nightly 10,000)."""

from __future__ import annotations

import argparse
import json
import random
import sys

from ingest_ref import checks
from ingest_ref.paths import latest_geom_version
from ingest_ref.scripts import run_script

from . import cases, histories, limits, recheck_cases, scripts, sequences
from .make_fixtures import base_config
from .mutations import MUTATIONS, NAMED

KINDS = ("validation", "sequences", "limits", "publication", "client", "concurrency", *recheck_cases.KINDS)
EVENT_KINDS = ("validation", "sequences", "limits", "publication", *recheck_cases.KINDS)


def _client_case(rng, g, cfg):
    """One script whose result does not depend on timing precision (same redraw rule as
    scripts.make_set)."""
    while True:
        script = scripts.make_script(rng, g)
        expected = run_script(cfg, script)
        if not expected.pop("near_boundaries"):
            return {"script": script, "expected": expected,
                    "tags": scripts.tags_of(script, expected)}


def make_case(kind, index, rng, g, cfg):
    if kind == "validation":
        names = ["none"] + sorted(MUTATIONS) + sorted(NAMED)
        return cases.make_validation_case(rng, g, cfg, names[index % len(names)])
    if kind == "sequences":
        return sequences.make_sequence(rng, g, cfg)
    if kind == "limits":
        return limits.make_limit_sequence(rng, g, cfg, sorted(limits.VARIANTS)[index % 3])
    if kind == "publication":
        return histories.make_history(rng, g, cfg)[0]
    if kind == "client":
        return _client_case(rng, g, cfg)
    if kind == "concurrency":
        return cases.make_concurrency_group(rng, g, cfg)
    if kind in recheck_cases.KINDS:
        return recheck_cases.make_recheck_case(kind, index, rng, g, cfg)
    raise ValueError(f"unknown kind {kind}")


def generate(kind, count, seed, offset=0, resolve=False):
    """Yields (case_id, case) for indexes offset .. offset + count - 1."""
    g = checks.bundle(latest_geom_version())
    cfg = base_config(g)
    for index in range(offset, offset + count):
        case_id = f"{kind}/{seed}/{index}"
        case = make_case(kind, index, random.Random(case_id), g, cfg)
        if resolve and kind in EVENT_KINDS:
            case["events"] = sequences.resolve(case["events"])
        yield case_id, case


def header(kind, count, seed, offset):
    g = checks.bundle(latest_geom_version())
    return {"header": True, "kind": kind, "seed": seed, "offset": offset, "count": count,
            "geom_version": g.geom_version, "config": base_config(g)}


def dumps(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def main(argv=None, out=None):
    out = out or sys.stdout
    ap = argparse.ArgumentParser(prog="python -m ingest_gen.cli")
    ap.add_argument("kind", choices=KINDS)
    ap.add_argument("--count", type=int, default=500)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--resolve", action="store_true",
                    help="write repeated bodies in full instead of {body_of: i}")
    ap.add_argument("--no-header", action="store_true")
    args = ap.parse_args(argv)
    if args.count < 0 or args.offset < 0:
        ap.error("--count and --offset must be 0 or more")
    if not args.no_header:
        out.write(dumps(header(args.kind, args.count, args.seed, args.offset)) + "\n")
    for case_id, case in generate(args.kind, args.count, args.seed, args.offset, args.resolve):
        out.write(dumps(dict(case, case_id=case_id)) + "\n")
        out.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
