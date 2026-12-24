"""Q2: one recording under one mutant, for reading. Prints the right filter's rides in one line
each, then every ride of the mutant that differs: the finish's answer and the samples as rows
of equal label and zone.

usage: q2_look.py <mutant number> <family> <seed> [all]
       q2_look.py <mutant number> case <stored case name> [all]
With `all` every sample is printed, else rows of samples with the same label, zone and source.
A stored case has no labels: its rows show `held` for a tick that a ride of the right filter
holds and `new` for the others."""
import copy
import sys

from kit import G, GEOM, PARAMS, finish, wire  # first: sets the path

import q2_faulty as q  # noqa: E402
from gen.scenarios import World  # noqa: E402
from privacy_ref import model  # noqa: E402


def speed_of(rec, s):
    fix = rec["ticks"][s["tick"]].get("fix")
    return None if fix is None else fix.get("speed_mps")


def rows(ride, rec, labels, every):
    out, cur = [], None
    for s in ride["samples"]:
        sp = speed_of(rec, s)
        kind = "fast" if sp is not None and sp >= 8 else "none" if sp is None or sp < 0 else "slow"
        k = (labels[s["tick"]], q.zone_of(s) or "-", s["loc_source"], kind if s["loc_source"] == "gps" else "")
        if cur is None or cur[0] != k or every:
            cur = [k, s, s, 1]
            out.append(cur)
        else:
            cur[2], cur[3] = s, cur[3] + 1
    for k, a, b, n in out:
        print(f"    t {a['t_offset_s']:5d}..{b['t_offset_s']:5d}  n {n:3d}  {k[0]:8s} {k[2]:12s} {k[3]:4s} zone {k[1]:22s} "
              f"{a['line']} {a['m']:.0f}..{b['m']:.0f}")


def main(number, family, seed, every):
    name, changed, code = q.MUTANTS[number]
    if family == "case":
        from kit import ROOT
        from gen.codec import decode_case
        rec = decode_case((ROOT / "schema" / "fixtures" / "privacy" / "cases" / f"{seed}.json").read_text())["recording"]
        parts, truth = [], {"labels": None, "journey": None}
    else:
        rec, parts, truth = q.trace(World(G, GEOM), family, int(seed))
    right = model.filter_recording(rec, G, PARAMS)["rides"]
    if truth["labels"] is None:
        held = {s["tick"] for r in right for s in r["samples"]}
        truth["labels"] = ["train" if k in held else "new" for k in range(len(rec["ticks"]))]
    print(name, family, seed, "|".join(parts), "journey", sorted(truth["journey"] or []))
    names = {r[k] for r in right for k in ("from_station", "to_station")}
    for r in right:
        print("  right:", r["from_station"], r["to_station"], "ticks", r["samples"][0]["tick"], r["samples"][-1]["tick"],
              "harm", q.harm(r, (r["from_station"], r["to_station"]), truth, rec))
    params = copy.deepcopy(PARAMS)
    params["filter"].update(changed)
    keys = [q.key(r) for r in right]
    for ride in q.filtered(rec, params, code):
        if q.key(ride) in keys:
            continue
        check, pair, rules = finish(wire(ride["samples"]))
        print("  mutant:", ride["from_station"], ride["to_station"], "ticks", ride["samples"][0]["tick"],
              ride["samples"][-1]["tick"], "finish", check, pair, rules, "C4" if q.c4(wire(ride["samples"])) else "",
              "harm", q.harm(ride, pair or (), truth, rec, names) if not check else "")
        rows(ride, rec, truth["labels"], every)


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2], sys.argv[3], len(sys.argv) > 4)
