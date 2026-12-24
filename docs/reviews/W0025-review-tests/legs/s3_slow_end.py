"""S3: ingest_gen/slow_end.py on made-up samples, each one a stretch that is not the accepted slow end but one
detail. A judge that took any of them would wave through more than the limit of 2026-12-24 allows."""
import os, pathlib, sys
REPO = os.environ.get("RM_REPO") or str(pathlib.Path(__file__).resolve().parents[4])
sys.path.insert(0, f"{REPO}/tools/ingest_ref")
from ingest_gen.slow_end import slow_end_s
def ride(tail, fix_speed=20, n=6):
    s = [{"t_offset_s": 5 * i, "loc_source": "gps", "speed_mps": 25} for i in range(n)]
    s[-1]["speed_mps"] = fix_speed
    t = s[-1]["t_offset_s"]
    for dt, src in tail:
        t += dt; s.append({"t_offset_s": t, "loc_source": src, "speed_mps": None})
    return s
def end(s, k): return list(range(len(s) - k - 1, len(s)))
I, G, X = "interpolated", "gps", "extrapolated"
cases = [
  ("15 s of interpolated samples after a fast last fix", ride([(5, I), (5, I), (5, I)]), 3, 15),
  ("16 s", ride([(5, I), (5, I), (6, I)]), 3, None),
  ("a gps sample among them", ride([(5, I), (5, G), (5, I)]), 3, None),
  ("an extrapolated sample among them", ride([(5, I), (5, X)]), 2, None),
  ("the fix is slow", ride([(5, I), (5, I)], fix_speed=7.9), 2, None),
  ("the fix has no speed", ride([(5, I), (5, I)], fix_speed=None), 2, None),
  ("the fix is interpolated", ride([(5, I), (5, I), (5, I)]), 2, None),
]
for name, s, k, want in cases:
    got = slow_end_s(s, end(s, k))
    print(f"{'ok  ' if got == want else 'DIFF'} {name}: {got}")
s = ride([(5, I), (5, I)])
print("ok  " if slow_end_s(s, [3, 4, 5]) is None else "DIFF", "a stretch in the middle of the ride:", slow_end_s(s, [3, 4, 5]))
print("ok  " if slow_end_s(s, [5, 7]) is None else "DIFF", "a stretch with a hole:", slow_end_s(s, [5, 7]))
m = [dict(x, t_offset_s=100 - x["t_offset_s"]) for x in reversed(s)]
print("ok  " if slow_end_s(m, [0, 1, 2]) == 10 else "DIFF", "the same at the start of the ride:", slow_end_s(m, [0, 1, 2]))
