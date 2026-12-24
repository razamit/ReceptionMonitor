"""Q2: the privacy model with one rule broken at a time, on fresh journeys of the generator
with their ground truth. For every ride that differs from the right filter's: does the model's
finish refuse it, and if not, what does it publish that the right filter would not?

usage: q2_faulty.py <first mutant> <count> [recordings per family]
Harm of a ride that passes:
(a ride that passes A to H and fails the soft check C4 is quarantined and not published; it is
counted apart and not measured)
- `off`, by the generator's label of each tick: the longest time of samples in a row away from
  the train (home, walk, platform, vehicle, indoors) with a gps sample among them. The labels of
  that stretch are printed with their seconds.
- `wrong`: a station of the server's pair that the journey never touched and that no ride of
  the right filter from the same recording names.
- `stay`, by position and the recording's speed: the longest span of gps samples in a row in one
  station zone with no speed of 8 or more among them. The labels call a wait at a station on
  the way "train", so `off` cannot see it.
- `stop`, by position: the longest span of gps steps in a row slower than 8 m/s outside every
  zone (a track stop).
- `slow`, by position: the longest span of gps steps in a row slower than 8 m/s, in a zone or
  not. A walk into a station is in neither of the two above.
A ride is listed when off > 180, stay > 180, stop > 480, slow > 480 or wrong is not empty. `right` in its row
is what the right filter publishes at most from the same recording (off, stay, stop). The right
filter's own rides with off > 180 are printed first."""
import contextlib
import copy
import inspect
import sys

from kit import CFG, G, GEOM, PARAMS, checks, finish, wire  # first: sets the path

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


ZONES = {}
for _st in G.stations:
    for _on in _st.on:
        ZONES.setdefault(_on["line"], []).append((_on["zone_m"][0], _on["zone_m"][1], _st.id))


def zone_of(s):
    return next((sid for lo, hi, sid in ZONES.get(s["line"], ()) if lo <= s["m"] <= hi), None)


def harm(ride, pair, truth, rec, right_names=()):
    """(off, labels of that stretch, wrong, stay, stop, slow)."""
    labels, best, start, has_gps, seen, detail = truth["labels"], 0, None, False, {}, {}
    prev_t = None
    for s in ride["samples"]:
        if labels[s["tick"]] in ON_TRAIN:
            start, has_gps, seen, prev_t = None, False, {}, None
            continue
        start = s["t_offset_s"] if start is None else start
        if prev_t is not None:
            seen[labels[s["tick"]]] = seen.get(labels[s["tick"]], 0) + s["t_offset_s"] - prev_t
        prev_t = s["t_offset_s"]
        has_gps = has_gps or s["loc_source"] == "gps"
        if has_gps and s["t_offset_s"] - start > best:
            best, detail = s["t_offset_s"] - start, dict(seen)
    wrong = sorted(set(pair) - set(truth["journey"]) - set(right_names)) if truth.get("journey") else []
    gps = [s for s in ride["samples"] if s["loc_source"] == "gps"]
    stay, stay_from, stop, stop_from, slow, slow_from = 0, None, 0, None, 0, None
    for a, b in zip([None, *gps], gps):
        z = zone_of(b)
        fast = rec["ticks"][b["tick"]]["fix"].get("speed_mps", -1) >= 8
        if z is None or fast:
            stay_from = None
        else:
            if stay_from is None or stay_from[0] != z:
                stay_from = (z, b["t_offset_s"])
            stay = max(stay, b["t_offset_s"] - stay_from[1])
        crawl = (a is not None and a["line"] == b["line"]
                 and abs(b["m"] - a["m"]) < 8 * (b["t_offset_s"] - a["t_offset_s"]))
        if crawl:
            slow_from = a["t_offset_s"] if slow_from is None else slow_from
            slow = max(slow, b["t_offset_s"] - slow_from)
        else:
            slow_from = None
        if crawl and zone_of(a) is None and z is None:
            stop_from = a["t_offset_s"] if stop_from is None else stop_from
            stop = max(stop, b["t_offset_s"] - stop_from)
        else:
            stop_from = None
    return best, detail, wrong, stay, stop, slow


def c4(samples):
    """The soft check C4 as checks.soft_checks has it: such a ride is quarantined, not published."""
    sc, fast, stop, start = CFG["server_checks"], False, False, None
    for a, b in zip(samples, samples[1:]):
        v = checks.chord_m(a, b) / (b["t_offset_s"] - a["t_offset_s"])
        fast = fast or v > sc["c4_max_speed_mps"]
        if v < checks.STOP_SPEED_MPS:
            start = a["t_offset_s"] if start is None else start
            stop = stop or b["t_offset_s"] - start > sc["c4_max_stop_s"]
        else:
            start = None
    p1, p2 = (G.nearest(s["lat"], s["lon"]) for s in (samples[0], samples[-1]))
    step = G.step((p1[1], p1[2]), (p2[1], p2[2]))
    return fast or stop or step is None or step[0] < sc["c4_min_progress_m"]


def key(ride):
    return [(s["tick"], s["lat"], s["lon"], s["loc_source"]) for s in ride["samples"]]


def strip_speeds(rec, seed):
    """A phone that gives no speed for most fixes (iOS writes -1): 60 percent, or all of them."""
    import random
    rng = random.Random(seed)
    share = 1.0 if rng.random() < 0.3 else 0.6
    for t in rec["ticks"]:
        if "fix" in t and rng.random() < share:
            t["fix"]["speed_mps"] = -1
    return f"nospeed:{share}"


FAMILIES = (("plain", {}, 780000000), ("special", {"special": True}, 781000000),
            ("signal", {"signal": True}, 782000000), ("long_run", {"long_run": True}, 784000000),
            ("nospeed", {}, 785000000), ("nospeed_special", {"special": True}, 786000000))


def trace(world, family, seed):
    flags = next(f for name, f, _ in FAMILIES if name == family)
    truth = {}
    rec, parts = build_trace(world, seed, truth=truth, **flags)
    if family.startswith("nospeed"):
        parts.append(strip_speeds(rec, seed))
    return rec, parts, truth


def measures(rides, truth, rec, names=()):
    hs = [harm(r, (r["from_station"], r["to_station"]), truth, rec, names) for r in rides]
    return [max((h[k] for h in hs), default=0) for k in (0, 3, 4, 5)] + [max(hs, key=lambda h: h[0], default=(0, {}))[1]]


def main(first, count, per):
    world, traces = World(G, GEOM), []
    for family, _, base in FAMILIES:
        for seed in range(base, base + per):
            rec, parts, truth = trace(world, family, seed)
            right = model.filter_recording(rec, G, PARAMS)["rides"]
            names = {r[k] for r in right for k in ("from_station", "to_station")}
            traces.append((seed, parts, rec, truth, [key(r) for r in right], measures(right, truth, rec), names))
    tops = [max(t[5][k] for t in traces) for k in range(4)]
    print(f"{len(traces)} recordings; the right filter publishes at most off {tops[0]} s, stay {tops[1]} s, stop {tops[2]} s, slow {tops[3]} s")
    for seed, parts, _, _, _, base, _ in traces:
        if base[0] > 180:
            print("     right filter:", seed, base[0], base[4], "|".join(p for p in parts if "fault" not in p))
    for name, changed, code in MUTANTS[first:first + count]:
        params = copy.deepcopy(PARAMS)
        params["filter"].update(changed)
        differ, refused, passed, bad, soft = 0, {}, 0, [], 0
        for seed, parts, rec, truth, right, base, names in traces:
            for ride in filtered(rec, params, code):
                if key(ride) in right:
                    continue
                differ += 1
                check, pair, rules = finish(wire(ride["samples"]))
                if check:
                    refused["".join(rules)] = refused.get("".join(rules), 0) + 1
                    continue
                if c4(wire(ride["samples"])):
                    soft += 1
                    continue
                passed += 1
                off, detail, wrong, stay, stop, slow = harm(ride, pair, truth, rec, names)
                if off > 180 or stay > 180 or stop > 480 or slow > 480 or wrong:
                    bad.append((seed, off, detail, stay, stop, slow, wrong, pair, ride["sample_count"], ("right", *base[:4]),
                                "|".join(p for p in parts if "fault" not in p)))
        print(f"{name}: {differ} differ, {differ - passed - soft} refused {refused}, {soft} held back by C4, {passed} pass, {len(bad)} of them listed")
        for row in sorted(bad, key=lambda r: -max(r[1], r[3]))[:12]:
            print("    ", row)
        sys.stdout.flush()


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 60)
