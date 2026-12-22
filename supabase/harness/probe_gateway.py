"""W07 S1 probes of the local gateway (Kong in front of the edge runtime) and the function.

  RM_DB_URL=... RM_API_URL=... tools/ingest_ref/.venv/bin/python supabase/harness/probe_gateway.py

1. gzip: does a gzip body reach the function as sent (with and without the
   Content-Encoding header, and chunked)?
2. body size: bodies of 1 MB and 5 MB, and a gzip bomb (200 MB of zeros): what reaches
   the function, how fast the function stops, and what a real route answers (413).
3. the fullest valid chunk: 500 samples with every field set, values random within the
   schema bounds (realistic decimals, and full double precision as the worst case):
   sizes against the caps, and the function lets it through to the RPC.
4. limiter key: requests without the test hook carrying different X-Forwarded-For and
   X-Real-IP values must all land on one key hash, the one of the address the gateway
   saw.
These are local results only. The hosted gateway (Cloudflare and Supabase's own proxy)
is not verified by this script.
"""

from __future__ import annotations

import gzip
import json
import os
import random
import sys
import time
import uuid

import psycopg
import requests

from httpdb import BASE, SECRET, TOKEN, key_hash

DSN = os.environ.get("RM_DB_URL", "postgresql://postgres:postgres@127.0.0.1:55322/postgres")
HOOK = {"x-rm-test-token": TOKEN}
results = {}


def probe(data, headers=None):
    r = requests.post(f"{BASE}/_probe", data=data, headers={**HOOK, **(headers or {})}, timeout=60)
    return r.json()


def full_sample(rng, t, precise):
    def num(lo, hi, places):
        v = rng.uniform(lo, hi)
        return v if precise else round(v, places)
    return {
        "t_offset_s": t, "lat": round(rng.uniform(31.0, 33.0), 5), "lon": round(rng.uniform(34.5, 35.5), 5),
        "loc_source": "gps", "accuracy_m": num(0, 50, 1), "speed_mps": num(0, 100, 2), "rat": "NR",
        "in_service": True, "data_state": "connected", "transport": "cellular", "display_override": "NR_NSA",
        "rsrp": rng.randint(-156, -31), "rsrq": rng.randint(-43, 20), "rssi": rng.randint(-120, -25),
        "sinr": rng.randint(-23, 40), "cqi": rng.randint(0, 15), "timing_advance": rng.randint(0, 3846),
        "nr_ss_rsrp": rng.randint(-156, -31), "nr_ss_rsrq": rng.randint(-43, 20), "nr_ss_sinr": rng.randint(-23, 40),
        "pci": rng.randint(0, 1007), "tac": rng.randint(0, 16777215), "arfcn": rng.randint(0, 3279165),
        "band": rng.randint(1, 1024), "bandwidth_khz": rng.randint(0, 400000), "neighbour_count": rng.randint(0, 255),
        "cell_info_age_ms": rng.randint(0, 3600000), "cell_id": rng.randint(0, 68719476735),
        "probe_ok": True, "latency_ms": num(0, 60000, 1), "conn_reused": False, "connect_ms": num(0, 60000, 1),
        "colo": "TLV", "asn_group": "partner_hot",
        "down_kbps": num(0, 10000000, 1), "down_bytes": rng.randint(0, 16000000), "down_ms": rng.randint(0, 60000),
        "up_kbps": num(0, 10000000, 1), "up_bytes": rng.randint(0, 16000000), "up_ms": rng.randint(0, 60000),
        "battery_pct": rng.randint(0, 100), "charging": False, "screen_on": False,
    }


def fullest_chunk(precise):
    rng = random.Random(7)
    return {"ride_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)), "ride_secret": "A" * 42 + "A",
            "seq": 1, "samples": [full_sample(rng, 5 * i, precise) for i in range(500)]}


def main():
    raw = json.dumps({"pad": "x" * 200000}).encode()
    gz = gzip.compress(raw, mtime=0)
    results["gzip_with_header"] = probe(gz, {"content-encoding": "gzip"})
    results["gzip_without_header"] = probe(gz)
    results["plain_json"] = probe(raw)
    for mb in (1, 5):
        t = time.monotonic()
        p = probe(os.urandom(mb * 1024 * 1024))
        results[f"plain_{mb}mb"] = {**p, "seconds": round(time.monotonic() - t, 3)}
    bomb = gzip.compress(b"0" * (200 * 1024 * 1024), 9, mtime=0)
    t = time.monotonic()
    p = probe(bomb, {"content-encoding": "gzip"})
    results["bomb_200mb"] = {**p, "wire": len(bomb), "seconds": round(time.monotonic() - t, 3)}
    r = requests.post(f"{BASE}/chunk", data=bomb, headers={**HOOK, "content-encoding": "gzip"}, timeout=60)
    results["bomb_on_chunk_route"] = {"http": r.status_code, "body": r.json()}
    small_bomb = gzip.compress(b"0" * (50 * 1024 * 1024), 9, mtime=0)
    r = requests.post(f"{BASE}/chunk", data=small_bomb, headers={**HOOK, "content-encoding": "gzip"}, timeout=60)
    results["bomb_50mb_in_49kb_on_chunk_route"] = {"wire": len(small_bomb), "http": r.status_code, "body": r.json()}

    for precise in (False, True):
        body = fullest_chunk(precise)
        raw = json.dumps(body, separators=(",", ":")).encode()
        z6 = gzip.compress(raw, 6, mtime=0)
        r = requests.post(f"{BASE}/chunk", data=z6, headers={**HOOK, "content-encoding": "gzip",
                                                              "x-rm-test-addr": "198.51.100.200"}, timeout=60)
        results[f"fullest_chunk_{'double' if precise else 'realistic'}"] = {
            "json_bytes": len(raw), "gzip6_bytes": len(z6), "gzip9_bytes": len(gzip.compress(raw, 9, mtime=0)),
            "caps": [102400, 614400], "http": r.status_code, "body": r.json(), "by": r.headers.get("x-rm-test-by")}

    seen = probe(b"{}")["headers"]
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("delete from app.test_clock")
        c.execute("delete from app.rate_limits where scope = 'requests_hour'")
        spoofs = [{}, {"x-forwarded-for": "9.9.9.1"}, {"x-forwarded-for": "1.1.1.1, 2.2.2.2"},
                  {"x-real-ip": "8.8.8.8"}, {"x-forwarded-for": "2001:db8::1", "forwarded": "for=7.7.7.7"}]
        answers = [requests.post(f"{BASE}/finish", data=b"{}", headers=h, timeout=30).status_code for h in spoofs]
        rows = c.execute("select key_hash, count from app.rate_limits where scope = 'requests_hour'").fetchall()
        date = c.execute("select app.israel_date(extract(epoch from now())::bigint)::text").fetchone()[0]
    gateway_ip = seen["x-real-ip"]
    expect = key_hash(SECRET, gateway_ip, date)
    results["limiter_key"] = {"answers": answers, "rows": [(bytes(h) == expect, n) for h, n in rows],
                              "gateway_address_seen": "docker bridge address"}
    print(json.dumps(results, indent=1))
    ok = (results["gzip_with_header"]["first_bytes_gzip"] and results["bomb_on_chunk_route"]["http"] == 413
          and results["bomb_50mb_in_49kb_on_chunk_route"]["http"] == 413
          and all(v["http"] != 413 and v["by"] == "rpc" and v["gzip6_bytes"] <= 102400 and v["json_bytes"] <= 614400
                  for k, v in results.items() if k.startswith("fullest"))
          and results["limiter_key"]["rows"] == [(True, len(spoofs))])
    print("probes:", "ok" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
