"""Reviewer's trace kit for the W04 round 3 review (docs/reviews/W04-round3-review.md).

Written by the reviewer, independent of tools/privacy_ref/gen. It uses the reference model
only as the thing under test (filter_recording) and for the bundle geometry.

A trace is built second by second. Each second is either None (no fix) or a state
(line, m, lateral, speed, acc) with a ground truth label. `recording()` samples one state
every 5 s into ticks. Labels: "train" (on the train), anything else is off the train.
"""
from __future__ import annotations

import json
import math
import pathlib
import random
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools" / "privacy_ref"))

from privacy_ref.geo import Bundle, scales  # noqa: E402
from privacy_ref.model import filter_recording  # noqa: E402

GEOM = (REPO / "schema" / "geometry" / "LATEST").read_text().strip()
RAW = Bundle.load(REPO / "schema" / "geometry" / GEOM / "phone_bundle.json")
PARAMS = json.loads((REPO / "schema" / "params.json").read_text())
BUNDLE = RAW.same_place(PARAMS["filter"]["f6_same_place"])
T0_WALL_MS = 1797919200000


def offset_point(line_id, m, lateral):
    """Point at chainage m of a line, moved `lateral` metres to the left of rising m."""
    line = RAW.by_id[line_id]
    v = line.verts
    m = min(max(m, v[0][2]), v[-1][2])
    k = 0
    while k < len(v) - 2 and v[k + 1][2] < m:
        k += 1
    a, b = v[k], v[k + 1]
    kx, ky = scales((a[1] + b[1]) / 2.0)
    bx, by = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
    n = math.hypot(bx, by)
    t = (m - a[2]) / (b[2] - a[2])
    x, y = t * bx - by / n * lateral, t * by + bx / n * lateral
    return a[1] + y / ky, a[0] + x / kx


def station(sid, line=None):
    """(line, m, zone) of a station, on `line` when given."""
    st = next(s for s in BUNDLE.stations if s.id == sid)
    on = next(o for o in st.on if line is None or o["line"] == line)
    return on["line"], float(on["m"]), on["zone_m"]


def in_zone(line, m):
    return any(o["line"] == line and o["zone_m"][0] <= m <= o["zone_m"][1]
               for s in BUNDLE.stations for o in s.on)


class Path:
    """Stretches (line, from_m, to_m) in travel order."""

    def __init__(self, pieces):
        self.pieces = [(l, float(a), float(b)) for l, a, b in pieces]
        self.length = sum(abs(b - a) for _, a, b in self.pieces)

    def pos(self, s):
        s = min(max(s, 0.0), self.length)
        for line, a, b in self.pieces:
            span = abs(b - a)
            if s <= span:
                return line, a + (1 if b >= a else -1) * s
            s -= span
        line, _, b = self.pieces[-1]
        return line, b

    def s_of(self, line, m):
        off = 0.0
        for ln, a, b in self.pieces:
            if ln == line and min(a, b) <= m <= max(a, b):
                return off + abs(m - a)
            off += abs(b - a)
        raise ValueError(f"{line} {m} not on the path")

    def in_tunnel(self, s, portal=150.0):
        line, m = self.pos(s)
        return RAW.by_id[line].tunnel_interior(m, portal)

    def reversed(self):
        return Path([(l, b, a) for l, a, b in reversed(self.pieces)])

    def station_stops(self):
        """(s, station id) of every station whose platform point lies on the path."""
        out, off = [], 0.0
        for ln, a, b in self.pieces:
            for st in BUNDLE.stations:
                for on in st.on:
                    if on["line"] == ln and min(a, b) <= on["m"] <= max(a, b) and not on.get("carried"):
                        s = off + abs(on["m"] - a)
                        if not any(abs(s - x) < 700 for x, _ in out):
                            out.append((s, st.id))
            off += abs(b - a)
        return sorted(out)


def route_path(a, b):
    """Shortest track path between two positions as a Path."""
    step = RAW.step(a, b)
    return Path(step[1])


def kinematics(length, cruise, stops=(), limits=(), accel=0.6, brake=0.5, v0=0.0, v_end=0.0):
    """(s, v) per second along a path of `length`. stops: (s, dwell seconds). limits:
    (s_from, s_to, v_max). The mover brakes in time for every stop and limit."""
    stops = sorted(stops)
    s, v, out = 0.0, v0, []
    pending = list(stops)
    while s < length - 0.01:
        targets = [(length, v_end)] + [(x, 0.0) for x, _ in pending] + [(a, vm) for a, _, vm in limits if a > s]
        allowed = min(math.sqrt(vt * vt + 2 * brake * max(0.0, x - s)) for x, vt in targets)
        limit = min([cruise] + [vm for a, b, vm in limits if a <= s <= b])
        v = max(0.3, min(v + accel, limit, allowed))
        if pending and s + v >= pending[0][0]:
            x, dwell = pending.pop(0)
            s, v = x, 0.0
            out.append((s, 0.0))
            out.extend((s, 0.0) for _ in range(int(dwell)))
            continue
        s = min(length, s + v)
        out.append((s, v))
    return out


class Trace:
    def __init__(self, seed=0, noise_lat=0.0, noise_along=0.0, noise_speed=0.0, drop=0.0, phase=2):
        self.sec, self.labels = [], []
        self.rng = random.Random(seed)
        self.noise_lat, self.noise_along, self.noise_speed = noise_lat, noise_along, noise_speed
        self.drop, self.phase = drop, phase

    def add(self, state, label, seconds=1):
        for _ in range(int(seconds)):
            self.sec.append(state)
            self.labels.append(label)

    def stay(self, line, m, lateral, seconds, label, speed=0.0, acc=8.0):
        self.add((line, m, lateral, speed, acc), label, seconds)

    def walk_straight(self, a, b, speed, label, acc=8.0, fix=True):
        """Walk in a straight line between two points beside the track, a and b given as
        (line, m, lateral). Returns the seconds it took. State line "@" holds lat, lon."""
        (la1, lo1), (la2, lo2) = offset_point(*a), offset_point(*b)
        kx, ky = scales((la1 + la2) / 2.0)
        dist = math.hypot((lo2 - lo1) * kx, (la2 - la1) * ky)
        n = max(1, int(dist / speed))
        for k in range(1, n + 1):
            f = k / n
            self.add(("@", la1 + f * (la2 - la1), lo1 + f * (lo2 - lo1), speed, acc) if fix else None, label)
        return n

    def dark(self, seconds, label):
        self.add(None, label, seconds)

    def run(self, path, prof, lateral, label, acc=8.0, dark_tunnel=True, dark=(), no_speed=()):
        """Follow a kinematics profile along a path. dark: (s_from, s_to) without a fix.
        no_speed: (s_from, s_to) where the fix has no speed (-1, as iOS gives)."""
        for s, v in prof:
            if (dark_tunnel and path.in_tunnel(s)) or any(a <= s <= b for a, b in dark):
                self.add(None, label)
            else:
                line, m = path.pos(s)
                if any(a <= s <= b for a, b in no_speed):
                    v = -1
                self.add((line, m, lateral, v, acc), label)

    def recording(self, tick_ms=5000):
        ticks, labels = [], []
        n = len(self.sec) // 5
        for k in range(n):
            i = 5 * k + self.phase
            st, lab = self.sec[i], self.labels[i]
            labels.append(lab)
            t = {"t_ms": k * tick_ms}
            if st is not None and not (self.drop and self.rng.random() < self.drop):
                line, m, lateral, speed, acc = st
                if line != "@" and (self.noise_lat or self.noise_along):
                    lateral = lateral + self.rng.gauss(0, self.noise_lat)
                    m = m + self.rng.gauss(0, self.noise_along)
                if self.noise_speed and speed >= 0:
                    speed = max(0.0, speed + self.rng.gauss(0, self.noise_speed))
                lat, lon = (m, lateral) if line == "@" else offset_point(line, m, lateral)
                t["fix"] = {"lat": lat, "lon": lon, "acc_m": acc, "fix_t_ms": k * tick_ms - 400,
                            "speed_mps": round(speed, 2), "mock": False}
            ticks.append(t)
        rec = {"filter_version": PARAMS["filter_version"] if "filter_version" in PARAMS else PARAMS["filter"]["filter_version"],
               "geom_version": GEOM, "wall_ms_at_t0": T0_WALL_MS, "ticks": ticks}
        return rec, labels


def run_filter(rec, params=None):
    return filter_recording(rec, RAW, params or PARAMS)


def summary(result, labels):
    """Per ride: (from, to, samples, {label: count of samples}, gps samples per off-train label)."""
    out = []
    for r in result["rides"]:
        counts, gps = {}, {}
        for s in r["samples"]:
            lab = labels[s["tick"]]
            counts[lab] = counts.get(lab, 0) + 1
            if s["loc_source"] == "gps":
                gps[lab] = gps.get(lab, 0) + 1
        out.append((r["from_station"], r["to_station"], r["sample_count"], counts, gps))
    return out


def off_train(result, labels, ok=("train",)):
    """Published samples whose tick is not on the train: {label: count}."""
    out = {}
    for r in result["rides"]:
        for s in r["samples"]:
            lab = labels[s["tick"]]
            if lab not in ok:
                out[lab] = out.get(lab, 0) + 1
    return out


def pairs(result):
    return [(r["from_station"], r["to_station"]) for r in result["rides"]]


def published(result):
    return sum(r["sample_count"] for r in result["rides"])
