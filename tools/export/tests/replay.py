"""Replay a W30 publication history on the local database and the W30 model in lockstep.

Every upload, delete and allowlist change goes to the W06 RPCs (supabase/harness/rpcdb.py)
and to the model; every answer must match. A nightly run is the model's `nightly` and
export.nightly.run; a weekly run the model's `weekly` and export.weekly.run, writing to a
private and a public directory. After each run the caller's check compares the files with
the model's publication view.

About half the rides are attested (trust 2), chosen by ride ID, so a ride keeps its trust
when a shuffle moves its upload.
"""

from __future__ import annotations

import json
from pathlib import Path

from export import nightly, weekly
from export.db import Db
from export.stores import LocalStore
from ingest_gen import histories as H
from ingest_gen import rides as R
from ingest_ref.config import with_values
from ingest_ref.model import Model
from rpcdb import RpcDb, diff

W24_TABLES = ("app.ride_objects", "app.releases", "app.segment_stats", "app.route_stats")


def attested(ride_id: str) -> bool:
    return int(ride_id[:2], 16) % 2 == 0


class Stopped(BaseException):
    """A run killed in the middle of its file work. Not an Exception, so no handler of the
    jobs keeps the run alive, as with a real kill."""


class Faults:
    """Stops a run at random put and delete calls, before or after the call's effect. At
    most `most` stops per run, so the reruns end."""

    def __init__(self, rng, p=0.15, most=4):
        self.rng, self.p, self.most = rng, p, most
        self.left = 0
        self.stops = 0

    def hit(self):
        if self.left and self.rng.random() < self.p:
            self.left -= 1
            self.stops += 1
            raise Stopped()


class FaultyStore(LocalStore):
    def __init__(self, root, faults):
        super().__init__(root)
        self.faults = faults

    def put(self, key, data):
        self.faults.hit()
        super().put(key, data)
        self.faults.hit()

    def delete(self, key):
        self.faults.hit()
        super().delete(key)
        self.faults.hit()


class Replay:
    def __init__(self, cfg, timeline, root: Path, publication=None, faults=None):
        c = H.scaled_config(cfg)
        if publication:
            c = with_values(c, publication=publication)
        self.cfg = c
        self.timeline = timeline
        start = timeline[0][0] - 60
        self.m = Model(c, start)
        self.rpc = RpcDb()
        self.rpc.reset(c, start)
        with self.rpc.conn.transaction():
            self.rpc.conn.execute("truncate " + ", ".join(W24_TABLES))
        self.db = Db()
        self.faults = faults
        self.private = FaultyStore(root / "private", faults) if faults else LocalStore(root / "private")
        self.public = FaultyStore(root / "public", faults) if faults else LocalStore(root / "public")
        self.weekly_snapshots = []  # public tree after each weekly run

    def close(self):
        self.db.close()
        self.rpc.conn.close()

    def _both(self, e):
        want = self.m.apply(e)
        got = self.rpc.apply(e)
        if e["op"] in ("chunk", "finish", "delete"):
            assert got == want, f"{e['op']}: {diff(got, want)}"

    def _job(self, job):
        """Run a job; with faults, rerun it from the start each time it is stopped."""
        if self.faults:
            self.faults.left = self.faults.most
        while True:
            try:
                return job(self.db, self.private, self.public)
            except Stopped:
                pass

    def run(self, on_nightly=None, on_weekly=None):
        for t, _, _, p in self.timeline:
            if t > self.m.now:
                self._both({"op": "advance", "s": t - self.m.now})
            k = p["kind"]
            if k == "upload":
                r = p["ride"]
                ctx = {"attested": attested(r["ride_id"])}
                if ctx["attested"]:
                    r["header"]["attestation"] = {"kind": "play_integrity" if r["header"]["platform"] == "android"
                                                  else "app_attest", "token": "tok" + "A" * 20}
                for body in R.chunks_of(r, p["sizes"]):
                    self._both({"op": "chunk", "body": body, "ctx": ctx})
                self._both({"op": "finish", "body": R.finish_of(r, len(p["sizes"]))})
            elif k == "delete":
                self._both({"op": "delete", "body": R.delete_of(p["ride"])})
            elif k == "allow":
                self._both({"op": "set_config", "key": "publish_filter_versions", "value": p["value"]})
            elif k == "nightly":
                self.m.apply({"op": "nightly"})
                self._job(nightly.run)
                if on_nightly:
                    on_nightly(self)
            elif k == "weekly":
                want = self.m.apply({"op": "weekly"})
                out = self._job(weekly.run)
                assert out["missing"] == 0
                if self.faults:  # a rerun releases nothing; the next night clears leftovers
                    self._job(nightly.run)
                else:
                    assert out["released"] == want["released"], (out, want)
                self.weekly_snapshots.append(self.tree())
                if on_weekly:
                    on_weekly(self)
        return self

    # ---- reading the output ----------------------------------------------------------------
    def tree(self) -> dict:
        return {k: self.public.get(k) for k in self.public.keys()}

    def public_json(self, key):
        data = self.public.get(key)
        return None if data is None else json.loads(data)

    def ride_file_ids(self) -> set:
        return {k[len("rides/"):-len(".json")] for k in self.public.keys("rides/") if k != "rides/index.json"}

    def private_ids(self) -> dict:
        """kind -> ride IDs with an object in the private store (through ride_objects)."""
        out = {"archive": set(), "staged": set()}
        for key, kind, rid in self.db.rows("select object_key, kind, ride_id::text from app.ride_objects"):
            assert self.private.exists(key), "a recorded object is missing"
            out[kind].add(rid)
        return out
