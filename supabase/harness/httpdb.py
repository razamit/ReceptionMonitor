"""The ingest function over HTTP on a local stack, driven by W30 reference model events.

HttpDb is RpcDb (W06's harness) with the three calls sent as HTTP requests to the
local function instead of straight to the RPCs (tools/ingest_ref INTERFACE.md section 4,
W07). Other events (advance, housekeeping, measure, set_config) and the table reads stay
those of RpcDb; housekeeping also runs the function's hour window cleanup.

Test hooks (supabase/functions/ingest/testhooks.ts), sent with the hook token:
- x-rm-test-addr: ctx.addr, or for a call without one an IPv6 /64 of its own per ride
  (the model keys such a call `ride:<ride_id>`);
- x-rm-test-attested: ctx.attested;
- x-rm-test-gzip-bytes: only when ctx has no gzip_bytes (the model then charges 0).
  Otherwise the body is gzipped the way the model measured it and the function
  measures the wire size itself;
- x-rm-test-now: the model clock, for the daily limiter key.
The function answers with x-rm-test-by (function or rpc) and x-rm-test-files.

The key hashes are computed here as the function does (HMAC of the address key with the
day's key) so the views map them back to the model's key text.
"""

from __future__ import annotations

import gzip
import hashlib
import hmac
import json
import os

import requests

from rpcdb import RpcDb

API = os.environ.get("RM_API_URL", "http://127.0.0.1:55321")
BASE = API + "/functions/v1/ingest/v1"
SECRET = os.environ.get("RM_LIMITER_SECRET", "local-test-limiter-secret-0123456789abcdef").encode()
TOKEN = os.environ.get("RM_TEST_HOOK_TOKEN", "local-test-hook-token-0123456789")


def canonical(body) -> tuple[bytes, bytes]:
    """(json, gzip) bytes as ingest_ref.gate.body_sizes measures them."""
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return raw, gzip.compress(raw, compresslevel=6, mtime=0)


def key_hash(master: bytes, key_text: str, israel_date: str) -> bytes:
    day = hmac.new(master, ("rm-limiter-v1|" + israel_date).encode(), hashlib.sha256).digest()
    return hmac.new(day, key_text.encode(), hashlib.sha256).digest()


def ride_addr(rid: str) -> str:
    h = hashlib.sha256(rid.encode()).hexdigest()
    return f"fd{h[:2]}:{h[2:6]}:{h[6:10]}:{h[10:14]}::1"


def oversize_body(kind: str, cap: int) -> bytes:
    if kind == "gzip":
        return gzip.compress(os.urandom(cap + 64), mtime=0)
    return gzip.compress(b'{"pad":"' + b"a" * (cap + 64) + b'"}', mtime=0)


class HttpDb(RpcDb):
    def __init__(self, conn=None):
        super().__init__(conn)
        self.http = requests.Session()
        self.now = 0
        self.by = []          # (event op, "function" or "rpc") per call, in order
        self.cfg = {}

    def reset(self, cfg, start):
        super().reset(cfg, start)
        self.now = start
        self.by = []
        self.cfg = cfg

    def israel_date(self) -> str:
        return self.conn.execute("select app.israel_date(%s)::text", (self.now,)).fetchone()[0]

    def remember(self, key_text: str):
        self.keys[key_hash(SECRET, key_text, self.israel_date())] = key_text

    def send(self, op, body, ctx=None, oversize=None, session=None):
        ctx = ctx or {}
        rid = body.get("ride_id") if isinstance(body, dict) else None
        headers = {"x-rm-test-token": TOKEN, "x-rm-test-now": str(self.now),
                   "x-rm-test-attested": "1" if ctx.get("attested") else "0",
                   "content-type": "application/json", "content-encoding": "gzip"}
        if ctx.get("addr"):
            headers["x-rm-test-addr"] = ctx["addr"]
            from ingest_ref.admission import address_key  # noqa: WPS433
            self.remember(address_key(ctx["addr"]))
        else:
            headers["x-rm-test-addr"] = ride_addr(str(rid))
            text = f"ride:{rid}"
            self.keys[key_hash(SECRET, self.addr_key_of(ride_addr(str(rid))), self.israel_date())] = text
        if oversize:
            cap = self.cfg["payload"]["max_chunk_gzip_bytes" if oversize == "gzip" else "max_chunk_json_bytes"]
            data = oversize_body(oversize, cap)
        else:
            raw, data = canonical(body)
            if "gzip_bytes" in ctx:
                assert len(data) == ctx["gzip_bytes"] and len(raw) == ctx["json_bytes"], "size drift"
            else:
                headers["x-rm-test-gzip-bytes"] = "0"
        r = (session or self.http).post(f"{BASE}/{op}", data=data, headers=headers, timeout=60)
        if r.status_code >= 500 and r.status_code != 503:
            raise RuntimeError(f"function answered {r.status_code}")
        out = {"http": r.status_code, "body": r.json()}
        if r.status_code in (429, 503) and r.headers.get("retry-after") != str(out["body"].get("retry_after_s")):
            raise RuntimeError("Retry-After header does not mirror retry_after_s")
        self.by.append((op, r.headers.get("x-rm-test-by")))
        files = r.headers.get("x-rm-test-files")
        if files and rid:
            f = json.loads(files)
            for kind in f.get("write", []):
                self.files[kind].add(rid)
            for kind in f.get("remove", []):
                self.files[kind].discard(rid)
        return out

    @staticmethod
    def addr_key_of(addr: str) -> str:
        from ingest_ref.admission import address_key  # noqa: WPS433
        return address_key(addr)

    def apply(self, e, conn=None, session=None):
        if e["op"] in ("chunk", "finish", "delete"):
            return self.send(e["op"], e.get("body"), e.get("ctx"), e.get("oversize"), session)
        return self.step(e)

    def step(self, e):
        out = super().step(e)
        if e["op"] == "advance":
            self.now += int(e["s"])
        elif e["op"] == "housekeeping":
            self.conn.execute("select app.gate_housekeeping()")
        return out

    def http_view(self) -> dict:
        view = self.rpc_view()
        req = {}
        for h, start, n in self.conn.execute(
                "select key_hash, extract(epoch from window_start)::bigint, count from app.rate_limits "
                "where scope = 'requests_hour'").fetchall():
            req[f"{self.keys.get(bytes(h), bytes(h).hex())}|{start}"] = n
        view["requests"] = dict(sorted(req.items()))
        return view
