"""Planted fault, rolled back: in rule C a step inside a station counts as good also above 15 s.
Ride 1 of s1_rides.py must then pass, and be refused by C on the migration as committed."""
import re, psycopg
from geo import DSN
from dbrun import run
REPO = str(__import__("pathlib").Path(__file__).resolve().parents[4])
V = "2026-12-20.3"
sql = open(f"{REPO}/supabase/migrations/20261223300300_w0025_recheck_legs.sql").read()
fn = re.search(r"create function app\.leg_recheck.*?\n\$\$;\n", sql, re.S).group(0).replace("create function", "create or replace function")
old = "(k.inside and k.d <= max_gap)"
assert fn.count(old) == 1
def s(t, m, v=30.0): return {"t": t, "src": "gps", "v": v, "lines": ["coast"], "ms": [float(m)]}
def train(t, m0, m1):
    out = []; m = m0
    while m < m1: out.append(s(t, m)); t += 5; m += 150
    return out, t
a, t = train(0, 71300, 73600)
b, _ = train(t + 37, 74000, 81200)
ride = a + [s(t, 73700, 0.0), s(t + 16, 73815, 0.0), s(t + 32, 73930, 0.0)] + b
conn = psycopg.connect(DSN, autocommit=False)
print("as committed:", run(conn, V, ride))
conn.execute(fn.replace(old, "(k.inside)"))
print("with the fault:", run(conn, V, ride))
conn.rollback()
print("after rollback:", run(conn, V, ride))
conn.rollback()
