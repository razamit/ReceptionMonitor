"""The re-check's rules along the ride: C train steps and track stops, D stay in a station
zone, F interpolated samples, G the longest slow stretch
(docs/plans/2026-12-23-server-recheck.md, section 1).

Each rule takes a RideTrack and returns None when the ride passes, else a short reason. The
reason is for tests and reports; the server answers C3 for C, D and F, and C7 for G. The
rules trust that A0 and C2 passed: extrapolated samples lie only in a row at an end of the
ride, next to a gps sample, and offsets rise.

C and D look at the same parts and share one walk, `legs`. Its third answer, the stations where
the ride stood, is for rule H (recheck_ends.py). Why each stand step speaks for itself is in
docs/plans/2026-12-24-server-recheck-zone-edge.md, section 1."""

from __future__ import annotations

import functools
from dataclasses import dataclass

from .recheck_track import RideTrack, Row, parts


# ---- F7 chain -------------------------------------------------------------------------
def chain_steps(ride: RideTrack, end: bool) -> list:
    """Per gps step, whether it is F7 chain towards the end (else the start) of the ride: it
    and every gps step farther out has at most max_fix_gap_s and two samples with a fast speed
    field or none, and no row of these steps without a speed at the outer sample is slow for
    certain."""
    steps = list(zip(ride.gps, ride.gps[1:]))
    chain = [False] * len(steps)
    row = Row(ride.limits)
    for k in reversed(range(len(steps))) if end else range(len(steps)):
        step = ride.step(*steps[k])
        inner, outer = steps[k] if end else reversed(steps[k])
        if step.seconds > ride.limits.max_fix_gap_s:
            break
        if ride.speed[inner] is not None and not ride.fast_field(inner):
            break  # the chain would start from a fix at rest
        if ride.speed[outer] is None:
            if not row.add(step):
                break
        elif ride.fast_field(outer):
            row.clear()
        else:
            break
        chain[k] = True
    return chain


# ---- C and D --------------------------------------------------------------------------
@dataclass(frozen=True)
class Legs:
    """What rules C and D say of a ride. The reason is that of the first part that fails."""
    slow: str | None  # C
    stay: str | None  # D
    stood: frozenset  # H: stations with a stand that no track stop explains, no end of this ride


@functools.lru_cache(maxsize=4)  # C, D and H ask for the same ride
def legs(ride: RideTrack) -> Legs:
    """Every part of the ride is made of train steps with at most station_stop_s in each
    station, or it is a track stop."""
    lim = ride.limits
    chains = [dict(zip(ride.gps, chain_steps(ride, end))) for end in (False, True)]
    slow, stay, stood = None, None, set()
    stops = []  # (first sample, last sample, seconds) of the track stops so far
    for part in parts(ride):
        a, b = part.samples[0], part.samples[-1]
        seconds = ride.t[b] - ride.t[a]
        stands = stand_steps(ride, part, *chains)
        open_track = part.between and _on_open_track(ride, part)
        if not (open_track and seconds <= lim.track_stop_s):
            stood |= {station for _, _, station in stands}
        trains, held = _train_steps(ride, part, *chains), held_times(ride, part, stands, chains)
        longest = max(held.values(), default=0)
        if trains and longest <= lim.station_stop_s:
            continue
        in_zone = max((i for i in ride.gps if i < a and ride.allowed_stations(i)
                       and not any(first <= i <= last for first, last, _ in stops)), default=-1)
        earlier = [s for _, last, s in stops if last > in_zone]
        if open_track and seconds + sum(earlier) <= lim.track_stop_s + len(earlier):
            stops.append((a, b, seconds))
        elif trains:
            stay = stay or f"{longest} s in {max(held, key=held.get)}"
        else:
            slow = slow or f"{'track stops' if open_track else 'slow'} from {ride.t[a]} to {ride.t[b]} s"
    return Legs(slow, stay, frozenset(stood))


def rule_c(ride: RideTrack) -> str | None:
    """Train steps and track stops."""
    for i, j in _neighbours(ride):
        if ride.t[j] - ride.t[i] > ride.limits.max_fix_gap_s and ride.slow(i, j):
            return f"gap from {ride.t[i]} to {ride.t[j]} s"
    return legs(ride).slow


def rule_d(ride: RideTrack) -> str | None:
    """Stay in a station zone."""
    return legs(ride).stay


def _chain_with_a_speed(ride, i, j, to_start, to_end):
    return (to_start[i] and ride.speed[i] is not None) or (to_end[i] and ride.speed[j] is not None)


def _train_steps(ride, part, to_start, to_end):
    row = Row(ride.limits)
    for i, j in zip(part.samples, part.samples[1:]):
        stands = (ride.t[j] - ride.t[i] <= ride.limits.max_fix_gap_s
                  and ride.allowed_stations(i) & ride.allowed_stations(j))
        if stands or _chain_with_a_speed(ride, i, j, to_start, to_end):
            row.clear()
        elif not row.add(ride.step(i, j)):
            return False
    return True


def _on_open_track(ride, part):
    """The conditions of a track stop, but for its length."""
    if any(ride.t[j] - ride.t[i] > ride.limits.max_fix_gap_s
           for i, j in zip(part.samples, part.samples[1:])):
        return False
    for line in set.intersection(*({line for line, _ in ride.kept[i]} for i in part.samples)):
        ms = [m for i in part.samples for kept, m in ride.kept[i] if kept == line]
        if not ride.zone_between(line, min(ms), max(ms)):
            return True
    return False


def stand_steps(ride, part, to_start, to_end) -> list:
    """[(i, j, station)] of the part's stand steps that are slow for certain by themselves: the
    filter then has both fixes in this station, or the part is a track stop."""
    out = []
    for i, j in zip(part.samples, part.samples[1:]):
        both = ride.allowed_stations(i) & ride.allowed_stations(j)
        if (len(both) == 1 and ride.t[j] - ride.t[i] <= ride.limits.max_fix_gap_s
                and not _chain_with_a_speed(ride, i, j, to_start, to_end) and ride.slow(i, j)):
            out.append((i, j, *both))
    return out


def held_times(ride, part, stands, chains) -> dict:
    """{station: seconds} from the first to the last offset at which the train was in it for
    certain: a sample surely in the zone, or a sample of a stand step."""
    at = {}
    if not any(all(chain[i] for i in part.samples[:-1]) for chain in chains):
        for i in part.samples:
            for station in ride.certain_stations(i):
                at.setdefault(station, []).append(ride.t[i])
    for i, j, station in stands:
        at.setdefault(station, []).extend((ride.t[i], ride.t[j]))
    return {station: max(offsets) - min(offsets) for station, offsets in at.items()}


# ---- F --------------------------------------------------------------------------------
def _neighbours(ride):
    """Pairs of samples that stand for fixes next to each other: the gps samples, and the
    ride's first and last sample where they are interpolated."""
    ends = [i for i in (0, len(ride) - 1) if ride.source[i] == "interpolated"]
    fixes = sorted({*ride.gps, *ends})
    return list(zip(fixes, fixes[1:]))


def rule_f(ride: RideTrack) -> str | None:
    """Interpolated samples lie on the path between their neighbours at the share of the time."""
    for x, y in _neighbours(ride):
        between = [s for s in range(x + 1, y) if ride.source[s] == "interpolated"]
        if between and not any(_even(ride, x, y, px, py, between)
                               for px in ride.kept[x] for py in ride.kept[y]):
            return f"uneven from {ride.t[x]} to {ride.t[y]} s"
    return None


def _even(ride, x, y, px, py, between):
    length, seconds = ride.length(px, py), ride.t[y] - ride.t[x]
    slack = length / (seconds - 1) + 2 * ride.limits.position_tol_m
    for s in between:
        there = length * (ride.t[s] - ride.t[x]) / seconds
        if not any(abs(ride.length(px, p) - there) <= slack
                   and abs(ride.length(p, py) - (length - there)) <= slack for p in ride.kept[s]):
            return False
    return True


# ---- G --------------------------------------------------------------------------------
def slow_stretch_s(ride: RideTrack) -> int:
    """SPEC.md section 5: the longest run of slow steps outside every zone, of any source.
    A step is slow, and a sample outside the zones, only when that holds for all kept lines."""
    longest, start = 0, None
    outside = [not any(ride.stations_at(p, 0) for p in kept) for kept in ride.kept]
    for i in range(len(ride) - 1):
        step = ride.step(i, i + 1)
        if outside[i] and outside[i + 1] and step.metres < ride.limits.min_speed_mps * step.seconds:
            start = ride.t[i] if start is None else start
            longest = max(longest, ride.t[i + 1] - start)
        else:
            start = None
    return longest


def rule_g(ride: RideTrack) -> str | None:
    """C7, the longest slow stretch."""
    seconds = slow_stretch_s(ride)
    return f"slow stretch of {seconds} s" if seconds > ride.limits.slow_stretch_s else None
