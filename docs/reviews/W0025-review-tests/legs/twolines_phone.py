"""S2 scan, step 3: which of the positions that keep two lines can a phone upload? A phone publishes positions on
its bundle line (SPEC.md F8), rounded to 5 decimals. Every bundle line is walked in steps of 0.2 m."""
import json, math, os, pathlib, sys
REPO = os.environ.get("RM_REPO") or str(pathlib.Path(__file__).resolve().parents[4])
for v in ("2026-12-20.1", "2026-12-20.2", "2026-12-20.3"):
    res = {(round(r[0], 5), round(r[1], 5)): r for r in json.load(open(f"/tmp/rv-legs/res.{v}.json"))}
    b = json.load(open(f"{REPO}/schema/geometry/{v}/phone_bundle.json"))
    seen = {}
    for line in b["lines"]:
        pts = line["v"]
        for (x0, y0, m0), (x1, y1, m1) in zip(pts, pts[1:]):
            n = max(1, int((m1 - m0) / 0.2))
            for k in range(n + 1):
                f = k / n
                key = (round(y0 + (y1 - y0) * f, 5), round(x0 + (x1 - x0) * f, 5))
                if key in res and key not in seen:
                    seen[key] = (line["id"], m0 + (m1 - m0) * f)
    out = [(res[k], seen[k]) for k in seen if res[k][6] == []]
    far34 = [(r, s) for r, s in out if r[5] is not None and r[5] >= 34]
    print(v, "bundle positions that keep two lines:", len(seen), "outside every zone grown by 3 m:", len(out),
          "34 m or more apart:", len(far34), "114 m or more:", sum(1 for r, s in out if r[5] >= 114),
          "farthest", round(max(r[5] for r, s in out), 1), "largest distance to the nearest line", round(max(r[4] for r, s in far34), 2))
    groups = {}
    for r, s in far34:
        g = groups.setdefault((s[0], tuple(sorted(r[2]))), [])
        g.append((s[1], r[5])); print("     ", r[0], r[1], r[2], [round(x, 1) for x in r[3]], "nearest line", round(r[4], 2), "m, pair", round(r[5], 1), "m") if v.endswith(".3") else None
    for k, g in sorted(groups.items()):
        print("   on bundle line", k[0], "keeping", k[1], ": positions", len(g), "from", round(min(m for m, _ in g)), "to", round(max(m for m, _ in g)),
              "m, pair distance", round(min(d for _, d in g), 1), "to", round(max(d for _, d in g), 1))
    held_none = [(res[k], seen[k]) for k in seen if res[k][6] != [] and res[k][7] == []]
    print("   touched by a zone, held by none:", len(held_none))
