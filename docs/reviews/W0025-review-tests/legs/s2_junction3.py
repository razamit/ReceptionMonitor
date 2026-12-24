"""S2: a stand at a bundle position whose two kept positions lie 35.1 m apart (on `coast`, 17 m after the switch).
Rule C cannot call it slow, rule G can: 600 s is the cap. Geometry 2026-12-20.3. Rolled back."""
import json, psycopg, s2_finish as f
from s2_junction2 import smp, ride
from geo import DSN
P = (32.46581, 34.94411)
with psycopg.connect(DSN) as c:
    c.execute("insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint)")
    f.V = "2026-12-20.3"
    for n, sec in enumerate((595, 610), 1):
        s = ride(c, [smp(k, P) for k in range(sec // 5)])
        p = c.execute("select app.leg_recheck(%s, p), app.slow_stretch_s(%s, p) from (select app.ride_positions(%s, %s::jsonb) p) x", (f.V, f.V, f.V, json.dumps(s))).fetchone()
        print(sec, "s at the position: leg_recheck", p[0], "slow stretch", p[1])
        rid, r = f.send(c, n, s); f.state(c, rid)
    c.rollback()
