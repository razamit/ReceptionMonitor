"""S2: the same samples with two geometry versions in the header. On 2026-12-20.1 the ride starts 200 m after
Tel Aviv University's zone; on 2026-12-20.3 the carried zone on `ayalon` (0 to 328 m) holds its first samples."""
import psycopg, s2_finish as f
from geo import DSN
with psycopg.connect(DSN) as c:
    c.execute("insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint)")
    f.V = "2026-12-20.1"
    s = f.wire(c, f.go(200, 5360, 30, 30, line="ayalon"))
    for n, v in enumerate(["2026-12-20.1", "2026-12-20.3", "2026-12-20.2"], 1):
        f.V = v
        print("header", v)
        rid, r = f.send(c, n, s)
        f.state(c, rid)
    c.rollback()
