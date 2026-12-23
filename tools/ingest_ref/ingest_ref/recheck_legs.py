"""The re-check's rules along the ride: C train steps and track stops, D stay in a station
zone, F interpolated samples, G the longest slow stretch
(docs/plans/2026-12-23-server-recheck.md, section 1).

Each rule takes a RideTrack and returns None when the ride passes, else a short reason. The
reason is for tests and reports; the server answers C3 for C, D and F, and C7 for G. The
rules trust that A0 and C2 passed: extrapolated samples lie only in a row at an end of the
ride, next to a gps sample, and offsets rise."""

from __future__ import annotations

from .recheck_track import RideTrack, Row, parts


# ---- F7 chain -------------------------------------------------------------------------
def chain_steps(ride: RideTrack, end: bool) -> list:
    """Per gps step, whether it is F7 chain towards the end (else the start) of the ride: it
    and every gps step farther out has at most max_fix_gap_s and an outer sample with a fast
    speed field or none, and no row of these steps without a speed is slow for certain."""
    steps = list(zip(ride.gps, ride.gps[1:]))
    chain = [False] * len(steps)
    row = Row(ride.limits)
    for k in reversed(range(len(steps))) if end else range(len(steps)):
        step, outer = ride.step(*steps[k]), steps[k][1 if end else 0]
        if step.seconds > ride.limits.max_fix_gap_s:
            break
        if ride.speed[outer] is None:
            if not row.add(step):
                break
        elif ride.fast_field(outer):
            row.clear()
        else:
            break
        chain[k] = True
    return chain


# ---- C --------------------------------------------------------------------------------
def rule_c(ride: RideTrack) -> str | None:
    """Train steps and track stops."""
    lim = ride.limits
    for i, j in _neighbours(ride):
        if ride.t[j] - ride.t[i] > lim.max_fix_gap_s and ride.slow(i, j):
            return f"gap from {ride.t[i]} to {ride.t[j]} s"
    to_start, to_end = (dict(zip(ride.gps, chain_steps(ride, end))) for end in (False, True))
    stops = []  # (last sample, seconds) of the track stops so far
    for part in parts(ride):
        if _train_steps(ride, part, to_start, to_end):
            continue
        a, b = part.samples[0], part.samples[-1]
        if not (part.between and _on_open_track(ride, part)):
            return f"slow from {ride.t[a]} to {ride.t[b]} s"
        in_zone = max((i for i in ride.gps if i <= b and ride.allowed_stations(i)), default=-1)
        earlier = [seconds for last, seconds in stops if last > in_zone]
        stops.append((b, ride.t[b] - ride.t[a]))
        if ride.t[b] - ride.t[a] + sum(earlier) > lim.track_stop_s + len(earlier):
            return f"track stops up to {ride.t[b]} s"
    return None


def _train_steps(ride, part, to_start, to_end):
    row = Row(ride.limits)
    for i, j in zip(part.samples, part.samples[1:]):
        stands = (ride.t[j] - ride.t[i] <= ride.limits.max_fix_gap_s
                  and ride.allowed_stations(i) & ride.allowed_stations(j))
        chain = (to_start[i] and ride.speed[i] is not None) or (to_end[i] and ride.speed[j] is not None)
        if stands or chain:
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


# ---- D --------------------------------------------------------------------------------
def rule_d(ride: RideTrack) -> str | None:
    """Stay in a station zone."""
    chains = [dict(zip(ride.gps, chain_steps(ride, end))) for end in (False, True)]
    for part in parts(ride):
        if any(all(chain[i] for i in part.samples[:-1]) for chain in chains):
            continue
        first = {}
        for i in part.samples:
            for station in ride.certain_stations(i):
                seconds = ride.t[i] - first.setdefault(station, ride.t[i])
                if seconds > ride.limits.station_stop_s:
                    return f"{seconds} s in {station}"
    return None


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
