"""The judge of `broken` (supabase/harness/recheck_checks.py) with one rule of the database off.

  python -B judge_broken.py <worktree> <database url> <cases.jsonl> [fault ...]
  python -B judge_broken.py <worktree> <database url> restore

cases.jsonl: a kept file of the kind `broken` (run_model_cases.py broken --save). Each fault is
planted in the database of the review's own stack, the rides run, and the fault is taken out again:

- C off, D off: app.leg_recheck is renamed and a function of its name calls it and strikes the
  letter from `failed`;
- H.2 off: the same, with `stood` emptied (no station counts as stood in);
- legs off: the same, with `failed` and `stood` emptied (C, D, F, G and H.2);
- H.1 off: in app.filter_recheck_ends the margin of "a sample may not lie in the end station" is
  made 1,000 km at both ends (two mutants of supabase/harness/mutants_ends.py together).

For every ride that the planted database takes and the real one refuses it prints what each line
of defence says: the comparison with the model's answer, and the judge by labels (`_broken`),
which speaks only for a ride with more than 180 s off the train by the generator's labels."""

from __future__ import annotations

import collections
import contextlib
import io
import json
import sys

from judges_common import RC, RpcDb

LEG = "app.leg_recheck(text, app.ride_position[])"
ENDS_OLD = "array[x.station_id], tol, false), true)"
ENDS_NEW = "array[x.station_id], 1e6, false), true)"
WRAP = """create function app.leg_recheck(p_geom_version text, p_positions app.ride_position[],
                                         out failed text[], out stood text[])
language plpgsql {volatility} as $$
begin
  select r.failed, r.stood into failed, stood from app.leg_recheck_real(p_geom_version, p_positions) r;
  {change}
end $$"""
CHANGES = {"C off": "failed := array_remove(failed, 'C');", "D off": "failed := array_remove(failed, 'D');",
           "H.2 off": "stood := '{}';", "legs off": "failed := '{}'; stood := '{}';"}
FAULTS = [*CHANGES, "H.1 off"]


def ends_source(conn):
    return conn.execute("select pg_get_functiondef(p.oid) from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
                        "where n.nspname = 'app' and p.proname = 'filter_recheck_ends'").fetchone()[0]


def restore(conn):
    """The real functions back, whatever is planted."""
    if conn.execute("select to_regprocedure('app.leg_recheck_real(text, app.ride_position[])')").fetchone()[0]:
        conn.execute(f"drop function if exists {LEG}")
        conn.execute("alter function app.leg_recheck_real(text, app.ride_position[]) rename to leg_recheck")
    source = ends_source(conn)
    if ENDS_NEW in source:
        conn.execute(source.replace(ENDS_NEW, ENDS_OLD))


@contextlib.contextmanager
def planted(conn, fault):
    restore(conn)
    try:
        if fault in CHANGES:
            v = conn.execute(f"select provolatile from pg_proc where oid = '{LEG}'::regprocedure").fetchone()[0]
            conn.execute(f"alter function {LEG} rename to leg_recheck_real")
            conn.execute(WRAP.format(volatility={"i": "immutable", "s": "stable", "v": "volatile"}[v], change=CHANGES[fault]))
        elif fault == "H.1 off":
            source = ends_source(conn)
            assert source.count(ENDS_OLD) == 2, source.count(ENDS_OLD)
            conn.execute(source.replace(ENDS_OLD, ENDS_NEW))
        yield
    finally:
        restore(conn)


class Seeing(RpcDb):
    last = None

    def apply(self, e, conn=None):
        self.last = super().apply(e, conn)
        return self.last


def run_all(db, cases):
    """{case_id: what the database and the judge said}, and the report."""
    report, out = RC.RecheckReport("broken"), {}
    for header, case in cases:
        db.reset(case.get("config") or header["config"], case["start"])
        before, printed = len(report.reasons), io.StringIO()
        with contextlib.redirect_stdout(printed):
            problems = report.run(db, case)
        body = db.last["body"]
        out[case["case_id"]] = {
            "taken": body.get("status") in ("accepted", "quarantined"), "answer": [body.get("status"), body.get("check")],
            "model": [p for p in problems if "off the train pass" not in p],
            "labels": [p for p in problems if "off the train pass" in p],
            "rounding": printed.getvalue().startswith("rounding"),
            "reason": report.reasons[before][0] if len(report.reasons) > before else None,
            "numbers": report.reasons[before][2] if len(report.reasons) > before else None}
    return out, report


def kept(path):
    with open(path) as lines:
        header = json.loads(next(lines))
        return [(header, json.loads(line)) for line in lines]


def main():
    db = Seeing()
    if sys.argv[3] == "restore":
        restore(db.conn)
        return print("restored")
    cases = kept(sys.argv[3])
    by_id = {c["case_id"]: c for _, c in cases}
    restore(db.conn)
    clean, report = run_all(db, cases)
    off = [i for i, c in by_id.items() if c["facts"]["off_s"] > RC.OFF_TRAIN_S]
    print(f"clean: {len(cases)} rides, {sum(r['taken'] for r in clean.values())} taken, "
          f"{sum(bool(r['model'] or r['labels']) for r in clean.values())} failures, rounding {sum(r['rounding'] for r in clean.values())}; "
          f"{len(off)} rides have more than 180 s off the train by the labels, {sum(clean[i]['taken'] for i in off)} of them taken: "
          f"{dict(collections.Counter(clean[i]['reason'] for i in off if clean[i]['taken']))}")
    print(f"  the model's letters of the refused rides: {dict(collections.Counter(c['refused_by'] for c in by_id.values() if c['refused_by']))}")
    for fault in sys.argv[4:] or FAULTS:
        with planted(db.conn, fault):
            got, _ = run_all(db, cases)
        new = [i for i in by_id if got[i]["taken"] and not clean[i]["taken"]]
        lost = [i for i in by_id if clean[i]["taken"] and not got[i]["taken"]]
        long = [i for i in new if by_id[i]["facts"]["off_s"] > RC.OFF_TRAIN_S]
        short = [i for i in new if i not in long]
        print(f"\n{fault}: the planted database takes {len(new)} rides that the real one refuses"
              f" (the model's letters: {dict(collections.Counter(by_id[i]['refused_by'] for i in new))}), refuses {len(lost)} that it takes")
        print(f"  the comparison with the model fails {sum(bool(got[i]['model']) for i in new)} of the {len(new)}, "
              f"counted as rounding {sum(got[i]['rounding'] for i in new)}")
        print(f"  above 180 s off the train by the labels: {len(long)}; the judge by labels fails {sum(bool(got[i]['labels']) for i in long)}, "
              f"passes {sum(not got[i]['labels'] for i in long)}")
        for i in long:
            f = by_id[i]["facts"]
            print(f"    {'FAIL' if got[i]['labels'] else 'pass'} {i} {f['switch']}, {f['off_s']} s off the train, {got[i]['reason']}: {(got[i]['numbers'] or '')[:230]}")
        print(f"  at most 180 s off the train by the labels (the judge by labels does not speak): {len(short)}, "
              f"with samples the right filter does not publish: {sum(bool(by_id[i]['facts']['new']) for i in short)}, "
              f"off the train among those samples: {sum(bool(by_id[i]['facts']['off_and_not_in_the_right_filters_rides']) for i in short)}, "
              f"longest {max([by_id[i]['facts']['off_s'] for i in short], default=0)} s")
        for i in short:
            f = by_id[i]["facts"]
            print(f"    {i} {f['switch']}, {f['off_s']} s off the train, on foot {f['on_foot_s']} s, new {f['new']}, "
                  f"the judge by labels: {'FAIL' if got[i]['labels'] else 'silent'}, the model: {'FAIL' if got[i]['model'] else 'pass'}")
    db.conn.execute("delete from app.test_clock")


if __name__ == "__main__":
    main()
