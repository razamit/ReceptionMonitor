"""Q2 on the stored privacy fixtures (schema/fixtures/privacy/cases, geometry 2026-12-20.3):
each was built to sit at one rule's limit, so a filter with that rule broken gives another
ride. No labels here. For every ride of a mutant that differs from the right filter's and
passes the finish: `new` when it holds a tick that no ride of the right filter holds, with the
longest such stretch in seconds, and `stay`, `stop` and `slow` as in q2_faulty.py. A ride is
listed when stay > 180, stop > 480 or slow > 180, and every ride when at most 12 pass.

usage: q2_edge.py <first mutant> <count> [case name prefix]"""
import copy
import sys

from kit import G, GEOM, PARAMS, ROOT, finish, wire  # first: sets the path

import q2_faulty as q  # noqa: E402
from gen.codec import decode_case  # noqa: E402
from privacy_ref import model  # noqa: E402


def cases(prefix):
    for path in sorted((ROOT / "schema" / "fixtures" / "privacy" / "cases").glob(prefix + "*.json")):
        case = decode_case(path.read_text())
        if case["case"]["geometry"] == GEOM:
            yield path.stem, case["recording"]


def new_s(ride, held):
    """Longest time of samples in a row on ticks that no ride of the right filter holds."""
    best, start = 0, None
    for s in ride["samples"]:
        if s["tick"] in held:
            start = None
        else:
            start = s["t_offset_s"] if start is None else start
            best = max(best, s["t_offset_s"] - start + 5)
    return best


def main(first, count, prefix):
    stored = []
    for name, rec in cases(prefix):
        right = model.filter_recording(rec, G, PARAMS)["rides"]
        stored.append((name, rec, [q.key(r) for r in right], {s["tick"] for r in right for s in r["samples"]}))
    print(f"{len(stored)} stored cases on {GEOM}")
    for mname, changed, code in q.MUTANTS[first:first + count]:
        params = copy.deepcopy(PARAMS)
        params["filter"].update(changed)
        differ, refused, passed, rows, soft = 0, {}, 0, [], 0
        for name, rec, right, held in stored:
            for ride in q.filtered(rec, params, code):
                if q.key(ride) in right:
                    continue
                differ += 1
                check, pair, rules = finish(wire(ride["samples"]))
                if check:
                    refused["".join(rules)] = refused.get("".join(rules), 0) + 1
                    continue
                if q.c4(wire(ride["samples"])):
                    soft += 1
                    continue
                passed += 1
                truth = {"labels": ["train"] * len(rec["ticks"])}
                _, _, _, stay, stop, slow = q.harm(ride, pair, truth, rec)
                rows.append((slow, stay, stop, new_s(ride, held), name, pair, ride["sample_count"]))
        print(f"{mname}: {differ} differ, {differ - passed - soft} refused {refused}, {soft} held back by C4, {passed} pass")
        for row in sorted(rows, reverse=True)[:12]:
            if row[0] > 180 or row[1] > 180 or row[2] > 480 or len(rows) <= 12:
                print("    ", row)
        sys.stdout.flush()


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "")
