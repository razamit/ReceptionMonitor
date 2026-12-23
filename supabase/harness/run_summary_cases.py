"""Random rides, model against SQL: events, segment rows, ride values and statistics.

  tools/ingest_ref/.venv/bin/python supabase/harness/run_summary_cases.py --count 1000 --seed 1

Each case is one generated ride with random radio states (not read, out of service, every
data state, changing radio types and cells), random signal values and tests, and gaps in
time. It goes through rpc.ingest_chunk and rpc.finish_ride. The harness reads the snapped
samples back and compares, with tools/ingest_ref/ingest_ref/summaries.py on them:
ride_events, the radio class rows of ride_segments, then after app.stage_ride the rows
"all" and ride_summaries, then after app.refresh_public_stats the statistics of this one
ride. Case k of a seed is the same in every run (--offset k --count 1). Exit code 1 on any
difference. The last lines count the situations the cases reached; a missing one fails.
"""

from __future__ import annotations

import argparse
import collections
import random
import sys

from psycopg.rows import dict_row

from rpcdb import REPO, RpcDb

sys.path.insert(0, str(REPO / "tools" / "ingest_ref"))

from ingest_gen import rides as R  # noqa: E402
from ingest_gen.sequences import BASE  # noqa: E402
from ingest_ref import checks, summaries as S  # noqa: E402
from ingest_ref.config import load_config, with_values  # noqa: E402
from ingest_ref.paths import latest_geom_version  # noqa: E402

MODES = ("none", "off", "on", "nodata", "unread")
SIGNALS = {"rsrp": (-140, -44), "rsrq": (-20, -3), "rssi": (-113, -51), "sinr": (-20, 30),
           "nr_ss_rsrp": (-140, -44), "nr_ss_rsrq": (-20, -3), "nr_ss_sinr": (-20, 30)}
NEEDED = ("ride never read", "data state never read", "partly read", "dropout over unread samples",
          "no_data over an unread data state", "dropout ended by an unread data state",
          "dropout ended by an unread sample", "time gap over 60 s", "test in an unread sample")


# ---- the ride --------------------------------------------------------------------------------
def radio(rng, mode, android):
    """The radio fields of one sample in a mode; {} when the radio was not read."""
    if mode == "none":
        return {}
    state = {"on": "connected", "unread": "unknown",
             "nodata": rng.choice(["connecting", "disconnected", "suspended"]),
             "off": rng.choice(["connected", "disconnected", "suspended", "unknown"])}[mode]
    rat = "NONE" if mode == "off" and rng.random() < 0.8 else rng.choice(["LTE", "LTE", "LTE", "NR", "3G", "2G"])
    out = {"rat": rat, "in_service": mode != "off", "data_state": state,
           "transport": rng.choice(["cellular", "wifi", "none", "other"])}
    if android:
        for k, (lo, hi) in SIGNALS.items():
            if rng.random() < 0.5:
                out[k] = rng.randint(lo, hi)
        if rng.random() < 0.7:
            out["cell_id"] = rng.randint(1, 3)
        if rng.random() < 0.7:
            out["pci"] = rng.randint(1, 3)
    return out


def modes(rng, n):
    """One mode per sample, in stretches; some rides stay in one mode, or never leave two."""
    x = rng.random()
    pool = {0: ("none",), 1: ("unread",)}.get(int(x * 25)) or rng.sample(MODES, rng.randint(2, 5))
    out = []
    while len(out) < n:
        out += [rng.choice(pool)] * rng.choice([1, 1, 1, 2, 3, 5, 20])
    return out[:n]


def make_case(seed, k, g):
    rng = random.Random(f"summary/{seed}/{k}")
    ride = R.make_ride(rng, g, start_epoch=BASE - 3 * 3600, min_m=16000, max_m=30000)
    android = ride["header"]["platform"] == "android"
    rows = ride["samples"]
    if rng.random() < 0.4:  # a time gap: samples in the middle are missing
        cut = min(rng.randint(5, 25), len(rows) - 62)
        if cut > 0:
            at = rng.randrange(5, len(rows) - cut - 5)  # the last sample stays: it carries duration_s
            del rows[at:at + cut]
    ride["header"]["sample_count"] = len(rows)
    for s, mode in zip(rows, modes(rng, len(rows))):
        R.drop_radio(s)
        s.update(radio(rng, mode, android))
        if rng.random() < 0.1:
            s.update(down_kbps=rng.randint(10, 90000), down_bytes=1000, down_ms=500)
        if rng.random() < 0.1:
            s.update(up_kbps=rng.randint(10, 9000), up_bytes=1000, up_ms=500)
    return ride, R.split_counts(rng, len(rows))


# ---- the comparison --------------------------------------------------------------------------
def close(a, b):
    if a is None or b is None or isinstance(b, (str, bool, list)):
        return a == b
    return abs(a - b) <= 1e-5 * max(1.0, abs(b))


def compare(what, got, want):
    """got: a database row; want: the model's. Every key of the model's row is compared."""
    return [f"{what} {k}: sql {got.get(k)!r} model {v!r}" for k, v in want.items() if not close(got.get(k), v)]


def compare_rows(what, got, want):
    if set(got) != set(want):
        return [f"{what}: rows only in sql {sorted(set(got) - set(want))[:3]}, only in the model {sorted(set(want) - set(got))[:3]}"]
    return [p for k in want for p in compare(f"{what} {k}", got[k], want[k])]


def situations(samples, evs):
    known = [S.known(s) for s in samples]
    states = [S.state(s) if S.known(s) else "none" for s in samples]
    at = {s["t_offset_s"]: i for i, s in enumerate(samples)}
    if not any(known):
        yield "ride never read"
    elif not all(known):
        yield "partly read"
    if set(states) == {"unread"}:
        yield "data state never read"
    if any(b["t_offset_s"] - a["t_offset_s"] > 60 for a, b in zip(samples, samples[1:])):
        yield "time gap over 60 s"
    if any(not k and s.get("probe_ok") is not None for k, s in zip(known, samples)):
        yield "test in an unread sample"
    for e in evs:
        if e["duration_s"] is None:
            continue
        i, j = at[e["t_offset_s"]], at[e["t_offset_s"] + e["duration_s"]]
        if e["kind"] == "dropout":
            if "none" in states[i:j]:
                yield "dropout over unread samples"
            if states[j] in ("unread", "none"):
                yield "dropout ended by an unread " + ("sample" if states[j] == "none" else "data state")
        elif "unread" in states[i:j]:
            yield "no_data over an unread data state"


def run_case(db, cfg, ride, sizes, tags):
    rid = ride["ride_id"]
    db.reset(cfg, BASE)
    db.conn.execute("truncate app.ride_objects, app.segment_stats, app.route_stats")
    for body in R.chunks_of(ride, sizes):
        a = db.call("chunk", body)
        if a["http"] != 200:
            return [f"chunk refused: {a}"]
    a = db.call("finish", R.finish_of(ride, len(sizes)))
    if a["body"].get("status") != "accepted":
        return [f"not accepted: {a}"]

    cur = db.conn.cursor(row_factory=dict_row)
    rows = lambda sql: cur.execute(sql, (rid,)).fetchall()  # noqa: E731
    samples = rows("select * from app.samples where ride_id = %s order by idx")
    got = rows("select * from app.ride_events where ride_id = %s order by idx")
    want = S.events(samples)
    tags.update(set(situations(samples, want)))
    problems = [] if len(got) == len(want) else [f"events: sql {len(got)}, model {len(want)}"]
    for i, (x, y) in enumerate(zip(got, want)):
        problems += compare(f"event {i}", x, y)
    segments = "select * from app.ride_segments where ride_id = %s"
    problems += compare_rows("class row", {(r["segment_id"], r["rat_class"]): r for r in rows(segments)}, S.class_rows(samples))

    key = ride["ride_id"].replace("-", "")
    db.conn.execute("select app.stage_ride(%s, %s, %s)", (rid, f"archive/{key}.json.gz", f"staged/{key}.json.gz"))
    alls = S.all_rows(samples)
    problems += compare_rows("row all", {r["segment_id"]: r for r in rows(segments) if r["rat_class"] == "all"}, alls)
    values = S.ride_values(samples)
    problems += compare("ride", rows("select * from app.ride_summaries where ride_id = %s")[0], values)

    db.conn.execute(
        "update app.rides set status = 'published', publish_batch = '2027-W01', period = '2027-W01', "
        "period_rule = 'week', day_part = 'morning', published_on = received_date, route_id = 'r' where ride_id = %s", (rid,))
    db.conn.execute("select app.refresh_public_stats()")
    where = "where period = 'all' and platform = 'all' and trust_level = 'all'"
    stats = {m: v for m, v in db.conn.execute(f"select metric, p50 from app.route_stats {where}").fetchall()}
    problems += compare("route_stats", stats, {
        "connected_share": values["connected_share"], "nr_share": values["nr_share"],
        "dropouts_per_100km": S.dropouts_per_100km(values)})
    per = {(s, c): {"share": v} for s, c, v in db.conn.execute(
        f"select segment_id, rat_class, p50 from app.segment_stats {where} and metric = 'connected_share'").fetchall()}
    model = {**{(s, "all"): r for s, r in alls.items()}, **S.class_rows(samples)}
    problems += compare_rows("segment_stats", per, {k: {"share": S.segment_connected_share(r)} for k, r in model.items()})
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--offset", type=int, default=0)
    a = ap.parse_args()
    g = checks.bundle(latest_geom_version())
    cfg = with_values(load_config(), accepted_geom_versions=[g.geom_version])
    db, failed, tags = RpcDb(), 0, collections.Counter()
    for k in range(a.offset, a.offset + a.count):
        ride, sizes = make_case(a.seed, k, g)
        problems = run_case(db, cfg, ride, sizes, tags)
        if problems:
            failed += 1
            if failed <= 10:
                print(f"FAIL summary/{a.seed}/{k}: " + "; ".join(problems[:4]))
    db.conn.execute("truncate app.rides, app.ride_objects, app.segment_stats, app.route_stats cascade")
    db.conn.execute("delete from app.test_clock")
    print(f"summary: {a.count - failed}/{a.count} rides equal the model")
    print("situations: " + ", ".join(f"{k} {tags[k]}" for k in NEEDED))
    missing = [k for k in NEEDED if not tags[k]] if a.count >= 200 else []
    if missing:
        print(f"not reached: {missing}")
    return 1 if failed or missing else 0


if __name__ == "__main__":
    sys.exit(main())
