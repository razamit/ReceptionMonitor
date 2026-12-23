"""The reference filter: filter(recording, bundle, params) -> result (SPEC.md).
F9 output, F10 minimum and F11 fail closed live here; the rules are in the modules."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from .classify import FilterError, classify, make_runs, place, validate
from .ends import clip, f7, positions
from .legs import moving_groups, split_legs

ISRAEL = ZoneInfo("Asia/Jerusalem")


def started_hour(wall_ms):
    local = datetime.fromtimestamp(wall_ms / 1000.0, tz=timezone.utc).astimezone(ISRAEL)
    local = local.replace(minute=0, second=0, microsecond=0)
    off = local.utcoffset()
    hours = int(off.total_seconds() // 3600)
    return local.strftime("%Y-%m-%dT%H:00:00") + f"+{hours:02d}:00"


def nearest_rank(values, pct):
    vals = sorted(values)
    return vals[max(1, math.ceil(pct / 100.0 * len(vals))) - 1]


def filter_recording(rec, bundle, params, hits=None, debug=None):
    """Run the filter. params is the whole params.json object. hits, when given, is a
    set that collects which rule outcomes were met (for the coverage check). debug,
    when given, is a list that receives one dict per ride with the F6 cut and the F7
    stretches (for NI-4) and the F7 profiles (for f7_profile); neither changes the result."""
    hits = set() if hits is None else hits
    try:
        result = _filter(rec, bundle, params["filter"], params["recording"]["max_recording_s"], hits,
                         debug if debug is not None else [])
        hits.add("F11+")
        return result
    except FilterError as e:
        hits.add("F11-")
        return {"status": "error", "error": str(e), "legs": [], "rides": []}
    except Exception:  # any other failure also fails closed
        hits.add("F11-")
        return {"status": "error", "error": "internal", "legs": [], "rides": []}


def _filter(rec, bundle, p, max_recording_s, hits, debug):
    validate(rec, bundle, p, max_recording_s)
    bundle = bundle.same_place(p["f6_same_place"])
    infos = classify(rec, bundle, p, hits)
    runs = make_runs(infos, bundle, p, hits)
    legs = []
    for run in runs:
        groups = moving_groups(run, infos, p, hits)
        run.groups = groups
        legs.extend(split_legs(run, groups, infos, bundle, p, hits))

    taken_until = -1
    for leg in legs:
        if leg.outcome != "kept":
            continue
        leg.ext_end = f7(leg, infos, bundle, p, "arrival", taken_until, len(infos), hits)
        leg.ext_start = f7(leg, infos, bundle, p, "departure", taken_until, len(infos), hits)
        if leg.ext_end:
            taken_until = max(leg.ext_end["ticks"], default=taken_until)

    rides, out_legs = [], []
    for leg in legs:
        entry = {"first_tick": leg.first, "last_tick": leg.last}
        if leg.outcome == "kept":
            ride, outcome, cut = _ride(leg, infos, bundle, p, rec["wall_ms_at_t0"], hits)
            leg.outcome = outcome
            if ride:
                rides.append(ride)
                debug.append(cut)
            for name, ext in (("f7_start", leg.ext_start), ("f7_end", leg.ext_end)):
                if ext:
                    entry[name] = {"station": ext["station"], "mode": ext["mode"]}
        entry["outcome"] = leg.outcome
        out_legs.append(entry)
    hits.add("F9+" if rides else "F9-")
    return {"status": "ok", "legs": out_legs, "rides": rides}


def _ride(leg, infos, bundle, p, wall_ms_at_t0, hits):
    placed = positions(leg, infos, hits)
    res = clip(leg, placed, bundle, p, hits)
    if res is None:
        hits.add("F6-")
        return None, "one_station", None
    hits.add("F6+")
    kept, s1, sn, _, _ = res
    if len(kept) > p["f10_max_ticks"]:
        hits.add("F10-")
        return None, "too_long", None
    first_pos, last_pos = placed[kept[0]][0], placed[kept[-1]][0]
    step = bundle.step(first_pos, last_pos)
    if len(kept) < p["f10_min_ticks"] or step is None or step[0] < p["f10_min_length_m"]:
        hits.add("F10-")
        return None, "too_short", None
    hits.add("F10+")

    t0 = infos[kept[0]].t_ms
    dec = p["f9_coord_decimals"]
    samples, lateral = [], []
    for k in kept:
        pos, src = placed[k]
        lat, lon = bundle.latlon(pos)
        s = {"tick": k, "t_offset_s": (infos[k].t_ms - t0) // 1000,
             "lat": round(lat, dec), "lon": round(lon, dec), "loc_source": src,
             "line": pos[0], "m": round(pos[1], 2)}
        if src == "gps":
            fx = infos[k].fix
            s["accuracy_m"] = fx["acc_m"]
            if fx.get("speed_mps") is not None and fx["speed_mps"] >= 0:
                s["speed_mps"] = fx["speed_mps"]
            lateral.append(infos[k].d)
        samples.append(s)
    ride = {"from_station": s1, "to_station": sn,
            "started_hour": started_hour(wall_ms_at_t0 + t0),
            "duration_s": samples[-1]["t_offset_s"], "sample_count": len(samples)}
    if lateral:
        ld = p["f9_lateral_decimals"]
        ride["lateral_p50_m"] = round(nearest_rank(lateral, 50), ld)
        ride["lateral_p90_m"] = round(nearest_rank(lateral, 90), ld)
    ride["samples"] = samples
    return ride, "kept", _cut_span(leg, infos, bundle, p)


def _cut_span(leg, infos, bundle, p):
    """NI-4's span for one ride (SPEC.md section 5): the leg's range (its train stretch,
    F7's outward chain included), widened over a split at either end of its split range
    to the whole F4 group on the other side (where an F5 split falls depends on both
    groups), then back to the latest on fix of the run at or before that start which
    F8a places where the nearest track rule alone would (the line memory starts there),
    then to the F7 stretches."""
    run = leg.run
    lo, hi = leg.first, leg.last
    before = [g for g in run.groups if g.fixes[-1] < leg.split_first]
    after = [g for g in run.groups if g.fixes[-1] > leg.split_last]
    if before:
        lo = min(lo, before[-1].fixes[0])
    if after:
        hi = max(hi, after[0].fixes[-1])
    lo = max(k for k in run.fixes if k <= lo and place(infos[k], bundle, None, p) == infos[k].pos)
    if leg.ext_start:
        lo = min(lo, leg.ext_start["stretch"][0])
    if leg.ext_end:
        hi = max(hi, leg.ext_end["stretch"][1])
    return {"lo": lo, "hi": hi, "f7": [e["profile"] for e in (leg.ext_start, leg.ext_end) if e]}
