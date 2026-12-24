"""The twin of an uploaded ride: a recording from which the unchanged privacy filter publishes that
very ride. When there is one, no check of the upload can refuse the ride without refusing an output
of the right filter. The judge of `broken` asks for it (supabase/harness/recheck_checks.py, and
"Limit of any server check" in docs/plans/2026-12-23-server-recheck.md).

`twin_of` gets the samples as uploaded and the two stations the server found, nothing else: not the
recording, not a label, not the line or chainage the phone had. It makes up what the upload does not
show and an honest rider could have had:

- the time of a tick inside its whole second. An offset is floored, so the first sample is at 0 and
  every other one somewhere in [t, t + 1);
- a few moving fixes in the zone of each end station, 20 m/s, where F6 cuts them off.

- the place of a fix inside the rounding: any point of the track that rounds to the uploaded 5 decimals.

Every gps sample becomes a fix at such a place with the uploaded speed and accuracy, every
interpolated sample a tick without a fix. The times come from the rules of the filter: a step between
two fixes that are not in one moving group makes 8 m/s, or is at most 15 s long inside one station, and
an interpolated sample lies at the share of the time that its place asks for. Each of these ties
only two neighbouring fixes, so going once through the ride and once back finds times when there
are any. Where there are none, the two fixes of
the step in the way move apart inside their rounding; when that is not enough, the stretch may be a
track stop, and is then only asked for steps of at most 15 s. The filter has the last word.

**The same ride** is strict: the same stations, as many samples, and for each one the same offset,
source, speed and accuracy, and a place within 2 m, interpolated samples too.

A ride with extrapolated samples gets no twin here. The judge then reports it."""

from __future__ import annotations

from dataclasses import dataclass

from .recordings import params, world  # first: puts tools/privacy_ref on sys.path

from gen.motion import along  # noqa: E402
from ingest_ref.checks import chord_m  # noqa: E402
from privacy_ref.classify import classify, make_runs  # noqa: E402
from privacy_ref.legs import moving_groups  # noqa: E402
from privacy_ref.model import filter_recording  # noqa: E402

SAME_M = 2.0
PLACE_M = 1.0  # what the place of an interpolated sample may be off when its time is chosen
ADDED_MPS, ADDED_FIXES = 20.0, 6
TAIL_S = 0.998  # the latest time inside a second
GUARD_S = 0.003  # times are rounded to milliseconds afterwards
T0_MS = 1_000_000


@dataclass
class Twin:
    same: bool
    why: str = ""  # why not
    gps_m: float = 0.0  # the largest distance between the two rides
    other_m: float = 0.0
    recording: dict | None = None


class NoTimes(Exception):
    pass


def twin_of(samples, pair) -> Twin:
    if any(s["loc_source"] == "extrapolated" for s in samples):
        return Twin(False, "it has an F7 run, which this module does not rebuild")
    p = params()["filter"]
    g = world().bundle.same_place(p["f6_same_place"])
    chain = _anchors(samples, pair, g, p)
    if isinstance(chain, str):
        return Twin(False, chain)
    try:
        times = _times(samples, chain, p)
    except NoTimes as e:
        return Twin(False, str(e))
    rec, first = _recording(samples, chain, times, g)
    return _compare(rec, first, samples, pair)


# ---- the fixes, and what the filter asks of each step ------------------------------------------
@dataclass
class Added:
    """The fixes added at one end: from the ride's outer fix along a path into the station."""
    pos: tuple
    pieces: list
    length: float
    at: float  # how far along it the first one lies

    def ticks(self, g, t0_ms, first_s, way):
        """In the order of time; first_s is the time of the one next to the ride."""
        out = [_tick(t0_ms + round((first_s + way * k) * 1000),
                     *g.latlon(along(self.pieces, min(self.at + ADDED_MPS * k, self.length), self.pos)), ADDED_MPS)
               for k in range(ADDED_FIXES)]
        return out[::way]


@dataclass
class Anchor:
    """A fix of the twin: a gps sample (`i`), or the first fix added in an end station."""
    i: int | None
    pos: tuple
    P: float
    room: tuple  # how far it can move along the line, back and forward in m, inside its rounding
    groups: set  # the moving groups it is in
    lo: float  # its time in seconds lies between these
    hi: float
    added: Added | None = None


def _tick(t_ms, lat=None, lon=None, speed=None, acc=None):
    if lat is None:
        return {"t_ms": t_ms}
    fix = {"lat": lat, "lon": lon, "acc_m": acc if acc is not None else 5.0, "mock": False, "fix_t_ms": t_ms}
    return {"t_ms": t_ms, "fix": fix if speed is None else dict(fix, speed_mps=speed)}


def _fix(g, s, pos, t_ms):
    return _tick(t_ms, *g.latlon(pos), s.get("speed_mps"), s.get("accuracy_m"))


def _place(g, s):
    """(line, m) in the middle of the points of the nearest line that round to the uploaded
    place, and how far they go to each side. The nearest point when none does."""
    _, line, m = g.nearest(s["lat"], s["lon"])
    end = g.by_id[line].length_m
    fits = [x for k in range(-40, 41) if 0 <= (x := m + k * 0.04) <= end
            and all(round(v, 5) == s[key] for v, key in zip(g.latlon((line, x)), ("lat", "lon")))]
    if not fits:
        return (line, m), (0.0, 0.0)
    middle = (fits[0] + fits[-1]) / 2
    return (line, middle), (middle - fits[0], fits[-1] - middle)


def _zones(g, pos):
    return {st.id for st in g.stations for on in st.on if on["line"] == pos[0] and on["zone_m"][0] <= pos[1] <= on["zone_m"][1]}


def _anchors(samples, pair, g, p):
    """The gps samples as the filter places them, with an added fix before and after, or the
    reason why there are none."""
    gps = [i for i, s in enumerate(samples) if s["loc_source"] == "gps"]
    if not gps:
        return "it has no gps sample"
    places, ends = [_place(g, samples[i]) for i in gps], []
    for (pos, _), station in ((places[0], pair[0]), (places[-1], pair[1])):
        path, enter = _into(g, pos, station)
        if path is None:
            return f"no way to {station}"
        ends.append(Added(pos, path[1], path[0], min(enter + 0.5, path[0])))
    last = samples[-1]["t_offset_s"]
    before = ends[0].ticks(g, T0_MS, -max(1.0, ends[0].at / ADDED_MPS), -1)
    after = ends[1].ticks(g, T0_MS, last + 1 + max(1.0, ends[1].at / ADDED_MPS), 1)
    # The times in the middle of each second: enough to place the fixes and to find the groups.
    ticks = [*before, *(_fix(g, samples[i], pos, T0_MS + samples[i]["t_offset_s"] * 1000 + (500 if i else 0))
                         for i, (pos, _) in zip(gps, places)), *after]
    infos = classify({"ticks": ticks}, g, p, set())
    runs = make_runs(infos, g, p, set())
    if len(runs) != 1 or len(runs[0].fixes) != len(ticks):
        return f"its fixes make {len(runs)} runs with {sum(len(r.fixes) for r in runs)} of {len(ticks)} fixes"
    member = {}
    for n, group in enumerate(moving_groups(runs[0], infos, p, set())):
        for k in group.fixes:
            member.setdefault(k, set()).add(n)
    n = len(before) - 1  # the added fix next to the ride
    out = []
    for k in range(n, n + len(gps) + 2):
        i = gps[k - n - 1] if n < k <= n + len(gps) else None
        lo, hi = (-3600.0, -GUARD_S) if k == n else (last + GUARD_S, last + 3600.0)
        if i is not None:
            lo = samples[i]["t_offset_s"]
            hi = lo + TAIL_S if i else 0.0
        out.append(Anchor(i, infos[k].pos, runs[0].P[k], places[k - n - 1][1] if i is not None else (0.0, 0.0), member.get(k, set()), lo, hi))
    out[0].added, out[-1].added = ends
    return out


def _into(g, pos, station):
    """The shortest path (length, stretches) to a track point of the station, and how far along
    it the station's zone begins."""
    st = next((s for s in g.stations if s.id == station), None)
    steps = [s for on in (st.on if st else ()) if (s := g.step(pos, (on["line"], float(on["m"]))))]
    if not steps:
        return None, 0.0
    length, pieces, _ = min(steps, key=lambda s: s[0])
    gone = 0.0
    for line, m1, m2 in pieces:
        for on in st.on:
            lo, hi = on["zone_m"]
            if on["line"] == line and max(min(m1, m2), lo) <= min(max(m1, m2), hi):
                edge = min(max(m1, lo), hi)
                return (length, pieces), gone + abs(edge - m1)
        gone += abs(m2 - m1)
    return (length, pieces), length


# ---- the times ----------------------------------------------------------------------------------
def _times(samples, chain, p) -> dict:
    """Seconds of every sample, and of the two added fixes (keys -1 and len(samples))."""
    g = world().bundle.same_place(p["f6_same_place"])
    part, parts = 0, []  # the stretch between two moving fixes that each step belongs to
    for a in chain[:-1]:
        part += bool(a.groups)
        parts.append(part)
    stops, apart = set(), set()
    while True:
        rows = [_rows(samples, g, p, a, b, parts[k] in stops) for k, (a, b) in enumerate(zip(chain, chain[1:]))]
        spans, stuck = [(chain[0].lo, chain[0].hi)], None
        for k, b in enumerate(chain[1:]):
            span = _reach(rows[k], spans[-1], (b.lo, b.hi))
            if span is None:
                stuck = k
                break
            spans.append(span)
        if stuck is None:
            break
        if stuck not in apart:
            apart.add(stuck)
            _move_apart(chain[stuck], chain[stuck + 1])
            continue
        if parts[stuck] in stops:
            where = [chain[j].lo for j in (stuck, stuck + 1)]
            raise NoTimes(f"no times for the step from {where[0]:.0f} to {where[1]:.0f} s")
        stops.add(parts[stuck])
    t = [sum(spans[-1]) / 2 if spans[-1][1] < chain[-1].hi - 1 else spans[-1][0]]
    for k in range(len(rows) - 1, -1, -1):
        lo, hi = spans[k]
        for x, y, r in rows[k]:
            if x > 0:
                hi = min(hi, (r - y * t[0]) / x)
            elif x < 0:
                lo = max(lo, (r - y * t[0]) / x)
        t.insert(0, (lo + hi) / 2)
    out = {-1: t[0], len(samples): t[-1]}
    for k, (a, b) in enumerate(zip(chain, chain[1:])):
        if b.i is not None:
            out[b.i] = t[k + 1]
        for x, share in _between(samples, g, a, b):
            off = samples[x]["t_offset_s"]
            out[x] = min(max(t[k] + share * (t[k + 1] - t[k]), off), off + TAIL_S) if x else 0.0
    return out


def _move_apart(a, b):
    """Two fixes to the ends of their rounding, away from each other, when they lie on one line."""
    if a.pos[0] != b.pos[0] or a.pos[1] == b.pos[1]:
        return
    up = 1 if b.pos[1] > a.pos[1] else -1
    for x, way, along_p in ((a, -up, -1), (b, up, 1)):
        by = x.room[way > 0]
        x.pos = (x.pos[0], x.pos[1] + way * by)
        x.P += along_p * by * (1 if b.P > a.P else -1)
        x.room = (0.0, 0.0)


def _between(samples, g, a, b):
    """(sample, its share of the way) for the interpolated samples between two fixes."""
    first, last = -1 if a.i is None else a.i, len(samples) if b.i is None else b.i
    for x in range(first + 1, last):
        d, line, m = g.nearest(samples[x]["lat"], samples[x]["lon"])
        there, on = g.step(a.pos, (line, m))[0], g.step((line, m), b.pos)[0]
        yield x, there / (there + on) if there + on else 0.0


def _rows(samples, g, p, a, b, stop):
    """What the filter asks of the times of two fixes next to each other: x * ta + y * tb <= r."""
    metres = abs(b.P - a.P)
    gap, seconds = p["f4_max_fix_gap_s"], metres / p["f4_min_speed_mps"]
    if stop or a.groups & b.groups:
        seconds = gap
    elif _zones(g, a.pos) & _zones(g, b.pos):
        seconds = max(gap, seconds)
    inside = list(_between(samples, g, a, b))
    rows = [(-1.0, 1.0, seconds - GUARD_S), (1.0, -1.0, -GUARD_S * (len(inside) + 1))]
    slack = PLACE_M / metres if metres > PLACE_M else 1.0
    for x, share in inside:
        off, late = samples[x]["t_offset_s"], TAIL_S if x else 0.0
        up, down = min(share + slack, 1.0), max(share - slack, 0.0)
        rows.append((up - 1.0, -up, -float(off)))  # the tick is not before its second
        rows.append((1.0 - down, down, off + late))  # and not after it
    return rows


def _reach(rows, span_a, span_b):
    """The times tb can have when ta is in its span (Fourier and Motzkin: ta is eliminated)."""
    rows = [*rows, (1.0, 0.0, span_a[1]), (-1.0, 0.0, -span_a[0])]
    lo, hi = span_b
    over, under = [r for r in rows if r[0] > 0], [r for r in rows if r[0] < 0]
    left = [(y, r) for x, y, r in rows if x == 0]
    left += [(y / x - v / u, r / x - w / u) for x, y, r in over for u, v, w in under]
    for y, r in left:
        if y > 1e-12:
            hi = min(hi, r / y)
        elif y < -1e-12:
            lo = max(lo, r / y)
        elif r < -1e-9:
            return None
    return (lo, hi) if lo <= hi else None


# ---- the recording, and the ride it gives ---------------------------------------------------------
def _recording(samples, chain, times, g):
    """The ticks, and the index of the ride's first sample among them."""
    ms = lambda s: T0_MS + round(s * 1000)  # noqa: E731
    before = chain[0].added.ticks(g, T0_MS, times[-1], -1)
    after = chain[-1].added.ticks(g, T0_MS, times[len(samples)], 1)
    pos = {a.i: a.pos for a in chain}
    ticks = [_fix(g, s, pos[i], ms(times[i])) if i in pos else _tick(ms(times[i])) for i, s in enumerate(samples)]
    return {"filter_version": 1, "geom_version": world().geom_version, "wall_ms_at_t0": 1798000000000,
            "ticks": before + ticks + after}, len(before)


def _compare(rec, first, samples, pair) -> Twin:
    out = filter_recording(rec, world().bundle, params())
    ticks = range(first, first + len(samples))
    rides = [r for r in out["rides"] if any(s["tick"] in ticks for s in r["samples"])]
    legs = [(x["first_tick"] - first, x["last_tick"] - first, x["outcome"]) for x in out["legs"]]
    if len(rides) != 1:
        return Twin(False, f"{len(rides)} rides, {out.get('error', '')} legs {legs}", recording=rec)
    ride, far = rides[0], {"gps": 0.0, "interpolated": 0.0}
    if [ride["from_station"], ride["to_station"]] != list(pair):
        return Twin(False, f"stations {ride['from_station']} > {ride['to_station']}", recording=rec)
    if [s["tick"] for s in ride["samples"]] != list(ticks):
        return Twin(False, f"{len(ride['samples'])} samples of {len(samples)}, legs {legs}", recording=rec)
    for a, b in zip(ride["samples"], samples):
        for key in ("t_offset_s", "loc_source", "speed_mps", "accuracy_m"):
            if a.get(key) != b.get(key):
                return Twin(False, f"{key} {a.get(key)} for {b.get(key)} at {b['t_offset_s']} s", recording=rec)
        far[b["loc_source"]] = max(far[b["loc_source"]], chord_m(a, b))
    same = max(far.values()) <= SAME_M
    return Twin(same, "" if same else f"a sample {max(far.values()):.1f} m away", far["gps"], far["interpolated"], rec)
