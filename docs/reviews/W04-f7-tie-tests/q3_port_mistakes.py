"""Questions 3 and 4: which stored cases does a port fail when it makes one mistake?

One wrong filter per mistake that a Kotlin or Swift port of the two changes (F7 step 6, F5
rule 1) and of the two text clarifications (the time of a fix, a position past a line's end)
could make from SPEC.md and the port list. Each is the model with one piece of source text
replaced, in the worker process only. The stored cases are replayed by the platforms' pass
rule (replay_fixtures.port_equal). `base` is the model itself and must fail none.

  <python> q3_port_mistakes.py list
  <python> q3_port_mistakes.py <name,name,...> [processes] [stop]

Every wrong filter replays the 45 new cases first (question 4: does a case test its name),
then the older cases of its scope: `f7` (the expected legs report F7), `legs2` (two legs or
more), `all`, or `new` (the 45 only). stop, when given, ends the older cases at that many
failures (the count is then a lower bound, `ran` says how many cases ran).
One process needs no lock; more go through flock /tmp/rm-heavy.lock.
"""
from __future__ import annotations

import inspect
import json
import math
import multiprocessing
import subprocess
import sys
import textwrap

import kit
from privacy_ref import classify as classify_mod, ends, geo, legs, model


def edit(module, name, pairs, also=(), cls=None):
    """Replace pieces of the source of module.name (or of the method cls.name); each piece
    must occur exactly once."""
    src = textwrap.dedent(inspect.getsource(getattr(cls or module, name)))
    for old, new in pairs:
        assert src.count(old) == 1, (name, old, src.count(old))
        src = src.replace(old, new)
    ns = module.__dict__
    keep = ns.get(name)
    exec(src, ns)
    fn = ns[name]
    if cls is not None:
        setattr(cls, name, fn)
        if keep is None:
            del ns[name]
        else:
            ns[name] = keep
    for m in also:
        setattr(m, name, fn)


def profile(fn):
    ends.profile_s = fn


# ---- F7 step 6 ------------------------------------------------------------------------------
T_LINE = "T = abs(infos[stretch[-1]].t_ms - infos[F].t_ms) / 1000.0 if stretch else 0.0"
TAU = "tau = abs(infos[k].t_ms - infos[F].t_ms) / 1000.0"
FIT = 'mode, v, D = "fit", v_fit, T'
CALL = "s = profile_s(tau, dist, v, a, D)"
D_LINE = "D = dist / v + v / (2 * a) if v > 0 else math.inf"
MODE = "    mode = None\n    if D <="
FIX_T = 'infos[F].fix["fix_t_ms"]'


def f7(*pairs):
    edit(ends, "f7", pairs, also=(model,))


def old_formula(tau, dist, v, a, D):
    return min(max(min(v * tau, dist - (a / 2) * (D - tau) ** 2), 0.0), dist)


def ge(tau, dist, v, a, D):
    left = D - tau
    return v * tau if left >= v / a else max(0.0, dist - (a / 2) * left ** 2)


def by_position(tau, dist, v, a, D):
    """Cruise until the place where the braking must start, not until the time."""
    if v * tau < dist - v * v / (2 * a):
        return v * tau
    return max(0.0, dist - (a / 2) * (D - tau) ** 2)


def no_clamp(tau, dist, v, a, D):
    left = D - tau
    return v * tau if left > v / a else dist - (a / 2) * left ** 2


def short_move_first(tau, dist, v, a, D):
    """A short run: the train brakes from sqrt(2 a dist) at once and then stands at the station."""
    if dist < v * v / (2 * a):
        return dist - (a / 2) * max(0.0, math.sqrt(2 * dist / a) - tau) ** 2
    return REAL(tau, dist, v, a, D)


def short_brake_harder(tau, dist, v, a, D):
    """A short run: the train leaves F at v and brakes as hard as the run needs."""
    if dist < v * v / (2 * a):
        t_stop = 2 * dist / v
        return v * tau - (v / (2 * t_stop)) * tau ** 2 if tau < t_stop else dist
    return REAL(tau, dist, v, a, D)


def half_fit(tau, dist, v, v0, a, D, part):
    """A fit: v' in one part only, the v of step 4 in the other."""
    left = D - tau
    if left > (v0 if part == "threshold" else v) / a:
        return (v0 if part == "cruise" else v) * tau
    return max(0.0, dist - (a / 2) * left ** 2)


def half(part):
    ends.half_fit = half_fit
    f7((MODE, "    mode = None\n    v0 = v\n    if D <="), (CALL, f's = half_fit(tau, dist, v, v0, a, D, "{part}")'))


REAL = ends.profile_s

# ---- F5 rule 1 -------------------------------------------------------------------------------
KEY = "key=lambda k: (run.P[k] * g.direction, -k))"
SPAN = "span = [k for k in run.fixes if g.fixes[0] <= k <= h.fixes[-1]]"
MAX = kit.TIE_LINE


def split(*pairs):
    edit(legs, "split_legs", pairs, also=(model,))


# ---- a position past a line's end ---------------------------------------------------------------
def zone_m_clamped():
    real = legs.station_at

    def station_at(bundle, pos):
        v = bundle.by_id[pos[0]].verts
        return real(bundle, (pos[0], min(max(pos[1], v[0][2]), v[-1][2])))
    legs.station_at = ends.station_at = station_at


def point_past_end(how):
    """Line.point_at for an m up to 1 m past the last vertex (a junction's m): fail, or go on
    along the last segment. The model's other calls (50 m before or past an end) stay clamped."""
    real = geo.Line.point_at

    def point_at(self, m):
        v = self.verts
        if not v[-1][2] < m <= v[-1][2] + 1.0:
            return real(self, m)
        if how == "fail":
            raise ValueError("chainage outside line")
        t = (m - v[-2][2]) / (v[-1][2] - v[-2][2])
        return (v[-2][1] + t * (v[-1][1] - v[-2][1]), v[-2][0] + t * (v[-1][0] - v[-2][0]))
    geo.Line.point_at = point_at


# ---- the time of a fix ------------------------------------------------------------------------
def ft(info):
    return info.fix["fix_t_ms"] if info.fix else info.t_ms


def fix_time(module, name, pairs, also=()):
    module._ft = ft
    edit(module, name, pairs, also=also)


def fix_t_step3():
    fix_time(legs, "train_stretches", [("pair_ms = infos[b].t_ms - infos[a].t_ms", "pair_ms = _ft(infos[b]) - _ft(infos[a])")])
    edit(legs, "_train_step", [("seconds = (infos[y].t_ms - infos[x].t_ms) / 1000.0", "seconds = (_ft(infos[y]) - _ft(infos[x])) / 1000.0")])
    edit(legs, "_track_stop", [("infos[y].t_ms - infos[x].t_ms > p", "_ft(infos[y]) - _ft(infos[x]) > p")])


def fix_t_f3():
    classify_mod._ft = ft
    src = inspect.getsource(classify_mod.make_runs)
    assert src.count("info.t_ms - last.t_ms") == 2
    exec(src.replace("info.t_ms - last.t_ms", "_ft(info) - _ft(last)"), classify_mod.__dict__)
    model.make_runs = classify_mod.make_runs


# ---- geometry (the zone end cases) --------------------------------------------------------------
def zone_round():
    real = kit.bundle
    done = set()

    def bundle(name=kit.GEOM):
        b = real(name)
        if name not in done:
            done.add(name)
            for st in b.stations:
                for on in st.on:
                    on["zone_m"] = [float(round(x)) for x in on["zone_m"]]
        return b
    kit.bundle = bundle


def geometry_2():
    real, old = kit.run, "2026-12-20.2"

    def run(rec, geom=kit.GEOM, debug=None):
        if geom != kit.GEOM:
            return real(rec, geom, debug)
        return real(dict(rec, geom_version=old), old, debug)
    kit.run = run


LIMIT = 'if t2 - t1 > p["f5_station_stop_split_s"] * 1000:'

# name: (scope, what the port did, the change)
WRONG = {
    "base": ("all", "the model itself", lambda: None),
    # F7 step 6, the author's mutants that the new cases are named for (question 4)
    "old_formula": ("f7", "P02: the lesser of the two formulas", lambda: profile(old_formula)),
    "departure_s_from_station": ("f7", "P08", lambda: f7((CALL, CALL + '\n            s = dist - s if end == "departure" else s'))),
    "departure_tau_from_stretch_start": ("f7", "P09", lambda: f7(
        (TAU, TAU.replace("infos[F].t_ms", '(infos[F] if end == "arrival" else infos[stretch[-1]]).t_ms')))),
    "no_clamp_at_0": ("f7", "P10", lambda: profile(no_clamp)),
    "fit_keeps_v": ("f7", "P11", lambda: f7((FIT, 'mode, D = "fit", T'))),
    # F7 step 6, mistakes the author did not try
    "tau_whole_seconds": ("f7", "tau = ms // 1000 (integer division)", lambda: f7(
        (TAU, "tau = float(abs(infos[k].t_ms - infos[F].t_ms) // 1000)"))),
    "tau_and_T_whole_seconds": ("f7", "T and tau = ms // 1000", lambda: f7(
        (TAU, "tau = float(abs(infos[k].t_ms - infos[F].t_ms) // 1000)"),
        (T_LINE, "T = float(abs(infos[stretch[-1]].t_ms - infos[F].t_ms) // 1000) if stretch else 0.0"))),
    "tau_rounded": ("f7", "tau rounded to the nearest second", lambda: f7(
        (TAU, "tau = math.floor(abs(infos[k].t_ms - infos[F].t_ms) / 1000.0 + 0.5)"))),
    "tau_from_tick_count": ("f7", "tau = 5 s times the number of ticks from F", lambda: f7((TAU, "tau = 5.0 * abs(k - F)"))),
    "tau_signed": ("f7", "tau = t - t(F), negative at a departure", lambda: f7(
        (TAU, "tau = (infos[k].t_ms - infos[F].t_ms) / 1000.0"))),
    "t_F_fix_time_step6": ("f7", "t(F) = fix_t_ms of F in step 6 only", lambda: f7((TAU, TAU.replace("infos[F].t_ms", FIX_T)))),
    "t_F_fix_time_T_and_step6": ("f7", "t(F) = fix_t_ms of F in T and in step 6", lambda: f7(
        (TAU, TAU.replace("infos[F].t_ms", FIX_T)), (T_LINE, T_LINE.replace("infos[F].t_ms", FIX_T)))),
    "fit_D_recomputed": ("f7", "a fit: D = dist / v' + v' / (2a), not T", lambda: f7(
        (FIT, 'mode, v, D = "fit", v_fit, dist / v_fit + v_fit / (2 * a)'))),
    "fit_keeps_D": ("f7", "a fit: v' but the D of step 4", lambda: f7((FIT, 'mode, v = "fit", v_fit'))),
    "fit_threshold_old_v": ("f7", "a fit: v' in the cruise, the braking starts v / a before D", lambda: half("threshold")),
    "fit_cruise_old_v": ("f7", "a fit: v in the cruise, the braking starts v' / a before D", lambda: half("cruise")),
    "left_ge": ("f7", "left >= v / a", lambda: profile(ge)),
    "cruise_by_position": ("f7", "cruise while v * tau < dist - v^2 / (2a)", lambda: profile(by_position)),
    "short_run_moves_first": ("f7", "short run: brakes at once, then stands at the station", lambda: profile(short_move_first)),
    "short_run_brakes_harder": ("f7", "short run: from v, braking as hard as needed", lambda: profile(short_brake_harder)),
    "short_run_D_shortened": ("f7", "short run: D = sqrt(2 dist / a)", lambda: f7(
        (D_LINE, D_LINE + "\n    if v > 0 and dist < v * v / (2 * a):\n        D = math.sqrt(2 * dist / a)"))),
    # F5 rule 1
    "no_tie_rule": ("legs2", "T01: the rule before the diff", lambda: split((MAX, ""))),
    "always_g_last": ("legs2", "T02", lambda: split((MAX, "            best = g.fixes[-1]\n"))),
    "earlier_of_the_two": ("legs2", "T04", lambda: split((MAX, MAX.replace("max(", "min(")))),
    "latest_on_any_tie": ("legs2", "the latest fix wins every tie, also among H's fixes", lambda: split(
        (KEY, "key=lambda k: (run.P[k] * g.direction, k))"))),
    "span_from_g_last": ("legs2", "the fixes from G's last to H's last, the earliest on a tie", lambda: split(
        (SPAN, "span = [k for k in run.fixes if g.fixes[-1] <= k <= h.fixes[-1]]"), (MAX, ""))),
    # a position past a line's end
    "zone_m_clamped": ("all", "the zone test with m clamped to the line", zone_m_clamped),
    "point_fails_past_end": ("all", "no clamp for the point: no segment found", lambda: point_past_end("fail")),
    "point_last_segment_extended": ("all", "the last segment extended, not clamped", lambda: point_past_end("extend")),
    # the time of a fix: fix_t_ms in one rule
    "fix_t_rule2": ("all", "fix_t_ms in F5 rule 2", lambda: fix_time(legs, "_station_stop", [
        ("t1, t2 = infos[s1].t_ms, infos[s2].t_ms", "t1, t2 = _ft(infos[s1]), _ft(infos[s2])")])),
    "fix_t_f3": ("all", "fix_t_ms in the F3 gap and step time", fix_t_f3),
    "fix_t_f4": ("all", "fix_t_ms in the F4 gap", lambda: fix_time(legs, "moving_groups", [
        ("info.t_ms - infos[last].t_ms", "_ft(info) - _ft(infos[last])")], also=(model,))),
    "fix_t_step3": ("all", "fix_t_ms in F5 step 3", fix_t_step3),
    "fix_t_f7_chain": ("all", "fix_t_ms in the chain of F7 step 1", lambda: fix_time(ends, "_still_moving", [
        ("abs(infos[k].t_ms - infos[a].t_ms)", "abs(_ft(infos[k]) - _ft(infos[a]))")])),
    "fix_t_f8": ("all", "fix_t_ms of the two on fixes in F8", lambda: fix_time(ends, "positions", [
        ("ta, tb = infos[a].t_ms, infos[b].t_ms", "ta, tb = _ft(infos[a]), _ft(infos[b])")], also=(model,))),
    # the zone end cases and the pair of finding 6
    "zone_m_whole_metres": ("new", "zone_m rounded to whole metres", zone_round),
    "geometry_2": ("new", "the real cases on geometry 2026-12-20.2", geometry_2),
    "limit_ge": ("new", "rule 2 splits at exactly 180 s", lambda: edit(legs, "_station_stop", [(LIMIT, LIMIT.replace(">", ">="))])),
}


def new_ids():
    old = subprocess.run(["git", "show", "f9c498d:schema/fixtures/privacy/manifest.json"], cwd=kit.REPO,
                         capture_output=True, text=True, check=True).stdout
    old = set(json.loads(old)["cases"])
    return [i for i in kit.stored_ids() if i not in old]


def work(job):
    name, stop = job
    scope, what, change = WRONG[name]
    new = new_ids()
    cases = {i: kit.stored(i) for i in kit.stored_ids()}
    f7_legs = lambda c: any(l.get("f7_start") or l.get("f7_end") for l in c["expected"]["legs"])  # noqa: E731
    keep = {"all": lambda c: True, "new": lambda c: False, "f7": f7_legs,
            "legs2": lambda c: len(c["expected"]["legs"]) >= 2}[scope]
    older = [i for i in cases if i not in new and keep(cases[i])]
    change()
    fail_new, fail_old, ran = [], [], 0
    for group, fail in ((new, fail_new), (older, fail_old)):
        for i in group:
            if stop and len(fail_old) >= stop:
                break
            c = cases[i]
            ran += 1
            try:
                ok = kit.port_equal(kit.run(c["recording"], c["case"]["geometry"]), c["expected"])
            except Exception:  # a wrong filter that breaks outright also fails the case
                ok = False
            if not ok:
                fail.append(i)
    return {"wrong_filter": name, "what": what, "scope": scope, "ran": ran, "new_fail": fail_new,
            "older_fail": len(fail_old), "older_first": fail_old[:6]}


def main(argv):
    if argv[0] == "list":
        for name, (scope, what, _) in WRONG.items():
            print(f"{name:34} {scope:6} {what}")
        return
    names = list(WRONG) if argv[0] == "every" else argv[0].split(",")
    procs = int(argv[1]) if len(argv) > 1 else 1
    stop = int(argv[2]) if len(argv) > 2 else 0
    jobs = [(n, stop) for n in names]
    if len(jobs) == 1:  # one name: in this process, no lock needed
        print(json.dumps(work(jobs[0])), flush=True)
        return
    with multiprocessing.Pool(procs, maxtasksperchild=1) as pool:
        for out in pool.imap(work, jobs, chunksize=1):
            print(json.dumps(out), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
