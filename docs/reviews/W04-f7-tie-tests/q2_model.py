"""Question 2 in the whole model: F7 runs that the real bundle cannot make.

On the real bundle no F7 path crosses a junction (Navon, Modiin Center and the airport are each
reached along one line), so no stored case on it walks a profile over two lines. Here: the
synthetic straight bundle with an underground station V on line t, 4 km past the junction with
line s at km 20, and a tunnel on t from 800 m. A train comes along s from either side (rising
and falling m), arrives at V or leaves it, with the usual 5 s ticks, with one tick only in the
stretch, with Stop at once (the fit) and with ticks that are not whole seconds.

For every run the script takes v, D and dist from the model's debug output and checks each
published extrapolated sample against the profile derived in q2_profile.py (mine): its metres
from F along s to the junction and then along t.
"""
import kit
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.properties import check_invariants, f7_failures
from privacy_ref.synth import Ticks, straight_bundle
from q2_profile import A, mine

JUNCTION, V_M = 20000.0, 4000.0


def bundle():
    b = straight_bundle("synthetic.q2")
    t = next(x for x in b["lines"] if x["id"] == "t")
    t["tunnels_m"] = [[800.0, t["length_m"]]]
    b["stations"].append({"id": "V", "he": "V", "en": "V", "underground": True,
                          "on": [{"line": "t", "m": V_M, "zone_m": [V_M - 400, V_M + 400]}]})
    return Bundle.from_json(b)


B = bundle()


def trace(side, leaving, stretch_ticks, step_ms=5000, v=20.0):
    """side +1: from D (km 7) up to km 19; -1: from B (km 30) down to km 21."""
    start, last = (7000.0, 19000.0) if side > 0 else (30000.0, 21000.0)
    tk = Ticks(B, step_ms)
    tk.dwell("s", start, 6, 5.0)
    tk.ride("s", start + side * v * step_ms / 1000, last, v, 5.0)
    tk.none(stretch_ticks)
    if leaving:  # the same recording backwards in time
        end = tk.ticks[-1]["t_ms"]
        ticks = []
        for t in reversed(tk.ticks):
            fix = {"fix": dict(t["fix"], fix_t_ms=end - t["t_ms"])} if "fix" in t else {}
            ticks.append({"t_ms": end - t["t_ms"], **fix})
        tk.ticks = ticks
    return tk.recording("synthetic.q2")


def check(name, rec, side, leaving):
    debug = []
    r = filter_recording(rec, B, kit.PARAMS, None, debug)
    bad = check_invariants(rec, B, kit.PARAMS, r) + f7_failures(debug)
    if len(r["rides"]) != 1 or not debug[0]["f7"]:
        print(f"{name}: no F7 ride, legs {r['legs']}")
        return
    ride, run = r["rides"][0], debug[0]["f7"][0]
    v, D, dist = run["v"], run["D"], run["dist"]
    ss = ride["samples"]
    ext = [s for s in ss if s["loc_source"] == "extrapolated"]
    f = ss[len(ext)] if leaving else ss[-len(ext) - 1]
    t_f = rec["ticks"][f["tick"]]["t_ms"]
    to_junction = abs(JUNCTION - f["m"])
    worst, lines = 0.0, set()
    for s in ext:
        tau = abs(rec["ticks"][s["tick"]]["t_ms"] - t_f) / 1000.0
        d = mine(tau, dist, v, A, D)
        got = abs(s["m"] - f["m"]) if s["line"] == "s" else to_junction + s["m"]  # metres from F along the path
        lines.add(s["line"])
        worst = max(worst, abs(got - d))
    mode = [g.get("f7_start", g.get("f7_end")) for g in r["legs"] if "f7_start" in g or "f7_end" in g]
    print(f"{name}: {ride['from_station']} to {ride['to_station']}, {mode[0]['mode']}, v {v:.2f}, D {D:.2f}, dist {dist:.1f}, "
          f"{len(ext)} extrapolated on {sorted(lines)}, worst {worst:.3f} m, failures {bad}")


if __name__ == "__main__":
    for side in (1, -1):
        for leaving in (False, True):
            word = ("from below" if side > 0 else "from above") + (", leaving" if leaving else ", arriving")
            check(f"{word}, 5 s ticks", trace(side, leaving, 80), side, leaving)
            check(f"{word}, Stop at once (fit)", trace(side, leaving, 44), side, leaving)
            check(f"{word}, 4.7 s ticks", trace(side, leaving, 80, step_ms=4700), side, leaving)
    # one tick only in the stretch: 150 s after F, then nothing
    tk = Ticks(B)
    tk.dwell("s", 7000.0, 6, 5.0)
    tk.ride("s", 7100.0, 19000.0, 20.0, 5.0)
    tk.none(gap_ms=150000)
    check("one tick 150 s after F (fit)", tk.recording("synthetic.q2"), 1, False)
