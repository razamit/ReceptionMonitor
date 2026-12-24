"""Does `_rounding` of supabase/harness/recheck_checks.py forgive more than a rounding difference?

  python -B judge_rounding.py <worktree> <database url>

The ride: recheck/21/1 (tamper edge_stand, a stand as the last samples, at the edge of a zone). The
six samples of the stand are moved 2 units of the fifth decimal of the longitude to the west, about
1.9 m. For that ride the model on the phone's track answers C3 and the model on the server's full
track accepts it, and the accepting answer is in `near`: a true rounding case. The control is the
same ride with the stand moved 6 units, about 5.7 m: both tracks accept it.

Each fault changes what the judge is given as the database's answer (the answer of the finish, or
the state read back), nothing else. The database itself is not changed."""

from __future__ import annotations

import contextlib
import copy
import io

from judges_common import RC, RpcDb, answers, case_of, one_case, run_case


class Faulty(RpcDb):
    fault = None

    def apply(self, e, conn=None):
        got = super().apply(e, conn)
        if e["op"] == "finish" and self.fault in ANSWER:
            got = copy.deepcopy(got)
            ANSWER[self.fault](got)
        return got

    def rpc_view(self):
        view = super().rpc_view()
        if self.fault in VIEW:
            VIEW[self.fault](view)
        return view


def _each_ride(change):
    def go(view):
        for ride in view["rides"].values():
            change(ride)
    return go


def _status(got):
    if got["body"]["status"] == "accepted":
        got["body"]["status"] = "quarantined"


def _check(got):
    got["body"]["check"] = "C4"


def _http(got):
    got["http"] = 500


def _stub_kept(view):
    view["stubs"] = {}


ANSWER = {"the answer says quarantined": _status, "the answer has http 500": _http,
          "the answer names check C4": _check, "the answer says quarantined, the row too": _status}
VIEW = {
    "the row has trust attested": _each_ride(lambda r: r.update(trust="attested")),
    "the row stays open": _each_ride(lambda r: r.update(status="open")),
    "the row says quarantined": _each_ride(lambda r: r.update(status="quarantined")),
    "the answer says quarantined, the row too": _each_ride(lambda r: r.update(status="quarantined")),
    "the row is not staged": _each_ride(lambda r: r.update(staged_on=None)),
    "the row has no chunks": _each_ride(lambda r: r.update(chunks=[], samples=0)),
    "the counters are empty": lambda v: v.update(counters={}),
    "no stub is written": _stub_kept,
    "a stub is written beside the ride": lambda v: v["stubs"].update({k: "C3" for k in v["rides"]}),
    "the two stations are swapped": _each_ride(lambda r: r.update(from_station=r["to_station"], to_station=r["from_station"])),
    "the from station is another": _each_ride(lambda r: r.update(from_station="ashkelon")),
}
FAULTS = [None, *dict.fromkeys([*ANSWER, *VIEW])]


def _moved(samples, units):
    out = copy.deepcopy(samples)
    for s in out[105:]:
        s["lon"] = round(s["lon"] - units * 1e-5, 5)
    return out


def main():
    base = one_case("recheck", 21, 1)
    samples = RC.uploaded(base)
    cases = {"moved 1.9 m (the two tracks differ)": case_of(_moved(samples, 2), "judges/rounding/moved", ["edge_stand"]),
             "moved 5.7 m (control, both tracks accept)": case_of(_moved(samples, 6), "judges/rounding/control", ["edge_stand"])}
    db = Faulty()
    for name, case in cases.items():
        phone, full = answers(RC.uploaded(case))
        print(f"\n{name}: the model on the phone's track {phone}, on the full track {full}, near {case['near']}")
        for fault in FAULTS:
            db.fault = fault
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                problems, report = run_case(db, case)
            said = "FAIL" if problems else ("pass, counted as rounding" if report.n["rounding"] else "pass")
            print(f"  {fault or 'no fault':45s} {said}" + (f": {problems[0][:150]}" if problems else ""))
            if fault is None:
                print(f"    the judge's line: {out.getvalue().strip()[:330]}")
    db.conn.execute("delete from app.test_clock")


if __name__ == "__main__":
    main()
