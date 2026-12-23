"""Rides for the tests of the server re-check: made of stretches on the real track, placed
by hand on a small test network, and recordings for the privacy filter."""

import random

from ingest_ref import recheck_legs as legs
from ingest_ref.recheck_ends import (passes_through, rule_a0, rule_b, run_at, run_failures, stations_pair,
                                     stations_within)
from ingest_ref.recheck_track import RideTrack

from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import load_params

RULES = {"C": legs.rule_c, "D": legs.rule_d, "F": legs.rule_f, "G": legs.rule_g}
GPS, INTER, EXTRA = "gps", "interpolated", "extrapolated"


def refused_by(ride) -> str:
    """The letters of the rules that refuse the ride."""
    return "".join(name for name, rule in RULES.items() if rule(ride) is not None)


# ---- on the real track ----------------------------------------------------------------
def go(m0, m1, mps=30, field="same", source=GPS, dt=5):
    """Samples from m0 up to, but not at, m1. field: the speed sent, None for none."""
    n = max(1, round(abs(m1 - m0) / (mps * dt)))
    return [(m0 + (m1 - m0) * k / n, mps if field == "same" else field, source, dt) for k in range(n)]


def stand(m, seconds, field=0, source=GPS, dt=5, noise=0, seed=1):
    rng = random.Random(seed)
    return [(m + rng.uniform(-noise, noise), field, source, dt) for _ in range(seconds // dt)]


def samples_on(g, line, *stretches):
    """Upload samples with positions on the centerline at 5 decimals. The seconds of a
    stretch follow each of its samples."""
    out, t = [], 0
    for m, field, source, dt in [x for s in stretches for x in s]:
        lat, lon = g.latlon((line, m))
        s = {"t_offset_s": t, "lat": round(lat, 5), "lon": round(lon, 5), "loc_source": source}
        if source == GPS and field is not None:
            s["speed_mps"] = field
        out.append(s)
        t += dt
    return out


def joined(g, *parts, dt=5):
    """Samples of parts (line, stretches...) one after the other, dt seconds apart."""
    out = []
    for line, *stretches in parts:
        t0 = out[-1]["t_offset_s"] + dt if out else 0
        out += [{**s, "t_offset_s": s["t_offset_s"] + t0} for s in samples_on(g, line, *stretches)]
    return out


# ---- a small network, positions given in metres ---------------------------------------
def network():
    """Line a, 100 km, with stations P, Q and R; line b leaves it at km 50; line c runs beside
    a and joins it at km 0. Only the chainages matter, no point is projected here."""
    def line(name, length, lat):
        return {"id": name, "length_m": length, "v": [[34.0, lat, 0.0], [34.0 + length / 1e5, lat, length]]}

    def station(name, line_id, m):
        return {"id": name, "underground": False,
                "on": [{"line": line_id, "m": m, "zone_m": [m - 400, m + 400]}]}
    return Bundle.from_json({
        "geom_version": "test",
        "lines": [line("a", 100000.0, 32.0), line("b", 30000.0, 32.1), line("c", 100000.0, 32.2)],
        "stations": [station("p", "a", 1000), station("q", "a", 20000), station("r", "a", 40000),
                     station("s", "b", 20000)],
        "junctions": [{"a": "a", "a_m": 50000.0, "b": "b", "b_m": 0.0},
                      {"a": "a", "a_m": 0.0, "b": "c", "b_m": 0.0}]})


NETWORK = network()


def placed(limits, rows, g=NETWORK):
    """A ride from rows (t, position, speed or None, source). A position is m on line a, one
    (line, m), or a list of these for a sample that keeps more than one line."""
    kept, samples = [], []
    for t, pos, speed, source in rows:
        kept.append(pos if isinstance(pos, list) else [pos if isinstance(pos, tuple) else ("a", pos)])
        samples.append({"t_offset_s": t, "loc_source": source, **({} if speed is None else {"speed_mps": speed})})
    return RideTrack(g, samples, kept, limits)


def along(t0, m0, *legs_):
    """Rows of gps samples from (t0, m0): each leg is (steps, seconds, metres, speed), the
    speed being that of the sample at the end of the step. The first sample has speed 30."""
    rows, t, m = [(t0, m0, 30, GPS)], t0, m0
    for steps, seconds, metres, speed in legs_:
        for _ in range(steps):
            t, m = t + seconds, m + metres
            rows.append((t, m, speed, GPS))
    return rows


# ---- recordings for the filter --------------------------------------------------------
def recording(g, points, seed=1, jitter_ms=40, dark_ms=5000):
    """points: per tick None (no fix) or (line, m, speed or None). dark_ms: the time next to a
    tick without a fix."""
    rng, ticks, t = random.Random(seed), [], 0
    for p, after in zip(points, [*points[1:], None]):
        tick = {"t_ms": t}
        if p is not None:
            lat, lon = g.latlon((p[0], p[1]))
            tick["fix"] = {"lat": lat, "lon": lon, "acc_m": 8.0, "fix_t_ms": t, "mock": False}
            if p[2] is not None:
                tick["fix"]["speed_mps"] = float(p[2])
        ticks.append(tick)
        t += (dark_ms if p is None or after is None else 5000) + rng.randint(0, jitter_ms)
    return {"filter_version": 1, "geom_version": g.geom_version, "wall_ms_at_t0": 1798000000000, "ticks": ticks}


def points_on(g, line, *stretches):
    """Ticks of a recording; a tick has no fix without a source and inside a tunnel."""
    return [None if source is None or g.by_id[line].tunnel_interior(m, 150) else (line, m, field)
            for s in stretches for m, field, source, _ in s]


def filtered(g, points, **kw):
    """The rides the privacy filter makes of a recording."""
    result = filter_recording(recording(g, points, **kw), g, load_params())
    assert result["status"] == "ok", result
    return result["rides"]


# ---- the finish as a whole ------------------------------------------------------------
def refusals(ride, ends) -> list:
    """The names of everything that refuses the ride, with A by its conditions. For a run no
    station takes, the station with the fewest failures speaks."""
    if rule_a0(ride):
        return ["A0"]
    names, choices = {"B"} if rule_b(ride) else set(), []
    for end in (False, True):
        near = [st for st in ride.g.stations if st.id in stations_within(ride, ends, len(ride) - 1 if end else 0)
                and not passes_through(ride, ends, st.id)]
        run = run_at(ride, end)
        failures = {st.id: run_failures(ride, ends, run, st) if run else [] for st in near}
        names |= {"H"} if not near else set(min(failures.values(), key=len))
        choices.append([sid for sid, failed in failures.items() if not failed])
    if all(choices) and not any(a != b for a in choices[0] for b in choices[1]):
        names.add("H")
    assert (stations_pair(ride, ends) is None) == bool(names - {"B"})
    return sorted(names | set(refused_by(ride)))
