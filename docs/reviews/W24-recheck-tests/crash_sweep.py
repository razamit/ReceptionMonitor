"""W24 re-check: the deletion order inside a weekly run and after a crash at every step.

A world of eight staged rides that are due (tools/export/tests/test_faults.py, World). One
ride, the victim, is deleted and the delete is answered. Rule: from that answer on its
ride file is never written, the same night's nightly run leaves no file and no private
object of it, and after the next weekly run it stands in tombstones.json only (or
nowhere when it was never released). It never comes back, also not a week later.

Modes, each over every put and delete call k of the run (both stores):
  delete    weekly run: the delete is answered at call k, the run goes on to its end.
  crash-nw  weekly run: delete answered at call k and the run is killed there. Then a
            nightly run, a weekly rerun, and the weekly run of the next week.
  crash-w   the same without the nightly run (the weekly rerun comes first).
  withhold  the ride's filter version has left the allowlist; the weekly run that moves
            its file to the private store is killed at call k, the ride is deleted, the
            version returns, weekly rerun, nightly.
  nightly   nightly run with deleted rides waiting: killed at call k, then rerun.

Usage: crash_sweep.py [mode ...]   (default: all). Exit code: number of broken rules.

Self check: with RM_SWEEP_FAULT=1 the weekly job writes a ride file without the look at
the ride (the state before the fix of finding 5). The sweep must then report broken rules;
`RM_SWEEP_FAULT=1 crash_sweep.py delete` did, see crash_sweep_fault.out.txt."""

from __future__ import annotations

import os
import sys
import tempfile
import threading
from pathlib import Path

from _recheck import DAY, Crash, Ops, World, bundle_and_config, names

broken = []


def note(mode, k, text):
    broken.append((mode, k, text))
    print(f"BROKEN   {mode} at call {k}: {text}")


def world(tmp, g, cfg):
    return World(g, cfg, Path(tmp))


def count_calls(g, cfg, job):
    with tempfile.TemporaryDirectory() as tmp:
        w = world(tmp, g, cfg)
        try:
            ops = Ops(w.rp)
            job(w)
            return ops.n
        finally:
            w.rp.close()


def end_state(mode, k, w, rid, released, private=True):
    """After the last weekly run: the ride is in no file but tombstones.json. With
    private=False no nightly run came yet, so its private objects may still be there."""
    named = names(w.rp, rid)
    if not named <= {"tombstones.json"}:
        note(mode, k, f"the deleted ride is named in {sorted(named)}")
    if not released and named:
        note(mode, k, f"a ride that was never released is named in {sorted(named)}")
    alive = {r for (r,) in w.rp.db.rows("select ride_id::text from app.rides")}
    if w.rp.ride_file_ids() - alive:
        note(mode, k, "the ride file of the deleted ride is public")
    if private and w.left_of_deleted():
        note(mode, k, "a private object of the deleted ride is left after the nightly run")
    index = w.rp.public_json("rides/index.json")
    if index and {r["ride_id"] for r in index["rides"]} != w.rp.ride_file_ids():
        note(mode, k, "rides/index.json and the ride files differ")


def weekly_modes(g, cfg, modes):
    n = count_calls(g, cfg, lambda w: w.weekly())
    print(f"weekly run of the world: {n} store calls")
    transient = waited = 0
    for mode in modes:
        for k in range(n + 1):
            with tempfile.TemporaryDirectory() as tmp:
                w = world(tmp, g, cfg)
                try:
                    victim = w.rides[3]
                    rid = victim["ride_id"]
                    state = {}

                    def act():
                        """The delete runs beside the job. At the put of the ride's own file the
                        job holds the ride lock, so the delete waits and is answered after it."""
                        state["published"] = w.rp.db.one(
                            "select status = 'published' from app.rides where ride_id = %s", (rid,))
                        t = threading.Thread(target=w.delete, args=(victim,))
                        t.start()
                        t.join(1.0)
                        if t.is_alive():
                            ops.pending = t
                            state["waited"] = k
                        else:
                            ops.mark()

                    ops = Ops(w.rp, at=k, act=act, crash=mode != "delete")
                    try:
                        w.weekly()
                    except Crash:
                        pass
                    ops.settle()
                    waited += "waited" in state
                    if "published" not in state:  # k is past the last call: delete after the run
                        act()
                    late = [key for key, data in ops.late_puts if rid in key]
                    if late:
                        note(mode, k, f"the ride file was written after the delete was answered: {late}")
                    transient += any(rid.encode() in data for key, data in ops.late_puts if key == "rides/index.json")
                    ops.at = None
                    if mode == "delete":
                        if k < n:  # the weekly run alone: every public file is right at its end
                            end_state(mode, k, w, rid, state["published"], private=False)
                        w.at(w.rp.m.now + DAY)
                        w.nightly()
                        if rid in w.rp.ride_file_ids() or w.left_of_deleted():
                            note(mode, k, "the nightly run left the ride file or a private object")
                        continue
                    if mode == "crash-nw":
                        w.at(w.rp.m.now + DAY)
                        w.nightly()
                        if rid in w.rp.ride_file_ids() or w.left_of_deleted():
                            note(mode, k, "the nightly run left the ride file or a private object")
                    w.weekly()
                    late = [key for key, data in ops.late_puts if rid in key]
                    if late:
                        note(mode, k, f"the rerun wrote the ride file of the deleted ride: {late}")
                    if mode == "crash-w":
                        w.at(w.rp.m.now + DAY)
                        w.nightly()
                    end_state(mode, k, w, rid, state["published"])
                    w.at(w.rp.m.now + 7 * DAY)
                    w.nightly()
                    w.weekly()
                    end_state(mode + " (a week later)", k, w, rid, state["published"])
                finally:
                    w.rp.close()
        print(f"ok       {mode}: {n + 1} points" if not [b for b in broken if b[0].startswith(mode)] else f"FAILED   {mode}")
    print(f"note     in {waited} runs the delete waited for the ride lock while the ride's own file was written")
    print(f"note     in {transient} runs rides/index.json was written with the ride after the delete was answered, "
          "and corrected by a later pass or run")


def withhold_mode(g, cfg):
    mode = "withhold"

    def prepare(w):
        w.rp._both({"op": "set_config", "key": "publish_filter_versions", "value": [1, 2]})
        assert w.weekly()["released"] == 8
        w.rp._both({"op": "set_config", "key": "publish_filter_versions", "value": [1]})

    class W2(World):
        def make(self, start):
            r = super().make(start)
            r["header"]["filter_version"] = 2
            return r

    def fresh(tmp):
        w = W2(g, cfg, Path(tmp))
        prepare(w)
        return w

    with tempfile.TemporaryDirectory() as tmp:
        w = fresh(tmp)
        try:
            ops = Ops(w.rp)
            out = w.weekly()
            n = ops.n
            assert out["withheld"] == 8, out
        finally:
            w.rp.close()
    print(f"withholding weekly run: {n} store calls")
    for k in range(n + 1):
        with tempfile.TemporaryDirectory() as tmp:
            w = fresh(tmp)
            try:
                victim = w.rides[3]
                rid = victim["ride_id"]
                ops = Ops(w.rp, at=k, crash=True)
                try:
                    w.weekly()
                except Crash:
                    pass
                ops.at = None
                w.delete(victim)
                ops.mark()
                w.rp._both({"op": "set_config", "key": "publish_filter_versions", "value": [1, 2]})
                w.weekly()
                late = [key for key, data in ops.late_puts if rid in key]
                if late:
                    note(mode, k, f"the ride file of the deleted ride was written again: {late}")
                if len(w.rp.ride_file_ids()) != 7:
                    note(mode, k, f"{len(w.rp.ride_file_ids())} ride files, 7 expected back")
                w.at(w.rp.m.now + DAY)
                w.nightly()
                end_state(mode, k, w, rid, True)
            finally:
                w.rp.close()
    print(f"ok       {mode}: {n + 1} points" if not [b for b in broken if b[0] == mode] else f"FAILED   {mode}")


def nightly_mode(g, cfg):
    mode = "nightly"

    def fresh(tmp):
        """Released rides, two of them deleted, a staged ride deleted, two rides to stage."""
        w = world(tmp, g, cfg)
        assert w.weekly()["released"] == 8
        staged, *new = (w.make(w.rp.m.now - 5 * 3600) for _ in range(3))
        w.upload(staged)
        w.nightly()
        for r in (*w.rides[:2], staged):
            w.delete(r)
        for r in new:
            w.upload(r)
        return w

    with tempfile.TemporaryDirectory() as tmp:
        w = fresh(tmp)
        try:
            ops = Ops(w.rp)
            w.nightly()
            n = ops.n
        finally:
            w.rp.close()
    print(f"nightly run: {n} store calls")
    for k in range(n + 1):
        with tempfile.TemporaryDirectory() as tmp:
            w = fresh(tmp)
            try:
                ops = Ops(w.rp, at=k, crash=True)
                try:
                    w.nightly()
                except Crash:
                    pass
                ops.at = None
                ops.mark()
                w.nightly()
                if w.left_of_deleted():
                    note(mode, k, "the rerun left a file or private object of a deleted ride")
                unstaged = w.rp.db.one("select count(*) from app.rides where status = 'processed' and staged_on is null")
                orphans = set(w.rp.private.keys()) - {x for (x,) in w.rp.db.rows("select object_key from app.ride_objects")}
                if unstaged or orphans:
                    note(mode, k, f"{unstaged} rides not staged, {len(orphans)} orphans after the rerun")
                w.at(w.rp.m.now + 7 * DAY)
                w.weekly()
                for r in w.rides[:2]:
                    if not names(w.rp, r["ride_id"]) <= {"tombstones.json"}:
                        note(mode, k, "a deleted ride is named outside tombstones.json after the weekly run")
            finally:
                w.rp.close()
    print(f"ok       {mode}: {n + 1} points" if not [b for b in broken if b[0] == mode] else f"FAILED   {mode}")


def main(argv):
    modes = argv or ["delete", "crash-nw", "crash-w", "withhold", "nightly"]
    if os.environ.get("RM_SWEEP_FAULT"):
        from export import weekly

        def put_without_a_look(db, public, rid, key, data):
            public.put(key, data)
            return True

        weekly._put_ride_file = put_without_a_look
        print("fault on: ride files are written without the look at the ride")
    g, cfg = bundle_and_config()
    weekly = [m for m in modes if m in ("delete", "crash-nw", "crash-w")]
    if weekly:
        weekly_modes(g, cfg, weekly)
    if "withhold" in modes:
        withhold_mode(g, cfg)
    if "nightly" in modes:
        nightly_mode(g, cfg)
    print("broken rules:", len(broken))
    return len(broken)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
