"""The phone's upload queue (plan section 2, "Upload format"), the expected behaviour that
the Android (W12) and iOS (W21) queues are tested against with the scripts of
ingest_gen/scripts.py. The server is the model (server.py, no gate).

The queue is serial: in each run it first sends the pending delete calls in the order the
rider deleted, then works through the rides in queue order. A ride sends its chunks in
seq order, one request at a time, then finish. Every state change is persisted before the
next request, so after an app kill the queue resumes from the last handled response.

Model definitions where the plan is silent (see INTERFACE.md):
- Status: queued (no chunk acknowledged since the last start from seq 0), uploading,
  uploaded, rejected, too_short, deleted, delete_failed.
- Backoff after the n-th failure in a row: max(retry_backoff_s[n-1] (the last value
  repeats), Retry-After). A success resets the count. 404 on a later chunk or on finish
  restarts from seq 0 at once; 404 on chunk 0 cannot be fixed by a restart, so it backs
  off like a 5xx (W30 review finding 10).
- Give up (status rejected, reason expired): a ride older than 30 days since it was
  queued, or older than 14 days once it met any 5xx other than 503. Checked at each run
  for every ride not final, including rides waiting for an app update after 426. A
  ride given up after a chunk was handed to the transport owes a delete call, since the
  server may hold it (finding 9).
- A user delete marks the ride deleted at once. A delete call is owed only when a chunk
  of the ride was ever handed to the transport. The answer to a delete call decides
  (blocker 3), so the phone never shows a ride as deleted while the server may keep it:
    200, 404, 410    done: the server holds no such ride
    426              wait for an app update, then send again
    429, 5xx, no answer   retry with the same backoff, never given up
    any other code   give up: status delete_failed with the code as reason; the app
                     shows an error and points to the privacy page form
  A ride given up while still uploading keeps status rejected and its delete call.
- Clock jumps change nothing: the queue measures time with a clock that a wall clock
  change does not move."""

from __future__ import annotations

from . import clock

FINAL = ("uploaded", "rejected", "too_short", "deleted", "delete_failed")


class Killed(Exception):
    """The app died at a request (fault kill_before_send or kill_after_send)."""


class Client:
    def __init__(self, cfg, transport, now_fn):
        self.cfg = cfg["client"]
        self.transport = transport  # (ride index, call, seq, body) -> response or "network"
        self.now = now_fn
        self.rides = []
        self.delete_order = []

    # ---- rider actions ----------------------------------------------------------------
    def enqueue(self, ride):
        """ride: {"chunks": [bodies], "finish": body, "delete": body, "too_short": bool}"""
        self.rides.append({
            "src": ride, "status": "too_short" if ride.get("too_short") else "queued",
            "acked": set(), "answer": None, "reason": None, "queued_at": self.now(),
            "next_at": self.now(), "fails": 0, "other_5xx": False, "waiting_update": False,
            "attempted": False, "delete_pending": False, "delete_next_at": None,
            "delete_fails": 0})
        return len(self.rides) - 1

    def user_delete(self, i):
        r = self.rides[i]
        if r["status"] in ("deleted", "delete_failed"):
            return
        r["status"], r["reason"] = "deleted", "user"
        r["waiting_update"] = False
        if r["attempted"] and not r["delete_pending"]:
            self._owe_delete(r)

    def _owe_delete(self, r):
        r["delete_pending"], r["delete_next_at"], r["delete_fails"] = True, self.now(), 0
        self.delete_order.append(self.rides.index(r))

    def app_update(self):
        for r in self.rides:
            if r["waiting_update"]:
                r["waiting_update"], r["next_at"] = False, self.now()
                if r["delete_pending"]:
                    r["delete_next_at"] = self.now()

    # ---- one run of the queue ---------------------------------------------------------
    def run(self):
        try:
            for i in list(self.delete_order):
                r = self.rides[i]
                if r["delete_pending"] and not r["waiting_update"] \
                        and r["delete_next_at"] <= self.now():
                    self._delete(i, r)
            for i, r in enumerate(self.rides):
                if r["status"] in FINAL:
                    continue
                if self._expired(r):
                    continue
                if not r["waiting_update"] and r["next_at"] <= self.now():
                    self._upload(i, r)
        except Killed:
            return "killed"
        return "done"

    def _expired(self, r):
        age = self.now() - r["queued_at"]
        days = (self.cfg["give_up_after_other_5xx_days"] if r["other_5xx"]
                else self.cfg["keep_if_only_429_503_network_days"])
        if age > days * clock.DAY_S:
            r["status"], r["reason"] = "rejected", "expired"
            r["waiting_update"] = False
            if r["attempted"]:
                self._owe_delete(r)
            return True
        return False

    def _backoff(self, r, res, key="fails", at="next_at"):
        steps = self.cfg["retry_backoff_s"]
        delay = steps[min(r[key], len(steps) - 1)]
        if isinstance(res, dict):
            delay = max(delay, res.get("body", {}).get("retry_after_s", 0))
        r[key] += 1
        r[at] = self.now() + delay

    def _upload(self, i, r):
        for _ in range(40):  # a bound only; finite faults end the loop long before
            seq = next((k for k in range(len(r["src"]["chunks"])) if k not in r["acked"]), None)
            call = "chunk" if seq is not None else "finish"
            body = r["src"]["chunks"][seq] if seq is not None else r["src"]["finish"]
            if call == "chunk":
                r["attempted"] = True
            res = self.transport(i, call, seq, body)
            if self._handle(r, call, seq, res) != "continue":
                return

    def _handle(self, r, call, seq, res):
        if res == "network":
            self._backoff(r, res)
            return "stop"
        code, status = res["http"], res.get("body", {}).get("status")
        if code == 200:
            r["fails"] = 0
            if call == "chunk":
                r["acked"].add(seq)
                r["status"] = "uploading"
                return "continue"
            r["status"], r["answer"] = "uploaded", status
            return "stop"
        if code == 404 and call == "chunk" and seq == 0:
            self._backoff(r, res)
            return "stop"
        if code == 404:
            r["acked"].clear()
            r["status"] = "queued"
            return "continue"
        if code == 410:
            r["status"], r["reason"] = "deleted", "server"
            return "stop"
        if code == 426:
            r["waiting_update"] = True
            return "stop"
        if code >= 500 or code == 429:
            r["other_5xx"] = r["other_5xx"] or (code >= 500 and code != 503)
            self._backoff(r, res)
            return "stop"
        r["status"], r["reason"] = "rejected", str(code)
        return "stop"

    def _delete(self, i, r):
        res = self.transport(i, "delete", None, r["src"]["delete"])
        code = None if res == "network" else res["http"]
        if code is None or code == 429 or code >= 500:
            self._backoff(r, res, key="delete_fails", at="delete_next_at")
            return
        if code == 426:
            r["waiting_update"] = True
            return
        r["delete_pending"] = False
        self.delete_order.remove(i)
        if code not in (200, 404, 410):
            r["status"], r["reason"] = "delete_failed", str(code)

    # ---- state to compare -------------------------------------------------------------
    def state(self):
        return [{"status": r["status"], "answer": r["answer"], "reason": r["reason"],
                 "delete_pending": r["delete_pending"],
                 "waiting_update": r["waiting_update"]} for r in self.rides]
