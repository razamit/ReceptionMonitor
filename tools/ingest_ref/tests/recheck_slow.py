"""Rules C, D, F and G of the re-check once more, straight from the text of the plan and as
simple as possible: every part of a row, every range of samples, no running values. Only for
short rides. Shares nothing with recheck_track.py and recheck_legs.py but the ride itself
(offsets, sources, speeds, kept lines) and the track distance. `stood` is what rule H takes from
the legs."""

import functools
from itertools import product


class Slow:
    def __init__(self, ride):
        self.r, self.lim, self.e = ride, ride.limits, ride.limits.position_tol_m
        self.n = len(ride.t)
        self.gps = [i for i in range(self.n) if ride.source[i] == "gps"]

    # ---- steps and rows
    def d(self, i, j):
        return self.r.t[j] - self.r.t[i]

    def longest(self, i, j):
        """(metres, line or None, signed metres) of the longest pair of kept positions. Rule J:
        two gps samples change the line only when the later one is not on the earlier one's."""
        best, gps = None, self.r.source[i] == "gps" and self.r.source[j] == "gps"
        for p, q in product(self.r.kept[i], self.r.kept[j]):
            if gps and p[0] != q[0] and any(line == p[0] for line, _ in self.r.kept[j]):
                continue
            metres = self.r.g.step(p, q)[0]
            if best is None or metres > best[0]:
                best = (metres, p[0] if p[0] == q[0] else None, q[1] - p[1])
        return best

    def stretches(self, steps):
        """The least number of stretches: try every length of the first one."""
        @functools.lru_cache(None)
        def least(k):
            if k == len(steps):
                return 0
            best = 1 + least(k + 1)
            for end in range(k + 2, len(steps) + 1):
                own = [self.longest(*s) for s in steps[k:end]]
                if len({line for _, line, _ in own}) == 1 and own[0][1] is not None and not (
                        any(x > 0 for *_, x in own) and any(x < 0 for *_, x in own)):
                    best = min(best, 1 + least(end))
            return best
        return least(0)

    def slow(self, steps):
        """Some part of the row lacks more than one second."""
        return any(sum(self.longest(*s)[0] for s in part) + 2 * self.e * self.stretches(tuple(part))
                   < self.lim.min_speed_mps * (sum(self.d(*s) for s in part) - 1)
                   for a in range(len(steps)) for b in range(a, len(steps)) for part in [steps[a:b + 1]])

    # ---- groups and parts, as positions in the list of gps samples
    def fast(self, i):
        return self.r.speed[i] is not None and self.r.speed[i] >= self.lim.min_speed_mps

    @functools.cached_property
    def ranges(self):
        """Every row of fast gps samples that makes its samples moving."""
        out, last = [], len(self.gps) - 1
        for a in range(last + 1):
            for b in range(a, last + 1):
                row = self.gps[a:b + 1]
                steps = tuple(zip(row, row[1:]))
                if not all(map(self.fast, row)) or any(self.d(*s) > self.lim.max_fix_gap_s for s in steps):
                    continue
                metres = sum(self.longest(*s)[0] for s in steps) + 2 * self.e * self.stretches(steps)
                if a == 0 or b == last or len(row) >= self.lim.min_fixes and metres >= self.lim.min_advance_m:
                    out.append((a, b))
        return out

    @functools.cached_property
    def parts(self):
        """[(samples, between two moving samples)]"""
        last = len(self.gps) - 1
        moving = [k for k in range(last + 1) if any(a <= k <= b for a, b in self.ranges)]
        out = []
        if not moving:
            out.append((0, last, False))
        else:
            out += [(0, moving[0], False), (moving[-1], last, False)]
            out += [(a, b, True) for a in moving for b in moving
                    if a < b and not any(a < k < b for k in moving)
                    and not any(x <= a and b <= y for x, y in self.ranges)]
        return [(self.gps[a:b + 1], between) for a, b, between in sorted(out) if b > a]

    # ---- zones
    def zones(self, i, grow):
        """Per kept line the stations with the sample in their zone."""
        return [{st.id for st in self.r.g.stations for on in st.on if on["line"] == line
                 and on["zone_m"][0] - grow <= m <= on["zone_m"][1] + grow} for line, m in self.r.kept[i]]

    def may_be_in(self, i):
        return set().union(*self.zones(i, self.e))

    def surely_in(self, i):
        return set.intersection(*self.zones(i, -self.e))

    # ---- F7 chain
    def chain(self, k, end):
        """gps step k is chain towards the end (start): so are all farther out. The inner sample
        of each may not be at rest either (rule S1)."""
        steps = list(zip(self.gps, self.gps[1:]))
        own = steps[k:] if end else steps[:k + 1]
        outer = [s[1] if end else s[0] for s in own]
        inner = [s[0] if end else s[1] for s in own]
        none = [self.r.speed[i] is None for i in outer]
        return (all(self.d(*s) <= self.lim.max_fix_gap_s for s in own)
                and all(x or self.fast(i) for x, i in zip(none, outer))
                and all(self.r.speed[i] is None or self.fast(i) for i in inner)
                and not any(all(none[a:b]) and self.slow(own[a:b])
                            for a in range(len(own)) for b in range(a + 1, len(own) + 1)))

    # ---- the rules: True when refused
    def c(self):
        ends = [i for i in {0, self.n - 1} if self.r.source[i] == "interpolated"]
        fixes = sorted(self.gps + ends)
        if any(self.d(i, j) > self.lim.max_fix_gap_s and self.slow([(i, j)]) for i, j in zip(fixes, fixes[1:])):
            return True
        return any(answer == "C" for answer, _ in self.answers)

    @functools.cached_property
    def answers(self):
        """Per part (answer, held): the answer is "" for train steps, "stop" for a track stop, or
        the rule that refuses the part. held: {station: held time}."""
        out = []
        for samples, between in self.parts:
            a, b = samples[0], samples[-1]
            train, held = self._train(samples), self._held(samples)
            if train and all(seconds <= self.lim.station_stop_s for seconds in held.values()):
                out.append(("", held))
                continue
            stops = [(s[0], s[-1]) for (s, _), (answer, _) in zip(self.parts, out) if answer == "stop"]
            restarts = [i for i in self.gps if i < a and self.may_be_in(i) and not any(i in range(x, y + 1) for x, y in stops)]
            own = [(a, b)] + [s for s in stops if not any(s[1] < i for i in restarts)]
            if (between and self._open(samples)
                    and sum(self.d(*s) for s in own) <= self.lim.track_stop_s + len(own) - 1):
                out.append(("stop", held))
            else:
                out.append(("D" if train else "C", held))
        return out

    # ---- stands in a station
    def _with_speed(self, s):
        """The gps step is chain and its outer sample has a speed."""
        k = self.gps.index(s[0])
        return (self.r.speed[s[1]] is not None and self.chain(k, True)
                or self.r.speed[s[0]] is not None and self.chain(k, False))

    def _stand(self, s):
        """The station of a stand step that is slow for certain by itself, else None."""
        both = self.may_be_in(s[0]) & self.may_be_in(s[1])
        if self.d(*s) > self.lim.max_fix_gap_s or len(both) != 1 or self._with_speed(s) or not self.slow([s]):
            return None
        return min(both)

    def _held(self, samples):
        steps, ks = list(zip(samples, samples[1:])), [self.gps.index(i) for i in samples[:-1]]
        no_chain = not all(self.chain(k, True) for k in ks) and not all(self.chain(k, False) for k in ks)
        out = {}
        for st in {st.id for st in self.r.g.stations}:
            at = [i for i in samples if no_chain and st in self.surely_in(i)
                  or any(i in s and self._stand(s) == st for s in steps)]
            if at:
                out[st] = max(self.d(i, j) for i in at for j in at)
        return out

    @functools.cached_property
    def stood(self):
        """Rule H: a stand in a part that is no track stop by its own seconds."""
        return {self._stand(s) for samples, between in self.parts for s in zip(samples, samples[1:])
                if not (between and self._open(samples)
                        and self.d(samples[0], samples[-1]) <= self.lim.track_stop_s)} - {None}

    def _train(self, samples):
        steps = list(zip(samples, samples[1:]))

        def exempt(s):
            return (self.d(*s) <= self.lim.max_fix_gap_s and bool(self.may_be_in(s[0]) & self.may_be_in(s[1]))
                    or self._with_speed(s))
        free = [not exempt(s) for s in steps]
        return not any(all(free[a:b]) and self.slow(steps[a:b])
                       for a in range(len(steps)) for b in range(a + 1, len(steps) + 1))

    def _open(self, samples):
        if any(self.d(*s) > self.lim.max_fix_gap_s for s in zip(samples, samples[1:])):
            return False
        for line in {line for i in samples for line, _ in self.r.kept[i]}:
            ms = [[m for x, m in self.r.kept[i] if x == line] for i in samples]
            if all(ms):
                lo, hi = min(m for x in ms for m in x), max(m for x in ms for m in x)
                if all(on["line"] != line or hi < on["zone_m"][0] + self.e or lo > on["zone_m"][1] - self.e
                       for st in self.r.g.stations for on in st.on):
                    return True
        return False

    def d_(self):
        return any(answer == "D" for answer, _ in self.answers)

    def f(self):
        ends = [i for i in {0, self.n - 1} if self.r.source[i] == "interpolated"]
        fixes = sorted(self.gps + ends)
        far = lambda p, q: self.r.g.step(p, q)[0]  # noqa: E731
        for x, y in zip(fixes, fixes[1:]):
            between = [s for s in range(x + 1, y) if self.r.source[s] == "interpolated"]
            total = self.d(x, y)
            if between and all(any(all(
                    abs(far(px, p) - far(px, py) * self.d(x, s) / total) > far(px, py) / (total - 1) + 2 * self.e
                    or abs(far(p, py) - far(px, py) * self.d(s, y) / total) > far(px, py) / (total - 1) + 2 * self.e
                    for p in self.r.kept[s]) for s in between)
                    for px in self.r.kept[x] for py in self.r.kept[y]):
                return True
        return False

    def g(self):
        def slow_step(i):
            return (self.longest(i, i + 1)[0] < self.lim.min_speed_mps * self.d(i, i + 1)
                    and not any(z for k in (i, i + 1) for z in self.zones(k, 0)))
        return any(self.d(i, j) > self.lim.slow_stretch_s and all(map(slow_step, range(i, j)))
                   for i in range(self.n) for j in range(i + 1, self.n))

    def refused(self) -> str:
        return "".join(name for name, rule in (("C", self.c), ("D", self.d_), ("F", self.f), ("G", self.g)) if rule())
