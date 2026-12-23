"""M1, invariant 7 against the filter: does a ride the filter keeps always pass the server's
C7 (SPEC.md section 5)? The filter judges slow by the speed field of the fixes (F4), C7 by
the positions of the samples. A train that crawls just under 8 m/s by position while its
speed field reads 8 m/s or more part of the time is the case where the two differ.

  <venv python> docs/reviews/W04-round3-tests/c7_crawl.py

Atlit to Binyamina on the coast line (19.7 km of open track between the zones): 30 m/s,
then a crawl of `seconds` at `v_pos` by position, then 30 m/s on. The speed field of the
crawl follows `pattern`, one value per tick. Prints the rides, the longest slow stretch
as C7 measures it and what the model's invariant check says.
"""
from __future__ import annotations

import rt
from privacy_ref.properties import check_invariants, slow_stretch_s

LINE = "coast"
ATLIT, BINYAMINA = 50100.0, 70740.0  # both inside their station's zone


def trace(seconds, v_pos, pattern):
    ticks, m = [], ATLIT

    def fix(speed):
        lat, lon = rt.offset_point(LINE, m, 3.0)
        t = len(ticks) * 5000
        ticks.append({"t_ms": t, "fix": {"lat": lat, "lon": lon, "acc_m": 8.0, "fix_t_ms": t - 400,
                                         "speed_mps": speed, "mock": False}})

    for _ in range(12):
        fix(0.0)
    while m < 56000.0:
        m += 150.0
        fix(30.0)
    for k in range(seconds // 5):
        m += v_pos * 5
        fix(pattern[k % len(pattern)])
    while m < BINYAMINA - 150.0:
        m += 150.0
        fix(30.0)
    m = BINYAMINA
    for _ in range(12):
        fix(0.0)
    return {"filter_version": rt.PARAMS["filter"]["filter_version"], "geom_version": rt.GEOM,
            "wall_ms_at_t0": rt.T0_WALL_MS, "ticks": ticks}


def main():
    cap = rt.PARAMS["server_checks"]["c7_max_slow_stretch_s"]
    print(f"C7 cap {cap} s")
    for name, v_pos, pattern in (("speed field 8.2 throughout, position 7.9 m/s", 7.9, (8.2,)),
                                 ("three ticks 8.2 and one 7.9, position 7.9 m/s", 7.9, (8.2, 8.2, 8.2, 7.9)),
                                 ("three ticks 8.1 and one 7.9, position 7.95 m/s", 7.95, (8.1, 8.1, 8.1, 7.9)),
                                 ("speed field 7.9 throughout (plain track stop)", 7.9, (7.9,))):
        for seconds in (400, 600, 700, 900, 960, 1200):
            rec = trace(seconds, v_pos, pattern)
            res = rt.run_filter(rec)
            slow = [slow_stretch_s(r["samples"], rt.BUNDLE, rt.PARAMS["filter"]) for r in res["rides"]]
            bad = check_invariants(rec, rt.RAW, rt.PARAMS, res)
            print(f"{name:52} crawl {seconds:5} s: rides {rt.pairs(res)} legs {len(res['legs'])} "
                  f"slow stretch {slow} invariants {bad if bad else 'ok'}")


if __name__ == "__main__":
    main()
