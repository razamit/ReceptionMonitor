"""Log grep after rejected payloads (plan section 4: "A test greps the Postgres log ...
after the rejected fixtures have run").

  tools/ingest_ref/.venv/bin/python supabase/harness/grep_logs.py --since 2026-12-22T03:00:00Z \
      validation --count 500 --seed 21

Regenerates the same cases the runner used (same kind, count and seed), collects the
values of every payload the model rejects with a hard check (422): ride IDs, secrets and
each sample's coordinates as text. Then reads the database container's log since the
given time and fails when any of them appears. It also prints the log's line count and
its ERROR lines, so a run that logged nothing at all is visible as such.
The function log (the edge function) is W07's.

The kind `probes` (W06 fix round) sends hand made payloads through the RPCs instead:
chunks with a missing envelope key against an open ride, `{}`, an array body, and
integers written with a zero fraction (146.0) in every integer field of a header, a
sample and a finish body, plus one real fraction. It fails on any ERROR line or any
probe value (ride IDs, secrets, coordinates) in the log.
"""

from __future__ import annotations

import argparse
import random
import secrets
import subprocess
import sys

from rpcdb import REPO, RpcDb, connect
from run_model_cases import generated

sys.path.insert(0, str(REPO / "tools" / "ingest_ref"))

from ingest_gen import rides as R  # noqa: E402
from ingest_ref import checks  # noqa: E402
from ingest_ref.config import load_config  # noqa: E402

START = 1_799_125_200  # 2027-01-05 07:00 Israel time
INT_FIELDS = ("t_offset_s", "rsrp", "rsrq", "rssi", "sinr", "cqi", "timing_advance", "pci", "tac",
              "arfcn", "band", "bandwidth_khz", "neighbour_count", "cell_info_age_ms", "cell_id",
              "latency_ms", "down_bytes", "down_ms", "up_bytes", "up_ms", "battery_pct")

CONTAINER = "supabase_db_receptionmonitor"


def needles_of(body) -> set[str]:
    out = set()
    if not isinstance(body, dict):
        return out
    for key in ("ride_id", "ride_secret"):
        if isinstance(body.get(key), str) and len(body[key]) >= 20:
            out.add(body[key])
    for s in body.get("samples") or []:
        if isinstance(s, dict):
            for key in ("lat", "lon"):
                v = s.get(key)
                if isinstance(v, float):
                    out.add(f"{v:.5f}")
    return out


def probes():
    """Sends the probe payloads; returns (number sent, needles)."""
    cfg = load_config()
    g = checks.bundle(cfg["accepted_geom_versions"][-1])
    rng = random.Random(7)
    db = RpcDb()
    db.reset(cfg, START + 3600)
    sent, needles = 0, set()

    def send(op, body, ctx=None):
        nonlocal sent
        sent += 1
        needles.update(needles_of(body))
        return db.call(op, body, ctx or {"addr": f"10.9.{sent // 200}.{sent % 200 + 1}"})

    ride = R.make_ride(rng, g, start_epoch=START, platform="android")
    n = len(ride["samples"])
    c0, c1 = R.chunks_of(ride, [n // 2, n - n // 2])
    send("chunk", c0)
    for drop in ("ride_secret", "seq", "ride_id"):
        send("chunk", {k: v for k, v in c1.items() if k != drop})
    send("chunk", {"ride_id": c1["ride_id"], "seq": 1})
    send("chunk", dict(c1, ride_secret=None))
    send("chunk", {})
    send("chunk", [1])
    # Zero fractions: every integer field of the header and of a sample, one ride each.
    for field in ("duration_s", "sample_count", "filter_version", "consent_version",
                  "test_bytes_down", "test_bytes_up", "seq") + INT_FIELDS:
        r = R.make_ride(rng, g, start_epoch=START, platform="android")
        body = R.chunks_of(r, [len(r["samples"])])[0]
        if field == "seq":
            body["seq"] = 0.0
        elif field in body["ride"]:
            body["ride"][field] = float(body["ride"][field])
        else:
            s = next((x for x in body["samples"][1:] if field in x), body["samples"][1])
            s[field] = float(s.get(field, 1))
        send("chunk", body)
        send("finish", {"ride_id": r["ride_id"], "ride_secret": r["ride_secret"],
                        "chunk_count": 1.0, "sample_count": float(len(r["samples"]))})
    r = R.make_ride(rng, g, start_epoch=START, platform="android")
    body = R.chunks_of(r, [len(r["samples"])])[0]
    body["samples"][1]["t_offset_s"] = body["samples"][1]["t_offset_s"] + 0.5
    send("chunk", body)
    return sent, needles


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["validation", "sequences", "probes"])
    ap.add_argument("--count", type=int, default=500)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--since", required=True, help="UTC time the run started, as docker logs --since")
    a = ap.parse_args()
    needles = set()
    rejected = 0
    if a.kind == "probes":
        rejected, needles = probes()
    for _, case in ([] if a.kind == "probes" else generated(a.kind, a.count, a.seed)):
        for e in case.get("events", []):
            exp = e.get("expect") or {}
            if e.get("op") in ("chunk", "finish") and exp.get("http") == 422:
                rejected += 1
                needles |= needles_of(e.get("body"))
    # Positive control: a marker written to the log as a WARNING must be found, so the
    # grep reads the right log.
    marker = "w06-log-control-" + secrets.token_hex(8)
    with connect() as c:
        c.execute(f"do $$ begin raise warning '{marker}'; end $$")
    logs = subprocess.run(["docker", "logs", "--since", a.since, CONTAINER],
                          capture_output=True, text=True)
    text = logs.stdout + logs.stderr
    lines = text.splitlines()
    if marker not in text:
        print("FAIL the control marker is not in the log: wrong container or log")
        return 1
    hits = sorted(n for n in needles if n in text)
    errors = [ln for ln in lines if "ERROR" in ln]
    lines = [ln for ln in lines if marker not in ln]
    print(f"{a.kind}: {rejected} rejected payloads, {len(needles)} values; log since {a.since}: "
          f"{len(lines)} lines besides the control, {len(errors)} ERROR lines, {len(hits)} payload values found")
    for ln in errors[:10]:
        print("  " + ln[:200])
    for h in hits[:10]:
        print("  FOUND " + h)
    return 1 if hits or (a.kind == "probes" and errors) else 0


if __name__ == "__main__":
    sys.exit(main())
