"""The mutation run of the F7 profile fix and of the tie fix (docs/reports/W04.md, "F7 profile
fix"): `profile_s` and its use in ends.py, F5 rule 1 in legs.py.

  python f7_mutants.py check
  python f7_mutants.py run ID [ID ...]      # mutants.py: stored fixtures and Python tests
  python f7_mutants.py stored [ID ...]      # only the stored cases, all of them: which would
                                            # a port with this mistake fail; no ID: every mutant

Clones of HEAD, so commit first. R3B_WORK names the work directory, as in mutants.py."""
from __future__ import annotations

import concurrent.futures
import json
import queue
import subprocess
import sys

import mutants

ALL = []


def m(mid, name, what, *edits):
    ALL.append({"id": mid, "what": what, "edits": [(name, a, b) for a, b in edits]})


IF = "    if left > v / a:\n        return v * tau\n"
BRAKE = "return max(0.0, dist - (a / 2) * left ** 2)"
D = "D = dist / v + v / (2 * a) if v > 0 else math.inf"
CALL = "s = profile_s(tau, dist, v, a, D)"
TAU = "tau = abs(infos[k].t_ms - infos[F].t_ms) / 1000.0\n        if tau"
FIT = 'mode, v, D = "fit", v_fit, T'

m("P01", "ends.py", "cruise and brake swapped", (IF, IF.replace(">", "<=")))
m("P02", "ends.py", "the old formula: the lesser of the two", (IF + "    " + BRAKE,
  "    return max(0.0, min(v * tau, dist - (a / 2) * left ** 2))"))
m("P03", "ends.py", "the braking lasts v / (2a)", (IF, IF.replace("v / a", "v / (2 * a)")))
m("P04", "ends.py", "the braking lasts 2v / a", (IF, IF.replace("v / a", "2 * v / a")))
m("P05", "ends.py", "the braking lasts a * v", (IF, IF.replace("v / a", "a * v")))
m("P06", "ends.py", "D = dist / v, no time to brake", (D, D.replace(" + v / (2 * a)", "")))
m("P07", "ends.py", "D = dist / v + v / a", (D, D.replace("v / (2 * a)", "v / a")))
m("P08", "ends.py", "departure: s counted from the station",
  (CALL, CALL + '\n            s = dist - s if end == "departure" else s'))
m("P09", "ends.py", "departure: tau counted from the start of the stretch",
  (TAU, TAU.replace("infos[F].t_ms", '(infos[F] if end == "arrival" else infos[stretch[-1]]).t_ms')))
m("P10", "ends.py", "no clamp at 0: a short run starts behind F", (BRAKE, "return dist - (a / 2) * left ** 2"))
m("P11", "ends.py", "a fit keeps v and not v'", (FIT, 'mode, D = "fit", T'))
m("P12", "ends.py", "the braking distance is a * t^2", (BRAKE, BRAKE.replace("(a / 2)", "a")))

NAVON = "            if best in h.fixes and best not in g.fixes:\n"
MAX = "            best = max(best, g.fixes[-1])\n"
m("T01", "legs.py", "rule 1: the tie fix removed", (MAX, ""))
m("T02", "legs.py", "rule 1: always G's last fix", (MAX, "            best = g.fixes[-1]\n"))
m("T03", "legs.py", "rule 1: the later of the two before the step back from H, not after it",
  (NAVON, MAX + NAVON), (MAX + "            splits", "            splits"))
m("T04", "legs.py", "rule 1: the earlier of the two", (MAX, MAX.replace("max(", "min(")))


def stored(ids):
    by_id = {x["id"]: x for x in ALL + [{"id": "base", "what": "the unchanged tree", "edits": []}]}
    slots = queue.Queue()
    for i in range(mutants.SLOTS):
        slots.put(i)

    def one(mid):
        i = slots.get()
        try:
            d = mutants.slot_dir(i)
            mutants.apply(d, by_id[mid])
            r = subprocess.run([sys.executable, str(mutants.HERE / "replay_fixtures.py"), str(d)],
                               capture_output=True, text=True, env=mutants.ENV)
            mutants.git("checkout", "-q", "--", ".", cwd=d)
            if r.returncode:
                return mid, None, r.stderr.strip().splitlines()[-1:]
            out = json.loads(r.stdout)
            assert out["package"].startswith(str(d)), out["package"]
            return mid, out["ran"], out["port_fail"]
        finally:
            slots.put(i)

    mutants.WORK.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(mutants.SLOTS) as pool:
        for mid, ran, bad in pool.map(one, ids or ["base"] + [x["id"] for x in ALL]):
            print(f"{mid:5} {len(bad) if ran else 'CRASH'} of {ran}: {by_id[mid]['what']}: {' '.join(bad)}", flush=True)


def main(argv):
    mutants.MUTANTS = ALL
    if argv[:1] == ["stored"]:
        return stored(argv[1:])
    mutants.main(argv)


if __name__ == "__main__":
    main(sys.argv[1:])
