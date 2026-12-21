"""The ingest function's own controls in front of the RPCs (plan section 5, W07): the
request limit per address, the payload cap, and at chunk 0 the breaker, the rides per
address and the daily budgets with the reserved attested share and pressure mode.

Order: before every call, the hourly request limit (429) then the payload cap (413).
When a new ride would open (after its hard checks passed): breaker (503), rides per
address today (429), daily budgets (429). A ride is charged at chunk 0: one ride and its
header sample_count in rows. Archive bytes are charged for every stored chunk and checked
at chunk 0 only, so a ride that got in can always finish.

Model definitions where the plan is silent (see INTERFACE.md):
- One rides-per-address counter per day for both classes (app.rate_limits has one
  rides_day scope). A new ride is refused when the counter has reached the limit of its
  own class: 6 unattested, 30 attested, 2 for either class in pressure mode.
- Pressure for attested rides: any budget used to pressure_at of the whole budget (both
  classes counted). For unattested rides: any unattested use at pressure_at of its share.
- The request counter counts admitted requests only, so it never passes the limit.
- Retry-After: to the next hour for the request limit; to the next Israel midnight for
  rides per address, budgets and the breaker (the nightly job measures sizes daily)."""

from __future__ import annotations

import gzip
import ipaddress
import json
import math
from fractions import Fraction

from . import clock
from .responses import limited, resp

RESOURCES = ("rides", "sample_rows", "archive_bytes")


def address_key(addr: str) -> str:
    ip = ipaddress.ip_address(addr)
    if ip.version == 6:
        return str(ipaddress.ip_network(f"{addr}/64", strict=False))
    return str(ip)


def body_sizes(body) -> tuple[int, int]:
    """(json bytes, gzip bytes) of the canonical encoding a harness may also use."""
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return len(raw), len(gzip.compress(raw, compresslevel=6, mtime=0))


class Gate:
    def __init__(self):
        self.requests = {}   # (address key, hour start) -> admitted requests
        self.rides_day = {}  # (address key, Israel date) -> rides opened
        self.measured = {"db_bytes": 0, "storage_bytes": 0}
        self.last = None     # why the last refusal happened; diagnostics, not state

    # ---- every call -------------------------------------------------------------------
    def before_call(self, server, ctx):
        now, pa = server.now, server.cfg["per_address"]
        cls = "attested" if ctx.get("attested") else "unattested"
        slot = (address_key(ctx["addr"]), clock.hour_start(now))
        if self.requests.get(slot, 0) >= pa["requests_per_hour"]:
            server.count("limit_refused", cls)
            self.last = "hour_limit"
            return limited("rate_limited", slot[1] + clock.HOUR_S - now)
        self.requests[slot] = self.requests.get(slot, 0) + 1
        cap = server.cfg["payload"]
        if ctx.get("json_bytes", 0) > cap["max_chunk_json_bytes"] or \
                ctx.get("gzip_bytes", 0) > cap["max_chunk_gzip_bytes"]:
            self.last = "too_large"
            return resp("too_large")
        return None

    # ---- chunk 0 ----------------------------------------------------------------------
    def level(self, cfg) -> str:
        b, m = cfg["breaker"], self.measured
        if m["db_bytes"] >= b["db_closed_bytes"] or m["storage_bytes"] >= b["storage_closed_bytes"]:
            return "closed"
        if m["db_bytes"] >= b["db_attested_only_bytes"] or \
                m["storage_bytes"] >= b["storage_attested_only_bytes"]:
            return "attested_only"
        return "open"

    @staticmethod
    def used(server, res, cls):
        return server.counters.get((clock.date_str(server.now), res, cls), 0)

    @staticmethod
    def shares(cfg, res):
        """(whole budget, unattested share) of one resource, exact."""
        b = cfg["daily_budget"]
        whole = b[res]
        return whole, math.floor(whole * Fraction(str(b["unattested_share"])))

    def pressure(self, server, cls) -> bool:
        at = Fraction(str(server.cfg["daily_budget"]["pressure_at"]))
        for res in RESOURCES:
            whole, share = self.shares(server.cfg, res)
            if cls == "attested":
                total = self.used(server, res, "attested") + self.used(server, res, "unattested")
                if total >= at * whole:
                    return True
            elif self.used(server, res, "unattested") >= at * share:
                return True
        return False

    def admit(self, server, header, ctx, cls):
        cfg, now = server.cfg, server.now
        to_midnight = clock.next_local_midnight(now) - now
        lvl = self.level(cfg)
        if lvl == "closed" or (lvl == "attested_only" and cls == "unattested"):
            server.count("breaker_refused", cls)
            self.last = f"breaker_{lvl}"
            return limited("unavailable", to_midnight)
        pa = cfg["per_address"]
        pressure = self.pressure(server, cls)
        if pressure:
            limit = pa["rides_per_day_pressure"]
        else:
            limit = pa["rides_per_day_attested" if cls == "attested" else "rides_per_day_unattested"]
        slot = (address_key(ctx["addr"]), clock.date_str(now))
        if self.rides_day.get(slot, 0) >= limit:
            server.count("limit_refused", cls)
            self.last = "address_rides_pressure" if pressure else "address_rides"
            return limited("rate_limited", to_midnight)
        need = {"rides": 1, "sample_rows": header["sample_count"],
                "archive_bytes": self.gzip_bytes(ctx)}
        for res in RESOURCES:
            whole, share = self.shares(cfg, res)
            mine = self.used(server, res, cls)
            total = mine + self.used(server, res, "attested" if cls == "unattested" else "unattested")
            if total + need[res] > whole or (cls == "unattested" and mine + need[res] > share):
                server.count("budget_refused", cls)
                self.last = f"budget_{res}_{cls}"
                return limited("rate_limited", to_midnight)
        server.count("rides", cls)
        server.count("sample_rows", cls, header["sample_count"])
        self.rides_day[slot] = self.rides_day.get(slot, 0) + 1
        return None

    @staticmethod
    def gzip_bytes(ctx):
        return int(ctx.get("gzip_bytes", 0))

    def charge_archive(self, server, ctx, cls):
        server.count("archive_bytes", cls, self.gzip_bytes(ctx))

    # ---- nightly ----------------------------------------------------------------------
    def measure(self, db_bytes: int, storage_bytes: int):
        self.measured = {"db_bytes": db_bytes, "storage_bytes": storage_bytes}

    def housekeeping(self, server):
        now, today = server.now, clock.date_str(server.now)
        self.requests = {k: v for k, v in self.requests.items() if k[1] + clock.HOUR_S > now}
        self.rides_day = {k: v for k, v in self.rides_day.items() if k[1] >= today}
