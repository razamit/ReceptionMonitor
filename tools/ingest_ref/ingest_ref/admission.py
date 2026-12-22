"""Admission of a new ride, inside the ingest_chunk RPC (W06), in the same transaction as
the insert (plan section 5; W30 review blocker 2). The ingest function (W07, gate.py)
does not check any of this itself: it passes three inputs and ingest_chunk decides.

Inputs from the function, read from the event's ctx:
  addr        stands for p_addr_key, the HMAC of the address key. The model keys by the
              address key itself (IPv4 as is, IPv6 its /64). Without addr the key is
              "ride:<ride_id>", so each ride counts alone (cases made without the
              function); a harness passes that text as the key.
  attested    p_attested, the attestation verifier's verdict for chunk 0
  gzip_bytes  p_gzip_bytes, the request size on the wire; 0 when absent

What it owns, after the hard checks of chunk 0 passed and only for a new ride: the
breaker (503), rides per address today (429), the daily budgets with the reserved
attested share and pressure mode (429), then the charge of one ride and its header
sample_count. Archive bytes are charged for every stored chunk and checked at chunk 0
only, so a ride that got in can always finish.

Model definitions where the plan is silent (see INTERFACE.md):
- One rides-per-address counter per day for both classes (app.rate_limits has one
  rides_day scope). A new ride is refused when the counter has reached the limit of its
  own class: 6 unattested, 30 attested, 2 for either class in pressure mode.
- Pressure for attested rides: any budget used to pressure_at of the whole budget (both
  classes counted). For unattested rides: any unattested use at pressure_at of its share.
- Retry-After runs to the next Israel midnight (the nightly job measures sizes daily)."""

from __future__ import annotations

import ipaddress
import math
from fractions import Fraction

from . import clock
from .responses import limited

RESOURCES = ("rides", "sample_rows", "archive_bytes")


def address_key(addr: str) -> str:
    ip = ipaddress.ip_address(addr)
    if ip.version == 6:
        return str(ipaddress.ip_network(f"{addr}/64", strict=False))
    return str(ip)


def key_of(ctx, ride_id) -> str:
    return address_key(ctx["addr"]) if ctx.get("addr") else f"ride:{ride_id}"


def gzip_bytes(ctx) -> int:
    return int(ctx.get("gzip_bytes", 0))


class Admission:
    def __init__(self):
        self.rides_day = {}  # (address key, Israel date) -> rides opened
        self.measured = {"db_bytes": 0, "storage_bytes": 0}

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

    def admit(self, server, rid, header, ctx, cls):
        """None when the new ride may open (and is charged), else the refusal."""
        cfg, now = server.cfg, server.now
        to_midnight = clock.next_local_midnight(now) - now
        lvl = self.level(cfg)
        if lvl == "closed" or (lvl == "attested_only" and cls == "unattested"):
            server.count("breaker_refused", cls)
            server.last = f"breaker_{lvl}"
            return limited("unavailable", to_midnight)
        pa = cfg["per_address"]
        pressure = self.pressure(server, cls)
        if pressure:
            limit = pa["rides_per_day_pressure"]
        else:
            limit = pa["rides_per_day_attested" if cls == "attested" else "rides_per_day_unattested"]
        slot = (key_of(ctx, rid), clock.date_str(now))
        if self.rides_day.get(slot, 0) >= limit:
            server.count("limit_refused", cls)
            server.last = "address_rides_pressure" if pressure else "address_rides"
            return limited("rate_limited", to_midnight)
        need = {"rides": 1, "sample_rows": header["sample_count"], "archive_bytes": gzip_bytes(ctx)}
        for res in RESOURCES:
            whole, share = self.shares(cfg, res)
            mine = self.used(server, res, cls)
            total = mine + self.used(server, res, "attested" if cls == "unattested" else "unattested")
            if total + need[res] > whole or (cls == "unattested" and mine + need[res] > share):
                server.count("budget_refused", cls)
                server.last = f"budget_{res}_{cls}"
                return limited("rate_limited", to_midnight)
        server.count("rides", cls)
        server.count("sample_rows", cls, header["sample_count"])
        self.rides_day[slot] = self.rides_day.get(slot, 0) + 1
        return None

    @staticmethod
    def charge_archive(server, ctx, cls):
        server.count("archive_bytes", cls, gzip_bytes(ctx))

    # ---- nightly ----------------------------------------------------------------------
    def measure(self, db_bytes: int, storage_bytes: int):
        self.measured = {"db_bytes": db_bytes, "storage_bytes": storage_bytes}

    def housekeeping(self, server):
        today = clock.date_str(server.now)
        self.rides_day = {k: v for k, v in self.rides_day.items() if k[1] >= today}
