"""Review W11, S1: the port's result (out/<case>.json) against the reference model with F6 as
the amended text asks (amended.py), on every case file of a folder.

  python compare_amended.py <case dir> [bundle name for all cases]"""
import json
import pathlib
import sys

import amended
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import SCHEMA, bundle_path, load_params
from gen.codec import decode_case

amended.use()
d = pathlib.Path(sys.argv[1])
params = load_params()
bundles = {}


def bundle(name):
    if name not in bundles:
        path = SCHEMA / "fixtures/privacy/geometry" / f"{name}.json" if name.startswith("synthetic.") else bundle_path(name)
        bundles[name] = Bundle.load(path)
    return bundles[name]


n = same = changed = 0
for f in sorted(d.glob("*.json")):
    po = d / "out" / f.name
    if not po.exists():
        continue
    case = decode_case(f.read_text())
    out = json.loads(po.read_text())
    res = filter_recording(case["recording"], bundle(case["case"]["geometry"]), params)
    n += 1
    diff = []
    if out["status"] != res["status"]:
        diff.append("status")
    pl = [(l["first_tick"], l["last_tick"], l["outcome"], l.get("f7_start"), l.get("f7_end")) for l in out["legs"]]
    ml = [(l["first_tick"], l["last_tick"], l["outcome"], l.get("f7_start"), l.get("f7_end")) for l in res["legs"]]
    if pl != ml:
        diff.append(f"legs {pl} / {ml}")
    if len(out["rides"]) != len(res["rides"]):
        diff.append("ride count")
    for pr, mr in zip(out["rides"], res["rides"]):
        if (pr["from_station"], pr["to_station"], pr["started_hour"], pr["duration_s"]) != \
                (mr["from_station"], mr["to_station"], mr["started_hour"], mr["duration_s"]):
            diff.append("ride head")
        ps = [(s[0], s[1], s[4]) for s in pr["samples"]]
        ms = [(s["tick"], s["t_offset_s"], s["loc_source"]) for s in mr["samples"]]
        if ps != ms:
            diff.append(f"samples {ps[0]}..{ps[-1]} / {ms[0]}..{ms[-1]}")
        elif any(abs(a[2] - b["lat"]) > 1.0000001e-5 or abs(a[3] - b["lon"]) > 1.0000001e-5 for a, b in zip(pr["samples"], mr["samples"])):
            diff.append("coordinates")
    if res != case["expected"]:
        changed += 1
    if diff:
        print(f.stem, diff[:3])
    else:
        same += 1
print(f"{same} of {n} equal to the amended model; on {changed} of them the amended model differs from the model as it is")
