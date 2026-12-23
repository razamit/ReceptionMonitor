"""Common kit of the re-check of the W04 round 3 fix round (docs/reviews/W04-round3-recheck.md).

Written by the re-checker. The reference model is the thing under test; from it this kit
takes only the geometry helpers (Bundle, beside) and, for the rule comparison, the steps
before F5 (classify, make_runs, moving_groups), which earlier reviews covered.

The zone lookup and rule A below are written from SPEC.md alone (F6 "Same place" and F5
rule 2), on the raw JSON of the bundle, and do not call legs.station_at or
legs._station_stop.

Run every script from the repo root:
  flock /tmp/rm-heavy.lock <venv python> docs/reviews/W04-round3-recheck-tests/<script>.py
"""
from __future__ import annotations

import json
import os
import pathlib
import sys

# RC_REPO: another tree to test (an export of an older commit), for "was it so before"
REPO = pathlib.Path(os.environ.get("RC_REPO") or pathlib.Path(__file__).resolve().parents[3])
sys.path.insert(0, str(REPO / "tools" / "privacy_ref"))

import privacy_ref  # noqa: E402
from privacy_ref.geo import Bundle  # noqa: E402
from privacy_ref.model import filter_recording  # noqa: E402
from privacy_ref.synth import beside  # noqa: E402,F401

assert str(REPO) in privacy_ref.__file__, privacy_ref.__file__  # the tree under test

GEOM = (REPO / "schema" / "geometry" / "LATEST").read_text().strip()
PARAMS = json.loads((REPO / "schema" / "params.json").read_text())
P = PARAMS["filter"]
T0_WALL_MS = 1797919200000


def load(geom=GEOM):
    path = REPO / "schema" / "geometry" / geom / "phone_bundle.json"
    return Bundle.load(path), json.loads(path.read_text())


RAW, RAW_JSON = load()
MERGED = RAW.same_place(P["f6_same_place"])


# ---- zones, from SPEC.md F6 on the raw JSON --------------------------------------------
def my_zones(bundle_json=None, groups=None):
    """[(station id, line, lo, hi, m)] after the same place merge, in merged bundle order."""
    bundle_json = RAW_JSON if bundle_json is None else bundle_json
    groups = P["f6_same_place"] if groups is None else groups
    ids = [s["id"] for s in bundle_json["stations"]]
    name = {}
    for g in groups:
        have = [i for i in g if i in ids]
        if have:
            for i in have:
                name[i] = have[0]
    order, entries = [], {}
    for s in bundle_json["stations"]:
        sid = name.get(s["id"], s["id"])
        if sid not in entries:
            entries[sid] = []
            order.append(sid)
        for on in s["on"]:
            entries[sid].append((on["line"], on["zone_m"][0], on["zone_m"][1], on["m"]))
    return [(sid, *e) for sid in order for e in entries[sid]]


ZONES = my_zones()


def my_station(line, m, zones=None):
    """Station whose zone holds (line, m). Zones of two stations do not meet in this
    geometry (checked in q4_geometry.py), so the first hit is the only one."""
    for sid, ln, lo, hi, _ in (ZONES if zones is None else zones):
        if ln == line and lo <= m <= hi:
            return sid
    return None


# ---- rule A, from SPEC.md F5 rule 2 -----------------------------------------------------
def my_rule_a(fixes, t_ms, station_of, limit_ms=None):
    """fixes: the on fix ticks from G's last to H's first, in order. t_ms[k]: tick time.
    station_of(k): station of that on fix or None. Returns the split tick or None."""
    limit_ms = P["f5_station_stop_split_s"] * 1000 if limit_ms is None else limit_ms
    first, last = {}, {}
    for k in fixes:
        s = station_of(k)
        if s is None:
            continue
        first.setdefault(s, k)
        last[s] = k
    over = sorted((first[s], s) for s in first if t_ms[last[s]] - t_ms[first[s]] > limit_ms)
    if not over:
        return None
    s1, s = over[0]
    s2 = last[s]
    target = t_ms[s1] + t_ms[s2]
    best_k, best_d = None, None
    for k in range(s1, s2 + 1):
        d = abs(2 * t_ms[k] - target)
        if best_d is None or d < best_d:
            best_k, best_d = k, d
    return best_k


# ---- running and measuring ------------------------------------------------------------
def run(rec, params=None, bundle=None):
    return filter_recording(rec, RAW if bundle is None else bundle, PARAMS if params is None else params)


def pairs(res):
    return [(r["from_station"], r["to_station"]) for r in res["rides"]]


def stand_spans(res, rec, zones=None):
    """From the output alone. For every ride and station: the longest time, in ms, between two
    gps samples placed in that station with no gps sample of f4_min_speed_mps or more
    strictly between them. Rule A allows at most 180,000. Returns [(ms, ride index, station,
    first tick, last tick)] for every ride and station that has one."""
    out = []
    fast = P["f4_min_speed_mps"]
    for ri, ride in enumerate(res["rides"]):
        open_ = {}  # station: first tick of the current stand
        best = {}
        for s in ride["samples"]:
            if s["loc_source"] != "gps":
                continue
            k = s["tick"]
            st = my_station(s["line"], s["m"], zones)
            if st is not None:
                open_.setdefault(st, k)
                ms = rec["ticks"][k]["t_ms"] - rec["ticks"][open_[st]]["t_ms"]
                if ms > best.get(st, (0,))[0]:
                    best[st] = (ms, ri, st, open_[st], k)
            if s.get("speed_mps", 0) >= fast:
                # a stand cannot run over a fast fix; the fast fix can start the next one
                open_ = {st: k} if st is not None else {}
        out.extend(best.values())
    return out


def published(res, labels, what="stay", source=None):
    """Ticks with that label in the rides, by sample source when given."""
    return sum(1 for r in res["rides"] for s in r["samples"]
               if labels[s["tick"]] == what and (source is None or s["loc_source"] == source))
