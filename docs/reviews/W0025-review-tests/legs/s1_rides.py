"""S1 rides on exact positions, geometry 2026-12-20.3, line coast. Caesarea's zone is 73532 to 74378 m."""
import psycopg
from geo import Geo, DSN
from mymodel import Model
from dbrun import run
V = "2026-12-20.3"
conn = psycopg.connect(DSN, autocommit=True)
model = Model(Geo(V, conn))
def s(t, m, v=30.0, src="gps"): return {"t": t, "src": src, "v": v if src == "gps" else None, "lines": ["coast"], "ms": [float(m)]}
def train(t, m0, m1, dt=5, mps=30.0):
    out = []; m = m0
    while m < m1: out.append(s(t, m)); t += dt; m += mps * dt
    return out, t
def show(name, ride):
    print(name, "| database", run(conn, V, ride), "| reviewer's model", model.check(ride))
# 1. the open point: two steps of 16 s and 115 m, both inside Caesarea's zone, between two groups
a, t = train(0, 71300, 73600)
ride = a + [s(t, 73700, 0.0), s(t + 16, 73815, 0.0), s(t + 32, 73930, 0.0)]
b, _ = train(t + 37, 74000, 81200); show("1 two steps of 16 s, 115 m each, in a zone", ride + b)
ride = a + [s(t, 73700, 0.0), s(t + 16, 73815, 0.0)]
b, _ = train(t + 21, 73900, 81200); show("1b one such step", ride + b)
# 2. a stand of 2,000 s, 1.5 m inside the zone's edge (touched by the grown zone, not held by the shrunk one)
for name, m in (("2 stand 2000 s at zone start + 1.5 m", 73533.5), ("2b at zone start - 1.5 m", 73530.5),
                ("2c at zone start + 3.5 m", 73535.5), ("2d at zone start - 3.5 m", 73528.5)):
    a, t = train(0, 71300, 73500)
    mid = [s(t + 5 * k, m, 0.0) for k in range(401)]
    b, _ = train(t + 2005, 73600, 81200); show(name, a + mid + b)
