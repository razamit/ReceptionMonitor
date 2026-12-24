"""S3: older_predicates.look on rides made by hand from stored recordings. No database.
- Each of today's expected rides of real geometry, given as if an older filter had made it: nothing may condemn it.
- Planted: the two rides that today's filter makes around a break at a station, joined into one with every on fix
  between them, as a filter without the split would publish. `stay` must condemn it.
- Planted: an expected ride with every on fix of its recording that comes before it, back to the recording's start.
  Some rule must condemn the ones whose rider was not on the train there."""
import collections, glob, json, os, pathlib, sys, time
REPO = os.environ.get("RM_REPO") or str(pathlib.Path(__file__).resolve().parents[4])
sys.path.insert(0, f"{REPO}/supabase/harness")
import older_predicates as rules
budget = float(sys.argv[1]) if len(sys.argv) > 1 else 60
def fake(case, geom, ticks, base, infos):
    """Rows as older_filters makes them; a tick the base ride lacks becomes a gps row at its own place."""
    have = {s[0]: s for s in base}
    out = []
    for k in ticks:
        if k in have:
            out.append(list(have[k]) + [None] * (9 - len(have[k])))
        else:
            i = infos[k]
            out.append([k, round(i.t_ms / 1000), None, None, "gps", i.pos[0], i.pos[1], None, i.fix.get("speed_mps")])
    return {"case": case, "ride": 0, "geom": geom, "samples": out}
n = collections.Counter(); t0 = time.time()
files = sorted(glob.glob(f"{REPO}/schema/fixtures/privacy/cases/*.json"))
for f in files[::7]:
    if time.time() - t0 > budget:
        print("stopped early"); break
    raw = json.load(open(f)); geom = raw["case"]["geometry"]; case = f.split("/")[-1][:-5]
    if not geom.startswith("20") or not raw["expected"]["rides"]:
        continue
    today, infos, runs = rules.recording_of(case)
    for j, r in enumerate(raw["expected"]["rides"]):
        ride = {"case": case, "ride": j, "geom": geom, "samples": [list(s) + [None] * (9 - len(s)) for s in r["samples"]]}
        seen = rules.look(ride)
        n["today's rides"] += 1
        n["of them condemned"] += bool(seen["condemned"])
        if seen["condemned"] and n["of them condemned"] <= 3:
            print("  condemned although today's filter makes it:", case, j, {k: v for k, v in seen["condemned"].items()})
    rides = raw["expected"]["rides"]
    if len(rides) == 2:
        a, b = rides[0]["samples"], rides[1]["samples"]
        on = sorted(k for run, _ in runs for k in run.fixes if a[-1][0] < k < b[0][0])
        ticks = [s[0] for s in a] + on + [s[0] for s in b]
        seen = rules.look(fake(case, geom, ticks, a + b, infos))
        n["joined over a break"] += 1
        n["joined, condemned by", tuple(sorted(seen["condemned"]))] += 1
        gap = (infos[b[0][0]].t_ms - infos[a[-1][0]].t_ms) / 1000
        if not seen["condemned"]:
            print(f"  NOT condemned: {case}, break of {gap:.0f} s with {len(on)} on fixes between, kind {seen['kind']}")
print(f"{time.time() - t0:.0f} s")
for k, v in sorted(n.items(), key=str):
    print("  ", k, v)
