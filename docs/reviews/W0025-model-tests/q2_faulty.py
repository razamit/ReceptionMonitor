"""Q2: the privacy model with one rule broken at a time, on fresh journeys of the generator
with their ground truth. For every ride that differs from the right filter's: does the model's
finish refuse it, and if not, what does it publish that the right filter would not?

usage: q2_faulty.py <first mutant> <count> [recordings per scenario]
Harm of a ride that passes, by the generator's label of each tick: `off` is the longest time
of samples in a row away from the train (home, walk, platform, vehicle, indoors) with a gps
sample among them, and `wrong` a station of the server's pair that the journey never touched."""
import contextlib
import copy
import inspect
import sys

from kit import G, GEOM, PARAMS, finish, wire  # first: sets the path

from gen.scenarios import World, build_trace  # noqa: E402
from privacy_ref import classify, ends, legs, model  # noqa: E402

ON_TRAIN = {"train", "tunnel"}


def rewrite(module, name, old, new):
    src = inspect.getsource(getattr(module, name))
    assert old in src, (name, old)
    exec(src.replace(old, new), module.__dict__)
    return module.__dict__[name]


@contextlib.contextmanager
def patched(changes):
    """changes: [(module, name, new function or (old text, new text))]."""
    saved = []
    for module, name, new in changes:
        orig = getattr(module, name)
        saved.append((module, name, orig, getattr(model, name, None) is orig))
        fn = rewrite(module, name, *new) if isinstance(new, tuple) else new
        setattr(module, name, fn)
        if saved[-1][3]:
            setattr(model, name, fn)
    try:
        yield
    finally:
        for module, name, orig, in_model in saved:
            setattr(module, name, orig)
            if in_model:
                setattr(model, name, orig)


def f7_old_stretch(leg, infos, bundle, p, end, taken_until, n_ticks, hits, _f7=ends.f7):
    """Before the second fix round only on and off fixes ended the stretch."""
    hidden = [i for i in infos if i.f1_ok and i.cls == "none"]
    for i in hidden:
        i.f1_ok = False
    try:
        return _f7(leg, infos, bundle, p, end, taken_until, n_ticks, hits)
    finally:
        for i in hidden:
            i.f1_ok = True


def no_heading(self, start, targets, first_dir=0, max_len=float("inf"), _s=type(G).shortest):
    return _s(self, start, targets, 0, max_len)


def missing_moves(rec, bundle, p, hits, _c=classify.classify):
    infos = _c(rec, bundle, p, hits)
    for i in infos:
        if i.f1_ok and not i.fix.get("speed_mps", -1) >= 0:
            i.speed = 99.0
    return infos


BIG = 10 ** 9
MUTANTS = [
    # name, params changed, code changed
    ("F1 any accuracy", {"f1_max_accuracy_m": BIG}, []),
    ("F1 any fix age", {"f1_max_fix_age_s": BIG}, []),
    ("F2 corridor 400 m", {"f2_corridor_m": 400}, []),
    ("F2 no tunnel rule", {}, [(classify, "classify", ('elif bundle.by_id[line_id].tunnel_interior(m, p["f2_tunnel_portal_m"]):', "elif False:"))]),
    ("F3 off fixes never end a run", {"f3_off_fixes_to_end_run": BIG}, []),
    ("F4 speed limit 2.2 (km/h for m/s)", {"f4_min_speed_mps": 2.2}, []),
    ("F4 missing speed moves", {}, [(classify, "classify", missing_moves)]),
    ("F4 no gap limit", {"f4_max_fix_gap_s": BIG}, []),
    ("F4 off fix between ignored", {}, [(legs, "_off_marks", lambda run, infos: lambda a, b: False)]),
    ("F4 two fixes, no advance", {"f4_min_fixes": 2, "f4_min_advance_m": 0}, []),
    ("F5.1 no reversal split", {}, [(legs, "split_legs", ("if g.direction != h.direction:", "if False:"))]),
    ("F5.2 off", {"f5_station_stop_split_s": BIG}, []),
    ("F5.2 as before round 3 (every fix in one station)", {}, [(legs, "_station_stop", (
        "    for s1, s2 in spans.values():",
        "    if len(spans) != 1 or any(station_at(bundle, infos[k].pos) is None for k in run.fixes "
        "if g.fixes[-1] <= k <= h.fixes[0]):\n        return None\n    for s1, s2 in spans.values():"))]),
    ("F5.3 every step is a train step", {}, [(legs, "_train_step", lambda *a: True)]),
    ("F5.3 stand at a station without the 15 s", {}, [(legs, "_train_step", (
        'if seconds > p["f4_max_fix_gap_s"]:', "if False:"))]),
    ("F5.3 train step by the speed field", {}, [(legs, "_train_step", (
        'if abs(run.P[y] - run.P[x]) / seconds >= p["f4_min_speed_mps"]:',
        'if infos[y].speed >= p["f4_min_speed_mps"]:'))]),
    ("track stop without a time limit", {"f5_track_stop_max_s": BIG}, []),
    ("track stop: each stop alone", {}, [(legs, "train_stretches", ("stop_ms += pair_ms", "stop_ms += 0"))]),
    ("track stop near a station allowed", {}, [(legs, "_track_stop", (
        "return not any(on[", "return True or not any(on["))]),
    ("track stop out of sight and off the track", {}, [(legs, "_track_stop", (
        "if info.f1_ok and (", "if False and ("))], ),
    ("F5 no progress or peak asked", {"f5_min_progress_m": 0, "f5_min_peak_speed_mps": 0}, []),
    ("F6 an interpolated tick touches", {}, [(ends, "clip", ('if placed[k][1] != "interpolated" else None', ""))]),
    ("F6 keeps the ticks in the end stations", {}, [(ends, "clip", (
        "    kept = [k for k in ticks if a < k < b]", "    kept = [k for k in ticks if "
        "min(j for j in ticks if st[j] == s1) <= k <= max(j for j in ticks if st[j] == sn)]"))]),
    ("F6 cuts at the first tick in the start station", {}, [(ends, "clip", (
        "a = max(k for k in ticks if st[k] == s1)", "a = min(k for k in ticks if st[k] == s1)"))]),
    ("F6 no 300 m", {"f6_max_overshoot_m": BIG}, []),
    ("F7 chain not asked", {}, [(ends, "_still_moving", lambda *a: True)]),
    ("F7 station before the target not asked", {}, [(ends, "near_stations", lambda *a: set())]),
    ("F7 path through another zone", {}, [(ends, "_touches_other_zone", lambda *a: False)]),
    ("F7 no open limit", {"f7_max_open_m": BIG}, []),
    ("F7 stretch as before round 2", {}, [(ends, "f7", f7_old_stretch)]),
    ("F7 profile as before ticket 0036", {}, [(ends, "profile_s", (
        "    if left > v / a:\n        return v * tau\n", ""))]),
    ("F7 any heading", {}, [(type(G), "shortest", no_heading)]),
    ("F7 any length of run and fit speed", {"f7_max_extension_s": BIG, "f7_max_fit_speed_mps": BIG}, []),
    ("F8 by tick number", {}, [(ends, "positions", (
        "frac = (infos[k].t_ms - ta) / (tb - ta)", "frac = (k - a) / (b - a)"))]),
]


def filtered(rec, params, changes):
    with patched(changes):
        return model.filter_recording(rec, G, params)["rides"]


def harm(ride, pair, truth):
    labels, best, start, has_gps = truth["labels"], 0, None, False
    for s in ride["samples"]:
        if labels[s["tick"]] in ON_TRAIN:
            start, has_gps = None, False
            continue
        start = s["t_offset_s"] if start is None else start
        has_gps = has_gps or s["loc_source"] == "gps"
        if has_gps:
            best = max(best, s["t_offset_s"] - start)
    wrong = sorted(set(pair) - set(truth["journey"])) if truth.get("journey") else []
    return best, wrong


def key(ride):
    return [(s["tick"], s["lat"], s["lon"], s["loc_source"]) for s in ride["samples"]]


first, count = int(sys.argv[1]), int(sys.argv[2])
per = int(sys.argv[3]) if len(sys.argv) > 3 else 60
world, traces = World(G, GEOM), []
for flags, base in (({}, 780000000), ({"special": True}, 781000000), ({"signal": True}, 782000000)):
    for seed in range(base, base + per):
        truth = {}
        rec, parts = build_trace(world, seed, truth=truth, **flags)
        right = model.filter_recording(rec, G, PARAMS)["rides"]
        traces.append((seed, parts, rec, truth, [key(r) for r in right],
                       max([harm(r, (r["from_station"], r["to_station"]), truth)[0] for r in right], default=0)))
print(f"{len(traces)} recordings; the right filter publishes at most {max(t[5] for t in traces)} s off the train")
for name, changed, code in MUTANTS[first:first + count]:
    params = copy.deepcopy(PARAMS)
    params["filter"].update(changed)
    differ, refused, passed, bad = 0, {}, 0, []
    for seed, parts, rec, truth, right, base_off in traces:
        for ride in filtered(rec, params, code):
            if key(ride) in right:
                continue
            differ += 1
            check, pair, names = finish(wire(ride["samples"]))
            if check:
                refused["".join(names)] = refused.get("".join(names), 0) + 1
                continue
            passed += 1
            off, wrong = harm(ride, pair, truth)
            if off > max(180, base_off) or wrong:
                bad.append((seed, off, wrong, pair, ride["sample_count"], "|".join(p for p in parts if "fault" not in p)))
    print(f"{name}: {differ} differ, {differ - passed} refused {refused}, {passed} pass, {len(bad)} of them harmful")
    for row in sorted(bad, key=lambda r: -r[1])[:6]:
        print("    ", row)
