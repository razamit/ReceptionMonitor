"""The mutation run of the W04 review fix round (docs/reports/W04.md, "Review fix round").

  python fix_mutants.py check
  python fix_mutants.py run ID [ID ...]        # like mutants.py: stored fixtures and Python tests
  python fix_mutants.py cases ID [ID ...]      # which gen/edge_mutants.py cases a port would fail
  python fix_mutants.py wide DIR ID [ID ...]   # traces that are not stored: every case under DIR
                                               # (gen.platform_cases --out, without the NI
                                               # variants) and stay_and_turn_traces below
  python fix_mutants.py bundle                 # what the junctions and stations of the bundle
                                               # say about C08, G02, G03 and G09, all of them

Uses the reviewer's harness (mutants.py: throwaway clones of HEAD under R3B_WORK) and the
reviewer's mutants (mutant_list.py). F5 rule 2 is a new function since then, so the
reviewer's R01 to R06 no longer apply; they are patched here against `_station_stop`, and
A01 to A08 are new mistakes in that function."""
from __future__ import annotations

import concurrent.futures
import json
import pathlib
import subprocess
import sys

import mutant_list
import mutants

HERE = pathlib.Path(__file__).resolve().parent
OLD_RULE_2 = {"R01", "R02", "R03", "R04", "R05", "R06"}
NEW = []


def m(mid, kind, what, *edits):
    NEW.append({"id": mid, "kind": kind, "what": what, "edits": [("legs.py", a, b) for a, b in edits]})


LIMIT = 'if t2 - t1 > p["f5_station_stop_split_s"] * 1000:'
SPAN = "        if g.fixes[-1] <= k <= h.fixes[0]:\n"
KEEP = "                spans.setdefault(st, [k, k])[1] = k\n"
PLACED = "            if st is not None:\n" + KEEP
EACH = "    for s1, s2 in spans.values():\n"
TICK = "return min(range(s1, s2 + 1), key=lambda k: (abs(2 * infos[k].t_ms - (t1 + t2)), k))"

m("R01", "edge", "rule 2: a stay of exactly 180 s splits", (LIMIT, LIMIT.replace("t1 > p[", "t1 >= p[")))
m("R02", "rule", "rule 2: fixes placed in any station count as one stay",
  (KEEP, '                spans.setdefault("any", [k, k])[1] = k\n'))
m("R03", "rule", "rule 2: fixes outside every zone count as one place too", (PLACED, "            " + KEEP.strip() + "\n"))
m("R04", "port", "rule 2: G's last and H's first fix are left out", (SPAN, SPAN.replace("<=", "<")))
m("R05", "edge", "rule 2: the latest tick wins a tie for the split tick", (TICK, TICK.replace(", k))", ", -k))")))
m("R06", "port", "rule 2: the split tick is chosen among on fixes, not among all ticks",
  (TICK, TICK.replace("range(s1, s2 + 1)", "[k for k in run.fixes if s1 <= k <= s2]")))
m("A01", "edge", "rule 2: G's last fix is left out", (SPAN, SPAN.replace("g.fixes[-1] <=", "g.fixes[-1] <")))
m("A02", "edge", "rule 2: H's first fix is left out", (SPAN, SPAN.replace("<= h.fixes[0]", "< h.fixes[0]")))
m("A03", "port", "rule 2: of two stations that qualify the one met last wins",
  (EACH, "    for s1, s2 in reversed(spans.values()):\n"))
m("A04", "port", "rule 2: of two stations that qualify the one with the longer stay wins",
  (EACH, "    for s1, s2 in sorted(spans.values(), key=lambda s: infos[s[0]].t_ms - infos[s[1]].t_ms):\n"))
m("A05", "port", "rule 2: only the station met first is looked at",
  (EACH, "    for s1, s2 in list(spans.values())[:1]:\n"))
m("A06", "rule", "rule 2: a fix outside the station starts its time again",
  (PLACED, "            for other in [x for x in spans if x != st]:\n                del spans[other]\n" + PLACED))
m("A07", "port", "rule 2: G's last and H's first fix must lie in the station (the rule before the review)",
  (EACH, "    if any(station_at(bundle, infos[k].pos) is None for k in (g.fixes[-1], h.fixes[0])):\n        return None\n" + EACH))
m("A08", "port", "rule 2: the time and the middle run from G's last to H's first fix, not from s1 to s2",
  ("t1, t2 = infos[s1].t_ms, infos[s2].t_ms", "s1, s2 = g.fixes[-1], h.fixes[0]\n        t1, t2 = infos[s1].t_ms, infos[s2].t_ms"))

ALL = [x for x in mutant_list.MUTANTS if x["id"] not in OLD_RULE_2] + NEW
BASE = {"id": "base", "what": "the unchanged tree", "edits": []}

RUN = '''
import json, pathlib, sys
root, here, mode, src = sys.argv[1:5]
sys.path[:0] = [root + "/tools/privacy_ref", here]
import privacy_ref
assert privacy_ref.__file__.startswith(root), privacy_ref.__file__
from replay_fixtures import port_equal
from fix_mutants import brief, traces
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version, load_params
bundle, params = Bundle.load(bundle_path(latest_geom_version())), load_params()
out = []
for cid, rec, want in traces(mode, src, root):
    got = filter_recording(rec, bundle, params)
    if want is None:
        out.append([cid, got])
    elif not port_equal(got, want):
        out.append([cid, brief(want) + "  ->  " + brief(got)])
print(json.dumps(out))
'''


def brief(res):
    rides = ", ".join(f"{r['from_station']}-{r['to_station']} {r['sample_count']}" for r in res["rides"])
    legs = " ".join(f"{x['first_tick']}-{x['last_tick']}{'<' if 'f7_start' in x else ''}{'>' if 'f7_end' in x else ''}"
                    for x in res["legs"])
    return f"[{rides or 'no ride'} | legs {legs}]"


def stay_and_turn_traces(geom, bundle):
    """Traces the tests build and the fixtures do not hold: every row of the station stays in
    five tick phases, turn-offs over every curve of three radii, changes of train."""
    from gen import edge_junction, edge_station_stay, edge_turnoff
    for r in edge_station_stay.ROWS:
        for phase in range(5):
            yield f"{r[0]}@{phase}", edge_station_stay.trace(r, bundle, geom, phase)[0]
    for k, l in edge_turnoff.turn_offs(bundle):
        for radius, dark, phase in ((200, False, 2), (300, True, 0), (300, True, 3), (800, True, 0)):
            yield f"turnoff-{edge_turnoff.name(k, l)}-{radius}-{phase}", edge_turnoff.ride(
                bundle, geom, k, l, radius, dark, phase)[0]
    for journey in edge_junction.TWO_LINES + edge_junction.ONE_LINE:
        for dark in (0.0, 1500.0):
            yield f"change-{'-'.join(journey)}-{dark:.0f}", edge_junction.change_trains(
                bundle, geom, *journey, 120, dark)[0]


def traces(mode, src, root):
    """(id, recording, expected result or None)."""
    from gen.codec import decode_case
    from privacy_ref.geo import Bundle
    from privacy_ref.paths import bundle_path, latest_geom_version
    if mode == "cases":
        for f in sorted(pathlib.Path(root, "schema/fixtures/privacy/cases").glob("e-mutant-*.json")):
            c = decode_case(f.read_text())
            yield f.stem, c["recording"], c["expected"]
        return
    geom = latest_geom_version()
    base = pathlib.Path(src) / "base.json"  # results of the unchanged model on the built traces
    want = dict(json.loads(base.read_text())) if base.exists() else {}
    for cid, rec in stay_and_turn_traces(geom, Bundle.load(bundle_path(geom))):
        yield cid, rec, want.get(cid)
    if want:
        for f in sorted(f for f in pathlib.Path(src).glob("*/cases/*.json") if "-ni" not in f.stem):
            c = decode_case(f.read_text())
            yield f"{f.parts[-3]}/{f.stem}", c["recording"], c["expected"]


def own_run(mode, src, ids):
    by_id = {x["id"]: x for x in ALL + [BASE]}

    def one(job):
        slot, group = job
        d, lines = mutants.slot_dir(slot), []
        for mid in group:
            mutants.git("checkout", "-q", "--", ".", cwd=d)
            mutants.apply(d, by_id[mid])
            r = subprocess.run([sys.executable, "-c", RUN, str(d), str(HERE), mode, src],
                               capture_output=True, text=True, env=mutants.ENV)
            if r.returncode:
                raise SystemExit(f"{mid}: {r.stderr[-1500:]}")
            lines.append((mid, json.loads(r.stdout)))
        mutants.git("checkout", "-q", "--", ".", cwd=d)
        return lines
    jobs = [(i, ids[i::mutants.SLOTS]) for i in range(mutants.SLOTS) if ids[i::mutants.SLOTS]]
    with concurrent.futures.ThreadPoolExecutor(mutants.SLOTS) as pool:
        got = dict(x for lines in pool.map(one, jobs) for x in lines)
    return [(mid, got[mid]) for mid in ids]


def bundle_facts():
    """Mutants whose only effect goes through a junction or a merged station: ask all of them."""
    sys.path.insert(0, str(mutants.SOURCE / "tools/privacy_ref"))
    from privacy_ref.geo import Bundle
    from privacy_ref.paths import bundle_path, latest_geom_version, load_params
    raw = Bundle.load(bundle_path(latest_geom_version()))
    signs, g02, g03, far = 0, 0, 0, 0.0
    for a, am, b, bm in raw.junctions:
        for la, ma, lb, mb in ((a, am, b, bm), (b, bm, a, am)):
            s = raw.junction_sign(la, ma, lb, mb)
            (ax, ay), (bx, by) = raw._way(la, ma, 1.0, 1.0), raw._way(lb, mb, 1.0, 1.0)
            signs, g02 = signs + 1, g02 + ((1 if ax * bx + ay * by >= 0 else -1) != s)
            ends = [(raw.by_id[x].point_at(m), raw.by_id[x].point_at(m + 50.0)) for x, m in ((la, ma), (lb, mb))]
            (ax, ay), (bx, by) = [(q[1] - p[1], q[0] - p[0]) for p, q in ends]
            g03 += (1 if ax * bx + ay * by >= 0 else -1) != s
            far = max(far, raw.by_id[lb].distance(*raw.latlon((la, ma)))[0])
    print(f"junction signs {signs}: G02 changes {g02}, G03 changes {g03}; C08: a junction end lies at most "
          f"{far:.1f} m from the other line")
    for g in load_params()["filter"]["f6_same_place"]:
        print("G09: same place", [(st.id, st.underground) for st in raw.stations if st.id in g])


def main(argv):
    mutants.MUTANTS = ALL
    if argv[:1] == ["bundle"]:
        return bundle_facts()
    if argv[:1] in (["cases"], ["wide"]):
        src = str(pathlib.Path(argv[1]).resolve()) if argv[0] == "wide" else "-"
        ids = argv[2:] if argv[0] == "wide" else argv[1:]
        if argv[0] == "wide" and not (pathlib.Path(src) / "base.json").exists():
            (pathlib.Path(src) / "base.json").write_text(json.dumps(own_run("wide", src, ["base"])[0][1]))
        for mid, bad in own_run(argv[0], src, ids):
            print(f"{mid:5} {len(bad)} differ")
            for cid, text in bad[:4 if argv[0] == "wide" else 99]:
                print(f"        {cid}: {text}")
        return
    mutants.main(argv)


if __name__ == "__main__":
    main(sys.argv[1:])
