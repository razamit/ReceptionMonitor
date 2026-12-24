"""The re-check's rules at the two ends of a ride (docs/plans/2026-12-23-server-recheck.md,
section 1): A the F7 run, B the F7 chain behind it, E the station before the target, and H the
pair of end stations of C3.

A run is the row of extrapolated samples at an end of the ride; F is the gps sample beside it.
Everything is written for a run at the end of the ride: `Run.samples` goes from F outward and
`Run.inward` from F inward, so a run at the start is the same rule. Each rule returns None when
the ride passes, else a short reason. The server answers C3 for all of them."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass

from .paths import SCHEMA  # first: puts tools/privacy_ref on sys.path

from privacy_ref.ends import near_stations as stations_before  # noqa: E402
from privacy_ref.geo import pieces_tunnel_length, point_distance  # noqa: E402
from privacy_ref.legs import zone_distance  # noqa: E402

from .recheck_legs import legs  # noqa: E402
from .recheck_track import RideTrack, Row, Step, stretches  # noqa: E402

HOLD_MPS = 60.0  # A5: the fastest mean speed field of a run that `hold` covers


@dataclass(frozen=True)
class EndLimits:
    max_overshoot_m: float
    max_track_m: float
    max_open_m: float
    max_run_s: int
    params: dict  # the filter's own values, for `stations_before`

    @staticmethod
    def load(cfg):
        sc, f = cfg["server_checks"], json.loads((SCHEMA / "params.json").read_text())["filter"]
        return EndLimits(sc["c3_max_overshoot_m"], f["f7_max_track_m"], f["f7_max_open_m"],
                         f["f7_max_extension_s"], f)


@dataclass(frozen=True)
class Run:
    end: bool  # at the end of the ride, else at its start
    samples: list  # F, then the extrapolated samples outward
    inward: list  # F, then the other gps samples inward

    @property
    def f(self):
        return self.samples[0]


def run_at(ride: RideTrack, end: bool) -> Run | None:
    """The run at one end of a ride that passed A0."""
    order = range(len(ride))[::-1] if end else range(len(ride))
    outer = []
    for i in order:
        if ride.source[i] != "extrapolated":
            return Run(end, [i, *reversed(outer)], ride.gps[::-1] if end else ride.gps) if outer else None
        outer.append(i)
    return None


# ---- A0 -------------------------------------------------------------------------------
def rule_a0(ride: RideTrack) -> str | None:
    """Extrapolated samples lie in one row at the start and one at the end, beside a gps sample."""
    rest = [i for i, source in enumerate(ride.source) if source != "extrapolated"]
    if not rest:
        return "extrapolated samples only"
    first, last = rest[0], rest[-1]
    if len(rest) != last - first + 1:
        return "an extrapolated sample inside the ride"
    if first > 0 and ride.source[first] != "gps" or last < len(ride) - 1 and ride.source[last] != "gps":
        return "a run beside an interpolated sample"
    return None


# ---- A and E, one run and one station -------------------------------------------------
def run_failures(ride: RideTrack, ends: EndLimits, run: Run, station) -> list:
    """The names of the conditions that keep `station` from being the one the run goes to. The
    path is the shortest one, so a pair of kept position and station position fails or passes
    as a whole; the pair with the fewest failures speaks for the station."""
    found = []
    if not station.underground:
        found.append("A1")
    if station.id not in stations_within(ride, ends, run.samples[-1]):
        found.append("A1")
    if abs(ride.t[run.samples[-1]] - ride.t[run.f]) > ends.max_run_s + 1:
        found.append("span")
    before = stations_before(ride.g, station, ends.params)
    if any(ride.certain_stations(i) & before for i in ride.gps):
        found.append("E")
    paths = [_path_failures(ride, ends, run, station, start, (on["line"], float(on["m"])))
             for start in ride.kept[run.f] for on in station.on]
    return sorted({*found, *min(paths, key=len)})


def _path_failures(ride, ends, run, station, start, target):
    slack = 2 * ride.limits.position_tol_m
    length, pieces, _ = ride.g.step(start, target)
    found = []
    if length > ends.max_track_m + slack or \
            length - pieces_tunnel_length(ride.g, pieces) > ends.max_open_m + slack:
        found.append("A2")
    if path_meets_a_zone(ride, [(*start, start[1]), *pieces], station.id):
        found.append("A3")
    away = [[ride.length(p, target) for p in ride.kept[i]] for i in run.samples]
    if any(min(outer) > max(inner) + slack for inner, outer in zip(away, away[1:])):
        found.append("A4")
    # a step counts by how much nearer the station it comes, so the whole run is one stretch
    row, times = Row(ride.limits, hold_s(length - slack)), [ride.t[i] for i in run.samples]
    if not all([row.add(Step(abs(t2 - t1), max(inner) - min(outer), "path", 1))
                for t1, t2, inner, outer in zip(times, times[1:], away, away[1:])]):
        found.append("A5")
    return found


def path_meets_a_zone(ride: RideTrack, pieces, target_id) -> bool:
    """A3: a piece (line, from m, to m) meets the zone, shrunk by e, of a station that is not
    the target."""
    e = ride.limits.position_tol_m
    return any(on["line"] == line and max(min(m1, m2), on["zone_m"][0] + e) <= min(max(m1, m2), on["zone_m"][1] - e)
               for line, m1, m2 in pieces for st in ride.g.stations if st.id != target_id for on in st.on)


def hold_s(path_m: float) -> float:
    """A5: the seconds a train may lag behind 8 m/s on a run of this length. A run shorter
    than the braking distance stands at F for (sqrt(d / v) - sqrt(v))^2 seconds, at most this
    long for a mean speed up to HOLD_MPS; a slow fit lags less."""
    if path_m >= HOLD_MPS ** 2:
        return 0.0
    return (math.sqrt(max(path_m, 0.0) / HOLD_MPS) - math.sqrt(HOLD_MPS)) ** 2


# ---- B --------------------------------------------------------------------------------
def rule_b(ride: RideTrack) -> str | None:
    """The F7 chain: from F inward to the leg's last moving fix G and its group."""
    for end in (False, True):
        run = run_at(ride, end)
        reason = run and _chain_to_a_group(ride, run)
        if reason:
            return f"{reason} ({'end' if end else 'start'})"
    return None


def _chain_to_a_group(ride, run):
    """Every gps sample from F inward has a fast speed field, or none and a step that no row
    makes slow for certain, and comes within max_fix_gap_s of the next, until a visible moving
    group is reached. Without one the filter cut it off, and then the innermost sample lies
    within max_fix_gap_s of the ride's other end."""
    lim, row, fast = ride.limits, Row(ride.limits), []
    for i, inner in zip(run.inward, [*run.inward[1:], None]):
        if ride.fast_field(i):
            row.clear()
            fast.append(i)
            steps = [ride.step(min(a, b), max(a, b)) for a, b in zip(fast, fast[1:])]
            if len(fast) >= lim.min_fixes and (sum(s.metres for s in steps) + 2 * lim.position_tol_m * stretches(steps)
                                               >= lim.min_advance_m):
                return None
        elif ride.speed[i] is None:
            fast = []
        else:
            return f"slow at {ride.t[i]} s"
        other = (0 if run.end else len(ride) - 1) if inner is None else inner
        if abs(ride.t[i] - ride.t[other]) > lim.max_fix_gap_s:
            return f"no fix before {ride.t[i]} s"
        if inner is not None and ride.speed[i] is None and not row.add(ride.step(min(i, inner), max(i, inner))):
            return f"slow without speeds at {ride.t[i]} s"
    return None


# ---- H, with A and E ------------------------------------------------------------------
def stations_within(ride: RideTrack, ends: EndLimits, i) -> dict:
    """{station id: metres} of the stations with a zone within c3_max_overshoot_m + 2e of
    sample i by track, 0 inside it."""
    reach, out = ends.max_overshoot_m + 2 * ride.limits.position_tol_m, {}
    for st in ride.g.stations:
        near = [p for p in ride.kept[i] if not all(_far_away(ride.g, p, on, reach) for on in st.on)]
        metres = min((zone_distance(ride.g, p, st.id) for p in near), default=math.inf)
        if metres <= reach:
            out[st.id] = metres
    return out


def _far_away(g, position, on, reach_m):
    """Shortcut only: a zone whose two ends are farther away in a straight line than reach_m
    plus the length of the zone cannot be within reach_m by track."""
    here, (lo, hi) = g.latlon(position), on["zone_m"]
    return all(point_distance(here, g.latlon((on["line"], m))) > reach_m + hi - lo for m in (lo, hi))


def end_stations(ride: RideTrack, ends: EndLimits, end: bool) -> dict:
    """{station id: metres from the outer sample to its zone} of the stations the ride can
    start (end) at: near enough, not one it passes through, and when the end has a run, one that
    this run can go to."""
    run, stations = run_at(ride, end), {st.id: st for st in ride.g.stations}
    return {sid: metres for sid, metres in stations_within(ride, ends, len(ride) - 1 if end else 0).items()
            if not passes_through(ride, sid) and not (run and run_failures(ride, ends, run, stations[sid]))}


def passes_through(ride: RideTrack, station_id) -> bool:
    """The station is no end of this ride: a sample of any source is surely in its zone, or the
    ride stood there outside of any track stop. The filter publishes neither in an end station."""
    return (station_id in legs(ride).stood
            or any(station_id in ride.certain_stations(i) for i in range(len(ride))))


def stations_pair(ride: RideTrack, ends: EndLimits):
    """(from, to): two different stations with the least summed distance, then bundle order;
    None when there is no such pair."""
    index = {st.id: st.index for st in ride.g.stations}
    pairs = [(d1 + d2, index[a], index[b], a, b) for a, d1 in end_stations(ride, ends, False).items()
             for b, d2 in end_stations(ride, ends, True).items() if a != b]
    return min(pairs)[3:] if pairs else None
