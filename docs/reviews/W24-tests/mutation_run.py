"""W24 review, S3: mutation run over the publication rules.

  RM_REPO=/path/to/a/COPY tools/ingest_ref/.venv/bin/python docs/reviews/W24-tests/mutation_run.py [--list] [ids...]

Use a throwaway clone: Python mutants edit files in RM_REPO, SQL mutants replace functions
and views in the LOCAL database (restored after each mutant). For every mutant:
1. pgTAP files 03, 12 and 13 (what CI runs for W24). Killed there: "pgtap".
2. Otherwise the export tool's tests with one history of each kind
   (RM_REPLAY_HISTORIES=1). Killed there: "export" (these tests are not in CI).
3. Otherwise "SURVIVED".
One line per mutant is appended to RM_MUTATION_OUT (default /tmp/w24-mutation.tsv)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(os.environ.get("RM_REPO") or Path(__file__).resolve().parents[3])
OUT = Path(os.environ.get("RM_MUTATION_OUT", "/tmp/w24-mutation.tsv"))
PY = os.environ.get("RM_PYTHON", str(REPO / "tools/ingest_ref/.venv/bin/python"))
MIG = REPO / "supabase" / "migrations"
S200, S300, S400, S500 = (MIG / f"20261223000{n}00_w24_{name}.sql" for n, name in
                          ((2, "staging"), (3, "release"), (4, "stats"), (5, "api_views")))
EXP = REPO / "tools" / "export" / "export"
PGTAP = ["supabase/tests/03_exporter_and_public_views.test.sql",
         "supabase/tests/12_public_views_stats.test.sql", "supabase/tests/13_weekly_release.test.sql"]

PAIRS = "       and count(distinct pair) >= (pc->>'field_value_min_pairs')::int"
BATCHES = "\n       and count(distinct publish_batch) >= (pc->>'field_value_min_batches')::int"
ALLOW_V = ("\n      and r.filter_version in (select x::int from app.config c, jsonb_array_elements_text(c.value) x\n"
           "                               where c.key = 'publish_filter_versions')")
ALLOW_R = ("\n  and r.filter_version in (select x::int from app.config c, jsonb_array_elements_text(c.value) x\n"
           "                           where c.key = 'publish_filter_versions')")
DECIDE = ("  update app.rides r set period_rule = d.rule\n"
          "  from pg_temp.w24_due d where d.ride_id = r.ride_id and r.period_rule is null;\n")
COUNT_N = "  select count(*) into n from pg_temp.w24_due d where d.period is not null;\n"

# id, file, old, new, occurrence (1 = first), what it breaks
M = [
    ("R01", S300, "- 1) + 14;", "- 1) + 7;", 1, "release one week early"),
    ("R02", S300, " and r.staged_on is not null", "", 1, "release a ride that is not staged"),
    ("R03", S300, "\n    and r.filter_version = any (allowed)", "", 1, "release a ride with a filter version off the list"),
    ("R04", S300, "< (pc->>'small_pair_rides')::int", "< (pc->>'small_pair_rides')::int - 1", 1, "small pair limit one lower"),
    ("R05", S300, "and e.batch_week = d.batch_week and e.pair", "and e.pair", 1, "small pair counted across batches"),
    ("R06", S300, "where e.period_rule is null\n", "where true\n", 1, "small pair count includes decided rides"),
    ("R07", S300, "if n < (pc->>'min_batch_rides')::int then", "if n < (pc->>'min_batch_rides')::int - 1 then", 1, "batch minimum one lower"),
    ("R08", S300, "from pg_temp.w24_due d where d.period is not null;\n  if n", "from pg_temp.w24_due d;\n  if n", 1, "batch minimum counts held rides that do not go out"),
    ("R09", S300, COUNT_N, DECIDE + COUNT_N, 1, "small pair decided in a run that releases nothing (the old model)"),
    ("R10", S300, "when today >= (app.batch_month(d.received_date) + interval '1 month')::date", "when today >= app.batch_month(d.received_date)", 1, "held ride does not wait for the month to end"),
    ("R11", S300, "then app.month_label(app.batch_month(d.received_date)) end", "then app.month_label(app.batch_month(app.started_local(d.started_hour)::date)) end", 1, "held ride carries the month of its start"),
    ("R12", S300, "when d.rule = 'week' then app.week_label(app.started_local(d.started_hour)::date)", "when d.rule = 'week' then app.week_label(d.received_date)", 1, "week period from the receive date"),
    ("R13", S300, "least(r.from_station, r.to_station) || '|' || greatest(r.from_station, r.to_station) as pair", "r.from_station || '|' || r.to_station as pair", 1, "station pair with direction"),
    ("R14", S300, "batch text := app.week_label(today - 14);", "batch text := app.week_label(today - 7);", 1, "batch label one week late"),
    ("R15", S200, "when p_hour between 5 and 9 then 'morning'", "when p_hour between 5 and 10 then 'morning'", 1, "day part boundary 10:00"),
    ("R16", S200, "when p_hour between 15 and 19 then 'evening'", "when p_hour between 15 and 20 then 'evening'", 1, "day part boundary 20:00"),
    ("R17", S200, "- 1) + 3)::date", "- 1) + 0)::date", 1, "month of a week from its Monday"),
    ("R18", S200, "select p_started at time zone 'Asia/Jerusalem'", "select p_started at time zone 'UTC'", 1, "ride start in UTC, not Israel time"),
    ("R19", S200, "  delete from app.samples where ride_id = p_ride_id;", "  perform 1;", 1, "samples kept after staging"),
    ("R20", S300, "day_part = app.day_part(extract(hour from app.started_local(r.started_hour))::int)", "day_part = app.day_part(extract(hour from r.started_hour at time zone 'UTC')::int)", 1, "day part from the UTC hour"),
    ("T01", S400, PAIRS, "", 1, "value named without the station pair spread"),
    ("T02", S400, BATCHES, "", 1, "value named without the batch spread"),
    ("T03", S400, "having count(*) >= (pc->>'field_value_min_rides')::int", "having count(*) >= (pc->>'field_value_min_rides')::int - 1", 1, "named value floor one lower"),
    ("T04", S400, PAIRS, "", 2, "maker fold named without the pair spread"),
    ("T05", S400, "lateral (select n >= (pc->>'field_value_min_rides')::int as ok) k", "lateral (select true as ok) k", 1, "medians for a row under the floor"),
    ("T06", S400, ALLOW_V, "", 1, "statistics count rides with a withdrawn filter version"),
    ("T07", S400, "case when m.metric = 'rides' then count(*) else count(m.v) end,\n         percentile_cont(0.1)", "count(*),\n         percentile_cont(0.1)", 1, "segment metric count = all rides"),
    ("T08", S400, "case when m.metric = 'rides' then count(*) else count(m.v) end,\n         percentile_cont(0.5) within group (order by m.v)\n  from app.visible", "count(*),\n         percentile_cont(0.5) within group (order by m.v)\n  from app.visible", 1, "route metric count = all rides"),
    ("T09", S400, "where r.trust = 2) t(trust_level);", "where r.trust >= 1) t(trust_level);", 1, "segment attested includes trust 1"),
    ("T10", S400, "from v where v.period_rule = 'week'", "from v", 1, "held ride also counted in the month of its start week"),
    ("T11", S400, "when p_kind = 'ms' then (round(p_value / 10) * 10)::real", "when p_kind = 'ms' then p_value::real", 1, "field latency median not coarse"),
    ("T12", S400, "greatest(0, (rs.seconds - rs.no_service_s - rs.no_data_s))", "greatest(0, (rs.seconds - rs.no_service_s))", 1, "segment connected share ignores no data"),
    ("T13", S400, "when 5 then 'friday' when 6 then 'saturday'", "when 6 then 'friday' when 7 then 'saturday'", 1, "day type one day late"),
    ("T14", S400, "percentile_cont(0.1) within group (order by m.v),", "percentile_cont(0.2) within group (order by m.v),", 1, "p10 is p20"),
    ("T15", S400, "case when s.track_km >= 1 then s.dropouts * 100.0 / s.track_km end", "case when s.track_km >= 1 then s.dropouts * 10.0 / s.track_km end", 1, "dropouts per 10 km"),
    ("T16", S400, "union all select v.ride_id, v.period from v\n", "union all select v.ride_id, v.period from v where v.period_rule = 'week'\n", 1, "held ride not counted in its month"),
    ("T17", S400, "n / (pc->>'count_round_to')::int * (pc->>'count_round_to')::int,", "n,", 1, "field counts not rounded"),
    ("V01", S500, ALLOW_R, "", 1, "rides_public shows a withdrawn filter version"),
    ("V02", S500, "from app.deletions d where d.was_published;", "from app.deletions d;", 1, "tombstones name rides that were never released"),
    ("V03", S500, "where r.status = 'processed' and r.staged_on is null);", "where r.status in ('processed', 'quarantined') and r.staged_on is null);", 1, "exporter reads samples of quarantined rides"),
    ("V04", S500, "create view api.rides_public with (security_barrier) as", "create view api.rides_public as", 1, "rides_public without security_barrier"),
    ("P01", EXP / "nightly.py", 'out["removed_public"] = remove_deleted_public_files(db, public)', 'out["removed_public"] = 0', 1, "nightly keeps the public file of a deleted ride"),
    ("P02", EXP / "nightly.py", 'out["removed_objects"] = remove_deleted_objects(db, private)', 'out["removed_objects"] = 0', 1, "nightly keeps private objects of deleted rides"),
    ("P03", EXP / "weekly.py", "        public.delete(key)\n        public.purge(key)\n        out[\"removed\"] += 1", "        out[\"removed\"] += 1", 1, "weekly leaves the file of a withheld or deleted ride public"),
    ("P04", EXP / "cli.py", 'failed ({type(e).__name__})', 'failed ({e})', 1, "CI log prints the error message"),
    ("P05", EXP / "nightly.py", "    if measure:\n", "    from . import weekly\n    weekly.sync(db, private, public)\n    if measure:\n", 1, "nightly rewrites index, statistics and tombstones"),
    ("P06", EXP / "db.py", '                self.exp.execute("set local role exporter")\n', "", 1, "the export reads as the privileged user"),
    ("P07", EXP / "cli.py", "if not r2 and any(", "if False and any(", 1, "remote database accepted without --r2"),
    ("P08", EXP / "publicfiles.py", '        if kind == "no_data":\n            continue\n', "", 1, "no_data events published"),
    ("P09", EXP / "stores.py", 'return f"{kind}/{secrets.token_hex(16)}.json.gz"', 'return f"{kind}/{int(__import__(\'time\').time() * 1e6):032x}.json.gz"', 1, "private keys from the clock, not random"),
    ("P10", EXP / "cli.py", '    print(f"{a.job}: ok")', '    print(f"{a.job}: ok", len(os.listdir(a.public)))', 1, "CI log prints a count"),
]


def psql(sql: str):
    subprocess.run(["docker", "exec", "-i", "supabase_db_receptionmonitor", "psql", "-U", "postgres", "-X", "-q",
                    "-v", "ON_ERROR_STOP=1"], input=sql.encode(), check=True, capture_output=True)


def replaceable(sql: str) -> str:
    sql = re.sub(r"^create function ", "create or replace function ", sql, flags=re.M)
    return re.sub(r"^create view (\S+) with \(security_barrier\) as", r"create or replace view \1 with (security_barrier) as",
                  re.sub(r"^create view (\S+) as", r"drop view \1; create view \1 as", sql, flags=re.M), flags=re.M)


def mutate(text, old, new, nth):
    parts = text.split(old)
    assert len(parts) > nth, f"pattern not found {nth} times: {old[:50]!r}"
    return old.join(parts[:nth]) + new + old.join(parts[nth:])


def run(cmd, cwd, env=None, timeout=540):
    try:
        p = subprocess.run(cmd, cwd=cwd, env={**os.environ, **(env or {})}, capture_output=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).decode(errors="replace")
    except subprocess.TimeoutExpired:
        return 124, "timeout"


def clean_db():
    """pgTAP tests 12 and 13 expect the database as the migrations leave it: empty ride
    tables, the production config, no test clock."""
    for p in (REPO / "supabase" / "harness", REPO / "tools" / "ingest_ref"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    from ingest_ref.config import load_config
    from rpcdb import RpcDb
    r = RpcDb()
    r.reset(load_config(), 0)
    with r.conn.transaction():
        r.conn.execute("delete from app.test_clock")
        r.conn.execute("truncate app.ride_objects, app.releases, app.segment_stats, app.route_stats, app.field_stats")
    r.conn.close()


def tests():
    clean_db()
    rc, out = run(["supabase", "test", "db"] + PGTAP, REPO)
    if rc != 0:
        m = re.findall(r"^(\S+\.test\.sql) .*?Failed: (\d+)\)", out, flags=re.M) or re.findall(r"Failed tests?:\s+([\d, -]+)", out)
        return "pgtap", str(m)[:80]
    rc, out = run([PY, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "tests"], REPO / "tools" / "export",
                  {"RM_REPLAY_HISTORIES": "1"})
    if rc != 0:
        m = re.findall(r"^(?:FAILED|ERROR) (\S+)", out, flags=re.M)
        return "export", (m[0] if m else out.strip().splitlines()[-1])[:80]
    return "SURVIVED", ""


def main(argv):
    if "--list" in argv:
        for m in M:
            print(m[0], m[1].name, "-", m[5])
        return
    ids = [a for a in argv if not a.startswith("-")] or [m[0] for m in M]
    for mid, path, old, new, nth, what in M:
        if mid not in ids and "BASE" not in ids:
            continue
        if "BASE" in ids:
            t0 = time.time()
            verdict, detail = tests()
            OUT.open("a").write(f"BASE\t{verdict}\t{detail}\t{time.time() - t0:.0f}s\tno mutation\n")
            return
        original = path.read_text()
        mutated = mutate(original, old, new, nth)
        t0 = time.time()
        try:
            if path.suffix == ".sql":
                try:
                    psql(replaceable(mutated))
                    verdict, detail = tests()
                except subprocess.CalledProcessError as e:
                    verdict, detail = "INVALID", e.stderr.decode(errors="replace").strip().splitlines()[-1][:80]
            else:
                path.write_text(mutated)
                verdict, detail = tests()
        finally:
            if path.suffix == ".sql":
                psql(replaceable(original))
            else:
                path.write_text(original)
        OUT.open("a").write(f"{mid}\t{verdict}\t{detail}\t{time.time() - t0:.0f}s\t{what}\n")


if __name__ == "__main__":
    main(sys.argv[1:])
