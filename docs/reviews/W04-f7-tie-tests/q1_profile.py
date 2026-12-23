"""Question 1, the profile: what does the new F7 step 6 publish that the old one did not?

Part 1, the 4,000 generated cases of /tmp/rm-seeds (made by the new model): every case whose
expected legs report F7 is run again with the old profile. Compared: legs, station pairs, which
ticks are published, the non-extrapolated samples, and for every extrapolated tick whether the
new position is at least as near the F7 station as the old one.

Part 2, a gap in the ticks before the profile ends (the one effect SPEC.md's change list
names): a train from the airport to Navon, no fix from km 36.66, ticks every 5 s up to
`gap` seconds before D, then none until 30 s after D.

  ... q1_profile.py seeds | gap
"""
import multiprocessing
import sys

import kit
from privacy_ref.synth import Ticks

A1, AIRPORT_M, LAST_FIX_M, NAVON_M = "a1", 10942.0, 36663.0, 53899.0
UNDER = {"jerusalem-navon": (A1, 53899.0), "ben-gurion-airport": (A1, 10942.0), "modiin-center": ("modiin", 6913.0)}


def one(path):
    c = kit.decode_case(path.read_text())
    exp = c["expected"]
    if not any("f7_end" in g or "f7_start" in g for g in exp["legs"]):
        return None
    with kit.patched(profile=kit.old_profile):
        old = kit.run(c["recording"], c["case"]["geometry"])
    out = {"id": c["case"]["case_id"], "same": old == exp}
    out["legs"] = old["legs"] == exp["legs"]
    out["pairs"] = [p[:2] for p in kit.pairs(old)] == [p[:2] for p in kit.pairs(exp)]
    po, pn = kit.published(old), kit.published(exp)
    out["new_only"] = sorted(set(pn) - set(po))
    out["old_only"] = sorted(set(po) - set(pn))
    out["real_differs"] = any(po[k] != pn[k] for k in set(po) & set(pn) if pn[k][0] != "extrapolated")
    out["source_differs"] = any(po[k][0] != pn[k][0] for k in set(po) & set(pn))
    # every extrapolated tick: the new place is at least as near the station
    farther = moved = 0
    stations = {r["samples"][0]["tick"]: r["from_station"] for r in exp["rides"]}
    stations.update({r["samples"][-1]["tick"]: r["to_station"] for r in exp["rides"]})
    for r in exp["rides"]:
        for end, name in ((0, r["from_station"]), (-1, r["to_station"])):
            if r["samples"][end]["loc_source"] != "extrapolated":
                continue
            line, m_st = UNDER[name]
            ss = r["samples"] if end == 0 else r["samples"][::-1]
            for s in ss:
                if s["loc_source"] != "extrapolated":
                    break
                if s["tick"] in po and s["line"] == line == po[s["tick"]][1]:
                    d_new, d_old = abs(s["m"] - m_st), abs(po[s["tick"]][2] - m_st)
                    moved += d_new != d_old
                    farther += d_new > d_old + 0.011
    out["farther"], out["moved"] = farther, moved
    out["new_extr"] = sum(v[0] == "extrapolated" for v in pn.values())
    out["old_extr"] = sum(v[0] == "extrapolated" for v in po.values())
    return out


def seeds():
    paths = kit.seed_paths()
    with multiprocessing.Pool(4) as pool:
        rows = [r for r in pool.imap_unordered(one, paths, chunksize=20) if r]
    print(f"{len(paths)} case files, {len(rows)} with F7 in a leg")
    print("identical with the old profile:", sum(r["same"] for r in rows))
    print("legs differ:", sum(not r["legs"] for r in rows), " station pairs differ:", sum(not r["pairs"] for r in rows))
    print("a gps or interpolated sample differs:", sum(r["real_differs"] for r in rows),
          " a tick changes its loc_source:", sum(r["source_differs"] for r in rows))
    new_only = [r for r in rows if r["new_only"]]
    old_only = [r for r in rows if r["old_only"]]
    print("cases where the new profile publishes a tick the old did not:", len(new_only),
          [(r["id"], len(r["new_only"])) for r in new_only][:10])
    print("cases where it publishes fewer ticks:", len(old_only), "ticks:", sum(len(r["old_only"]) for r in old_only))
    print("extrapolated ticks moved:", sum(r["moved"] for r in rows), " farther from the station than before:",
          sum(r["farther"] for r in rows))
    print("extrapolated samples, old and new:", sum(r["old_extr"] for r in rows), sum(r["new_extr"] for r in rows))


def trace(v, gap, after=30, tail=30):
    b = kit.bundle()
    tk = Ticks(b)
    tk.dwell(A1, AIRPORT_M, 12, 6.0)
    tk.ride(A1, AIRPORT_M + v * 5, LAST_FIX_M, v, 6.0)
    f = len(tk.ticks) - 1
    while "fix" not in tk.ticks[f] or kit.bundle().by_id[A1].tunnel_interior(0, 0) and False:
        f -= 1
    dist = NAVON_M - kit.bundle().nearest(tk.ticks[f]["fix"]["lat"], tk.ticks[f]["fix"]["lon"])[2]
    D = dist / v + v
    t_f = tk.ticks[f]["t_ms"]
    while (tk.t + 5000 - t_f) / 1000.0 <= D - gap:
        tk.none()
    tk.none(gap_ms=int(round((D + after) * 1000)) - (tk.t - t_f))
    tk.none(tail)
    return tk.recording(kit.GEOM), D


def gap():
    print("v m/s, gap s before D | old: rides, extrapolated samples | new: rides, extrapolated samples")
    for v in (9.0, 12.0, 16.0, 25.0, 40.0):
        for g in (0, 20, 45, 55, 70, 85, 100, 150):
            rec, D = trace(v, g)
            with kit.patched(profile=kit.old_profile):
                old = kit.run(rec)
            new = kit.run(rec)
            def show(r):
                return [p[:2] for p in kit.pairs(r)], sum(x[0] == "extrapolated" for x in kit.published(r).values())
            real_same = {k: x for k, x in kit.published(old).items() if x[0] != "extrapolated"} == \
                {k: x for k, x in kit.published(new).items() if x[0] != "extrapolated"}
            mark = "" if show(old)[0] == show(new)[0] else "  <-- station pair differs"
            print(f"{v:4.0f} {g:4d} D {D:6.1f} | {show(old)} | {show(new)} | gps samples same: {real_same}{mark}")


if __name__ == "__main__":
    {"seeds": seeds, "gap": gap}[sys.argv[1]]()
