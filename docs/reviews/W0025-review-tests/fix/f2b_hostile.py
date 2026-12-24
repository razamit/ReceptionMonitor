"""Review of the zone edge fix (ticket 0050), F2b: uploads with a stand that the server may still accept,
each asked of the database and of the unchanged privacy filter.

    python f2b_hostile.py <repository root> <database url> [name of a case, or a part of it]

A case is a list of rows (seconds to the next row, line, metres, speed field or None, source). The
database gets the rows as exact positions (`exact`) and as a phone uploads them, from the bundle line at
5 decimals (`wire`). The filter gets a recording with one fix per gps row at the same place and time; rows
that are not gps are ticks without a fix. "kept" says how much of the case's time, from its first to
its last row, lies in one ride of the filter.
"""
import json
import sys

ROOT, DSN = sys.argv[1], sys.argv[2]
ONLY = sys.argv[3] if len(sys.argv) > 3 else ""
sys.path[:0] = [ROOT + "/tools/ingest_ref", ROOT + "/tools/privacy_ref"]

import psycopg  # noqa: E402
from ingest_ref.paths import bundle_path, latest_geom_version  # noqa: E402
from privacy_ref.geo import Bundle  # noqa: E402
from privacy_ref.model import filter_recording  # noqa: E402
from privacy_ref.paths import load_params  # noqa: E402

V = latest_geom_version()
G = Bundle.load(bundle_path(V))
PARAMS = load_params()
GPS, INTER = "gps", "interpolated"

EXACT = """
with p as materialized (select (select array_agg(row((r.v->>0)::int, r.v->>1, (r.v->>2)::float8,
  array(select l.x->>0 from jsonb_array_elements(r.v->3) with ordinality l(x, o) order by l.o),
  array(select (l.x->>1)::float8 from jsonb_array_elements(r.v->3) with ordinality l(x, o) order by l.o))::app.ride_position order by r.o)
  from jsonb_array_elements(%(rows)s::jsonb) with ordinality r(v, o)) as s)
select l.failed, l.stood, e.from_station, e.to_station, app.slow_stretch_s(%(v)s, p.s)
from p, app.leg_recheck(%(v)s, p.s) l, app.filter_recheck_ends(%(v)s, p.s, l.stood) e
"""
WIRE = """
with p as materialized (select app.ride_positions(%(v)s, %(rows)s::jsonb) as s)
select l.failed, l.stood, e.from_station, e.to_station, app.slow_stretch_s(%(v)s, p.s)
from p, app.leg_recheck(%(v)s, p.s) l, app.filter_recheck_ends(%(v)s, p.s, l.stood) e
"""


# ---- rows ----------------------------------------------------------------------------------------
def go(line, m0, m1, mps=30.0, v="same", src=GPS, dt=5):
    """From m0 up to, not at, m1."""
    n = max(1, round(abs(m1 - m0) / (mps * dt)))
    return [(dt, line, m0 + (m1 - m0) * k / n, mps if v == "same" else v, src) for k in range(n)]


def rest(line, m, seconds, v=0.0, dt=5, noise=0.0):
    """At rest from the first row to the last for `seconds`; the last row is followed by dt."""
    n = seconds // dt
    out = [(dt, line, m + (noise if k % 2 else 0.0), v, GPS) for k in range(n)]
    out.append((dt, line, m + (noise if n % 2 else 0.0), v, GPS))
    return out if seconds % dt == 0 else out[:-1] + [(seconds % dt, *out[-1][1:])] + [out[-1]]


def at(line, m, v=30.0, dt=5, src=GPS):
    return [(dt, line, m, v, src)]


def timed(rows):
    t, out = 0, []
    for dt, line, m, v, src in rows:
        out.append((t, line, m, v, src))
        t += dt
    return out


# ---- the database --------------------------------------------------------------------------------
def answer(conn, sql, rows):
    failed, stood, frm, to, slow = conn.execute(sql, {"v": V, "rows": json.dumps(rows)}).fetchone()
    names = sorted(["null"] if failed is None else failed) + (["G"] if slow is None or slow > 600 else []) + ([] if frm else ["ends"])
    return ("refused " + " ".join(names)) if names else f"passes, {frm} to {to}, stood {sorted(stood)}, slow {slow} s"


def exact(conn, rows):
    return answer(conn, EXACT, [[t, src, v, [[line, m]]] for t, line, m, v, src in timed(rows)])


def wire(conn, rows):
    out = []
    for t, line, m, v, src in timed(rows):
        lat, lon = G.latlon((line, m))
        s = {"t_offset_s": t, "lat": round(lat, 5), "lon": round(lon, 5), "loc_source": src}
        if src == GPS:
            s["accuracy_m"] = 8
            if v is not None:
                s["speed_mps"] = v
        out.append(s)
    return answer(conn, WIRE, out)


# ---- the unchanged filter ------------------------------------------------------------------------
def filtered(rows, lead=()):
    """The filter's rides of a recording with these fixes. lead: rows before the case, so that the
    filter has a station behind the first row."""
    ticks, n_lead = [], len(lead)
    for t, line, m, v, src in timed([*lead, *rows]):
        tick = {"t_ms": t * 1000}
        if src == GPS:
            lat, lon = G.latlon((line, m))
            tick["fix"] = {"lat": lat, "lon": lon, "acc_m": 8.0, "fix_t_ms": t * 1000, "mock": False}
            if v is not None:
                tick["fix"]["speed_mps"] = float(v)
        ticks.append(tick)
    rec = {"filter_version": 1, "geom_version": V, "wall_ms_at_t0": 1798000000000, "ticks": ticks}
    result = filter_recording(rec, G, PARAMS)
    first, last = n_lead, len(ticks) - 1
    whole = ticks[last]["t_ms"] - ticks[first]["t_ms"]
    best = ""
    for ride in result["rides"]:
        a, b = max(first, ride["samples"][0]["tick"]), min(last, ride["samples"][-1]["tick"])
        if b > a:
            share = (ticks[b]["t_ms"] - ticks[a]["t_ms"]) / whole
            best = max(best, f"{share:4.0%} kept in a ride {ride['from_station']} to {ride['to_station']}")
    return best or "no ride: " + ",".join(leg["outcome"] for leg in result["legs"])


# ---- the cases -----------------------------------------------------------------------------------
# Geometry 2026-12-20.3, coast: Binyamina's zone ends at 71,175 m, Caesarea's is 73,532 to 74,378 m,
# Hadera West's starts at 81,236 m.
C = "coast"
BEFORE = go(C, 70700, 71300)  # for the filter only: from Binyamina's platform
AFTER = go(C, 81200, 81700)   # for the filter only: to Hadera West's platform


def two_stops(touch, second=73530.0, gap=466):
    """470 s on open track, a moving group, and 466 s again `second`. touch: a sample of the group
    one second before the second stop starts, None for a group that stays away from the zone."""
    rows = go(C, 71300, 72990) + at(C, 73000) + rest(C, 73000, 460) + go(C, 73000, 73400)
    rows += at(C, 73400, dt=4) + (at(C, touch, dt=1) if touch is not None else []) + at(C, second) + rest(C, second, gap - 10)
    return rows + at(C, second + 0.5) + go(C, 73700, 81200)


def stop_and_stand(m, first=460):
    """470 s on open track, a moving group, 170 s at rest `m`, and on. The first fast sample after
    the stand lies in the zone, 5 s after the last sample at rest."""
    rows = go(C, 71300, 72990) + at(C, 73000) + (rest(C, 73000, first) if first else [])
    return rows + go(C, 73000, m) + rest(C, m, 170) + go(C, m + 150, 81200)


CASES = {
    "0a one stop of 470 s on open track": two_stops(None, 73400.0, 0)[:-1 - len(go(C, 73700, 81200))] + go(C, 73400, 81200),
    "0b 170 s at rest 1 m inside the zone, no stop before": stop_and_stand(73533.0, 0),
    # lead 1 of the handoff: the sum starts again at a sample of a moving group within 3 m before a zone
    "1a two stops of 470 s, the group stays 130 m before the zone": two_stops(None, 73400.0),
    "1b two stops, the second one 2 m before the zone, no sample between": two_stops(None),
    "1c the same with a sample of the group 2.5 m before the zone": two_stops(73529.5),
    "1d the same with that sample 3.1 m before the zone": two_stops(73528.9),
    "1e the same with that sample 0.5 m inside the zone": two_stops(73532.5, 73531.9),
    "1f a stop of 470 s, then 170 s at rest 2 m before the zone": stop_and_stand(73530.0),
    "1g a stop of 470 s, then 170 s at rest 3.1 m before the zone": stop_and_stand(73528.9),
    "1h a stop of 470 s, then 170 s at rest 1 m inside the zone": stop_and_stand(73533.0),
    # the same band on its own, and at the far edge of the zone
    "2a 170 s at rest 2 m before the zone, no stop before": stop_and_stand(73530.0, 0),
    "2b 170 s at rest 2 m after the zone's end, then a stop of 470 s": go(C, 71300, 74230) + rest(C, 74380.0, 170)
    + go(C, 74530, 75990) + at(C, 76000) + rest(C, 76000, 460) + go(C, 76000, 81200),
    "2c 170 s at rest 3.1 m after the zone's end, then a stop of 470 s": go(C, 71300, 74230) + rest(C, 74381.1, 170)
    + go(C, 74530, 75990) + at(C, 76000) + rest(C, 76000, 460) + go(C, 76000, 81200),
}


def main():
    with psycopg.connect(DSN, autocommit=True) as conn:
        for name, rows in CASES.items():
            if ONLY in name:
                print(name)
                print("   database, exact:", exact(conn, rows))
                print("   database, wire :", wire(conn, rows))
                print("   filter         :", filtered([*rows, *AFTER], BEFORE))


if __name__ == "__main__":
    main()
