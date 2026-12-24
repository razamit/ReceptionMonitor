"""The judge of `honest` (`_honest` in supabase/harness/recheck_checks.py) with a database that treats
honest rides wrongly.

  python -B judge_honest.py <worktree> <database url> <cases.jsonl>

cases.jsonl: `python -m ingest_gen.cli honest --count N --seed S --resolve`. Each fault changes what
the judge is given as the answer of the finish and as the state read back; the database is not
changed. Each fault runs twice: against the model's answers as they are, and against answers that
hold the same fault (as if the model shared it), where only `_honest` can speak."""

from __future__ import annotations

import collections
import contextlib
import copy
import io
import json
import sys

from judges_common import RC, RpcDb


def refused_with(check):
    def answer(got, rid):
        got.update(http=422, body={"status": "invalid", "check": check})

    def view(v, rid):
        if v["rides"].pop(rid, None):
            v["stubs"][rid] = check
    return answer, view


def _quarantined(got, rid):
    if got["body"]["status"] == "accepted":
        got["body"]["status"] = "quarantined"


def _row(**values):
    def view(v, rid):
        if rid in v["rides"]:
            v["rides"][rid].update({k: f(v["rides"][rid]) for k, f in values.items()})
    return view


FAULTS = {
    "refused with C3": refused_with("C3"),
    "refused with C7": refused_with("C7"),
    "quarantined": (_quarantined, _row(status=lambda r: "quarantined")),
    "the two stations swapped": (lambda got, rid: None, _row(from_station=lambda r: r["to_station"], to_station=lambda r: r["from_station"])),
    "no stations in the row": (lambda got, rid: None, _row(from_station=lambda r: None, to_station=lambda r: None)),
}


class Faulty(RpcDb):
    fault, rid = None, None

    def apply(self, e, conn=None):
        got = super().apply(e, conn)
        if e["op"] == "finish" and self.fault:
            got = copy.deepcopy(got)
            FAULTS[self.fault][0](got, self.rid)
        return got

    def rpc_view(self):
        view = super().rpc_view()
        if self.fault:
            FAULTS[self.fault][1](view, self.rid)
        return view


def run(db, header, case):
    db.reset(case.get("config") or header["config"], case["start"])
    report, out = RC.RecheckReport("honest"), io.StringIO()
    with contextlib.redirect_stdout(out):
        problems = report.run(db, case)
    return problems, report


def shared(db, header, case):
    """The case with the answers and the state that this database gives."""
    db.reset(case.get("config") or header["config"], case["start"])
    other = copy.deepcopy(case)
    for e in other["events"]:
        e["expect"] = db.apply(e)
    other["final"] = db.rpc_view()
    return other


def main():
    with open(sys.argv[3]) as lines:
        header = json.loads(next(lines))
        cases = [json.loads(line) for line in lines]
    db = Faulty()
    for fault in (None, *FAULTS):
        n = collections.Counter()
        for case in cases:
            db.fault, db.rid = fault, case["events"][0]["body"]["ride_id"]
            if case["outcome"] == "hard":
                n["rides the model refuses, left out"] += 1
                continue
            problems, report = run(db, header, case)
            n["rides"] += 1
            n["FAIL against the model's answers"] += bool(problems)
            if fault:
                problems, report = run(db, header, shared(db, header, case))
                n["FAIL when the model shares the fault"] += bool(problems)
                n["of them passed as ticket 0032"] += report.n["ticket 0032"]
                if not problems:
                    n[f"passes, the ride was {case['outcome']}"] += 1
        print(f"{fault or 'no fault'}: {dict(n)}")
    db.conn.execute("delete from app.test_clock")


if __name__ == "__main__":
    main()
