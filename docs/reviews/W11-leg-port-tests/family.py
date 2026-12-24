"""Review W11, S1 c: the legs that the port keeps and the model drops, by which ends F7 set and
the station pair of the port's ride. python family.py <case dir>..."""
import collections
import json
import pathlib
import sys

import amended  # noqa: F401  (sets the path)
from gen.codec import decode_case

n = collections.Counter()
ex = {}
for d in map(pathlib.Path, sys.argv[1:]):
    for f in sorted(d.glob("*.json")):
        po = d / "out" / f.name
        if not po.exists():
            continue
        out, model = json.loads(po.read_text()), decode_case(f.read_text())["expected"]
        if [(l["first_tick"], l["last_tick"]) for l in out["legs"]] != [(l["first_tick"], l["last_tick"]) for l in model["legs"]]:
            n["legs differ"] += 1
            continue
        rides = iter(out["rides"])
        for pl, ml in zip(out["legs"], model["legs"]):
            ride = next(rides) if pl["outcome"] == "kept" else None
            if ride and ml["outcome"] != "kept":
                ends = ("start " if "f7_start" in pl else "") + ("end" if "f7_end" in pl else "")
                key = (f"F7 at {ends.strip() or 'no end'}", f"model {ml['outcome']}", f"{ride['from_station']} > {ride['to_station']}")
                n[key] += 1
                ex.setdefault(key, f.stem)
for k, v in sorted(n.items(), key=lambda kv: -kv[1]):
    print(v, k, ex.get(k, ""))
