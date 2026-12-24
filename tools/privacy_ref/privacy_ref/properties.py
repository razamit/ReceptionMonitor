"""Invariants and the non-interference replacements of SPEC.md section 5, so the model's
own tests and the generator can check every case."""

from __future__ import annotations

import copy
import functools
import json
import math

from .classify import classify, make_runs
from .geo import scales
from .legs import moving_groups, station_at, zone_distance
from .model import filter_recording
from .paths import load_params


def protected_window(rec, bundle, params, result):
    """Tick indices of NI-1's protected window."""
    p = params["filter"]
    infos = classify(rec, bundle, p, set())
    runs = make_runs(infos, bundle, p, set())
    kept = [(l["first_tick"], l["last_tick"]) for l in result["legs"] if l["outcome"] == "kept"]
    window = set()
    for run in runs:
        lo, hi = run.fixes[0], run.fixes[-1]
        if not any(lo <= a and b <= hi for a, b in kept):
            continue
        while lo > 0 and infos[lo - 1].cls == "none":
            lo -= 1
        while hi + 1 < len(infos) and infos[hi + 1].cls == "none":
            hi += 1
        window.update(range(lo, hi + 1))
    return window, infos


def _far_point(bundle, lat, lon, acc):
    """A point F2 classes off: more than 100 m + acc + 50 m from every track (since the
    fix round F2 rule 1 makes it off even above a tunnel)."""
    kx, _ = scales(lat)
    for dist in (3000, -3000, 6000, -6000, 12000, -12000, 25000, -25000):
        test_lon = lon + dist / kx
        d = bundle.nearest(lat, test_lon)[0]
        if d > 100 + acc + 50:
            return lat, test_lon
    raise RuntimeError("no far point")


def ni1(rec, bundle, params, result, rng):
    window, infos = protected_window(rec, bundle, params, result)
    out = copy.deepcopy(rec)
    for i, t in enumerate(out["ticks"]):
        fx = t.get("fix")
        if i in window or fx is None:
            continue
        if infos[i].f1_ok:
            acc = rng.uniform(3, 40)
            lat, lon = _far_point(bundle, fx["lat"] + rng.uniform(-0.01, 0.01), fx["lon"], acc)
            fx.update(lat=lat, lon=lon, acc_m=acc, speed_mps=rng.uniform(0, 30))
        else:
            fx["lat"] += rng.uniform(-0.01, 0.01)
    return out


def ni2(rec, bundle, params, rng):
    infos = classify(rec, bundle, params["filter"], set())
    out = copy.deepcopy(rec)
    for i, t in enumerate(out["ticks"]):
        if infos[i].cls == "off":
            fx = t["fix"]
            acc = rng.uniform(1, 50)
            lat, lon = _far_point(bundle, fx["lat"] + rng.uniform(-0.005, 0.005), fx["lon"], acc)
            fx.update(lat=lat, lon=lon, acc_m=acc)
    return out


def ni3(rec, bundle, params, rng):
    infos = classify(rec, bundle, params["filter"], set())
    out = copy.deepcopy(rec)
    for i, t in enumerate(out["ticks"]):
        fx = t.get("fix")
        if fx is not None and not infos[i].f1_ok:
            if rng.random() < 0.5:
                del t["fix"]
            else:
                fx.update(lat=fx["lat"] + rng.uniform(-0.02, 0.02), mock=True)
    return out


FORBIDDEN = {"walk", "home", "indoors"}  # ground truth labels no sample may come from
EXTRAPOLATED_OK = {"train", "tunnel", "platform"}


@functools.lru_cache(maxsize=None)
def same_place_id(sid):
    """The station id the filter reports for sid (params `f6_same_place`)."""
    for g in load_params()["filter"]["f6_same_place"]:
        if sid in g:
            return g[0]
    return sid


def ground_truth(result, truth):
    """Review finding 4: no kept sample comes from a tick the generator labelled walk,
    home or indoors, an extrapolated sample only from the train, a tunnel or a
    platform, and both stations of a ride belong to the drawn journey (unless a
    vehicle sample was kept: plan section 4, what F6 does not solve, says such a ride
    holds the car samples and the walk to the car, so walk is allowed there)."""
    bad = []
    labels = truth["labels"]
    for ride in result["rides"]:
        kinds = {labels[s["tick"]] for s in ride["samples"]}
        forbidden = FORBIDDEN - {"walk"} if "vehicle" in kinds else FORBIDDEN
        for s in ride["samples"]:
            lab = labels[s["tick"]]
            if lab in forbidden or (s["loc_source"] == "extrapolated" and lab not in EXTRAPOLATED_OK):
                bad.append(f"sample {s['tick']} ({s['loc_source']}) from a {lab} tick")
        if "vehicle" not in kinds:
            journey = {same_place_id(s) for s in truth["journey"]}
            for st in (ride["from_station"], ride["to_station"]):
                if st not in journey:
                    bad.append(f"station {st} not on the journey")
    return bad


def ni4(rec, bundle, params, result, debug):
    """NI-4: each ride comes out the same from the recording cut to its span (the
    model's debug cut, SPEC.md section 5), tick indices moved by the cut. The cut may
    hold more of the neighbouring legs; the ride must be one of its rides. Returns a
    list of failures."""
    bad = []
    for ride, cut in zip(result["rides"], debug):
        lo, hi = cut["lo"], cut["hi"]
        part = dict(rec, ticks=rec["ticks"][lo:hi + 1])
        got = filter_recording(part, bundle, params)
        want = copy.deepcopy(ride)
        for smp in want["samples"]:
            smp["tick"] -= lo
        if json.dumps(want, sort_keys=True) not in [json.dumps(r, sort_keys=True) for r in got["rides"]]:
            bad.append(f"NI-4 ride {ride['from_station']}-{ride['to_station']} span {lo}-{hi}")
    return bad


def f7_profile(profile):
    """The shape of one F7 run (SPEC.md F7 step 6), from the model's own profile: v, a, D,
    dist and the (tau, s) of its extension ticks. The train never goes back, no step is
    faster than v, the speed is v until D - v / a, and falls only after that. On a run
    shorter than its braking distance the train stands at F first. Returns failures."""
    v, a, D, dist = (profile[k] for k in ("v", "a", "D", "dist"))
    points = [(0.0, 0.0)] + sorted(profile["points"])
    bad, before = [], None
    for (t1, s1), (t2, s2) in zip(points, points[1:]):
        speed = (s2 - s1) / (t2 - t1)
        where = f"tau {t1} to {t2} of {D:.1f} s, {dist:.0f} m at {v:.1f} m/s"
        if speed < -1e-6:
            bad.append(f"goes back: {where}")
        if speed > v + 1e-6:
            bad.append(f"{speed:.1f} m/s, faster than v: {where}")
        if t2 <= D - v / a and abs(speed - v) > 1e-6:
            bad.append(f"{speed:.1f} m/s before the braking: {where}")
        if before is not None and speed > before + 1e-6:
            bad.append(f"speeds up: {where}")
        before = speed if s1 > 0 else None  # a stand at F may end inside the first moving step
        if not 0 <= s2 <= dist or (D - t2 <= v / a and dist - s2 > (a / 2) * (D - t2) ** 2 + 1e-6):
            bad.append(f"{dist - s2:.1f} m left: {where}")
    return bad


def f7_failures(debug):
    """f7_profile over every F7 run of the kept rides (the model's debug list)."""
    return [x for cut in debug for run in cut["f7"] for x in f7_profile(run)]


def f7_steps(rec, ride, bundle, p):
    """Invariant 8: along the F7 runs of a ride (its extrapolated samples and the gps sample F
    beside them) no step is faster than f7_max_fit_speed_mps, or than the fastest fix of the
    recording when that is more, and the train never goes back towards F."""
    top = max([p["f7_max_fit_speed_mps"]] + [t["fix"].get("speed_mps") or 0 for t in rec["ticks"] if "fix" in t])
    bad = []
    ss = ride["samples"]
    n = next((i for i, s in enumerate(ss) if s["loc_source"] != "extrapolated"), 0)
    m = next((i for i, s in enumerate(reversed(ss)) if s["loc_source"] != "extrapolated"), 0)
    for run in (ss[:n + 1][::-1], ss[len(ss) - 1 - m:]):  # from F outward
        far = 0.0
        for x, y in zip(run, run[1:]):
            seconds = abs(rec["ticks"][y["tick"]]["t_ms"] - rec["ticks"][x["tick"]]["t_ms"]) / 1000.0
            step = bundle.step((x["line"], x["m"]), (y["line"], y["m"]))[0]
            if step > top * seconds + 0.05:
                bad.append(f"F7 step {x['tick']} to {y['tick']}: {step / seconds:.1f} m/s")
            s = bundle.step((run[0]["line"], run[0]["m"]), (y["line"], y["m"]))[0]
            if s < far - 0.05:
                bad.append(f"F7 goes back at {y['tick']}: {far - s:.1f} m")
            far = max(far, s)
    return bad


def slow_stretch_s(samples, bundle, p, fast_fix_ends=False):
    """The server's C7 (SPEC.md section 5): the longest run of consecutive steps, in
    seconds, that are slower than f4_min_speed_mps by position with both samples
    outside every station zone. fast_fix_ends: as invariant 7 measures it, a run also ends
    at every gps sample whose own speed is f4_min_speed_mps or more; the filter goes by
    that speed and not by the positions."""
    longest, start = 0, None
    for a, b in zip(samples, samples[1:]):
        pa, pb = (a["line"], a["m"]), (b["line"], b["m"])
        seconds = b["t_offset_s"] - a["t_offset_s"]
        slow = bundle.step(pa, pb)[0] < p["f4_min_speed_mps"] * seconds
        if slow and station_at(bundle, pa) is None and station_at(bundle, pb) is None:
            start = a["t_offset_s"] if start is None else start
            longest = max(longest, b["t_offset_s"] - start)
        else:
            start = None
        if fast_fix_ends and b["loc_source"] == "gps" and b.get("speed_mps", 0) >= p["f4_min_speed_mps"]:
            start = None
    return longest


def in_own_end_zone(ride, bundle):
    """Invariant 9: the ticks of a ride placed in a zone of its own from_station or to_station. A sample
    within 0.01 m of a zone end does not count: `m` is rounded to 0.01 m here."""
    own = {ride["from_station"], ride["to_station"]}
    zones = [(on["line"], *on["zone_m"]) for st in bundle.stations if st.id in own for on in st.on]
    return [s["tick"] for s in ride["samples"]
            if any(line == s["line"] and lo + 0.01 < s["m"] < hi - 0.01 for line, lo, hi in zones)]


def check_invariants(rec, bundle, params, result):
    """Invariants 1 to 5 and 7 to 9 of SPEC.md section 5 (6, determinism, is checked by the
    callers that run a case twice); returns a list of failures."""
    bad = []
    seen = set()
    n = len(rec["ticks"])
    bundle = bundle.same_place(params["filter"]["f6_same_place"])
    legs = {(l["first_tick"], l["last_tick"]) for l in result["legs"]}
    for ride in result["rides"]:
        ticks = [s["tick"] for s in ride["samples"]]
        if ticks != sorted(set(ticks)) or not all(0 <= k < n for k in ticks):
            bad.append("ticks not rising")
        if seen & set(ticks):
            bad.append("tick in two rides")
        seen |= set(ticks)
        for s in ride["samples"]:
            d = bundle.nearest(s["lat"], s["lon"])[0]
            if d > 1.0:
                bad.append(f"sample {s['tick']} {d:.2f} m off track")
        first, last = ride["samples"][0], ride["samples"][-1]
        for s, st in ((first, ride["from_station"]), (last, ride["to_station"])):
            dz = zone_distance(bundle, (s["line"], s["m"]), st)
            if dz is None or dz > params["filter"]["f6_max_overshoot_m"] + 0.01:
                bad.append(f"end {s['tick']} {dz} m from {st}")
        slow = slow_stretch_s(ride["samples"], bundle, params["filter"], fast_fix_ends=True)
        if slow > params["server_checks"]["c7_max_slow_stretch_s"]:  # invariant 7
            bad.append(f"slow stretch of {slow} s without a fast fix outside the stations")
        bad += f7_steps(rec, ride, bundle, params["filter"])  # invariant 8
        inside = in_own_end_zone(ride, bundle)  # invariant 9
        if inside:
            bad.append(f"{len(inside)} samples in the zone of the ride's own end station, first tick {inside[0]}")
        if ride["from_station"] == ride["to_station"]:
            bad.append("same station")
    if result["status"] == "ok" and not result["legs"] and result["rides"]:
        bad.append("rides without legs")
    for leg in legs:
        if leg[0] > leg[1]:
            bad.append("empty leg range")
    if any(not math.isfinite(s["lat"]) for r in result["rides"] for s in r["samples"]):
        bad.append("non-finite output")
    kept = [l for l in result["legs"] if l["outcome"] == "kept"]
    if len(kept) != len(result["rides"]):
        bad.append("kept legs and rides differ")
    for leg, ride in zip(kept, result["rides"]):  # invariant 4
        f7 = "f7_start" in leg or "f7_end" in leg
        for s in ride["samples"]:
            inside = leg["first_tick"] <= s["tick"] <= leg["last_tick"]
            if (s["loc_source"] == "extrapolated" and not f7) or (s["loc_source"] != "extrapolated" and not inside):
                bad.append(f"sample {s['tick']} outside its leg {leg['first_tick']}-{leg['last_tick']}")
    if result["rides"] and not _has_moving_group(rec, bundle, params["filter"]):  # invariant 5
        bad.append("ride without a moving group")
    return bad


def _has_moving_group(rec, bundle, p):
    infos = classify(rec, bundle, p, set())
    return any(moving_groups(run, infos, p, set()) for run in make_runs(infos, bundle, p, set()))
