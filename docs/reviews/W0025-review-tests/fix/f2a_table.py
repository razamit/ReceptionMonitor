"""Review of the zone edge fix, F2a: the table of the runs of f2a_honest.py.

    python f2a_table.py <out.jsonl> ...
"""
import collections
import json
import sys

rides, refused, differs, raises, dbraises, reach, ticks, kinds = (collections.Counter() for _ in range(8))
bad = []
for path in sys.argv[1:]:
    place = path.split("f2a-")[-1].rsplit("-", 1)[0]
    for line in open(path):
        r = json.loads(line)
        rides[place] += 1
        ticks[place, "under 1 s" if r["tick"] < 1000 else "1 to 3 s" if r["tick"] <= 3000 else "5 to 7 s" if r["tick"] <= 7000 else "10 to 15 s"] += 1
        if r.get("raises"):
            dbraises[place] += 1
            continue
        refused[place] += bool(r["refused"])
        differs[place] += r["same"] is False
        raises[place] += r["same"] is None
        kinds[place, r["kind"], r["way"]] += 1
        for name in r["reach"]:
            reach[name, place] += 1
        if r["refused"] or r["same"] is False:
            bad.append((path, r["k"], r["tick"], r["refused"], r["db"]))
places = sorted(rides)
print("| | " + " | ".join(places) + " |")
print("|---|" + "---|" * len(places))
for name, row in (("rides", rides), ("refused", refused), ("model and database differ", differs), ("model raises", raises), ("database raises", dbraises)):
    print(f"| {name} | " + " | ".join(str(row[p]) for p in places) + " |")
for band in ("under 1 s", "1 to 3 s", "5 to 7 s", "10 to 15 s"):
    print(f"| tick {band} | " + " | ".join(str(ticks[p, band]) for p in places) + " |")
for way, name in ((1, "way as listed"), (-1, "the other way")):
    print(f"| {name} | " + " | ".join(str(sum(v for (p, _, w), v in kinds.items() if p == place and w == way)) for place in places) + " |")
for name in sorted({n for n, _ in reach}):
    print(f"| {name} | " + " | ".join(str(reach[name, p]) for p in places) + " |")
for place in places:
    print(place, "kinds:", ", ".join(f"{k} {sum(v for (p, kk, _), v in kinds.items() if p == place and kk == k)}" for k in sorted({kk for p, kk, _ in kinds if p == place})))
for b in bad[:20]:
    print("BAD", b)
