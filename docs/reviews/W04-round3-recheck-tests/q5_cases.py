"""Question 5: does each of the 60 new stored cases test what its name says?

One wrong filter per named mistake (the docstrings of gen/edge_mutants.py, the rule before
the review for the station stays, the threshold for the at / over pairs). Each is the model
with one piece of source text replaced, in this process only. The 60 cases are replayed by
the platforms' pass rule (replay_fixtures.port_equal). A case tests its name when the wrong
filter of that name fails it.

  flock /tmp/rm-heavy.lock <python> q5_cases.py <k> <of> [processes]
replays the wrong filters k, k + of, ... (0 1 for all) of the first 20. Prints, per wrong
filter, the cases it fails. `base` is the model itself and must fail none.
  flock /tmp/rm-heavy.lock <python> q5_cases.py names <name,name,...> [processes]
replays the named ones; the last six (after "second batch" below) were added for the cases
that none of the first 20 failed. A fourth argument replays other stored cases than the 60
new ones, chosen by the start of their id (e-trackstop,e-f5-track).
"""
from __future__ import annotations

import inspect
import json
import multiprocessing
import sys
import textwrap

import q3_port_readings as q3
from privacy_ref import classify as classify_mod, ends, geo, legs, model

NEW = ("e-mutant-", "e-stationstay-", "e-f5-station_stay")


def swap(module, name, old, new, also=(), cls=None):
    """Replace one piece of the source of module.name (or of the method cls.name)."""
    src = textwrap.dedent(inspect.getsource(getattr(cls or module, name)))
    assert src.count(old) == 1, (name, old, src.count(old))
    ns = module.__dict__
    keep = ns.get(name)
    exec(src.replace(old, new), ns)
    fn = ns[name]
    if cls is not None:
        setattr(cls, name, fn)
        if keep is None:
            del ns[name]
        else:
            ns[name] = keep
    for m in also:
        setattr(m, name, fn)


def old_rule():
    def old_stop(run, g, h, infos, bundle, p):
        ta, tb = infos[g.fixes[-1]].t_ms, infos[h.fixes[0]].t_ms
        if tb - ta > p["f5_station_stop_split_s"] * 1000:
            stop = [k for k in run.fixes if g.fixes[-1] <= k <= h.fixes[0]]
            st = {legs.station_at(bundle, infos[k].pos) for k in stop}
            if len(st) == 1 and None not in st:
                return min(range(g.fixes[-1], h.fixes[0] + 1), key=lambda k: (abs(2 * infos[k].t_ms - (ta + tb)), k))
        return None
    legs._station_stop = old_stop


def junction_plus():
    real = geo.Bundle.junction_sign

    def junction_sign(self, line_a, m_a, line_b, m_b):
        if {line_a, line_b} == {"harishonim", "rehovot"}:
            return 1
        return real(self, line_a, m_a, line_b, m_b)
    geo.Bundle.junction_sign = junction_sign


def runs_only():
    """Rule 2 counts a run of fixes in one station: a fix placed elsewhere starts the span again."""
    def stop(run, g, h, infos, bundle, p):
        cur, s1 = None, None
        for k in run.fixes:
            if g.fixes[-1] <= k <= h.fixes[0]:
                st = legs.station_at(bundle, infos[k].pos)
                if st is None or st != cur:
                    cur, s1 = st, k
                elif infos[k].t_ms - infos[s1].t_ms > p["f5_station_stop_split_s"] * 1000:
                    s2 = k
                    for j in run.fixes:  # the run's last fix
                        if j > k and j <= h.fixes[0]:
                            if legs.station_at(bundle, infos[j].pos) != cur:
                                break
                            s2 = j
                    t1, t2 = infos[s1].t_ms, infos[s2].t_ms
                    return min(range(s1, s2 + 1), key=lambda i: (abs(2 * infos[i].t_ms - (t1 + t2)), i))
        return None
    legs._station_stop = stop


def no_rule_2():
    legs._station_stop = lambda run, g, h, infos, bundle, p: None


ALL_STEPS = "if all(_train_step(x, y, run, infos, bundle, p) for x, y in zip(between, between[1:])):"


def old_rule_and_no_cut():
    old_rule()
    swap(legs, "train_stretches", ALL_STEPS, "if True:")


def no_rule_2_and_no_cut():
    no_rule_2()
    swap(legs, "train_stretches", ALL_STEPS, "if True:")


STOP = (legs, "_station_stop")
LIMIT = 'if t2 - t1 > p["f5_station_stop_split_s"] * 1000:'
MUTANTS = {
    "base": lambda: None,
    # F5 rule 2
    "old_rule": old_rule,  # the rule before the review: only when G's last and H's first lie in the station
    "limit_ge": lambda: swap(*STOP, LIMIT, LIMIT.replace(">", ">=")),
    "limit_plus_1ms": lambda: swap(*STOP, LIMIT, LIMIT.replace("* 1000", "* 1000 + 1")),
    "limit_100s": lambda: swap(*STOP, LIMIT, 'if t2 - t1 > 100000:'),
    "limit_240s": lambda: swap(*STOP, LIMIT, 'if t2 - t1 > 240000:'),
    "station_met_last": lambda: swap(*STOP, "for s1, s2 in spans.values():", "for s1, s2 in reversed(list(spans.values())):"),
    "longest_stay": lambda: swap(*STOP, "for s1, s2 in spans.values():",
                                 "for s1, s2 in sorted(spans.values(), key=lambda v: infos[v[0]].t_ms - infos[v[1]].t_ms):"),
    "two_stations_one_stop": lambda: swap(*STOP, "spans.setdefault(st, [k, k])[1] = k", 'spans.setdefault("any", [k, k])[1] = k'),
    "ends_left_out": lambda: swap(*STOP, "if g.fixes[-1] <= k <= h.fixes[0]:", "if g.fixes[-1] < k < h.fixes[0]:"),
    "tie_later_tick": lambda: swap(*STOP, "(abs(2 * infos[k].t_ms - (t1 + t2)), k))", "(abs(2 * infos[k].t_ms - (t1 + t2)), -k))"),
    "split_on_a_fix": lambda: swap(*STOP, "min(range(s1, s2 + 1),", "min([k for k in run.fixes if s1 <= k <= s2],"),
    # F5 rule 1
    "turn_at_g_last": lambda: swap(legs, "split_legs", "                best -= 1  # the turn lies before H's fix (a terminus without a fix: Navon)\n",
                                   "                best -= 1\n            best = g.fixes[-1]\n", also=(model,)),
    # F5 step 3
    "sum_reset_at_moving_fix": lambda: swap(legs, "train_stretches", "for k in between):\n            stop_ms = 0", "for k in (a, b)):\n            stop_ms = 0"),
    "train_pair_adds": lambda: swap(legs, "train_stretches", "                pass\n", "                stop_ms += pair_ms\n"),
    "d_to_own_line": lambda: swap(legs, "_track_stop", "info.d > _track_stop_d(info, p)",
                                  'bundle.by_id[info.pos[0]].distance(info.fix["lat"], info.fix["lon"])[0] > _track_stop_d(info, p)'),
    # graph, junctions, F7
    "path_tie_other": lambda: swap(geo, "_paths", "if nd < dist.get(nxt, math.inf):",
                                   "if nd < dist.get(nxt, math.inf) or (nd == dist.get(nxt) and nxt not in done):", cls=geo.Bundle),
    "junction_sign_plus": junction_plus,
    "f7_heading_of_g": lambda: swap(ends, "f7", "heading = run.orient[F] * group.direction", "heading = run.orient[G] * group.direction", also=(model,)),
    "no_turn_off_over_3_lines": lambda: swap(classify_mod, "_advance", "o *= crossing_sign(bundle, before, visit, seconds, p)",
                                             "o *= crossing_sign(bundle, before, visit, seconds, p) if len(step[2]) == 2 "
                                             "else bundle.junction_sign(before[0], before[2], visit[0], visit[1])"),
    # second batch
    "no_rule_2": no_rule_2,  # rule 2 never splits
    "first_station_only": lambda: swap(*STOP, "for s1, s2 in spans.values():", "for s1, s2 in list(spans.values())[:1]:"),
    "runs_only": runs_only,
    "stand_step_anywhere": lambda: swap(legs, "_train_step", "    return st is not None and st == station_at(bundle, infos[y].pos)",
                                        "    return True"),
    # two mistakes at once: do the cases that every single one passes fail at all?
    "old_rule_and_no_cut": old_rule_and_no_cut,
    "no_rule_2_and_no_cut": no_rule_2_and_no_cut,
}


def work(job):
    name, prefixes = job
    ids = [i for i in json.loads((q3.FIX / "manifest.json").read_text())["cases"] if i.startswith(prefixes)]
    cases = [(i, q3.decode_case((q3.FIX / "cases" / f"{i}.json").read_text())) for i in ids]
    MUTANTS[name]()
    q3._bundles.clear()
    fail = []
    for case_id, c in cases:
        try:
            got = model.filter_recording(c["recording"], q3.bundle(c["case"]["geometry"]), q3.PARAMS)
            ok = q3.port_equal(got, c["expected"])
        except Exception as e:  # a wrong filter that breaks outright also fails the case
            ok = False
        if not ok:
            fail.append(case_id)
    return name, len(cases), fail


def main(argv):
    procs = int(argv[2]) if len(argv) > 2 else 4
    prefixes = NEW
    if argv[0] == "names":
        names = argv[1].split(",")
        if len(argv) > 3:  # other stored cases than the 60 new ones, by the start of their id
            prefixes = tuple(argv[3].split(","))
    else:
        names = list(MUTANTS)[:20][int(argv[0])::int(argv[1])]
    with multiprocessing.Pool(procs, maxtasksperchild=1) as pool:
        for name, n, fail in pool.imap(work, [(n, prefixes) for n in names], chunksize=1):
            print(json.dumps({"wrong_filter": name, "cases": n, "fails": len(fail), "which": fail}), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
