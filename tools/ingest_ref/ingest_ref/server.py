"""Ride states on the server (plan section 5, "Ride states on the server"): the core that
the RPCs ingest_chunk, finish_ride, delete_ride and housekeeping (W06) are tested against.
Admission of new rides (admission.py) is part of ingest_chunk. With a Gate (gate.py) in
front, the function's own checks (W07) run before every call.

State is plain dicts so a harness can compare it (see snapshot.py). Order of decisions in
a chunk call, the first that applies wins:
  envelope invalid -> 422 schema, nothing changes
  tombstone -> 410 | stub -> 422 with the stub's check
  ride exists: wrong secret -> 403; seq stored -> 200 duplicate (same hash) or 409
      (seq_content when open, ride_finished when finished); ride finished -> 409
      ride_finished
  no ride: seq above 0 -> 404; header version not accepted -> 426
  hard checks (schema, limits, C2, C1, C3) fail -> ride removed, stub, 422
  no ride: admission (breaker 503, rides per address 429, budgets 429); ride opened
  chunk stored, archive bytes charged -> 200 stored
With a gate, the function's request limit (429) and payload cap (413) come first.
Stored expiry times (open_until, stub expires_at) are rounded up to the hour."""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import re

from . import checks, clock, schema
from .admission import Admission
from .responses import conflict, invalid, resp

_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\Z")
_SECRET = re.compile(r"^[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]\Z")


def secret_hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def release_not_before(received: dt.date) -> dt.date:
    """Monday after the week that follows the received week: the first weekly run that
    may release the ride's batch."""
    return clock.week_monday(received) + dt.timedelta(days=14)


class Server:
    def __init__(self, cfg, now: int, gate=None, summary_rows=None):
        self.cfg = cfg
        self.now = now
        self.gate = gate
        self.admission = Admission()
        self.last = None  # why the last refusal happened; diagnostics, not state
        self.by = None    # who answered the last call: "function" (gate) or "rpc"
        # (ride) -> (ride_segments rows, ride_events rows). process_ride (W06 S2) owns
        # these counts; the model only applies the cap. Harnesses pass their own counts.
        self.summary_rows = summary_rows or (lambda ride: (0, 0))
        self.rides = {}
        self.stubs = {}
        self.tombstones = {}
        self.files = {"archive": set(), "staged": set()}
        self.counters = {}

    # ---- helpers ----------------------------------------------------------------------
    def count(self, counter, trust_class, n=1):
        key = (clock.date_str(self.now), counter, trust_class)
        self.counters[key] = self.counters.get(key, 0) + n

    @staticmethod
    def _envelope(body, keys):
        if not isinstance(body, dict):
            return None
        rid, sec = body.get("ride_id"), body.get("ride_secret")
        if not (isinstance(rid, str) and _ID.match(rid) and isinstance(sec, str)
                and _SECRET.match(sec)):
            return None
        for k in keys:
            v = body.get(k)
            if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 7:
                return None
        return rid, sec

    def _secret_ok(self, ride, secret):
        return hmac.compare_digest(ride["secret_hash"], secret_hash(secret))

    def _version_error(self, header):
        if not isinstance(header, dict):
            return None
        for field, key, typ in (("schema_version", "accepted_schema_versions", int),
                                ("filter_version", "accepted_filter_versions", int),
                                ("geom_version", "accepted_geom_versions", str)):
            v = header.get(field)
            if isinstance(v, typ) and not isinstance(v, bool) and v not in self.cfg[key]:
                return resp("upgrade_required")
        return None

    def _remove(self, rid):
        ride = self.rides.pop(rid)
        self.files["archive"].discard(rid)
        self.files["staged"].discard(rid)
        return ride

    def _reject(self, rid, check, trust_class):
        if rid in self.rides:
            self._remove(rid)
        hours = self.cfg["housekeeping"]["rejected_stub_hours"]
        self.stubs[rid] = {"check": check,
                           "expires_at": clock.ceil_hour(self.now + hours * clock.HOUR_S)}
        self.count("rejected", trust_class)
        return invalid(check)

    # ---- calls ------------------------------------------------------------------------
    def chunk(self, body, ctx=None):
        ctx = ctx or {}
        self.by = "rpc"
        if self.gate:
            early = self.gate.before_call(self, ctx)
            if early:
                self.by = "function"
                return early
        env = self._envelope(body, ["seq"])
        if env is None:
            return invalid("schema")
        rid, secret = env
        seq = body["seq"]
        if rid in self.tombstones:
            return resp("gone")
        if rid in self.stubs:
            return invalid(self.stubs[rid]["check"])
        ride = self.rides.get(rid)
        h = checks.chunk_hash(body)
        if ride is not None:
            if not self._secret_ok(ride, secret):
                return resp("wrong_secret")
            finished = ride["status"] != "open"
            if seq in ride["chunks"]:
                if ride["chunks"][seq]["hash"] == h:
                    return resp("duplicate")
                return conflict("ride_finished" if finished else "seq_content")
            if finished:
                return conflict("ride_finished")
            header = ride["header"]
            stored = sum(len(c["samples"]) for c in ride["chunks"].values())
            trust_class = "attested" if ride["trust"] == 2 else "unattested"
        else:
            if seq != 0:
                return resp("unknown_ride")
            header = body.get("ride")
            err = self._version_error(header)
            if err:
                return err
            stored = 0
            attested = bool(ctx.get("attested")) and isinstance(header, dict) \
                and "attestation" in header
            trust_class = "attested" if attested else "unattested"
        check = checks.chunk_checks(body, header, stored, self.now, self.cfg)
        if check:
            return self._reject(rid, check, trust_class)
        if ride is None:
            refused = self.admission.admit(self, rid, header, ctx, trust_class)
            if refused:
                return refused
            hours = self.cfg["housekeeping"]["open_ride_hours"]
            ride = self.rides[rid] = {
                "secret_hash": secret_hash(secret), "status": "open",
                "trust": 2 if trust_class == "attested" else 1,
                "received_date": clock.date_str(self.now),
                "open_until": clock.ceil_hour(self.now + hours * clock.HOUR_S),
                "header": header, "chunks": {}, "finish_answer": None,
                "content_hash": None, "from_station": None, "to_station": None,
                "quarantine": [], "staged_on": None, "publish_batch": None}
        ride["chunks"][seq] = {"hash": h, "samples": body["samples"]}
        self.admission.charge_archive(self, ctx, trust_class)
        return resp("stored")

    def finish(self, body, ctx=None):
        ctx = ctx or {}
        self.by = "rpc"
        if self.gate:
            early = self.gate.before_call(self, ctx)
            if early:
                self.by = "function"
                return early
        if not schema.valid("finish", body):
            return invalid("schema")
        rid = body["ride_id"]
        if rid in self.tombstones:
            return resp("gone")
        if rid in self.stubs:
            return invalid(self.stubs[rid]["check"])
        ride = self.rides.get(rid)
        if ride is None:
            return resp("unknown_ride")
        if not self._secret_ok(ride, body["ride_secret"]):
            return resp("wrong_secret")
        if ride["finish_answer"] is not None:
            return ride["finish_answer"]
        n = body["chunk_count"]
        if any(seq not in ride["chunks"] for seq in range(n)):
            return conflict("missing_chunk")
        stored = sum(len(c["samples"]) for c in ride["chunks"].values())
        if any(seq >= n for seq in ride["chunks"]) or body["sample_count"] != stored \
                or stored != ride["header"]["sample_count"]:
            return conflict("count_mismatch")
        trust_class = "attested" if ride["trust"] == 2 else "unattested"
        check, pair = checks.finish_hard_checks(ride, self.cfg)
        if check:
            return self._reject(rid, check, trust_class)
        ride["from_station"], ride["to_station"] = pair
        reasons = []
        ch = checks.content_hash(checks.ride_samples(ride))
        if any(r["content_hash"] == ch for r in self.rides.values()):
            reasons.append("replay")
        else:
            ride["content_hash"] = ch
        reasons += checks.soft_checks(ride, self.cfg)
        segs, events = self.summary_rows(ride)
        cap = self.cfg["summary_cap"]
        if segs > cap["ride_segments"] or events > cap["ride_events"]:
            reasons.append("summary_cap")
        ride["open_until"] = None
        ride["quarantine"] = reasons
        self.files["archive"].add(rid)
        if reasons:
            ride["status"] = "quarantined"
            self.count("quarantined", trust_class)
            answer = resp("quarantined")
        else:
            ride["status"] = "processed"
            rnb = release_not_before(dt.date.fromisoformat(ride["received_date"]))
            answer = resp("accepted", release_not_before=rnb.isoformat())
        ride["finish_answer"] = answer
        return answer

    def delete(self, body, ctx=None):
        ctx = ctx or {}
        self.by = "rpc"
        if self.gate:
            early = self.gate.before_call(self, ctx)
            if early:
                self.by = "function"
                return early
        if not schema.valid("delete", body):
            return invalid("schema")
        rid = body["ride_id"]
        ride = self.rides.get(rid)
        if ride is None:
            return resp("deleted")
        if not self._secret_ok(ride, body["ride_secret"]):
            return resp("wrong_secret")
        self._remove(rid)
        self.tombstones[rid] = {"deleted_date": clock.date_str(self.now),
                                "was_published": ride["status"] == "published",
                                "publish_batch": ride["publish_batch"]}
        return resp("deleted")

    # ---- housekeeping (nightly) -------------------------------------------------------
    def housekeeping(self):
        """Open rides and stubs whose time is up (now >= open_until or expires_at) are
        removed. No tombstone is written, so the phone can start the ride again."""
        for rid in [r for r, ride in self.rides.items()
                    if ride["status"] == "open" and self.now >= ride["open_until"]]:
            self._remove(rid)
        for rid in [r for r, s in self.stubs.items() if self.now >= s["expires_at"]]:
            del self.stubs[rid]
        self.admission.housekeeping(self)
        if self.gate:
            self.gate.housekeeping(self)
