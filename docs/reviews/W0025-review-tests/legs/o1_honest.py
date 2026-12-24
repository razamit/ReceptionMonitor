"""O1: how often does the model refuse an honest ride once `position_tol_m` is 0? The judge of `broken` accepts
"within the position slack" for a ride that the model takes with the slack and refuses without it, by any rule.
Honest rides are made as the kind `honest` makes them. No database."""
import collections, os, pathlib, random, sys, time
REPO = os.environ.get("RM_REPO") or str(pathlib.Path(__file__).resolve().parents[4])
sys.path.insert(0, f"{REPO}/tools/ingest_ref")
from ingest_ref.config import load_config
from ingest_gen.recheck_cases import refused_by
from ingest_gen.recordings import honest_ride, upload_samples, world
seed, count, budget = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
rng, g, cfg = random.Random(seed), world().bundle, load_config()
n = collections.Counter(); t0 = time.time(); made = 0
for i in range(count):
    if time.time() - t0 > budget:
        break
    rows, facts = honest_ride(rng, ["plain", "plain", "plain", "special", "signal", "long_run"])
    samples = upload_samples(rows)
    with_slack, without = refused_by(g, samples, cfg), refused_by(g, samples, cfg, position_tol_m=0)
    made += 1
    n["with the slack", with_slack or "passes"] += 1
    n["without the slack", without or "passes"] += 1
    n["excused as within the slack"] += bool(without and not with_slack)
    for tol in (1.0, 2.0):
        n[f"refused at position_tol_m {tol}"] += bool(refused_by(g, samples, cfg, position_tol_m=tol))
print(f"seed {seed}: {made} honest rides in {time.time() - t0:.0f} s")
for k, v in sorted(n.items(), key=str):
    print("  ", k, v)
