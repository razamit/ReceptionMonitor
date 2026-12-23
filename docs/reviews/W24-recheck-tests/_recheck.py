"""Shared setup of the W24 re-check scripts (docs/reviews/W24-recheck.md).

They need the local Supabase stack and empty its ride tables. Run from anywhere:
  tools/ingest_ref/.venv/bin/python docs/reviews/W24-recheck-tests/<script>.py
The harness of the first review (docs/reviews/W24-tests/_common.py) and the world of
tools/export/tests/test_faults.py are reused."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "W24-tests"))

from _common import DAY, H, R, bundle_and_config, load_config, ride, upload, week_start  # noqa: E402,F401

from test_faults import World  # noqa: E402  (tools/export/tests is on the path through _common)


class Crash(BaseException):
    """A job killed at a store call. Not an Exception, so no handler keeps the run alive."""


class Ops:
    """Counts every put and delete of both stores. At call number `at` it runs `act`
    (before the call's effect) and, with crash=True, kills the run there. It keeps every
    public put that came after `mark()`, the moment the delete was answered."""

    def __init__(self, rp, at=None, act=None, crash=False):
        self.rp, self.at, self.act, self.crash = rp, at, act, crash
        self.n, self.marked, self.late_puts = 0, False, []
        self.pending = None  # a thread whose delete waits for the ride lock of the running call
        self.real = {}
        for name, store in (("public", rp.public), ("private", rp.private)):
            for op in ("put", "delete"):
                self.real[(name, op)] = getattr(store, op)
                setattr(store, op, self._wrap(name, op))

    def _wrap(self, name, op):
        def call(key, *data):
            k, self.n = self.n, self.n + 1
            self.settle()
            if k == self.at:
                if self.act:
                    self.act()
                if self.crash:
                    raise Crash()
            if self.marked and name == "public" and op == "put":
                self.late_puts.append((key, data[0]))
            return self.real[(name, op)](key, *data)
        return call

    def mark(self):
        self.marked = True

    def settle(self):
        """The delete that waited is answered once the call it waited for has committed."""
        if self.pending is not None:
            self.pending.join()
            self.pending = None
            self.mark()

    def undo(self):
        for (name, op), f in self.real.items():
            setattr(getattr(self.rp, name), op, f)


def names(rp, rid) -> set:
    """Public files that name the ride, by path or content."""
    return {k for k, v in rp.tree().items() if rid in k or rid.encode() in v}
