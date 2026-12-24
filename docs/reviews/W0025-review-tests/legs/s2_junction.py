"""S2: a stand of 2,000 s outside every station, at a position that keeps two lines (the junction of `coast` and
`east`, 25 m after the switch, 2.3 km after Caesarea's zone). Sent through the RPCs on two geometry versions, with
the same stand 100 m earlier, on one line, beside it. Rolled back."""
import json, psycopg, s2_finish as f
from geo import DSN
LAT, LON = 32.46576, 34.94413           # a bundle position: 21 m along `east`, and on `coast` at 76,389 m, 42 m apart by track
def ride(c, stand_rows):
    a = f.wire(c, f.train(74400, 76260))
    b = f.wire(c, f.train(76540, 81200))
    out, t = [], 0
    for part in (a, stand_rows, b):
        t0 = t
        for s in part:
            s = dict(s); s["t_offset_s"] = t0 + s["t_offset_s"]; out.append(s); t = s["t_offset_s"] + 5
    return out
def stand_at(lat, lon, seconds):
    return [dict(t_offset_s=5 * k, loc_source="gps", lat=lat, lon=lon, speed_mps=0, accuracy_m=8, rat="LTE",
                 in_service=True, data_state="connected", transport="cellular") for k in range(seconds // 5)]
with psycopg.connect(DSN) as c:
    c.execute("insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint)")
    n = 0
    for v in ("2026-12-20.3", "2026-12-20.1"):
        f.V = v
        print("geometry", v)
        k = c.execute("select array_agg(line_id order by d), array_agg(round(m::numeric, 1) order by d) from app.track_candidates(%s, %s, %s)", (v, LAT, LON)).fetchone()
        print("  the position keeps", k)
        s = ride(c, stand_at(LAT, LON, 2000))
        p = c.execute("select app.leg_recheck(%s, p), app.slow_stretch_s(%s, p) from (select app.ride_positions(%s, %s::jsonb) p) x", (v, v, v, json.dumps(s))).fetchone()
        print("  2,000 s at the junction, speed 0, every 5 s: leg_recheck", p[0], "slow stretch", p[1])
        n += 1; rid, r = f.send(c, n, s); f.state(c, rid)
        one = f.wire(c, [dict(line="coast", m=76290, v=0, src="gps", dt=5)])[0]
        s = ride(c, stand_at(one["lat"], one["lon"], 2000))
        p = c.execute("select app.leg_recheck(%s, p), app.slow_stretch_s(%s, p) from (select app.ride_positions(%s, %s::jsonb) p) x", (v, v, v, json.dumps(s))).fetchone()
        print("  the same 100 m earlier, on one line: leg_recheck", p[0], "slow stretch", p[1])
        n += 1; rid, r = f.send(c, n, s); f.state(c, rid)
    c.rollback()
