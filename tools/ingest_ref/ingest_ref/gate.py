"""The ingest function's own checks (W07), in front of every RPC call (plan section 5).
Admission of new rides (breaker, rides per address, budgets) is not here: it runs inside
ingest_chunk (admission.py, W06), after the hard checks (W30 review blocker 2).

The function owns, before every call, in this order: the hourly request limit per
address key (429, Retry-After to the next hour) and the payload cap (413, from the wire
size and the size after gunzip). It also owns what the model does not compute: gunzip
and JSON parsing, the HMAC of the address key, and the attestation verifier. It then
calls the RPC: ingest_chunk(body, p_addr_key, p_attested, p_gzip_bytes),
finish_ride(body) or delete_ride(body).

Model definitions where the plan is silent (see INTERFACE.md):
- The request counter counts admitted requests only, so it never passes the limit.
- A request the function refuses never reaches the RPC. The hour limit writes one
  limit_refused counter row; the payload cap writes none."""

from __future__ import annotations

import gzip
import json

from . import clock
from .admission import address_key
from .responses import limited, resp


def body_sizes(body) -> tuple[int, int]:
    """(json bytes, gzip bytes) of the canonical encoding a harness may also use."""
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return len(raw), len(gzip.compress(raw, compresslevel=6, mtime=0))


class Gate:
    def __init__(self):
        self.requests = {}   # (address key, hour start) -> admitted requests

    def before_call(self, server, ctx):
        now, pa = server.now, server.cfg["per_address"]
        cls = "attested" if ctx.get("attested") else "unattested"
        slot = (address_key(ctx["addr"]), clock.hour_start(now))
        if self.requests.get(slot, 0) >= pa["requests_per_hour"]:
            server.count("limit_refused", cls)
            server.last = "hour_limit"
            return limited("rate_limited", slot[1] + clock.HOUR_S - now)
        self.requests[slot] = self.requests.get(slot, 0) + 1
        cap = server.cfg["payload"]
        if ctx.get("json_bytes", 0) > cap["max_chunk_json_bytes"] or \
                ctx.get("gzip_bytes", 0) > cap["max_chunk_gzip_bytes"]:
            server.last = "too_large"
            return resp("too_large")
        return None

    def housekeeping(self, server):
        now = server.now
        self.requests = {k: v for k, v in self.requests.items() if k[1] + clock.HOUR_S > now}
