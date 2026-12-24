"""O1: the stored expected rides of the privacy filter (schema/fixtures/privacy/cases), all of them honest, through
the model's rules with `position_tol_m` as configured and at 0, 1 and 2. A ride that passes with the slack and is
refused at 0 is one that the judge of `broken` would excuse as "within the position slack". No database."""
import collections, dataclasses, os, pathlib, sys, time
REPO = os.environ.get("RM_REPO") or str(pathlib.Path(__file__).resolve().parents[4])
sys.path[:0] = [f"{REPO}/tools/ingest_ref", f"{REPO}/tools/ingest_ref/tests"]
from ingest_ref.config import load_config
from ingest_ref.recheck_ends import EndLimits, rule_a0, rule_b, stations_pair
from ingest_ref.recheck_legs import rule_c, rule_d, rule_f, rule_g
from ingest_ref.recheck_track import Limits, RideTrack
from test_recheck_honest import stored_rides
cfg = load_config(); ends = EndLimits.load(cfg); lim = Limits.load(cfg)
def letters(bundle, samples, kept, tol):  # as ingest_gen.recheck_cases.refused_by, on the case's own bundle, placed once
    track = RideTrack(bundle, samples, kept, dataclasses.replace(lim, position_tol_m=tol))
    if rule_a0(track):
        return "0"
    return ("" if stations_pair(track, ends) else "H") + "".join(
        n for n, rule in zip("BCDFG", (rule_b, rule_c, rule_d, rule_f, rule_g)) if rule(track))
budget = float(sys.argv[1]) if len(sys.argv) > 1 else 1e9
shard, shards = (int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "0/1").split("/"))
n = collections.Counter(); t0 = time.time(); shown = 0
for i, (case, name, bundle, samples, pair) in enumerate(stored_rides()):
    if i % shards != shard:
        continue
    if time.time() - t0 > budget:
        print("stopped at ride", i); break
    up = [dict(s, lat=round(s["lat"], 5), lon=round(s["lon"], 5)) for s in samples]   # as an upload rounds
    kind = "real" if name.startswith("20") else "synthetic"
    kept = RideTrack.place(bundle, up, lim).kept
    own = letters(bundle, up, kept, lim.position_tol_m)
    n[kind, "rides"] += 1
    n[kind, "refused with the slack", own] += bool(own)
    for tol in (0.0, 1.0, 2.0):
        r = letters(bundle, up, kept, tol)
        n[kind, f"refused at {tol}", r] += bool(r)
        if not own and r:
            n[kind, f"excused at {tol}"] += 1
            if tol == 0.0 and shown < 6:
                shown += 1; print("  passes with the slack, refused at 0:", case, pair, r, len(up), "samples")
print(f"{time.time() - t0:.0f} s")
for k, v in sorted(n.items(), key=str):
    if v: print("  ", *k, v)
