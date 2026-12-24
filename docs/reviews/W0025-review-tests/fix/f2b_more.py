"""Review of the zone edge fix (ticket 0050), the rest of F2b: lead 2 at Ashkelon, the ride's own end
stations, Kiryat Motzkin and Kiryat Haim, rule S, rule J beside the switch, the rides that stand for
findings 5 and 6 in the unchanged filter, a few rides through rpc.ingest_chunk and rpc.finish_ride, and
what the finish answers when app.finish_check raises.

    python f2b_more.py <repository root> <database url> [name of a case, or a part of it | rpc | raise]

It uses the row builders and the three answers (exact, wire, filtered) of f2b_hostile.py. Nothing is
left in the database: the RPC runs are one transaction that is rolled back.
"""
import json
import math
import sys

import f2b_hostile as h
from f2b_hostile import C, G, GPS, V, at, exact, go, rest, timed, wire
from privacy_ref.model import filter_recording

import psycopg

ONLY = sys.argv[3] if len(sys.argv) > 3 else ""
E = 73532.0  # the start of Caesarea's zone on coast; it ends at 74,378 m
A, NW = "ayalon", "negev-west"


def published(rows, lead=(), tail=()):
    """The filter's rides of a recording with a fix per gps row. Returns (text, rides that hold a row
    of the case). lead and tail are rows before and after the case, for the filter only."""
    ticks = []
    for t, line, m, v, src in timed([*lead, *rows, *tail]):
        tick = {"t_ms": t * 1000}
        if src == GPS:
            lat, lon = G.latlon((line, m))
            tick["fix"] = {"lat": lat, "lon": lon, "acc_m": 8.0, "fix_t_ms": t * 1000, "mock": False}
            if v is not None:
                tick["fix"]["speed_mps"] = float(v)
        ticks.append(tick)
    rec = {"filter_version": 1, "geom_version": V, "wall_ms_at_t0": 1798000000000, "ticks": ticks}
    result = filter_recording(rec, G, h.PARAMS)
    first, last = len(lead), len(lead) + len(rows) - 1
    whole = ticks[last]["t_ms"] - ticks[first]["t_ms"]
    texts, rides = [], []
    for ride in result["rides"]:
        a, b = max(first, ride["samples"][0]["tick"]), min(last, ride["samples"][-1]["tick"])
        if b > a:
            share = (ticks[b]["t_ms"] - ticks[a]["t_ms"]) / whole
            texts.append(f"{share:4.0%} of the case in a ride {ride['from_station']} to {ride['to_station']}")
            rides.append(ride)
    return ("; ".join(texts) or "no ride: " + ",".join(leg["outcome"] for leg in result["legs"])), rides


# ---- findings 5 and 6: what the filter publishes with the same seconds --------------------------
def hop(m, to):
    """A moving group of three samples: at m, 42 m away, and at `to`."""
    return at(C, m) + at(C, min(m, to) - 42.0) + at(C, to)


def to_and_fro(stop_m, stand_m, rounds=2):
    """A stop of 470 s at stop_m and a stand of 175 s at stand_m, in turn, with a group of three fast
    samples between them that goes 42 m back and returns."""
    rows = go(C, 71300, stop_m) + at(C, stop_m)
    for _ in range(rounds):
        rows += rest(C, stop_m, 460) + hop(stop_m, stand_m) + rest(C, stand_m, 165) + hop(stand_m, stop_m)
    return rows + rest(C, stop_m, 460) + at(C, stop_m) + go(C, stop_m + 150, 81200)


# ---- lead 2: the junction of two lines inside Ashkelon's zone ------------------------------------
# ayalon ends at 54,221.9 m inside Ashkelon's zone (53,680 m to its end); negev-west starts there, in the
# zone to 311 m. Shrunk by 3 m neither the last 3 m of ayalon nor the first 3 m of negev-west is in it.
# The ride comes from Ashdod (zone to 41,957 m on ayalon) and goes on to the next station of negev-west.
NEXT_NW = min(on["zone_m"][0] for st in G.stations for on in st.on if on["line"] == NW and on["zone_m"][0] > 311)
FROM_ASHDOD, TO_NEXT = go(A, 42080, 54220), go(NW, 150, NEXT_NW - 120)
ASH = (go(A, 41500, 42080), go(NW, NEXT_NW - 120, NEXT_NW + 500))  # for the filter only


def ashkelon(seconds, fast_ends=True, line=A, m=54220.0, group_m=54220.0):
    """Stands at m. fast_ends: the samples before and after the stand lie at group_m with a fast speed
    field, and `seconds` runs from the first of them to the last. Else the samples at rest alone."""
    if fast_ends:
        return FROM_ASHDOD + at(line, group_m) + rest(line, m, seconds - 10) + at(line, group_m) + TO_NEXT
    return FROM_ASHDOD + rest(line, m, seconds) + TO_NEXT


# ---- the ride's own end stations: from Hadera West down to the far edge of Caesarea's zone -----------
E2 = 74378.0
ENDS = (go(C, 81700, 81200), go(C, E2 - 148, 73967) + rest(C, 73967.0, 60) + go(C, 73967, 70700))  # for the filter only


def ends(m, seconds, fast=True, v=0.0):
    return go(C, 81200, m) + rest(C, m, seconds, v=v) + (at(C, m) if fast else [])


# ---- Kiryat Motzkin (19,963 to 20,808 m) and Kiryat Haim (21,015 to 21,855 m), from Akko ------------
FROM_AKKO = go(C, 9480, 20810)
KIRYAT = (go(C, 8960, 9480), go(C, 20960, 21416) + rest(C, 21416.0, 60) + go(C, 21416, 23383))  # for the filter only


# ---- rule S ---------------------------------------------------------------------------------------
def last_at_rest(m, v, dt=15):
    """Every sample fast, then one more at the same place `dt` s later with the speed field v."""
    return go(C, 81200, m) + at(C, m, dt=dt) + at(C, m, v=v)


# ---- rule J: coast and east after their switch (coast 76,364 m, east 0 m), on to Hadera East --------
TO_SWITCH, TO_HADERA_EAST = go(C, 71300, 76380), go("east", 180, 1960)
EAST = (h.BEFORE, go("east", 1960, 2700))  # for the filter only


def beside(mc, me, seconds, v=0.0):
    """A sample every 5 s, in turn on coast at mc and on east at me."""
    return TO_SWITCH + [(5, C if k % 2 == 0 else "east", mc if k % 2 == 0 else me, v, GPS) for k in range(seconds // 5 + 1)] + TO_HADERA_EAST


def ground(a, b):
    (la, lo), (lb, lob) = G.latlon(a), G.latlon(b)
    return math.hypot((la - lb) * 111320, (lo - lob) * 111320 * math.cos(math.radians(la)))


TAIL_HW = h.AFTER
CASES = {
    # name: (rows, lead for the filter, tail for the filter)
    "0c a stop of 470 s before the zone, through it at speed, a stop of 470 s after it":
        (go(C, 71300, 72990) + at(C, 73000) + rest(C, 73000, 460) + go(C, 73000, 75990) + at(C, 76000)
         + rest(C, 76000, 460) + go(C, 76000, 81200), h.BEFORE, TAIL_HW),
    "3a stops of 470 s and stands of 175 s in turn, all 2 m before the zone, hops of 42 m back":
        (to_and_fro(E - 2, E - 2), h.BEFORE, TAIL_HW),
    "3b the same with the stops 1 m before the zone and the stands 1 m inside it":
        (to_and_fro(E - 1, E + 1), h.BEFORE, TAIL_HW),
    "3d one stop of 470 s 1 m before the zone, a group that goes on 84 m, one stand of 175 s there":
        (go(C, 71300, E - 1) + at(C, E - 1) + rest(C, E - 1, 460) + at(C, E - 1) + at(C, E + 41) + at(C, E + 83)
         + rest(C, E + 83, 165) + go(C, E + 83, 81200), h.BEFORE, TAIL_HW),
    "L2a Ashkelon: 470 s at rest 1.9 m before the end of ayalon, fast speed fields at both ends there": (ashkelon(470), *ASH),
    "L2b the same, 485 s": (ashkelon(485), *ASH),
    "L2c the same, 470 s, the two fast samples 6.1 m before the end of ayalon": (ashkelon(470, group_m=54215.8), *ASH),
    "L2d the same place, 175 s at rest, no fast speed field at rest": (ashkelon(175, False), *ASH),
    "L2e the same place, 165 s at rest, no fast speed field at rest": (ashkelon(165, False), *ASH),
    "L2f the same, 470 s, on negev-west at 1 m": (ashkelon(470, line=NW, m=1.0, group_m=1.0), *ASH),
    "4a ends with 170 s at rest 2 m before the end station's zone": (ends(E2 + 2, 170, False), *ENDS),
    "4b the same, then a fast speed field at that place": (ends(E2 + 2, 170), *ENDS),
    "4c ends with 470 s at rest 2 m before the zone, then a fast speed field": (ends(E2 + 2, 460), *ENDS),
    "4d ends with 470 s at rest 2 m inside the end station's zone, then a fast speed field": (ends(E2 - 2, 460), *ENDS),
    "4e ends with 170 s at rest 3.1 m inside the zone, then a fast speed field": (ends(E2 - 3.1, 170), *ENDS),
    "4f ends with 485 s at rest 2 m before the zone, then a fast speed field": (ends(E2 + 2, 475), *ENDS),
    "4g ends with 170 s at rest 2 m inside the end station's zone, no fast speed field": (ends(E2 - 2, 170, False), *ENDS),
    "5a ends with 170 s at rest 2 m after Kiryat Motzkin's zone, 205 m before Kiryat Haim's": (FROM_AKKO + rest(C, 20810.0, 170), *KIRYAT),
    "5b the same, 185 s": (FROM_AKKO + rest(C, 20810.0, 185), *KIRYAT),
    "5c ends with 170 s at rest 100 m inside Kiryat Motzkin, a group, and 170 s 2 m before Kiryat Haim's zone":
        (go(C, 9480, 20708) + rest(C, 20708.0, 170) + go(C, 20708, 21013) + rest(C, 21013.0, 170), KIRYAT[0],
         go(C, 21160, 21416) + rest(C, 21416.0, 60) + go(C, 21416, 23383)),
    "5d ends with 470 s at rest 2 m after Kiryat Motzkin's zone, then a fast speed field": (FROM_AKKO + rest(C, 20810.0, 460) + at(C, 20810.0), *KIRYAT),
    "5e ends with 170 s at rest 90 m inside Kiryat Motzkin (point 3 of section 2)": (go(C, 9480, 20718) + rest(C, 20718.0, 170), *KIRYAT),
    "6a every sample fast, the last one 15 s later at the same place with speed 0, open track": (last_at_rest(E2 + 150, 0.0), *ENDS),
    "6b the same without a speed on the last sample": (last_at_rest(E2 + 150, None), *ENDS),
    "6c as 6a, 2 m before the end station's zone": (last_at_rest(E2 + 2, 0.0), *ENDS),
    "6d as 6c without a speed on the last sample": (last_at_rest(E2 + 2, None), *ENDS),
    "6e as 6b, the last sample 16 s later": (last_at_rest(E2 + 150, None, 16), *ENDS),
    "7a 1,000 s at rest on coast 76,380 m, which keeps two lines": (TO_SWITCH + rest(C, 76380.0, 1000) + TO_HADERA_EAST, *EAST),
    "7b 1,000 s in turn on coast 76,395 m and east 30 m, speed 0": (beside(76395.0, 30.0, 1000), *EAST),
    "7c the same without speeds": (beside(76395.0, 30.0, 1000, None), *EAST),
    "7d 1,000 s in turn on coast 76,380 m and east 15 m (each keeps both lines), speed 0": (beside(76380.0, 15.0, 1000), *EAST),
    "7e 1,000 s in turn on coast 76,395 m and coast 76,400 m, speed 0":
        (TO_SWITCH + [(5, C, 76395.0 + 5 * (k % 2), 0.0, GPS) for k in range(201)] + go(C, 76550, 81200), h.BEFORE, TAIL_HW),
    "7f 1,000 s in turn on coast 76,000 m and coast 76,045 m, plain track, speed 0":
        (go(C, 71300, 76000) + [(5, C, 76000.0 + 45 * (k % 2), 0.0, GPS) for k in range(201)] + go(C, 76150, 81200), h.BEFORE, TAIL_HW),
    "7g 1,000 s in turn on coast 76,000 m and coast 76,030 m, plain track, speed 0":
        (go(C, 71300, 76000) + [(5, C, 76000.0 + 30 * (k % 2), 0.0, GPS) for k in range(201)] + go(C, 76150, 81200), h.BEFORE, TAIL_HW),
}


def nearest_pair(conn):
    """The two places beside the switch, one on each line, that lie nearest on the ground and still pass C and G
    for 1,000 s of a sample every 5 s in turn, with speed 0."""
    best = None
    for k in range(0, 61):
        mc, me = 76364.0 + k, float(k)
        rows = beside(mc, me, 1000)
        answer = wire(conn, rows)
        if answer.startswith("passes"):
            d = ground((C, mc), ("east", me))
            if best is None or d < best[0]:
                best = (d, mc, me)
    return best


# ---- through the RPCs -----------------------------------------------------------------------------
RADIO = {"rat": "LTE", "in_service": True, "data_state": "connected", "transport": "cellular"}


def phone(rows):
    out = []
    for t, line, m, v, src in timed(rows):
        lat, lon = G.latlon((line, m))
        s = {"t_offset_s": t, "lat": round(lat, 5), "lon": round(lon, 5), "loc_source": src, **RADIO}
        if src == GPS:
            s["accuracy_m"] = 8
            if v is not None:
                s["speed_mps"] = v
        out.append(s)
    return out


def of_filter(ride):
    out, t0 = [], ride["samples"][0]["t_offset_s"]
    for s in ride["samples"]:
        row = {"t_offset_s": s["t_offset_s"] - t0, "lat": round(s["lat"], 5), "lon": round(s["lon"], 5), "loc_source": s["loc_source"], **RADIO}
        if s["loc_source"] == GPS:
            row.update({k: s[k] for k in ("accuracy_m", "speed_mps") if s.get(k) is not None})
        out.append(row)
    return out


def send(c, n, samples):
    rid, total = "00000000-0000-4000-8000-" + str(n).zfill(12), len(samples)
    for q in range((total - 1) // 500 + 1):
        body = dict(ride_id=rid, ride_secret="A" * 43, seq=q, samples=samples[q * 500:(q + 1) * 500])
        if q == 0:
            body["ride"] = dict(schema_version=1, geom_version=V, platform="android", app_version="1.0.0", os_version="16",
                                filter_version=1, budget_profile="light", consent_version=1, device_maker="samsung",
                                device_model="SM-S921B", operator_mccmnc="42502", operator_source="api", sim_mccmnc="42502",
                                roaming=False, multi_sim=False, started_hour="2027-01-05T06:00:00+02:00",
                                duration_s=samples[-1]["t_offset_s"], sample_count=total, test_bytes_down=0, test_bytes_up=0)
        r = c.execute("select rpc.ingest_chunk(%s::jsonb, pg_catalog.sha256(%s::bytea), false, 1000)",
                      (json.dumps(body), f"addr-{n}".encode())).fetchone()[0]
        if r["http"] != 200:
            return rid, total, f"chunk {q}: {r['http']} {json.dumps(r['body'], sort_keys=True)}"
    return rid, total, None


def finish(c, rid, total):
    return c.execute("select rpc.finish_ride(%s::jsonb)", (json.dumps(dict(ride_id=rid, ride_secret="A" * 43,
                     chunk_count=(total - 1) // 500 + 1, sample_count=total)),)).fetchone()[0]


def functions(c, samples):
    return h.answer(c, h.WIRE, [{k: v for k, v in s.items() if k not in RADIO} for s in samples])


def rpc(dsn):
    """Rides through rpc.ingest_chunk and rpc.finish_ride, beside the answer of the functions."""
    picks = [(name, phone(rows)) for name, rows in h.CASES.items() if name[:2] in ("0a", "0b", "1b", "1c", "1f", "1g", "1h", "2a", "2b", "2c")]
    picks += [(name, phone(rows)) for name, (rows, _, _) in CASES.items() if name[:2] in ("3a", "4a", "4c", "4d", "6a", "6b", "7a", "7b")
              or name[:3] in ("L2a", "L2b")]
    for name in ("0c", "3d", "4c", "L2e"):
        full = next(k for k in CASES if k.startswith(name))
        rows, lead, tail = CASES[full]
        for k, ride in enumerate(published(rows, lead, tail)[1]):
            picks.append((f"the filter's own ride {k + 1} of {name}, {ride['from_station']} to {ride['to_station']}", of_filter(ride)))
    for name in ("0a", "0b", "1h"):
        full = next(k for k in h.CASES if k.startswith(name))
        for k, ride in enumerate(published(h.CASES[full], h.BEFORE, h.AFTER)[1]):
            picks.append((f"the filter's own ride {k + 1} of {name}, {ride['from_station']} to {ride['to_station']}", of_filter(ride)))
    with psycopg.connect(dsn) as c:
        c.execute("delete from app.test_clock")
        c.execute("insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint)")
        differ = 0
        for n, (name, samples) in enumerate(picks, 1):
            by_functions = functions(c, samples)
            rid, total, err = send(c, n, samples)
            if err:
                print(f"{name}\n   {err}\n   functions: {by_functions}")
                continue
            r = finish(c, rid, total)
            row = c.execute("select status, from_station, to_station, quarantine_reasons from app.rides where ride_id = %s", (rid,)).fetchone()
            stub = c.execute("select kind, check_name from app.ride_stubs where ride_id = %s", (rid,)).fetchone()
            body = r["body"]
            passed = body.get("status") in ("accepted", "quarantined")
            same = passed == by_functions.startswith("passes") and (not passed or f"{row[1]} to {row[2]}" in by_functions)
            differ += not same
            print(f"{name}\n   finish   : {r['http']} {json.dumps(body, sort_keys=True)}; ride row {row}, stub {stub}\n"
                  f"   functions: {by_functions}\n   {'same answer' if same else 'DIFFERENT'}")
        print(f"{len(picks)} rides, {differ} where the finish and the functions differ")
        c.rollback()


def raises(dsn):
    """What rpc.finish_ride answers when a rule raises: app.leg_recheck replaced, in a transaction that is
    rolled back, by a function that divides by zero."""
    name = next(k for k in h.CASES if k.startswith("0a"))
    samples = phone(h.CASES[name])
    with psycopg.connect(dsn) as c:
        c.execute("delete from app.test_clock")
        c.execute("insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint)")
        rid, total, err = send(c, 1, samples)
        assert err is None, err
        before = c.execute("select status, finish_answer, from_station from app.rides where ride_id = %s", (rid,)).fetchone()
        sig = c.execute("select pg_get_function_identity_arguments(p.oid), pg_get_function_result(p.oid) from pg_proc p "
                        "join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'app' and p.proname = 'leg_recheck'").fetchone()
        print("app.leg_recheck(" + sig[0] + ") returns " + sig[1])
        c.execute("savepoint planted")
        c.execute("create or replace function app.leg_recheck(p_geom_version text, p_positions app.ride_position[], out failed text[], out stood text[]) "
                  "language plpgsql stable set search_path = '' as $$ begin failed := array[(1 / (cardinality(p_positions) - cardinality(p_positions)))::text]; end $$")
        try:
            c.execute("savepoint call")
            r = finish(c, rid, total)
            print("the finish answered", json.dumps(r, sort_keys=True))
        except psycopg.Error as e:
            print("the finish raises:", type(e).__name__, "sqlstate", e.sqlstate, "-", str(e).splitlines()[0])
            c.execute("rollback to savepoint call")
        after = c.execute("select status, finish_answer, from_station from app.rides where ride_id = %s", (rid,)).fetchone()
        stub = c.execute("select count(*) from app.ride_stubs where ride_id = %s", (rid,)).fetchone()[0]
        print("ride row before", before, "and after", after, "stubs", stub)
        c.execute("rollback to savepoint planted")
        r = finish(c, rid, total)
        print("with the real function again the same finish answers", r["http"], json.dumps(r["body"], sort_keys=True))
        c.rollback()


def main():
    dsn = sys.argv[2]
    if ONLY == "rpc":
        return rpc(dsn)
    if ONLY == "raise":
        return raises(dsn)
    print("ground distance: coast 76,395 m to east 30 m", round(ground((C, 76395.0), ("east", 30.0)), 1), "m; coast 76,380 m to east 15 m",
          round(ground((C, 76380.0), ("east", 15.0)), 1), "m")
    with psycopg.connect(dsn, autocommit=True) as conn:
        for name, (rows, lead, tail) in CASES.items():
            if ONLY in name:
                print(name)
                if not name.startswith(("L2", "7")):
                    print("   database, exact:", exact(conn, rows))
                print("   database, wire :", wire(conn, rows))
                print("   filter         :", published(rows, lead, tail)[0])
        if ONLY in "nearest":
            d, mc, me = nearest_pair(conn)
            print(f"nearest pair beside the switch that passes: coast {mc:,.0f} m and east {me:.0f} m, {d:.1f} m apart on the ground")


if __name__ == "__main__":
    main()
