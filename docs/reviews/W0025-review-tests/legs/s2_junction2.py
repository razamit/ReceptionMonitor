"""S2: how long the stand at the junction may be before the soft check C4 holds the ride back (a stop there is a run
of steps under 0.5 m/s by straight distance, longer than 1,200 s). Geometry 2026-12-20.3. Rolled back."""
import json, psycopg, s2_finish as f
from geo import DSN
A = (32.46576, 34.94413)                                # a bundle position, 21 m along `east`; `coast` kept too, 42 m apart by track
B1, B2 = (32.46579, 34.94415), (32.46576, 34.94413)    # two bundle positions on `east`, 3.8 m apart, pairs 34.4 and 42.0 m
def smp(k, p):
    return dict(t_offset_s=5 * k, loc_source="gps", lat=p[0], lon=p[1], speed_mps=0, accuracy_m=8, rat="LTE",
                in_service=True, data_state="connected", transport="cellular")
def ride(c, mid, m0=76260, m1=76540, first=74400, last=81200):
    out, t = [], 0
    for part in (f.wire(c, f.train(first, m0)), mid, f.wire(c, f.train(m1, last))):
        t0 = t
        for s in part:
            s = dict(s); s["t_offset_s"] = t0 + s["t_offset_s"]; out.append(s); t = s["t_offset_s"] + 5
    return out
if __name__ == "__main__":
  with psycopg.connect(DSN) as c:
      c.execute("insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint)")
      f.V = "2026-12-20.3"
      cases = [
        ("1,195 s at one position at the junction, speed 0", ride(c, [smp(k, A) for k in range(239)])),
        ("1,205 s", ride(c, [smp(k, A) for k in range(241)])),
        ("3,000 s to and fro between two positions 3.8 m apart at the junction, speed 0", ride(c, [smp(k, (B1, B2)[k % 2]) for k in range(600)])),
        ("finding 1 again: 2,000 s at one position 1.5 m inside Caesarea's zone", ride(c,
            f.wire(c, f.stand(73533.5, 2000, 0)), 73533.5, 73533.5, 71300, 81200)),
        ("finding 1 again: 1,195 s there", ride(c, f.wire(c, f.stand(73533.5, 1195, 0)), 73533.5, 73533.5, 71300, 81200)),
      ]
      for n, (name, s) in enumerate(cases, 1):
          p = c.execute("select app.leg_recheck(%s, p), app.slow_stretch_s(%s, p) from (select app.ride_positions(%s, %s::jsonb) p) x", (f.V, f.V, f.V, json.dumps(s))).fetchone()
          print(name, ": leg_recheck", p[0], "slow stretch", p[1], "samples", len(s))
          rid, r = f.send(c, n, s); f.state(c, rid)
      c.rollback()
