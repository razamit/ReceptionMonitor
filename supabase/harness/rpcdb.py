"""The W06 RPCs on a local database, driven by W30 reference model events.

RpcDb runs one model event at a time against the local Supabase database (W06 alone,
the model's `gate=False` view): chunk, finish and delete go to rpc.ingest_chunk,
rpc.finish_ride and rpc.delete_ride as service_role; advance moves app.test_clock;
housekeeping calls app.housekeeping(); measure calls app.record_sizes(); set_config
writes app.config. rpc_view() reads the tables back into the model's `rpc` snapshot
(tools/ingest_ref/INTERFACE.md section 1).

The ingest function (W07) passes the HMAC of the address key. Here the key is sha256 of
the model's address key text, and the view maps it back. The function also writes and
removes the Storage objects that the RPCs name in their "files" answer; this harness
does the same with a set per kind.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "ingest_ref"))

from ingest_ref.admission import key_of  # noqa: E402

DSN = os.environ.get("RM_DB_URL", "postgresql://postgres:postgres@127.0.0.1:54322/postgres")
RIDE_TABLES = ("app.rides", "app.ride_stubs", "app.deletions", "app.ingest_counters",
               "app.rate_limits", "app.size_measurements", "app.test_clock")


def connect(autocommit=True):
    return psycopg.connect(DSN, autocommit=autocommit)


def key_hash(text: str) -> bytes:
    return hashlib.sha256(text.encode()).digest()


class RpcDb:
    def __init__(self, conn=None):
        self.conn = conn or connect()
        self.cfg = None  # the config of the case, as the model has it
        self.keys = {}  # key hash -> address key text
        self.files = {"archive": set(), "staged": set()}

    # ---- case setup --------------------------------------------------------------------
    def reset(self, cfg: dict, start: int):
        """Empty every ride and control table, write the case's config and clock."""
        self.cfg = cfg
        with self.conn.transaction():
            self.conn.execute("truncate " + ", ".join(RIDE_TABLES) + " cascade")
            for k, v in cfg.items():
                # client values are the phone's; current_geom_version is not modelled
                # (the model loads it as null) and the snapping reads the database's.
                if k in ("client", "current_geom_version"):
                    continue
                self.conn.execute(
                    "insert into app.config (key, value) values (%s, %s) "
                    "on conflict (key) do update set value = excluded.value", (k, Jsonb(v)))
            self.conn.execute("insert into app.test_clock (id, now_epoch) values (true, %s)", (start,))
        self.keys = {}
        self.files = {"archive": set(), "staged": set()}

    # ---- calls ---------------------------------------------------------------------------
    def call(self, op, body, ctx=None, conn=None):
        """One RPC call as service_role. Returns the model's response shape and applies
        the Storage effects the answer names."""
        ctx = ctx or {}
        c = conn or self.conn
        with c.transaction():
            c.execute("set local role service_role")
            if op == "chunk":
                rid = body.get("ride_id") if isinstance(body, dict) else None
                text = key_of(ctx, rid)
                h = key_hash(text)
                self.keys[h] = text
                row = c.execute("select rpc.ingest_chunk(%s, %s, %s, %s)",
                                (Jsonb(body), h, bool(ctx.get("attested")),
                                 int(ctx.get("gzip_bytes", 0)))).fetchone()
            elif op == "finish":
                row = c.execute("select rpc.finish_ride(%s)", (Jsonb(body),)).fetchone()
            elif op == "delete":
                row = c.execute("select rpc.delete_ride(%s)", (Jsonb(body),)).fetchone()
            else:
                raise ValueError(op)
        out = row[0]
        files = out.pop("files", None)
        if files:
            rid = body["ride_id"]
            for kind in files.get("write", []):
                self.files[kind].add(rid)
            for kind in files.get("remove", []):
                self.files[kind].discard(rid)
        return out

    def step(self, e):
        op = e["op"]
        with self.conn.transaction():
            if op == "advance":
                self.conn.execute("update app.test_clock set now_epoch = now_epoch + %s", (int(e["s"]),))
            elif op == "housekeeping":
                self.conn.execute("select app.housekeeping()")
            elif op == "measure":
                self.conn.execute("select app.record_sizes(%s, %s)", (e["db_bytes"], e["storage_bytes"]))
            elif op == "set_config":
                self.conn.execute("update app.config set value = %s where key = %s",
                                  (Jsonb(e["value"]), e["key"]))
            else:
                raise ValueError(f"event {op} is not a W06 event")
        return None

    def apply(self, e, conn=None):
        if e["op"] in ("chunk", "finish", "delete"):
            return self.call(e["op"], e["body"], e.get("ctx"), conn)
        return self.step(e)

    # ---- the rpc view --------------------------------------------------------------------
    def rpc_view(self) -> dict:
        q = lambda sql: self.conn.execute(sql).fetchall()  # noqa: E731
        now = q("select now_epoch from app.test_clock")[0][0]
        chunks = {}
        for rid, seq, n in q("select ride_id::text, seq, sample_count from app.ride_chunks"):
            chunks.setdefault(rid, []).append((seq, n))
        rides = {}
        for (rid, status, trust, received, open_until, frm, to, staged, batch) in q(
                "select ride_id::text, status, trust, received_date, "
                "extract(epoch from open_until)::bigint, from_station, to_station, staged_on, "
                "publish_batch from app.rides"):
            cs = sorted(chunks.get(rid, []))
            rides[rid] = {"status": status, "trust": trust, "received_date": received.isoformat(),
                          "chunks": [s for s, _ in cs], "samples": sum(n for _, n in cs),
                          "open_until": open_until, "from_station": frm, "to_station": to,
                          "staged_on": staged.isoformat() if staged else None,
                          "publish_batch": batch}
        stubs = dict(q("select ride_id::text, check_name from app.ride_stubs"))
        tombs = {rid: {"deleted_date": d.isoformat(), "was_published": w, "publish_batch": b}
                 for rid, d, w, b in q("select ride_id::text, deleted_date, was_published, "
                                       "publish_batch from app.deletions")}
        counters = {f"{d.isoformat()}|{c}|{t}": v for d, c, t, v in
                    q("select day, counter, trust_class, value from app.ingest_counters")}
        rides_day = {}
        for h, d, n in q("select key_hash, app.israel_date(extract(epoch from window_start)::bigint), "
                         "count from app.rate_limits where scope = 'rides_day'"):
            rides_day[f"{self.keys.get(bytes(h), bytes(h).hex())}|{d.isoformat()}"] = n
        breaker = q("select app.breaker_level()")[0][0]
        return {"now": now, "rides": dict(sorted(rides.items())), "stubs": dict(sorted(stubs.items())),
                "tombstones": dict(sorted(tombs.items())),
                "files": {k: sorted(v) for k, v in self.files.items()},
                "counters": dict(sorted(counters.items())),
                "admission": {"rides_day": dict(sorted(rides_day.items())), "breaker": breaker}}


def diff(a, b, path="") -> list:
    """Paths where two JSON values differ (for failure reports)."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                out.append(f"{path}/{k}: {'missing' if k not in a else a[k]!r} vs {'missing' if k not in b else b[k]!r}")
            else:
                out += diff(a[k], b[k], f"{path}/{k}")
        return out
    return [] if a == b else [f"{path}: {json.dumps(a)[:200]} vs {json.dumps(b)[:200]}"]
