"""Question 4: what geometry 2026-12-20.3 changed in the stored cases, and the claim about
the five generated cases (docs/reports/W02.md, "Adoption of 2026-12-20.3", S1).

  <python> q4_stored_cases.py

Compares every case file of commit 97a1f78 (git show) with the one on disk: is the
recording the same but for the version string, and the expected result the same. For the
cases whose recording changed it runs the OLD recording on the new geometry and compares
with the OLD expected result, and lists the stops the trace generator's Path sees on the
south line in both versions.
"""
from __future__ import annotations

import json
import subprocess

import rc
from gen.codec import decode_case
from gen.motion import Path

BASE = "97a1f78"
FIX = "schema/fixtures/privacy"
ids = json.loads((rc.REPO / FIX / "manifest.json").read_text())["cases"]
old_ids = json.loads(subprocess.run(["git", "show", f"{BASE}:{FIX}/manifest.json"], cwd=rc.REPO,
                                    capture_output=True, text=True, check=True).stdout)["cases"]
print("cases now", len(ids), "before", len(old_ids), "new ids", len(set(ids) - set(old_ids)),
      "gone", len(set(old_ids) - set(ids)))
new_names = sorted(set(ids) - set(old_ids))
print("new:", new_names)


def strip(rec):
    rec = dict(rec)
    rec.pop("geom_version", None)
    return json.dumps(rec, sort_keys=True)


same = version_only = other_bundle = 0
changed = []
for cid in ids:
    if cid not in old_ids:
        continue
    new = decode_case((rc.REPO / FIX / "cases" / f"{cid}.json").read_text())
    old_text = subprocess.run(["git", "show", f"{BASE}:{FIX}/cases/{cid}.json"], cwd=rc.REPO,
                              capture_output=True, text=True, check=True).stdout
    old = decode_case(old_text)
    if old["case"]["geometry"] == new["case"]["geometry"]:
        other_bundle += 1
        if json.dumps(old, sort_keys=True) != json.dumps(new, sort_keys=True):
            changed.append((cid, "same bundle, other content"))
        continue
    if strip(old["recording"]) == strip(new["recording"]) and \
            json.dumps(old["expected"], sort_keys=True) == json.dumps(new["expected"], sort_keys=True):
        version_only += 1
    else:
        changed.append((cid, "recording" if strip(old["recording"]) != strip(new["recording"]) else "expected only"))
        if strip(old["recording"]) != strip(new["recording"]):
            rec = dict(old["recording"], geom_version=rc.GEOM)
            got = rc.filter_recording(rec, rc.RAW, rc.PARAMS)
            print(f"  {cid}: old recording on {rc.GEOM} gives the old expected result:",
                  json.dumps(got, sort_keys=True) == json.dumps(old["expected"], sort_keys=True),
                  "| stations then", [(r["from_station"], r["to_station"]) for r in old["expected"]["rides"]],
                  "now", [(r["from_station"], r["to_station"]) for r in new["expected"]["rides"]])
print("cases on a bundle that did not change:", other_bundle, "| real geometry, only the version string differs:",
      version_only, "| changed:", changed)

for geom in ("2026-12-20.2", "2026-12-20.3"):
    b, raw = rc.load(geom)
    south = b.by_id["south"]
    p = Path(b, [("south", 0.0, south.length_m)])
    bsc = next(on for s in raw["stations"] if s["id"] == "beer-sheva-center" for on in s["on"])
    print(geom, "south length", south.length_m, "beer-sheva-center m", bsc["m"], "zone", bsc["zone_m"],
          "| last stops of a Path over the whole south line:", [s for _, s in p.stops][-3:])
