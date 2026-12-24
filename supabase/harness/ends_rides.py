"""Rides for the mode `ends` of run_privacy_fixtures.py (ends_checks.py): rules A, B, E and H of
the server re-check, near every limit from both sides.

- built: a path on the track between two stations. Each end is made on its own, from the outer
  sample inward: a run or none, then the gps samples of the chain. About two of a ride's parts
  are picked to lie at a limit or past it (`Maker.edgy`), the others are plain; `Maker.around`
  gives a value a little under, at or a little over a limit.
- stored: the expected rides of the privacy fixtures, as they are and with one or two changes.
- filtered: a recording of a train into an underground station, through the privacy filter.

A ride is a list of rows [t, (line, m), speed or None, source], or upload samples."""

from __future__ import annotations

import json
import math
import random

from rpcdb import REPO  # first: puts tools/ingest_ref on sys.path

import ingest_ref.paths  # noqa: E402,F401  (puts tools/privacy_ref on sys.path)
from privacy_ref.geo import along, pieces_tunnel_length  # noqa: E402
from privacy_ref.model import filter_recording  # noqa: E402
from privacy_ref.paths import load_params  # noqa: E402

GPS, INTER, EXTRA = "gps", "interpolated", "extrapolated"
CASES = REPO / "schema" / "fixtures" / "privacy" / "cases"
VMIN, SLACK_M, REACH_M, INSIDE_M = 8.0, 6.0, 306.0, 3.0  # the limits that the numbers lie around
KEYS = ("tick", "t_offset_s", "lat", "lon", "loc_source", "line", "m", "accuracy_m", "speed_mps")


def hold_s(d):
    return 0.0 if d >= 3600 else (math.sqrt(max(d, 0.0) / 60) - math.sqrt(60)) ** 2


class Way:
    """The shortest path between the track points of two stations, by the distance from either."""

    def __init__(self, g, start, end):
        self.g, self.start, self.end = g, start, end
        a, b = ((s[1]["line"], float(s[1]["m"])) for s in (start, end))
        self.length, self.pieces, _ = g.step(a, b)
        back = [(line, m2, m1) for line, m1, m2 in reversed(self.pieces)]
        self.sides = {False: (self.pieces, a), True: (back, b)}

    def at(self, end: bool, d):
        """The position d metres from the station at this end; behind it for d < 0."""
        pieces, point = self.sides[end]
        if d >= 0:
            return along(pieces, d, point)
        line, m1, m2 = pieces[0]
        return line, min(max(m1 + (d if m2 > m1 else -d), 0.0), self.g.by_id[line].length_m)

    def zone_edge(self, end: bool):
        """Metres from the station's track point to where the path leaves its zone."""
        station, on = self.end if end else self.start
        (line, m1, m2), (lo, hi) = self.sides[end][0][0], on["zone_m"]
        return hi - m1 if m2 > m1 else m1 - lo

    def other_zones(self, end: bool, inside_m):
        """How far from the station the zones of the other stations on the path begin and end,
        inside_m within them."""
        out, before, own = [], 0.0, (self.end if end else self.start)[0].id
        for line, m1, m2 in self.sides[end][0]:
            for lo, hi in (on["zone_m"] for s in self.g.stations if s.id != own for on in s.on if on["line"] == line):
                out += [before + abs(m - m1) for m in (lo + inside_m, hi - inside_m) if min(m1, m2) <= m <= max(m1, m2)]
            before += abs(m2 - m1)
        return out

    def open_from(self, end: bool, open_m):
        """How far from the station the open track sums up to open_m, None when it never does."""
        pieces, lo, hi = self.sides[end][0], 0.0, min(self.length, 21000.0)
        def opened(d):
            left, total = d, 0.0
            for line, m1, m2 in pieces:
                part = min(left, abs(m2 - m1))
                to = m1 + (part if m2 > m1 else -part)
                total += part - pieces_tunnel_length(self.g, [(line, m1, to)])
                left -= part
            return total
        if opened(hi) < open_m:
            return None
        for _ in range(40):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if opened(mid) < open_m else (lo, mid)
        return hi


class Maker:
    def __init__(self, g, rnd: random.Random):
        self.g, self.rnd = g, rnd
        self.ends = [(s, on) for s in g.stations for on in s.on]
        self.under = [e for e in self.ends if e[0].underground]

    def around(self, value, spread):
        """At the limit or up to `spread` to either side, more often close to it."""
        return value + self.rnd.choice((0, 0.1, 0.3, 1, 1)) * self.rnd.uniform(-spread, spread)

    def edgy(self):
        """This part of the ride lies at a limit, or breaks a rule."""
        return self.rnd.random() < 0.4

    def way(self, runs):
        """A path whose far end (and near end, for a run at both) is mostly an underground station."""
        rnd = self.rnd
        while True:
            a, b = rnd.choice(self.ends), rnd.choice(self.ends)
            if runs[1] and rnd.random() < 0.93:
                b = rnd.choice(self.under)
            if runs[0] and rnd.random() < 0.93:
                a = rnd.choice(self.under)
            if a[0].id == b[0].id or self.g.step((a[1]["line"], float(a[1]["m"])), (b[1]["line"], float(b[1]["m"]))) is None:
                continue
            way = Way(self.g, a, b)
            if (2500 if any(runs) else 300) < way.length < 70000 and way.pieces:
                return way

    # ---- one end, from the outer sample inward: [metres from the station, speed, source, seconds inward]
    def outer(self, way, end):
        """Metres from the track point to the outer sample: before the zone, at its limit, inside."""
        edge = way.zone_edge(end)
        if not self.edgy():
            return edge + self.rnd.uniform(5, 290)
        return edge + self.rnd.choice((self.rnd.uniform(0, 290), self.rnd.uniform(0, 290), self.around(REACH_M, 6),
                                       self.around(-INSIDE_M, 3), self.around(0, 5)))

    def place_of_f(self, way, end):
        rnd, open_limit = self.rnd, way.open_from(end, 3000 + SLACK_M)
        if not self.edgy():
            return rnd.uniform(way.zone_edge(end) + 320, min(open_limit or 19900, 19900) - 20)
        zones = way.other_zones(end, SLACK_M / 2)
        if zones and rnd.random() < 0.25:  # rule A3
            return self.around(rnd.choice(zones[:4]), 4)
        return rnd.choice((rnd.uniform(420, 6000), rnd.uniform(400, 1500), rnd.uniform(5000, 19900), self.around(20000 + SLACK_M, 8),
                           self.around(3600 + SLACK_M, 60), rnd.uniform(390, 520),
                           *([self.around(open_limit, 8)] * 2 if open_limit else [])))

    def run(self, way, end):
        rnd, out, f = self.rnd, self.outer(way, end), self.place_of_f(way, end)
        if f <= out + 5 or f > way.length:
            return None
        dt = rnd.choice((1, 2, 5, 5, 5, 7, 12))
        kind = "train" if not self.edgy() else rnd.choice(("even", "limit", "limit", "stand", "stand", "back", "back", "to and fro", "span"))
        go, hold = f - out, hold_s(f - SLACK_M)
        rows = []  # (seconds after F, metres from the station)
        if kind == "train":  # F7 step 6: at v, then braking
            v = rnd.uniform(8, 60)
            total, t = f / v + v, dt
            while t < total:
                left = total - t
                d = min(f, f - v * t if left > 2 * v else left * left / 4)
                if d < out:
                    break
                rows.append((t, d))
                t += max(1, dt + rnd.choice((0, 0, 0, 1, -1)))
        elif kind in ("even", "limit", "span"):
            seconds = {"even": go / rnd.uniform(7, 60), "span": 1201 + rnd.randint(-2, 2),
                       "limit": (go + SLACK_M) / VMIN + 1 + hold + rnd.randint(-2, 2)}[kind]
            n = max(1, round(seconds / dt))
            rows = [(round(seconds * k / n), f - go * k / n) for k in range(1, n + 1)]
        elif kind == "stand":  # fast, a stand about as long as rule A5 allows, fast again
            v, at = rnd.uniform(25, 50), f - go * rnd.choice((0, 0, rnd.random(), 1))
            t, d = 0, f
            stand = max(1, round(hold + 1 + SLACK_M / VMIN) + rnd.randint(-2, 3))
            while d > at:
                t, d = t + dt, max(at, d - v * dt)
                rows.append((t, d))
            rows += [(t + k, at) for k in range(dt, stand, dt)] + [(t + stand, at)]
            t += stand
            while d > out:
                t, d = t + dt, max(out, d - v * dt)
                rows.append((t, d))
        else:
            v, t, d, turn = rnd.uniform(9, 50), 0, f, rnd.random()
            step = self.around(SLACK_M, 3)
            while d > out:
                t, d = t + dt, max(out, d - v * dt)
                rows.append((t, d))
                if rnd.random() < 0.15 if kind == "to and fro" else turn is not None and f - d > turn * go:
                    t, d, turn = t + rnd.choice((1, 1, dt)), d + step, None
                    rows.append((t, d))
        clean = [(0, f)]
        for t, d in rows:
            if t > clean[-1][0]:
                clean.append((t, d))
        if len(clean) < 2:
            return None
        return f, [[d, None, EXTRA, t - t0] for (t0, _), (t, d) in reversed(list(zip(clean, clean[1:])))]

    def chain(self, d):
        """gps samples from d inward, d growing."""
        rnd, rows = self.rnd, []
        def add(n, seconds, metres, speed):
            nonlocal d
            for _ in range(n):
                dt = seconds() if callable(seconds) else seconds
                rows.append([d, speed() if callable(speed) else speed, GPS, dt])
                d += metres(dt) if callable(metres) else metres
        if not self.edgy():
            v, dt = rnd.uniform(9, 45), rnd.choice((2, 5, 5))
            add(rnd.randint(4, 8), dt, v * dt, rnd.choice((v, v, None)))
            add(4, 5, 100.0, 20.0)
            return rows
        fast = lambda: rnd.choice((VMIN, rnd.uniform(8, 12), rnd.uniform(8, 45)))
        for kind in rnd.choices(("train", "short group", "no speeds", "row at the limit", "zero steps", "one speed", "gap"),
                                (5, 4, 3, 4, 2, 1, 1), k=rnd.randint(1, 3)):
            dt = rnd.choice((1, 2, 5, 5, 8))
            if kind == "train":
                v = rnd.uniform(8, 45)
                add(rnd.randint(1, 5), dt, v * dt, v)
            elif kind == "short group":  # about f4_min_advance_m less the slack, with turns
                n, turns = rnd.randint(3, 8), rnd.choice((1, 1, 1, 2, 3))
                part, way = max(0.0, self.around(60 - SLACK_M * turns, 4)) / (n - 1), 1
                for k in range(n):
                    way = -way if turns > 1 and 0 < k < turns else way
                    add(1, dt, way * part, fast)
            elif kind == "no speeds":
                v = rnd.uniform(6, 30)
                add(rnd.randint(1, 8), dt, v * dt, None)
            elif kind == "row at the limit":  # a row without speeds, about slow for certain
                n, turn = rnd.randint(1, 10), rnd.choice((1, 1, 1, -1))
                total = VMIN * (n * dt - 1) - SLACK_M * (2 if turn < 0 and n > 1 else 1)
                part, before = max(0.0, self.around(total, 3)) / n, rnd.randint(0, 2)
                add(before, dt, 40.0 * dt, None)
                add(n // 2, dt, turn * part, None)
                add(n - n // 2, dt, part, None)
            elif kind == "zero steps":
                add(rnd.randint(1, 3), 1, lambda _: rnd.choice((0.0, 0.0, 9.0, -4.0)), rnd.choice((None, None, 9.0)))
            elif kind == "one speed":
                add(1, dt, 20.0 * dt, rnd.choice((7.99, 7.9, 0.0, VMIN, VMIN)))
            else:
                add(1, rnd.choice((14, 15, 15, 16)), 300.0, rnd.choice((None, 25.0)))
        if rnd.random() < 0.75:
            add(4, 5, 100.0, 20.0)
        return rows

    def at_rest(self, way, end):
        """A stand at the edge of the ride's own station, alone or as a track stop: rule H.2."""
        rnd = self.rnd
        d, dt = way.zone_edge(end) + rnd.choice((0, 1, -1, 2.9, 3.1, -2.9, 5, 40)), rnd.choice((1, 2, 3, 5, 5, 5, 15, 16))
        seconds, stop = rnd.choice((dt, dt, 10, 60, 180, 185, 470, 475, 480, 481)), rnd.random() < 0.5
        step, speed = rnd.choice((0, 0, 0.5, 3.4, 8 * (dt - 1) - SLACK_M - 0.1, 8 * (dt - 1) - SLACK_M + 0.1)), rnd.choice((0.0, 0.0, None))
        n = max(1, round(seconds / dt))
        rows = [[d + (max(0.0, step) if k % 2 else 0), speed, GPS, dt] for k in range(n + 1)]
        if stop:
            rows[0][1] = rows[-1][1] = 20.0
        return rows + self.chain(d + 100)

    def end(self, way, end, run):
        """The rows of one end, or None when the numbers do not fit the way."""
        if not run:
            if self.rnd.random() < 0.3:
                return self.at_rest(way, end)
            d = self.outer(way, end)
            lead = [[d, None, INTER, self.rnd.randint(1, 16)]] if self.rnd.random() < 0.4 else []
            return lead + self.chain(d + 10 * len(lead))
        made = self.run(way, end)
        return made and made[1] + self.chain(made[0])

    def built(self):
        """Rows of one ride."""
        rnd = self.rnd
        runs = rnd.choice(((False, True), (False, True), (True, False), (True, False), (True, True), (False, False)))
        while True:
            way = self.way(runs)
            a, b = (self.end(way, end, runs[end]) for end in (False, True))
            if not a or not b or sum(len(x) for x in (a, b)) > 400:
                continue
            if rnd.random() < 0.08:  # almost nothing but the two ends
                keep = [k for k, r in enumerate(b) if r[2] == GPS][:rnd.randint(1, 3)]
                b = b[:(keep or [0])[-1] + 1]
                a = [[a[0][0], None, INTER, 0]] if not runs[0] else a
                b[-1][3] = rnd.choice((13, 14, 15, 15, 16, 60))
            gap = way.length - b[-1][0] - a[-1][0]
            if gap >= 0 or rnd.random() < 0.02:
                break
        middle = max(1, round(gap / rnd.uniform(15, 40)))
        if b[-1][3] and len(a) == 1:
            middle = b[-1][3]
        rows, t = [], 0
        for d, speed, source, seconds in a:
            rows.append([t, way.at(False, d), speed, source])
            t += seconds
        t = rows[-1][0] + middle
        inward = [r[3] for r in b]
        for k, (d, speed, source, _) in enumerate(reversed(b)):
            rows.append([t, way.at(True, d), speed, source])
            t += inward[len(b) - 2 - k] if k < len(b) - 1 else 0
        self.station_before(way, rows)
        self.sources(rows)
        return rows

    def small(self):
        """Rows for rule B alone: a run of two samples and a few gps samples with and without a
        speed, to and fro on a line or from line to line at a junction, mostly about slow for
        certain, or a group of about f4_min_advance_m."""
        rnd, n = self.rnd, self.rnd.randint(2, 12)
        a, am, b, bm = rnd.choice(self.g.junctions)
        spots = [(a, am, 1 if am + 900 < self.g.by_id[a].length_m else -1), (b, bm, 1 if bm + 900 < self.g.by_id[b].length_m else -1)]
        across, turns, silent, dt = rnd.random() < 0.3, rnd.random() < 0.3, rnd.choice((0.2, 0.5, 0.8)), rnd.choice((1, 1, 2, 3))
        step = rnd.choice((self.around(60 / n, 6), self.around(VMIN * dt, 6), self.around(VMIN * dt - SLACK_M, 4), 0.0, 60.0))
        rows, d, t, way = [[0, 0.0, None, EXTRA], [5, 0.0, None, EXTRA]], 0.0, 10, 1
        for k in range(n):
            speed = None if rnd.random() < silent else rnd.choice((VMIN, 9.0, 20.0, 20.0, 20.0, 7.9 if k > 2 else 8.0))
            rows.append([t, d, speed, GPS])
            way = -way if turns and rnd.random() < 0.3 else way
            d = abs(d + way * max(0.0, step + rnd.choice((0, 0, rnd.uniform(-2, 2)))))
            t += dt if rnd.random() < 0.95 else rnd.choice((14, 15, 16))
        for k, r in enumerate(rows):
            line, m, up = spots[k % 2 if across else 0]
            r[1] = line, m + up * (r[1] / 2 if across else r[1])
        rows.append([t, rows[-1][1], None, INTER])
        if rnd.random() < 0.5:
            rows = [[t - r[0], *r[1:]] for r in reversed(rows)]
        return rows

    def ties(self):
        """[rows]: a ride from exactly halfway between the zones of two stations to every other
        station of the line, and back: both stations pass with the same distance."""
        out, zones = [], {}
        for station, on in self.ends:
            zones.setdefault(on["line"], []).append(tuple(on["zone_m"]))
        exact = lambda m: m / 1000 * 1000 == m  # the server's kilometres give the same metres
        for line, there in zones.items():
            for hi, lo in ((a[1], b[0]) for a in there for b in there if 0 < b[0] - a[1] < 2 * REACH_M):
                for end in (z[0] - 100 if z[0] > lo else z[1] + 100 for z in there if exact(hi) and exact(lo)):
                    rows = [[0, (line, (hi + lo) / 2), 20.0, GPS], [3000, (line, min(max(end, 0.0), self.g.by_id[line].length_m)), 20.0, GPS]]
                    out += [rows, [[3000 - t, *r] for t, *r in reversed(rows)]]
        return out

    def station_before(self, way, rows):
        """Rule E: a sample at the edge of the station before Modiin Center, or inside it."""
        for end, (station, on) in ((False, way.start), (True, way.end)):
            if station.id != "modiin-center" or self.rnd.random() < 0.2:
                continue
            m = self.rnd.choice((self.around(2515 - 3, 2), self.around(1443 + 3, 2), self.rnd.uniform(1450, 2500)))
            d = on["m"] - m
            nearer = [k for k, r in enumerate(rows) if r[1][0] == "modiin" and r[1][1] > m]
            k = (min(nearer) if end else max(nearer) + 1) if nearer else None
            if k and k < len(rows) and EXTRA not in (rows[k][3], rows[k - 1][3]) and rows[k][0] - rows[k - 1][0] > 2:
                rows.insert(k, [(rows[k][0] + rows[k - 1][0]) // 2, way.at(end, d), 25.0, self.rnd.choice((GPS, GPS, GPS, INTER))])

    def sources(self, rows):
        """Rule A0: some rides get samples of a source that cannot be there."""
        rnd = self.rnd
        if rnd.random() < 0.05:
            for _ in range(rnd.randint(1, 2)):
                rows[rnd.randrange(len(rows))][3] = rnd.choice((GPS, INTER, EXTRA))
        elif rnd.random() < 0.01:
            for r in rows:
                r[3] = EXTRA
        elif rnd.random() < 0.03:  # a run beside a sample that is not gps
            for r, other in [*zip(rows, rows[1:]), *zip(rows[1:], rows)]:
                if r[3] == GPS and other[3] == EXTRA:
                    r[2:] = [None, INTER]

    def kept(self, rows):
        """The positions of every sample for the comparison without a projection. In one ride of
        three a stretch of samples keeps a second position: a little farther along, or on the line
        that the next junction joins, as far from it."""
        out, rnd = [[r[1]] for r in rows], self.rnd
        for _ in range(rnd.choice((0, 0, 0, 0, 1, 2))):
            first = rnd.randrange(len(rows))
            shift, near = rnd.choice((self.around(SLACK_M, 6), rnd.uniform(-40, 40))), rnd.random() < 0.5
            for k in range(first, min(len(rows), first + rnd.randint(1, 12))):
                line, m = rows[k][1]
                other = (line, m + shift)
                joins = [(abs(m - am), b, bm) for a, am, b, bm in self.g.junctions if a == line]
                joins += [(abs(m - bm), a, am) for a, am, b, bm in self.g.junctions if b == line]
                if near and joins:
                    d, line, at = min(joins)
                    other = (line, at + d if at + d <= self.g.by_id[line].length_m else at - d)
                other = other[0], min(max(other[1], 0.0), self.g.by_id[other[0]].length_m)
                out[k].insert(rnd.randint(0, 1), other)
        return out

    def samples(self, rows):
        """The rows as upload samples: 5 decimals, in one ride of three up to 6 m beside the track."""
        out, side = [], self.rnd.uniform(0, 6) if self.rnd.random() < 0.33 else 0.0
        for t, position, speed, source in rows:
            lat, lon = self.g.latlon(position)
            r, angle = self.rnd.uniform(0, side), self.rnd.uniform(0, 2 * math.pi)
            out.append(sample(t, lat + r * math.sin(angle) / 110900, lon + r * math.cos(angle) / 94500, speed, source))
        return out

    # ---- stored rides with changes --------------------------------------------------------
    def changed(self, samples):
        """One or two changes to a ride's samples, most of them at a run."""
        rnd, out = self.rnd, [dict(s) for s in samples]
        for _ in range(rnd.randint(1, 2)):
            gps = [k for k, s in enumerate(out) if s["loc_source"] == GPS]
            runs = [k for k, s in enumerate(out) if s["loc_source"] == EXTRA]
            if not gps or len(out) < 6:
                return out
            at_start = bool(runs) and runs[0] == 0 and (runs[-1] != len(out) - 1 or rnd.random() < 0.5)
            chain = gps[:8] if at_start else gps[-8:]
            kind = rnd.choice(("no speeds", "slow", "lost", "source", "time", "short", "longer"))
            if kind == "no speeds":
                for k in rnd.sample(chain, rnd.randint(1, len(chain))):
                    out[k].pop("speed_mps", None)
            elif kind == "slow":
                out[rnd.choice(chain)]["speed_mps"] = rnd.choice((7.99, 8.0, 3.0))
            elif kind == "lost":
                drop = set(rnd.sample(chain, rnd.randint(1, min(4, len(chain)))))
                out = [s for k, s in enumerate(out) if k not in drop]
            elif kind == "source":
                out[rnd.choice(chain)]["loc_source"] = rnd.choice((INTER, EXTRA))
            elif kind == "time":  # one step inside the run, or in the chain, takes longer
                k = rnd.choice([k for k in runs or chain if k] or [1])
                more = rnd.choice((1, 2, 5, 10, 20, 60, 400))
                for s in out[k:]:
                    s["t_offset_s"] += more
            elif kind == "short":
                cut = rnd.randint(1, min(12, len(out) - 4))
                out = out[cut:] if at_start else out[:-cut]
            else:  # the outer sample again and again
                last, more = out[0 if at_start else -1], rnd.randint(1, 12)
                if at_start:
                    for s in out:
                        s["t_offset_s"] += 5 * more
                    out = [dict(last, t_offset_s=5 * k) for k in range(more)] + out
                else:
                    out += [dict(last, t_offset_s=last["t_offset_s"] + 5 * k) for k in range(1, more + 1)]
        return [dict(s, t_offset_s=s["t_offset_s"] - out[0]["t_offset_s"]) for s in out]

    # ---- through the privacy filter ---------------------------------------------------------
    def filtered(self):
        """[(samples, (from, to))] of a train that loses its fixes before an underground station."""
        rnd = self.rnd
        v, cruise, none = rnd.uniform(8.1, 59), rnd.uniform(20, 44), rnd.randint(0, 5)
        while True:  # the filter wants a station at the other end too
            way = self.way((rnd.random() < 0.3, True))
            near = way.zone_edge(True) + 10
            f = rnd.uniform(near, rnd.choice((near + 130, min(way.open_from(True, 3000) or 19900, 19900))))
            if 1500 + 13 * 5 * v < way.length - f < 40000:
                break
        points, t, s = [], 0.0, 0.0
        while s < way.length - f:
            slow = s >= way.length - f - 13 * 5 * v
            points.append([t, way.at(False, s), v if slow else cruise])
            step = 5000 + rnd.uniform(-300, 300) + (rnd.uniform(0, 9000) if rnd.random() < 0.05 else 0)
            t, s = t + step, s + (v if slow else cruise) * step / 1000
        for p in points[len(points) - none:] if none else []:
            p[2] = None
        dark = (f / v + v) * rnd.uniform(0.5, 1.4) * 1000
        while dark > 0:
            points.append([t, None, None])
            step = 5000 + rnd.uniform(-300, 300)
            t, dark = t + step, dark - step
        if rnd.random() < 0.5:
            points = [[t - p[0], *p[1:]] for p in reversed(points)]
        ticks = []
        for t, position, speed in points:
            tick = {"t_ms": int(t)}
            if position and not self.g.by_id[position[0]].tunnel_interior(position[1], 150):
                lat, lon = self.g.latlon(position)
                tick["fix"] = {"lat": lat, "lon": lon, "acc_m": 8.0, "fix_t_ms": int(t), "mock": False}
                if speed is not None:
                    tick["fix"]["speed_mps"] = speed
            ticks.append(tick)
        ticks = [dict(x, t_ms=x["t_ms"] - ticks[0]["t_ms"], **({"fix": dict(x["fix"], fix_t_ms=x["t_ms"] - ticks[0]["t_ms"])}
                                                              if "fix" in x else {})) for x in ticks]
        result = filter_recording({"filter_version": 1, "geom_version": self.g.geom_version,
                                   "wall_ms_at_t0": 1798000000000, "ticks": ticks}, self.g, load_params())
        return [([sample(s["t_offset_s"], s["lat"], s["lon"], s.get("speed_mps"), s["loc_source"]) for s in r["samples"]],
                 (r["from_station"], r["to_station"])) for r in result["rides"]]


def sample(t, lat, lon, speed, source):
    s = {"t_offset_s": t, "lat": round(lat, 5), "lon": round(lon, 5), "loc_source": source}
    return s if speed is None else dict(s, speed_mps=round(speed, 2))


def stored_rides(version):
    """[(name, samples, (from, to), has a run)] of the expected rides on one geometry version."""
    out = []
    for path in sorted(CASES.glob("*.json")):
        case = json.loads(path.read_text())
        if case["case"]["geometry"] != version:
            continue
        for j, ride in enumerate(case["expected"]["rides"]):
            rows = [dict(zip(KEYS, a)) for a in ride["samples"]]
            samples = [sample(r["t_offset_s"], r["lat"], r["lon"], r["speed_mps"], r["loc_source"]) for r in rows]
            out.append((f"{path.stem} {j}", samples, (ride["from_station"], ride["to_station"]),
                        any(r["loc_source"] == EXTRA for r in rows)))
    return out
