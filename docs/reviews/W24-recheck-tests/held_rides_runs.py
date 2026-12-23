"""W24 re-check, ticket 0029: in which weekly run does a held ride leave?

Part 1, the calendar. For every run date t of 2026 to 2056 and every receive date d of the
100 days before it, with the database's own app.batch_month: the test of the release,
batch_month(t - 7) > batch_month(d), is true exactly when every ISO week of d's month is
due at t (t >= its Monday + 14). So in the first run that lets a month go, every ride of
that month is due, whatever the weekday of the run and however many runs were missed,
and no month waits longer than that.

Part 2, scenarios on app.weekly_release() itself with the production thresholds (20 and
5), in one transaction that is rolled back. January 2027 (ISO weeks 01 to 04), one ride
alone on its station pair in each week ("rare", so held), and 22 rides a week on a busy
pair. For every scenario the script prints the run each held ride left in. A scenario
FAILS when held rides of January that were staged in time leave in more than one run.
Rides that are staged late or whose filter version returns may leave alone (ticket 0029,
"What stays"); they are printed with what the run date gives away.

Exit code: failures."""

from __future__ import annotations

import datetime as dt
import sys

import psycopg

DSN = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
RARE = [("akko", "nahariya"), ("akko", "haifa-center"), ("nahariya", "haifa-center"), ("akko", "binyamina")]
BUSY = ("haifa-hof-hacarmel", "tel-aviv-hahagana")
MONDAYS = [dt.date(2027, 1, 4) + dt.timedelta(days=7 * i) for i in range(12)]  # W01 ...

HELPERS = """
create function pg_temp.at(t timestamptz) returns void language sql as $f$
  delete from app.test_clock;
  insert into app.test_clock values (true, extract(epoch from t)::bigint) $f$;
create function pg_temp.rid(n int) returns uuid language sql immutable as $f$
  select (lpad(to_hex(n), 8, '0') || '-0000-4000-8000-000000000000')::uuid $f$;
create function pg_temp.ride(n int, rcv date, fr text, t text, fv int default 1, staged boolean default true)
returns void language plpgsql as $f$
begin
  insert into app.rides (ride_id, secret_hash, status, trust, received_date, schema_version,
    geom_version, platform, app_version, os_version, filter_version, budget_profile,
    consent_version, device_maker, device_model, operator_mccmnc, operator_source,
    network_group, sim_mccmnc, roaming, multi_sim, started_hour, duration_s, sample_count,
    test_bytes_down, test_bytes_up, from_station, to_station, line_ids, staged_on)
  values (pg_temp.rid(n), sha256(n::text::bytea), 'processed', 1, rcv, 1,
    (select c.value #>> '{}' from app.config c where c.key = 'current_geom_version'), 'android',
    '1.0.0', '16', fv, 'light', 1, 'samsung', 'SM-A', '42502', 'api', 'cellcom', '42502', false, false,
    (rcv::timestamp + interval '7 hours') at time zone 'Asia/Jerusalem',
    3600, 100, 0, 0, fr, t, array['coast'], case when staged then rcv + 1 end);
  insert into app.ride_summaries (ride_id, sample_count, seconds, track_km, dropouts)
  values (pg_temp.rid(n), 100, 3600, 50, 0);
end $f$;
"""


def calendar(c) -> int:
    early, delayed = c.execute("""
      with t as (select g::date as t from generate_series(date '2026-01-01', date '2056-12-31', interval '1 day') g),
           x as (select t.t, (t.t - k) as d, (t.t - k) - (extract(isodow from t.t - k)::int - 1) as monday
                 from t, generate_series(0, 100) k),
           y as (select x.*, app.batch_month(t - 7) > app.batch_month(d) as let_go,
                        exists (select 1 from generate_series(-5, 5) j
                                where app.batch_month(monday + 7 * j) = app.batch_month(d)
                                  and t < monday + 7 * j + 14) as a_week_not_due
                 from x)
      select count(*) filter (where let_go and a_week_not_due),
             count(*) filter (where not let_go and not a_week_not_due and t >= monday + 14)
      from y""").fetchone()
    print(f"{'FAILED' if early or delayed else 'ok    '}   calendar, every run date of 2026 to 2056 and every receive date of the "
          f"100 days before: a month let go while one of its weeks is not due: {early}; a month kept "
          f"although all its weeks are due: {delayed}")
    return bool(early or delayed)


def config(c, allow=(1,)):
    for key, value in (("publication", '{"min_batch_rides": 20, "small_pair_rides": 5}'),
                       ("publish_filter_versions", str(list(allow)))):
        c.execute("insert into app.config (key, value) values (%s, %s::jsonb) "
                  "on conflict (key) do update set value = excluded.value", (key, value))


def seed(c, busy_per_week=22, weeks=10, rare_weeks=4, late=None, fv2=None):
    """Ride numbers: 1000 * (week + 1) + i busy, week + 1 rare. `late`: the rare ride of that
    week is not staged. `fv2`: the rare ride of that week carries filter version 2."""
    for w in range(weeks):
        day = MONDAYS[w] + dt.timedelta(days=1)
        c.execute("select pg_temp.ride(%s + n, %s, %s, %s) from generate_series(1, %s) n",
                  (1000 * (w + 1), day, *BUSY, busy_per_week if not callable(busy_per_week) else busy_per_week(w)))
        if w < rare_weeks:
            c.execute("select pg_temp.ride(%s, %s, %s, %s, %s, %s)",
                      (w + 1, day + dt.timedelta(days=2), *RARE[w], 2 if fv2 == w else 1, late != w))


def run(c, day):
    c.execute("select pg_temp.at(%s)", (f"{day} 04:00+02",))
    return c.execute("select app.weekly_release()").fetchone()[0]


def held(c):
    return c.execute("select ('x' || left(ride_id::text, 8))::bit(32)::int, published_on, period, period_rule, "
                     "app.week_label(received_date) from app.rides where ('x' || left(ride_id::text, 8))::bit(32)::int < 100 "
                     "order by 1").fetchall()


def scenario(c, name, runs, in_time=(1, 2, 3, 4), before=None, between=None, **kw) -> int:
    with c.transaction(force_rollback=True):
        c.execute("truncate app.rides cascade")
        c.execute("truncate app.releases")
        config(c)
        if before:
            before(c)
        seed(c, **kw)
        for day in runs:
            if between:
                between(c, day)
            run(c, day)
        rows = held(c)
        days = {r[1] for r in rows if r[0] in in_time}
        ok = len(days) == 1 and None not in days
        print(f"{'ok    ' if ok else 'FAILED'}   {name}")
        for n, day, period, rule, week in rows:
            print(f"           rare ride of {week}: rule {rule}, period {period}, left on {day}"
                  + ("" if n in in_time else "   (not in time: may leave alone)"))
        return not ok


def main():
    c = psycopg.connect(DSN, autocommit=True)
    failures = calendar(c)
    with c.transaction(force_rollback=True):
        c.execute(HELPERS)
        mondays = [MONDAYS[2] + dt.timedelta(days=7 * i) for i in range(9)]  # 18 January to 15 March
        failures += scenario(c, "A. a run every Monday", mondays)
        failures += scenario(c, "B. a run every Thursday", [d + dt.timedelta(days=3) for d in mondays])
        failures += scenario(c, "C. Monday runs and a hand run every Wednesday and Saturday",
                             sorted(d + dt.timedelta(days=k) for d in mondays for k in (0, 2, 5)))
        failures += scenario(c, "D. no run from 26 January to 21 February (missed runs)",
                             [d for d in mondays if not dt.date(2027, 1, 26) <= d <= dt.date(2027, 2, 21)])
        failures += scenario(c, "E. under 20 rides a week from ISO week 03 on: the batch waits over the month end",
                             mondays, busy_per_week=lambda w: 22 if w < 2 else 6)
        failures += scenario(c, "F. hardly any rides: 3 a week on the busy pair", mondays + [mondays[-1] + dt.timedelta(days=7 * i) for i in (1, 2, 3)],
                             busy_per_week=3, weeks=12)

        def stage_late(c, day):
            if day == dt.date(2027, 2, 15):
                c.execute("update app.rides set staged_on = %s where ride_id = pg_temp.rid(2)", (day - dt.timedelta(days=3),))
        failures += scenario(c, "G. the rare ride of ISO week 02 is staged on 12 February (late)", mondays,
                             in_time=(1, 3, 4), between=stage_late, late=1)

        def allow(c, day):
            if day == dt.date(2027, 1, 18):
                config(c, (1,))
            if day == dt.date(2027, 2, 22):
                config(c, (1, 2))
        failures += scenario(c, "H. the rare ride of ISO week 02 has filter version 2, withdrawn until 22 February",
                             mondays, in_time=(1, 3, 4), between=allow, fv2=1)

        def allow_early(c, day):
            if day == dt.date(2027, 1, 18):
                config(c, (1,))
            if day == dt.date(2027, 2, 1):
                config(c, (1, 2))
        failures += scenario(c, "I. the same, the version returns on 1 February, before the month leaves",
                             mondays, between=allow_early, fv2=1)
    c.close()
    print("failures:", failures)
    return failures


if __name__ == "__main__":
    sys.exit(main())
