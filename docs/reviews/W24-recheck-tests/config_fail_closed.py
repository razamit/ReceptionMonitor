"""W24 re-check, finding 3: what the release does with a missing, empty or broken config.

Part A (one transaction, rolled back): eight due rides, production shape of the config
with low thresholds (min_batch_rides 6, small_pair_rides 3). For every variant of the
three config values that the release reads, app.weekly_release() and
app.refresh_public_stats() are called. Fail closed means: an error, or nothing released.
"FAIL OPEN" is printed when rides are released although a threshold is not a whole number
of at least 1. The two functions are called one by one here, each in its own savepoint.
The weekly job calls them in one transaction, so there an error of the second (the
geometry version rows) also undoes the release.

Part B (real jobs): after a release the owner withdraws every filter version
(publish_filter_versions = []). Does the weekly job take the ride files down?
Ticket 0030, item 1. Then the same with a list that names a version no ride has.

Exit code: number of FAIL OPEN lines, plus 1 when part B leaves the ride files public."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import psycopg
from _recheck import World, bundle_and_config
from export.db import LOCAL_DSN

GOOD = {"publication": {"min_batch_rides": 6, "small_pair_rides": 3}, "publish_filter_versions": [1]}
MISSING = object()

VARIANTS = [
    ("control: full config", {}),
    ("publication: row missing", {"publication": MISSING}),
    ("publication: json null", {"publication": None}),
    ("publication: {}", {"publication": {}}),
    ("publication: an array", {"publication": [6, 3]}),
    ("min_batch_rides missing", {"publication": {"small_pair_rides": 3}}),
    ("min_batch_rides misspelt", {"publication": {"min_batch_ride": 6, "small_pair_rides": 3}}),
    ("min_batch_rides null", {"publication": {"min_batch_rides": None, "small_pair_rides": 3}}),
    ("min_batch_rides 0", {"publication": {"min_batch_rides": 0, "small_pair_rides": 3}}),
    ("min_batch_rides -5", {"publication": {"min_batch_rides": -5, "small_pair_rides": 3}}),
    ("min_batch_rides 0.4", {"publication": {"min_batch_rides": 0.4, "small_pair_rides": 3}}),
    ("min_batch_rides '6' (a string)", {"publication": {"min_batch_rides": "6", "small_pair_rides": 3}}),
    ("min_batch_rides '' (empty string)", {"publication": {"min_batch_rides": "", "small_pair_rides": 3}}),
    ("min_batch_rides true", {"publication": {"min_batch_rides": True, "small_pair_rides": 3}}),
    ("min_batch_rides [6]", {"publication": {"min_batch_rides": [6], "small_pair_rides": 3}}),
    ("small_pair_rides missing", {"publication": {"min_batch_rides": 6}}),
    ("small_pair_rides null", {"publication": {"min_batch_rides": 6, "small_pair_rides": None}}),
    ("small_pair_rides 0", {"publication": {"min_batch_rides": 6, "small_pair_rides": 0}}),
    ("small_pair_rides '' (empty string)", {"publication": {"min_batch_rides": 6, "small_pair_rides": ""}}),
    ("small_pair_rides 2.5", {"publication": {"min_batch_rides": 6, "small_pair_rides": 2.5}}),
    ("filter versions: row missing", {"publish_filter_versions": MISSING}),
    ("filter versions: json null", {"publish_filter_versions": None}),
    ("filter versions: []", {"publish_filter_versions": []}),
    ("filter versions: {}", {"publish_filter_versions": {}}),
    ("filter versions: 1 (a number)", {"publish_filter_versions": 1}),
    ("filter versions: [null]", {"publish_filter_versions": [None]}),
    ("filter versions: ['x']", {"publish_filter_versions": ["x"]}),
    ("filter versions: [0] (no ride has it)", {"publish_filter_versions": [0]}),
    ("geometry version: row missing", {"current_geom_version": MISSING}),
    ("geometry version: json null", {"current_geom_version": None}),
    ("geometry version: unknown", {"current_geom_version": "1999-01-01.1"}),
]


def call(c, sql):
    try:
        with c.transaction():
            return c.execute(sql).fetchone()[0]
    except psycopg.Error as e:
        return "error: " + (e.diag.message_primary or type(e).__name__)[:70]


def part_a(w) -> int:
    opened = 0
    c = psycopg.connect(LOCAL_DSN)
    try:
        for name, change in VARIANTS:
            with c.transaction(force_rollback=True):
                for key, value in {**GOOD, **change}.items():
                    c.execute("delete from app.config where key = %s", (key,))
                    if value is not MISSING:
                        c.execute("insert into app.config (key, value) values (%s, %s::jsonb)", (key, json.dumps(value)))
                rel = call(c, "select app.weekly_release()")
                rules = c.execute("select count(*) filter (where status = 'published'), "
                                  "count(*) filter (where period_rule = 'week'), "
                                  "count(*) filter (where period_rule = 'month') from app.rides").fetchone()
                stats = call(c, "select app.refresh_public_stats()")
                try:
                    with c.transaction():
                        visible = c.execute("select count(*) from api.rides_public").fetchone()[0]
                except psycopg.Error as e:
                    visible = "error: " + (e.diag.message_primary or "")[:40]
                pub = {**GOOD, **change}.get("publication")
                sane = isinstance(pub, dict) and all(
                    str(pub.get(k)).isdigit() and int(pub.get(k)) >= 1 and not isinstance(pub.get(k), bool)
                    for k in ("min_batch_rides", "small_pair_rides"))
                is_open = rules[0] > 0 and not sane
                opened += is_open
                print(f"{'FAIL OPEN' if is_open else 'ok       '} {name:38} release: {rel!s:60} published {rules[0]}, "
                      f"week {rules[1]}, month {rules[2]}; stats: {str(stats)[:60]}; visible rides: {visible}")
    finally:
        c.close()
    return opened


def part_b(w) -> int:
    assert w.weekly()["released"] == 8
    left = 0
    for value in ([], [0]):
        w.rp.rpc.apply({"op": "set_config", "key": "publish_filter_versions", "value": value})
        try:
            out = w.weekly()
        except Exception as e:  # noqa: BLE001
            out = f"failed ({type(e).__name__})"
        files = len(w.rp.ride_file_ids())
        index = w.rp.public_json("rides/index.json")
        print(f"{'FINDING  ' if files else 'ok       '}publish_filter_versions = {value}: weekly job: {out}; "
              f"ride files still public: {files}; rides in rides/index.json: {len(index['rides']) if index else 0}")
        left += bool(files) and value == []
    return left


def main():
    g, cfg = bundle_and_config()
    with tempfile.TemporaryDirectory() as tmp:
        w = World(g, cfg, Path(tmp))
        try:
            n = part_a(w)
            n += part_b(w)
        finally:
            w.rp.close()
    return n


if __name__ == "__main__":
    sys.exit(main())
