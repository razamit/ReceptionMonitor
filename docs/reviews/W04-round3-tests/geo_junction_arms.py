"""W04 round 3 review, geometry check G2: the junction table.

For every junction entry: the sign of SPEC.md "Junction sign" computed here from the raw
bundle JSON (not through the model), the cosine of the angle between the two lines, the
cosine with a 5 m and a 500 m window, and for each side how far the two lines stay within
100 m of each other ("arm": the turn-off rule can only fire beyond that distance).
It also lists the stations with a zone inside an arm or within 1 km of the junction.

Run: tools/privacy_ref/.venv/bin/python docs/reviews/W04-round3-tests/geo_junction_arms.py
"""
import json
import math

from rt import BUNDLE, GEOM, RAW, REPO
from privacy_ref.geo import scales

J = json.loads((REPO / "schema" / "geometry" / GEOM / "phone_bundle.json").read_text())
LINES = {l["id"]: l for l in J["lines"]}


def point(line_id, m):
    v = LINES[line_id]["v"]
    m = min(max(m, v[0][2]), v[-1][2])
    for k in range(len(v) - 1):
        if v[k][2] <= m <= v[k + 1][2]:
            span = v[k + 1][2] - v[k][2]
            t = 0.0 if span == 0 else (m - v[k][2]) / span
            return v[k][1] + t * (v[k + 1][1] - v[k][1]), v[k][0] + t * (v[k + 1][0] - v[k][0])


def way(line_id, m, kx, ky, w):
    (la1, lo1), (la2, lo2) = point(line_id, m - w), point(line_id, m + w)
    return (lo2 - lo1) * kx, (la2 - la1) * ky


def cosine(a, am, b, bm, w=50.0):
    kx, ky = scales(point(a, am)[0])
    (ax, ay), (bx, by) = way(a, am, kx, ky, w), way(b, bm, kx, ky, w)
    return (ax * bx + ay * by) / (math.hypot(ax, ay) * math.hypot(bx, by))


def arm(a, am, b, direction, limit=100.0, step=10.0, far=6000.0):
    """How far line a runs from the junction, in `direction` of its m, within `limit` of line b."""
    s = 0.0
    la = LINES[a]["length_m"]
    while s < far:
        m = am + direction * (s + step)
        if m < 0 or m > la:
            return s, True
        d, _ = RAW.by_id[b].distance(*point(a, m))
        if d > limit:
            return s, False
        s += step
    return s, False


def main():
    print("junction | sign (model) | cos 50 m | cos 5 m | cos 500 m | arms: metres each line stays within 100 m of the other")
    for j in J["junctions"]:
        a, am, b, bm = j["a"], float(j["a_m"]), j["b"], float(j["b_m"])
        c = cosine(a, am, b, bm)
        mine = 1 if c >= 0 else -1
        model = RAW.junction_sign(a, am, b, bm)
        rev = RAW.junction_sign(b, bm, a, am)
        arms = []
        for da in (1, -1):
            sa, end_a = arm(a, am, b, da)
            if sa >= 30:
                db = da * mine
                sb, end_b = arm(b, bm, a, db)
                arms.append(f"{a} {'up' if da > 0 else 'down'} {sa:.0f} m{'(end)' if end_a else ''} / "
                            f"{b} {'up' if db > 0 else 'down'} {sb:.0f} m{'(end)' if end_b else ''}")
        flag = "" if mine == model == rev else "  SIGN MISMATCH"
        print(f"{a} {am:.0f} / {b} {bm:.0f} | {mine:+d} ({model:+d}, reversed {rev:+d}) | {c:+.3f} | "
              f"{cosine(a, am, b, bm, 5.0):+.3f} | {cosine(a, am, b, bm, 500.0):+.3f} | {'; '.join(arms) or 'none'}{flag}")
        for st in BUNDLE.stations:
            for on in st.on:
                for line, m in ((a, am), (b, bm)):
                    if on["line"] == line and min(abs(on["zone_m"][0] - m), abs(on["zone_m"][1] - m), abs(on["m"] - m)) < 1000:
                        other = b if line == a else a
                        d = RAW.by_id[other].distance(*point(line, on["m"]))[0]
                        print(f"      station {st.id} on {line} m {on['m']:.0f} zone {on['zone_m'][0]:.0f}-{on['zone_m'][1]:.0f}: "
                              f"platform point {d:.0f} m from line {other}")


if __name__ == "__main__":
    main()
