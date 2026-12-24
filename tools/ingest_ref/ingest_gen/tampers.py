"""Changes to an honest ride's rows (recordings.py), for the kind `recheck`: what a changed
client could send, after the list in section 5 of docs/plans/2026-12-23-server-recheck.md. The
numbers are picked on both sides of the limits of rules A to H, so about as many rides pass as
fail. The model decides the answer; a name says only what was changed.

Every tamper gets (rng, g, rows) and returns new rows, or None when the ride has no place for it."""

from __future__ import annotations

from ingest_ref.recheck_track import kept_lines  # noqa: E402  first: puts tools/privacy_ref on sys.path

from privacy_ref.geo import along  # noqa: E402

GPS, INTER, EXTRA = "gps", "interpolated", "extrapolated"
FIELDS = ("none", "true", "nine", "nine")  # the speed field of made samples


def _row(g, t, pos, src, speed):
    lat, lon = g.latlon(pos)
    return {"t": t, "lat": lat, "lon": lon, "pos": pos, "src": src, "speed": speed if src == GPS else None,
            "acc": 8.0 if src == GPS else None, "label": None}


def _field(kind, mps):
    return {"none": None, "true": round(mps, 2), "nine": 9.0}[kind]


def _path(g, rows, i, j):
    """(length, position at a share of it) of the way from row i to row j."""
    length, pieces, _ = g.step(rows[i]["pos"], rows[j]["pos"])
    return length, lambda share: along(pieces, length * share, rows[i]["pos"])


def _later(rows, seconds):
    return [dict(r, t=r["t"] + seconds) for r in rows]


def _zones(g, pos, grow=0.0):
    return [st for st in g.stations for on in st.on if on["line"] == pos[0]
            and on["zone_m"][0] - grow <= pos[1] <= on["zone_m"][1] + grow]


def _place(rng, g, rows):
    """An index to change at: inside a station on the way, near an end, or anywhere."""
    inside = [i for i, r in enumerate(rows) if _zones(g, r["pos"])]
    kind = rng.choice(["station", "station", "open", "end"])
    if kind == "station" and inside:
        return rng.choice(inside)
    if kind == "end":
        return rng.choice([rng.randrange(0, 4), len(rows) - 1 - rng.randrange(0, 4)])
    return rng.randrange(len(rows))


def _seconds(rng):
    """Lengths around the limits: 15 s, 180 s, 480 s, 600 s, and between them."""
    lo, hi = rng.choice([(5, 30), (60, 150), (165, 195), (165, 195), (200, 440), (455, 500), (455, 500),
                         (560, 640), (560, 640), (700, 1500)])
    return rng.randint(lo, hi)


def stay(rng, g, rows):
    """A stand at one place, with or without noise."""
    i, seconds, tick = _place(rng, g, rows), _seconds(rng), rng.choice([5, 5, 5, 1, 14, 16])
    src, field, noise = rng.choice([GPS] * 6 + [INTER, EXTRA]), rng.choice(FIELDS), rng.choice([0, 0, 3, 12])
    line, m = rows[i]["pos"]
    new = []
    for k in range(1, seconds // tick + 1):
        at = min(max(m + rng.uniform(-noise, noise), 0.0), g.by_id[line].length_m)
        new.append(_row(g, rows[i]["t"] + k * tick, (line, at), src, _field(field, 0.0)))
    return rows[:i + 1] + new + _later(rows[i + 1:], len(new) * tick)


def at_a_limit(rng, g, rows):
    """A stand between two fast fixes next to each other, a few seconds under or over a limit: 180 s
    in a station zone (rule D), 480 s on open track (C), or 600 s there with a fast speed field
    (C7). Other stays hardly ever come within seconds of one."""
    limit, field = rng.choice([(180, 0.0), (180, None), (480, 0.0), (480, None), (600, 9.0)])

    def fits(a, b):
        if not all(r["src"] == GPS and (r["speed"] or 0) >= 8 for r in (a, b)):
            return False
        if limit == 180:  # well inside one zone, both of them
            return bool({st.id for st in _zones(g, a["pos"], -8.0)} & {st.id for st in _zones(g, b["pos"], -8.0)})
        return not _zones(g, a["pos"], 500) and not _zones(g, b["pos"], 500)

    places = [i for i in range(len(rows) - 1) if fits(rows[i], rows[i + 1])]
    if not places:
        return None
    i, whole, tick = rng.choice(places), limit + rng.randint(-6, 8), rng.choice([1, 5, 5, 14])
    new = [_row(g, rows[i]["t"] + k, rows[i]["pos"], GPS, field) for k in range(tick, whole, tick)]
    return rows[:i + 1] + new + _later(rows[i + 1:], rows[i]["t"] + whole - rows[i + 1]["t"])


def _next_to(rows, line, m, way):
    """The index of the last row before the ride passes m on this line, or None."""
    for k, (a, b) in enumerate(zip(rows, rows[1:])):
        if a["pos"][0] == b["pos"][0] == line and (m - a["pos"][1]) * way >= 0 and (b["pos"][1] - m) * way > 0:
            return k
    return None


def _edges(g, rows):
    """[(index of the row before it, line, metres, way of the train)] of the zone edges it passes."""
    out = []
    for line in {r["pos"][0] for r in rows}:
        for m in {float(m) for st in g.stations for on in st.on if on["line"] == line for m in on["zone_m"]}:
            out += [(k, line, m, way) for way in (1, -1) if (k := _next_to(rows, line, m, way)) is not None]
    return sorted(out)


def edge_stand(rng, g, rows):
    """Ticket 0050: a stand within 5 m of a zone's edge, on the way, or as the first or last samples
    of the ride, which then ends there."""
    edges = _edges(g, rows)
    where = rng.choice(["way", "way", "start", "end"])
    if where != "way":  # an edge the ride has not reached yet: a little past the first or last sample
        k = 0 if where == "start" else len(rows) - 1
        line, m = rows[k]["pos"]
        ends = [float(e) for st in g.stations for on in st.on if on["line"] == line for e in on["zone_m"] if abs(e - m) < 400]
        edges = [(k, line, e, 1) for e in ends]
    if not edges:
        return None
    k, line, edge, _ = rng.choice(edges)
    tick, seconds = rng.choice([5, 5, 5, 3, 2, 14]), rng.choice([rng.randint(5, 60), _seconds(rng), _seconds(rng)])
    field, by = rng.choice([0.0, 0.0, None]), rng.choice([0, 0, 1, 3.4])
    base = edge + rng.uniform(-5, 5)
    at = [min(max(base + by * (x % 2), 0.0), g.by_id[line].length_m) for x in range(max(1, seconds // tick) + 1)]
    speeds = [field] * len(at)
    if rng.random() < 0.5:  # fast samples on both sides of it, as at a signal
        speeds[0] = speeds[-1] = 12.0
    if where == "start":
        new = [_row(g, rows[0]["t"] + tick * x, (line, m), GPS, v) for x, (m, v) in enumerate(zip(at, speeds))]
        return new + _later(rows, tick * len(new))
    new = [_row(g, rows[k]["t"] + tick * (x + 1), (line, m), GPS, v) for x, (m, v) in enumerate(zip(at, speeds))]
    return rows[:k + 1] + new + _later(rows[k + 1:], tick * len(new))


def switch_stand(rng, g, rows):
    """Ticket 0050, rule J: a stand up to 15 m from a junction, where a place keeps both lines. On this
    track the two are at most 30 m apart, so a sample every 2 or 3 s shows the rule and one every 5 s
    does not. One of the two junctions lies in a tunnel, so the samples beside it get a fix."""
    places = []
    for line, m in {(j[k], j[k + 1]) for j in g.junctions for k in (0, 2)}:
        for x in (-10, -3, 3, 6, 10, 14):
            if 0 <= m + x <= g.by_id[line].length_m and len(kept_lines(g, *g.latlon((line, m + x)), 4.0)) > 1:
                places += [(k, (line, m + x)) for way in (1, -1) if (k := _next_to(rows, line, m + x, way)) is not None]
    if not places:
        return None
    k, pos = rng.choice(sorted(places))
    tick, seconds, field = rng.choice([2, 3, 3, 3, 5]), _seconds(rng), rng.choice([0.0, 0.0, 9.0, None])
    t = rows[k]["t"] + rng.choice([2, 5])
    speeds = [12.0, *[field] * (seconds // tick - 1), 12.0]
    new = [_row(g, t + tick * x, pos, GPS, v) for x, v in enumerate(speeds)]
    beside = [dict(r, src=GPS, speed=20.0, acc=8.0) if r["src"] == INTER and k - 4 <= i <= k + 5 else r for i, r in enumerate(rows)]
    return beside[:k + 1] + new + _later(beside[k + 1:], new[-1]["t"] - rows[k]["t"])


def rest_at_an_end(rng, g, rows):
    """Ticket 0050, rule S1: the ride ends or begins with a gps sample at rest, mostly up to 15 s from
    the train, and often with 15 s of interpolated samples beside it."""
    at_start = rng.random() < 0.5
    k = 0 if at_start else len(rows) - 1
    if rows[k]["src"] != GPS:
        return None
    pos, away = rows[k]["pos"], rng.choice([5, 10, 14, 15, 15, 15, 16])
    speed = rng.choice([0.0, 0.0, 0.0, 7.9, 8.0, None])
    times = [(away, GPS), *[(away + 5 * x, INTER) for x in range(1, rng.choice([0, 3, 3, 4]) + 1)]]
    new = [_row(g, rows[k]["t"] + s, pos, src, speed) for s, src in times]
    if not at_start:
        return rows + new
    last = times[-1][0]
    return [_row(g, rows[0]["t"] + last - s, pos, src, speed) for s, src in reversed(times)] + _later(rows, last)


def edge_stops(rng, g, rows):
    """Ticket 0050: two track stops with no station between them but the edge that one touches."""
    edges = [e for e in _edges(g, rows) if e[0] + 30 < len(rows)]
    if not edges:
        return None
    k, line, edge, _ = rng.choice(edges)
    outside = rng.uniform(-2.5, 6)
    zone_below = any(on["line"] == line and on["zone_m"][1] == edge for st in g.stations for on in st.on)
    first = (line, min(max(edge + outside * (1 if zone_below else -1), 0.0), g.by_id[line].length_m))

    def stop(t, pos, seconds):
        return [_row(g, t + 5 * x, pos, GPS, 12.0 if x in (0, seconds // 5) else 0.0) for x in range(seconds // 5 + 1)]
    seconds = [rng.randint(200, 300), rng.randint(200, 300)]
    out = rows[:k + 1] + stop(rows[k]["t"] + 5, first, seconds[0])
    later = [i for i in range(k + 3, len(rows)) if rows[i]["src"] == GPS and not _zones(g, rows[i]["pos"], 20)]
    if not later:
        return None
    second = rng.choice(later[:40])
    rest = rows[k + 1:] if rng.random() < 0.5 else [r for r in rows[k + 1:] if not _zones(g, r["pos"], 5)]
    rest = _later(rest, seconds[0] + 5)
    i = next(i for i, r in enumerate(rest) if r["pos"] == rows[second]["pos"])
    new = stop(rest[i]["t"] + 5, rest[i]["pos"], seconds[1])
    return out + rest[:i + 1] + new + _later(rest[i + 1:], seconds[1] + 5)


def slow_way(rng, g, rows):
    """A stretch of the ride made slowly: a walk, a bike, a crawl."""
    mps, seconds = rng.choice([1.0, 3.0, 5.0, 6.9, 7.5, 7.9, 8.2]), _seconds(rng)
    i = min(_place(rng, g, rows), len(rows) - 2)
    j = i + 1
    while j < len(rows) - 1 and _path(g, rows, i, j)[0] < mps * seconds:
        j += 1
    length, at = _path(g, rows, i, j)
    tick = rng.choice([5, 5, 5, 10])
    n = int(length / (mps * tick))
    if n < 1:
        return None
    src, field = rng.choice([GPS] * 6 + [INTER, EXTRA]), rng.choice(FIELDS)
    new = [_row(g, rows[i]["t"] + k * tick, at(k / (n + 1)), src, _field(field, mps)) for k in range(1, n + 1)]
    return rows[:i + 1] + new + _later(rows[j:], rows[i]["t"] + (n + 1) * tick - rows[j]["t"])


def gap(rng, g, rows):
    """Samples lost, and a while in which they were: a taxi without a fix."""
    i = min(_place(rng, g, rows), len(rows) - 2)
    j = min(len(rows) - 1, i + 1 + rng.choice([0, 1, 3, 10, 30]))
    more = rng.choice([0, 1, 8, 12, 30, 120, 600, 1000])
    return rows[:i + 1] + _later(rows[j:], more)


def slow_outer(rng, g, rows):
    """The ride begins or ends with interpolated samples only, evenly placed, often too slow for
    a train; in one of four no gps sample is left at all."""
    n = len(rows)
    k = n - 1 if rng.random() < 0.25 else rng.randint(1, min(30, n - 1))
    at_start = rng.random() < 0.5
    i, j = (0, k) if at_start else (n - 1 - k, n - 1)
    length, at = _path(g, rows, i, j)
    seconds = int(length / rng.choice([3.0, 6.0, 7.5, 7.9, 8.2, 12.0, 25.0]))
    if seconds < 10:
        return None
    m = seconds // 5
    t0 = rows[i]["t"]
    new = [_row(g, t0 + 5 * x, at(5 * x / seconds), INTER, None) for x in range(1, m + 1) if 5 * x < seconds]
    first, last = dict(rows[i]), dict(rows[j], t=t0 + seconds)
    if at_start or k == n - 1:
        first.update(src=INTER, speed=None, acc=None)
    if not at_start or k == n - 1:
        last.update(src=INTER, speed=None, acc=None)
    return rows[:i] + [first, *new, last] + _later(rows[j + 1:], t0 + seconds - rows[j]["t"])


def no_speeds(rng, g, rows):
    n = len(rows)
    i, length = rng.randrange(n), rng.choice([1, 2, 3, 8, 30, n])
    if rng.random() < 0.5:  # beside an end, where a chain lies
        i = rng.choice([0, max(0, n - length)])
    if length == n:
        i = 0
    return [dict(r, speed=None) if i <= k < i + length else r for k, r in enumerate(rows)]


def slow_fields(rng, g, rows):
    gps = [k for k, r in enumerate(rows) if r["src"] == GPS]
    if not gps:
        return None
    first, some = rng.randrange(len(gps)), rng.choice([1, 1, 2, 5, 30])
    if rng.random() < 0.4:
        first = rng.choice([0, max(0, len(gps) - some)])
    these, value = set(gps[first:first + some]), rng.choice([0.0, 3.0, 7.99, 8.0])
    return [dict(r, speed=value) if k in these else r for k, r in enumerate(rows)]


def no_fix(rng, g, rows):
    """A stretch marked as interpolated or extrapolated, positions as they were."""
    i, length = rng.randrange(len(rows)), rng.choice([1, 2, 5, 20, 60])
    src = rng.choice([INTER, INTER, EXTRA])
    return [dict(r, src=src) if i <= k < i + length else r for k, r in enumerate(rows)]


def moved(rng, g, rows):
    """Interpolated samples moved along the line, near rule F's slack."""
    these = [k for k, r in enumerate(rows) if r["src"] == INTER]
    if not these:
        return None
    first, by = rng.randrange(len(these)), rng.choice([-1, 1]) * rng.choice([2, 10, 25, 40, 60, 300])
    these = set(these[first:first + rng.choice([1, 3, 20])])
    out = []
    for k, r in enumerate(rows):
        if k in these:
            line, m = r["pos"]
            r = _row(g, r["t"], (line, min(max(m + by, 0.0), g.by_id[line].length_m)), INTER, None)
        out.append(r)
    return out


def cut_end(rng, g, rows):
    """An end cut off or, near a station on the way, cut just inside or outside the 300 m."""
    n, end = len(rows), rng.random() < 0.5
    if rng.random() < 0.3:
        k = rng.randint(1, max(1, n // 3))
    else:
        near = [k for k in range(20, n - 20) if not _zones(g, rows[k]["pos"]) and _zones(g, rows[k]["pos"], 330)]
        if not near:
            return None
        k = rng.choice(near)
        k = n - 1 - k if end else k
    out = rows[:n - k] if end else rows[k:]
    return out if len(out) > 5 else None


def turn_back(rng, g, rows):
    """There and back again: the ride from some place on in the other direction."""
    i, wait = rng.randrange(len(rows) // 2, len(rows)), rng.choice([5, 60, 170, 200, 600])
    j, t = rng.randrange(0, i), rows[i]["t"]
    back = [dict(r, t=t + wait + (t - r["t"])) for r in reversed(rows[j:i])]
    return rows[:i + 1] + back


def false_run(rng, g, rows):
    """The outermost samples marked as an F7 run, often at a place where none can be."""
    n = rng.choice([1, 3, 10, 40, 120])
    if len(rows) < n + 5:
        return None
    if rng.random() < 0.5:
        return [dict(r, src=EXTRA) if k < n else r for k, r in enumerate(rows)]
    return [dict(r, src=EXTRA) if k >= len(rows) - n else r for k, r in enumerate(rows)]


def run_on(rng, g, rows):
    """The ride cut somewhere and sent on as a run to an underground station near there."""
    ug = [(on["line"], float(on["m"])) for st in g.stations if st.underground for on in st.on]
    places = [(k, u) for k in range(len(rows) // 3, len(rows), 5) for u in ug
              if rows[k]["src"] == GPS and 200 < g.step(rows[k]["pos"], u)[0] < 24000]
    if not places:
        return None
    k, u = rng.choice(places)
    length, pieces, _ = g.step(rows[k]["pos"], u)
    mps, part = rng.choice([6.0, 12.0, 20.0, 35.0]), rng.choice([1.0, 1.0, 0.7])
    n = int(length * part / (mps * 5))
    return rows[:k + 1] + [_row(g, rows[k]["t"] + 5 * i, along(pieces, min(length, i * 5 * mps), rows[k]["pos"]), EXTRA, None)
                           for i in range(1, n + 1)]


def in_the_run(rng, g, rows):
    """For a ride with a run: it stands, goes back and forth, starts earlier, or its F is slow."""
    run = [k for k, r in enumerate(rows) if r["src"] == EXTRA]
    if not run:
        return None
    at_start = run[0] == 0
    f = next((k for k in (range(len(rows)) if at_start else reversed(range(len(rows)))) if rows[k]["src"] != EXTRA), 0)
    way = rng.choice(["stand", "back", "longer", "slow F", "beside", "slow chain"])
    beyond = [k for k in run if (k < f) == at_start]
    if not beyond:  # a sample marked by another tamper, not a run at this end
        return None
    k = rng.choice(beyond)
    if way == "stand":
        s, tick = rng.choice([5, 10, 60, 120, 400]), 5
        new = [dict(rows[k], t=rows[k]["t"] + tick * i) for i in range(1, s // tick + 1)]
        return rows[:k + 1] + new + _later(rows[k + 1:], s)
    if way == "back":
        line, m = rows[k]["pos"]
        other = min(max(m + rng.choice([-100, -20, -5, 5, 20, 100]), 0.0), g.by_id[line].length_m)
        return rows[:k] + [_row(g, rows[k]["t"], (line, other), EXTRA, None)] + rows[k + 1:]
    if way == "longer":
        n = rng.choice([1, 5, 20, 60])
        return [dict(r, src=EXTRA) if (f <= i < f + n if at_start else f - n < i <= f) else r for i, r in enumerate(rows)]
    if way == "slow F":
        return [dict(r, speed=rng.choice([None, 3.0, 7.99, 8.0])) if i == f else r for i, r in enumerate(rows)]
    if way == "beside":
        return [dict(r, src=INTER) if i == f else r for i, r in enumerate(rows)]
    s, tick = rng.choice([30, 120, 300, 900]), rng.choice([5, 5, 14, 16])  # standing before F
    new = [dict(rows[f], t=rows[f]["t"] + tick * i, speed=rng.choice([None, None, 9.0])) for i in range(1, s // tick + 1)]
    return rows[:f + 1] + new + _later(rows[f + 1:], len(new) * tick)


TAMPERS = {f.__name__: f for f in (stay, at_a_limit, edge_stand, edge_stops, rest_at_an_end, switch_stand, slow_way, gap, slow_outer, no_speeds, slow_fields, no_fix, moved, cut_end, turn_back,
                                   false_run, run_on, in_the_run)}
WEIGHTS = {"stay": 3, "at_a_limit": 3, "edge_stand": 3, "edge_stops": 2, "rest_at_an_end": 2, "switch_stand": 2, "slow_way": 3, "run_on": 2, "in_the_run": 3}


def tamper(rng, g, rows, max_samples=3600, max_s=18000):
    """(names, rows): zero to two tampers. One that the ride has no place for is drawn again."""
    names = []
    for _ in range(rng.choice([0, 1, 1, 1, 1, 2, 2])):
        for _ in range(20):
            name = rng.choices(list(TAMPERS), [WEIGHTS.get(n, 1) for n in TAMPERS])[0]
            new = TAMPERS[name](rng, g, rows)
            if new and len(new) <= max_samples and new[-1]["t"] - new[0]["t"] <= max_s:
                names, rows = [*names, name], new
                break
    return names, rows
