"""The stable interface: one Model, one event at a time.

    m = Model(cfg, now, gate=False)          # gate=True adds the function's own checks
    out = m.apply({"op": "chunk", "body": {...}, "ctx": {...}})   # -> response or None
    m.snapshot("rpc" | "http" | "publication")                     # -> comparable dict

Events (all JSON):
  chunk, finish, delete   {"body": request body, "ctx": {"addr", "attested",
                           "gzip_bytes", "json_bytes"}}; a chunk reads addr, attested
                           and gzip_bytes (the ingest_chunk inputs, admission.py); the
                           gate also reads addr and both sizes on every call
  advance                 {"s": seconds}
  housekeeping            nightly removal of expired open rides, stubs, limiter windows
  measure                 {"db_bytes", "storage_bytes"}: the nightly size measurement
  stage                   nightly staging and removal of deleted rides' public files
  nightly                 housekeeping then stage
  weekly                  weekly release
  set_config              {"key", "value"}: change one app.config row
Calls answer a response {"http", "body"}; the other events answer None, except weekly,
which answers {"released": n}."""

from __future__ import annotations

import copy

from .gate import Gate
from .publication import Publication
from .server import Server


class Model:
    def __init__(self, cfg, now: int, gate: bool = False, summary_rows=None):
        self.server = Server(copy.deepcopy(cfg), now, gate=Gate() if gate else None,
                             summary_rows=summary_rows)
        self.publication = Publication()

    @property
    def now(self):
        return self.server.now

    def apply(self, event):
        op, s = event["op"], self.server
        if op in ("chunk", "finish", "delete"):
            return getattr(s, op)(event["body"], event.get("ctx") or {})
        if op == "advance":
            s.now += int(event["s"])
        elif op == "housekeeping":
            s.housekeeping()
        elif op == "measure":
            s.admission.measure(event["db_bytes"], event["storage_bytes"])
        elif op == "stage":
            self.publication.stage(s)
        elif op == "nightly":
            s.housekeeping()
            self.publication.stage(s)
        elif op == "weekly":
            return {"released": self.publication.weekly(s)}
        elif op == "set_config":
            s.cfg[event["key"]] = copy.deepcopy(event["value"])
        else:
            raise ValueError(f"unknown event {op}")
        return None

    def snapshot(self, view: str = "rpc") -> dict:
        s = self.server
        out = {
            "now": s.now,
            "rides": {rid: {"status": r["status"], "trust": r["trust"],
                            "received_date": r["received_date"],
                            "chunks": sorted(r["chunks"]),
                            "samples": sum(len(c["samples"]) for c in r["chunks"].values()),
                            "open_until": r["open_until"],
                            "from_station": r["from_station"], "to_station": r["to_station"],
                            "staged_on": r["staged_on"], "publish_batch": r["publish_batch"]}
                      for rid, r in sorted(s.rides.items())},
            "stubs": {rid: st["check"] for rid, st in sorted(s.stubs.items())},
            "tombstones": {rid: dict(t) for rid, t in sorted(s.tombstones.items())},
            "files": {k: sorted(v) for k, v in s.files.items()},
            "counters": {"|".join(k): v for k, v in sorted(s.counters.items())},
            "admission": {
                "rides_day": {f"{k}|{d}": n for (k, d), n in sorted(s.admission.rides_day.items())},
                "breaker": s.admission.level(s.cfg)},
        }
        if view == "http" and s.gate:
            out["requests"] = {f"{k}|{h}": n for (k, h), n in sorted(s.gate.requests.items())}
        if view == "publication":
            out["public"] = copy.deepcopy(self.publication.public)
        return out
