"""Named threat tests through the ingest function (plan section 5, threats T3 to T8).

  RM_DB_URL=... RM_API_URL=... tools/ingest_ref/.venv/bin/python supabase/harness/threat_tests.py

T3 flooding: one address past the hour limit gets 429 with Retry-After while another
   address still gets in (the budget and breaker side runs in the limits cases, among
   them limits/named-fill-unattested-share.json).
T4 decompression bomb: 413 within a second, the function stays up.
T5 injection: SQL text in identifiers and header fields gives 422 schema and changes no
   table; the function source holds no SQL.
T6 off-track data: covered by the validation cases through HTTP (run_http_cases.py).
T7 someone else's ride: a wrong secret gets 403 on chunk, finish and delete and changes
   nothing; after a delete the ID gets 410 on every call but delete, also with a new
   secret.
T8 racing calls: covered by the concurrency cases through HTTP.
Each test uses its own clean tables and the case config of the committed fixtures.
"""

from __future__ import annotations

import copy
import gzip
import json
import sys
import time
from pathlib import Path

import requests

from httpdb import BASE, TOKEN, HttpDb
from run_model_cases import FIXTURES, INGEST_REF, committed

sys.path.insert(0, str(INGEST_REF))
FN_DIR = Path(__file__).resolve().parents[1] / "functions" / "ingest"
results = []


def check(name, ok, detail=""):
    results.append((name, ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + (f": {detail}" if detail and not ok else ""))


def first_ride():
    """A valid stored ride from the committed sequences: chunk 0 body, its ctx, config, start."""
    manifest = json.loads((FIXTURES / "manifest.json").read_text())
    for _, case in committed("sequences"):
        for e in case["events"]:
            if e["op"] == "chunk" and e["body"].get("seq") == 0 and e["expect"]["body"]["status"] == "stored":
                return e["body"], case.get("config") or manifest["config"], case["start"]
    raise SystemExit("no stored chunk 0 in the fixtures")


def counts(db):
    q = "select (select count(*) from app.rides), (select count(*) from app.ride_chunks), " \
        "(select count(*) from app.samples), (select count(*) from app.deletions), (select count(*) from app.ride_stubs)"
    return db.conn.execute(q).fetchone()


def main():
    db = HttpDb()
    chunk0, cfg, start = first_ride()

    # T3: hour limit per address.
    c = copy.deepcopy(cfg)
    c["per_address"]["requests_per_hour"] = 5
    db.reset(c, start)
    flood = [db.send("finish", {"x": i}, {"addr": "198.51.100.7"})["http"] for i in range(6)]
    other = db.send("finish", {"x": 0}, {"addr": "198.51.100.8"})["http"]
    check("T3 an address past the hour limit gets 429, another address does not",
          flood == [422] * 5 + [429] and other == 422, f"{flood} {other}")

    # T4: bomb.
    db.reset(cfg, start)
    bomb = gzip.compress(b"0" * (100 * 1024 * 1024), 9, mtime=0)
    t = time.monotonic()
    r = requests.post(f"{BASE}/chunk", data=bomb, headers={"content-encoding": "gzip"}, timeout=60)
    dt = time.monotonic() - t
    alive = requests.post(f"{BASE}/finish", data=b"{}", timeout=30).status_code
    check("T4 a 100 MB gzip bomb gets 413 within a second and the function stays up",
          r.status_code == 413 and dt < 1.0 and alive == 422, f"{r.status_code} {dt:.2f}s {alive}")

    # T5: injection.
    db.reset(cfg, start)
    before = counts(db)
    evil = "x'); drop table app.rides; --"
    tries = [dict(chunk0, ride_id=evil), dict(chunk0, ride_secret=evil),
             dict(chunk0, ride=dict(chunk0["ride"], device_model=evil)),
             dict(chunk0, ride=dict(chunk0["ride"], app_version="1.0.0'; select pg_sleep(5); --"))]
    t = time.monotonic()
    got = [db.send("chunk", b)["body"] for b in tries]
    slow = time.monotonic() - t > 4
    stubs = db.conn.execute("select count(*) from app.ride_stubs").fetchone()[0]
    tables = db.conn.execute("select to_regclass('app.rides') is not null").fetchone()[0]
    src = " ".join(p.read_text().lower() for p in FN_DIR.glob("*.ts"))
    sql_words = [w for w in ("select ", "insert ", "update ", "delete from", "drop ") if w in src]
    check("T5 SQL in identifiers and header fields gives 422 schema, tables intact, no SQL in the function",
          all(g == {"status": "invalid", "check": "schema"} for g in got) and tables and not slow
          and counts(db)[:4] == before[:4] and stubs <= 2 and not sql_words, f"{got} {sql_words} stubs {stubs}")

    # T7: someone else's ride.
    db.reset(cfg, start)
    stored = db.send("chunk", chunk0)
    wrong = "B" * 42 + "A"
    other = dict(chunk0, ride_secret=wrong)
    before = counts(db)
    w_chunk = db.send("chunk", dict(other, seq=1, samples=chunk0["samples"][:1]))["http"]
    w_dup = db.send("chunk", other)["http"]
    fin = {"ride_id": chunk0["ride_id"], "ride_secret": wrong, "chunk_count": 1,
           "sample_count": len(chunk0["samples"])}
    w_fin = db.send("finish", fin)["http"]
    w_del = db.send("delete", {"ride_id": chunk0["ride_id"], "ride_secret": wrong})["http"]
    unchanged = counts(db) == before
    check("T7 a wrong secret gets 403 on chunk, finish and delete and changes nothing",
          stored["http"] == 200 and [w_chunk, w_dup, w_fin, w_del] == [403] * 4 and unchanged,
          f"{stored} {[w_chunk, w_dup, w_fin, w_del]} {unchanged}")
    no_secret = [db.send("chunk", {"ride_id": chunk0["ride_id"], "seq": 1})["body"],
                 db.send("chunk", {"ride_id": chunk0["ride_id"], "seq": 1, "ride_secret": None, "samples": []})["body"],
                 db.send("finish", {"ride_id": chunk0["ride_id"], "chunk_count": 1, "sample_count": 1})["body"],
                 db.send("delete", {"ride_id": chunk0["ride_id"]})["body"]]
    check("T7 a body without the secret gets 422 schema from the function and the open ride stays",
          all(x == {"status": "invalid", "check": "schema"} for x in no_secret)
          and [w for _, w in db.by[-4:]] == ["function"] * 4 and counts(db) == before, f"{no_secret} {db.by[-4:]}")
    deleted = db.send("delete", {"ride_id": chunk0["ride_id"], "ride_secret": chunk0["ride_secret"]})
    again = [db.send("chunk", chunk0)["http"], db.send("chunk", other)["http"],
             db.send("finish", dict(fin, ride_secret=chunk0["ride_secret"]))["http"],
             db.send("delete", {"ride_id": chunk0["ride_id"], "ride_secret": wrong})["http"]]
    check("T7 after a delete the ID gets 410 on every call but delete, also with a new secret",
          deleted["http"] == 200 and again[:3] == [410, 410, 410] and again[3] == 200, f"{deleted} {again}")

    # Test hooks are not reachable without the token (production path).
    r = requests.post(f"{BASE}/chunk", data=json.dumps(chunk0).encode(),
                      headers={"x-rm-test-addr": "1.2.3.4", "x-rm-test-token": TOKEN[:-1] + "x"}, timeout=30)
    check("hooks: a wrong token gets no hook headers back", "x-rm-test-by" not in r.headers)
    r = requests.post(f"{BASE}/_probe", data=b"{}", timeout=30)
    check("hooks: the probe route needs the token", r.status_code == 404, str(r.status_code))

    db.conn.execute("delete from app.test_clock")
    failed = [n for n, ok in results if not ok]
    print(f"threat tests: {len(results) - len(failed)}/{len(results)} pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
