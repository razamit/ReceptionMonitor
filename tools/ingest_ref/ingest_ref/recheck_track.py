"""A ride placed on the track for the server re-check (docs/plans/2026-12-23-server-recheck.md,
section 1): the kept lines of every sample, steps, the row test, visible moving groups and
parts. The rules that use them are in recheck_legs.py.

Every rule refuses only what is certain, so each question about a sample has a mild answer:
a step is as long as the longest over the kept lines of both samples (`step`, which between two
gps samples keeps to the line of the first where it can: rule J), a sample is
in a zone that allows something when one kept line is (`allowed_stations`), and in a zone
that refuses something when all are (`certain_stations`)."""

from __future__ import annotations

import json
from dataclasses import dataclass

from .paths import SCHEMA  # first: puts tools/privacy_ref on sys.path

from privacy_ref.geo import sign  # noqa: E402


@dataclass(frozen=True)
class Limits:
    min_speed_mps: float
    max_fix_gap_s: int
    min_fixes: int
    min_advance_m: float
    station_stop_s: int
    track_stop_s: int
    slow_stretch_s: int
    position_tol_m: float  # called e in the plan
    line_tol_m: float
    same_place: tuple

    @staticmethod
    def load(cfg):
        """`server_checks` of the model's config, and the filter's own values."""
        sc = cfg["server_checks"]
        f = json.loads((SCHEMA / "params.json").read_text())["filter"]
        return Limits(f["f4_min_speed_mps"], f["f4_max_fix_gap_s"], f["f4_min_fixes"],
                      f["f4_min_advance_m"], f["f5_station_stop_split_s"], f["f5_track_stop_max_s"],
                      sc["c7_max_slow_stretch_s"], sc["position_tol_m"], sc["line_tol_m"],
                      tuple(tuple(ids) for ids in f["f6_same_place"]))


@dataclass(frozen=True)
class Step:
    seconds: int  # difference of the two offsets
    metres: float  # longest track distance over the kept lines (rule J: RideTrack._pairs)
    line: str | None = None  # None: the step goes over a junction
    direction: int = 0  # +1 or -1 along the line, 0 for a step without length


def kept_lines(g, lat, lon, line_tol_m):
    """[(line, m)] of every line within line_tol_m of the nearest distance, nearest first."""
    nearest, found = float("inf"), []
    for line in g.lines:
        if line.lower_bound(lat, lon) <= nearest + line_tol_m:
            d, m = line.distance(lat, lon)
            nearest = min(nearest, d)
            found.append((d, line.index, line.id, m))
    return [(line_id, m) for d, _, line_id, m in sorted(found) if d <= nearest + line_tol_m]


class RideTrack:
    """The samples of one ride in upload order. `kept` holds [(line, m)] per sample."""

    def __init__(self, g, samples, kept, limits):
        self.g = g.same_place(limits.same_place)
        self.kept = kept
        self.limits = limits
        self.t = [s["t_offset_s"] for s in samples]
        self.source = [s["loc_source"] for s in samples]
        self.speed = [s.get("speed_mps") for s in samples]
        self.gps = [i for i, src in enumerate(self.source) if src == "gps"]
        self._steps = {}

    @classmethod
    def place(cls, g, samples, limits):
        return cls(g, samples, [kept_lines(g, s["lat"], s["lon"], limits.line_tol_m) for s in samples],
                   limits)

    def __len__(self):
        return len(self.t)

    # ---- steps ---------------------------------------------------------------------
    def length(self, a, b):
        """Track distance of two positions (line, m). Every line of a bundle is reachable."""
        return self.g.step(a, b)[0]

    def step(self, i, j) -> Step:
        """The step from sample i to a later one, next to it among the gps samples or all samples."""
        if (i, j) not in self._steps:
            metres, a, b = max(((self.length(a, b), a, b) for a, b in self._pairs(i, j)), key=lambda r: r[0])
            line, direction = (a[0], sign(b[1] - a[1])) if a[0] == b[0] else (None, 0)
            self._steps[i, j] = Step(self.t[j] - self.t[i], metres, line, direction)
        return self._steps[i, j]

    def _pairs(self, i, j):
        """The pairs of kept positions that a step can join. Rule J: between two gps samples the
        filter keeps the line of the earlier one while the later one is near it (SPEC.md F8a),
        so a change of line counts only when the later sample does not keep that line."""
        pairs = [(a, b) for a in self.kept[i] for b in self.kept[j]]
        if self.source[i] == self.source[j] == "gps":
            lines = {line for line, _ in self.kept[j]}
            pairs = [(a, b) for a, b in pairs if a[0] == b[0] or a[0] not in lines]
        return pairs

    def slow(self, i, j) -> bool:
        """The step from i to j is slow for certain."""
        return not Row(self.limits).add(self.step(i, j))

    def fast_field(self, i) -> bool:
        return self.speed[i] is not None and self.speed[i] >= self.limits.min_speed_mps

    # ---- station zones -------------------------------------------------------------
    def stations_at(self, pos, grow_m):
        return {st.id for st in self.g.stations for on in st.on if on["line"] == pos[0]
                and on["zone_m"][0] - grow_m <= pos[1] <= on["zone_m"][1] + grow_m}

    def allowed_stations(self, i):
        """Stations with sample i in their zone, grown by e, on at least one kept line."""
        return set().union(*(self.stations_at(p, self.limits.position_tol_m) for p in self.kept[i]))

    def certain_stations(self, i):
        """Stations with sample i in their zone, shrunk by e, on every kept line."""
        return set.intersection(*(self.stations_at(p, -self.limits.position_tol_m) for p in self.kept[i]))

    def zone_between(self, line, m1, m2):
        """A station zone, shrunk by e, meets the stretch from m1 to m2 (m1 <= m2) of the line."""
        e = self.limits.position_tol_m
        return any(on["line"] == line and max(m1, on["zone_m"][0] + e) <= min(m2, on["zone_m"][1] - e)
                   for st in self.g.stations for on in st.on)


class Row:
    """The row test: a row of steps is slow for certain when any part of it, steps next to
    each other, has sum(metres) + 2e * stretches < 8 * (sum(seconds) - 1 - more_s).

    A stretch is steps on one line in one direction, since position errors cancel between
    neighbours there. A step without length has no direction and joins the stretch it is
    next to. A step over a junction is a stretch of its own.

    One pass. A part lacks `8 * seconds - metres - 2e * stretches`. `lack` holds the most
    that a part ending at the last step lacks, by the direction its last stretch has so far:
    the next step can join a stretch without a direction, whichever way it goes."""

    def __init__(self, limits, more_s=0.0):
        self.v = limits.min_speed_mps
        self.stretch_m = 2 * limits.position_tol_m
        self.limit = self.v * (1 + more_s)
        self.clear()

    def clear(self):
        """The row ends here; the next step starts a new one."""
        self.line, self.lack = None, {}

    def add(self, step: Step) -> bool:
        """False when a part that ends with this step is slow for certain."""
        more = self.v * step.seconds - step.metres
        lack = {step.direction: more - self.stretch_m}  # the part that starts with this step
        for direction, old in self.lack.items():
            joins = step.line is not None and step.line == self.line and (
                0 in (direction, step.direction) or direction == step.direction)
            now = (direction or step.direction) if joins else step.direction
            value = old + more - (0 if joins else self.stretch_m)
            lack[now] = max(value, lack.get(now, value))
        self.line, self.lack = step.line, lack
        return max(lack.values()) <= self.limit


# ---- visible moving groups and parts --------------------------------------------------
def moving_groups(ride: RideTrack) -> dict:
    """{sample index: group number} of the visible moving samples."""
    lim, group, rows = ride.limits, {}, []
    for i in ride.gps:
        if not ride.fast_field(i):
            rows.append([])
        elif rows and rows[-1] and ride.t[i] - ride.t[rows[-1][-1]] <= lim.max_fix_gap_s:
            rows[-1].append(i)
        else:
            rows.append([i])
    for number, row in enumerate(rows):
        if row and (row[0] == ride.gps[0] or row[-1] == ride.gps[-1]
                    or len(row) >= lim.min_fixes and _advances(ride, row)):
            group.update(dict.fromkeys(row, number))
    return group


def _advances(ride, row):
    steps = [ride.step(i, j) for i, j in zip(row, row[1:])]
    return (sum(s.metres for s in steps) + 2 * ride.limits.position_tol_m * stretches(steps)
            >= ride.limits.min_advance_m)


def stretches(steps) -> int:
    """Number of stretches in steps next to each other (see Row)."""
    n, line, direction = 0, None, 0
    for s in steps:
        if s.line is None or s.line != line or -1 == s.direction * direction:
            n, direction = n + 1, 0
        line, direction = s.line, s.direction or direction
    return n


@dataclass(frozen=True)
class Part:
    samples: list  # indices of its gps samples, both ends included
    between: bool  # from one visible moving sample to the next


def parts(ride: RideTrack) -> list:
    """The parts of the ride that rules C and D look at, in order. A part has at least two
    gps samples."""
    group = moving_groups(ride)
    moving = [i for i in ride.gps if i in group]
    cuts = [None, *moving, None]
    out = []
    for a, b in zip(cuts, cuts[1:]):
        if a is not None and b is not None and group[a] == group[b]:
            continue
        samples = [i for i in ride.gps if (a is None or i >= a) and (b is None or i <= b)]
        if len(samples) > 1:
            out.append(Part(samples, a is not None and b is not None))
    return out
