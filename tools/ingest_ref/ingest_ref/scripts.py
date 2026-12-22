"""Runs a client queue script against the model as the fake server and writes what the
phone must do: the ordered list of requests with the answer each one gets, the phone's
final state per ride and the server's final state. Platform tests (W12 S2, W21 S2)
replay the exchanges with a fake transport and compare.

Script: {"start", "rides": [{"chunks", "finish", "delete", "too_short"?}],
         "faults": [{"ride", "call", "seq"?, "attempts": [first, last], "fault", ...}],
         "steps": [{"op": "enqueue"|"run"|"advance"|"user_delete"|"form_delete"|
                    "server_housekeeping"|"app_update"|"clock_jump", ...}]}
Faults, matched on (ride, call, seq) and the attempt number of that request:
  network          the request never reaches the server; the phone sees a network error
  lost             the server handles it; the answer never reaches the phone
  kill_before_send the app dies as it hands the request over; nothing is sent
  kill_after_send  the server handles it, the app dies before reading the answer
  status           {"status": code, "retry_after_s"?}: answered without the server
A killed run ends; the next "run" step starts the app again from its persisted state."""

from __future__ import annotations

from .client import FINAL, Client, Killed
from .server import Server

INJECTED = {403: {"status": "wrong_secret"}, 404: {"status": "unknown_ride"},
            409: {"status": "conflict", "conflict": "seq_content"}, 410: {"status": "gone"},
            413: {"status": "too_large"}, 422: {"status": "invalid", "check": "C1"},
            426: {"status": "upgrade_required"}, 429: {"status": "rate_limited"},
            503: {"status": "unavailable"}, 500: {}, 502: {}, 504: {}}
MARGIN_S = 60


def find_fault(faults, ride, call, seq, attempt):
    for f in faults:
        if (f["ride"], f["call"], f.get("seq")) == (ride, call, seq) and \
                f["attempts"][0] <= attempt <= f["attempts"][1]:
            return f
    return None


def injected(f):
    body = dict(INJECTED[f["status"]])
    if f["status"] in (429, 503):
        body["retry_after_s"] = f.get("retry_after_s", 60)
    return {"http": f["status"], "body": body}


def run_script(cfg, script):
    server = Server(cfg, script["start"])
    attempts, exchanges, run_no, step_no = {}, [], [0], [0]
    near = []

    def transport(i, call, seq, body):
        key = (i, call, seq)
        n = attempts[key] = attempts.get(key, 0) + 1
        f = find_fault(script["faults"], i, call, seq, n)
        kind = f and f["fault"]
        ex = {"run": run_no[0], "step": step_no[0], "ride": i, "call": call, "seq": seq,
              "attempt": n, "fault": kind if kind != "status" else f"status_{f['status']}",
              "http": None}
        exchanges.append(ex)
        if kind == "kill_before_send":
            raise Killed()
        if kind == "network":
            return "network"
        if kind == "status":
            res = injected(f)
            ex["http"] = res["http"]
            return res
        res = getattr(server, call)(body)
        ex["http"], ex["response"] = res["http"], res["body"]
        if kind == "lost":
            return "network"
        if kind == "kill_after_send":
            raise Killed()
        return res

    client = Client(cfg, transport, lambda: server.now)
    for k, st in enumerate(script["steps"]):
        step_no[0] = k
        op = st["op"]
        if op == "enqueue":
            client.enqueue(script["rides"][st["ride"]])
        elif op == "run":
            near += _near_boundaries(client, server.now, cfg)
            client.run()
            run_no[0] += 1
        elif op == "advance":
            server.now += st["s"]
        elif op == "user_delete":
            client.user_delete(st["ride"])
        elif op == "form_delete":
            server.delete(script["rides"][st["ride"]]["delete"])
        elif op == "server_housekeeping":
            server.housekeeping()
        elif op == "app_update":
            client.app_update()
        elif op == "clock_jump":
            pass  # the phone's wall clock moves; the queue must not notice
    from .model import Model
    snap = Model.__new__(Model)
    snap.server, snap.publication = server, None
    return {"rides": client.state(), "exchanges": exchanges,
            "server": Model.snapshot(snap, "rpc"), "near_boundaries": near}


def _near_boundaries(client, now, cfg):
    """Runs this close to a retry time or a give-up age make a result depend on timing
    precision; the generator redraws such scripts."""
    out = []
    c = cfg["client"]
    for i, r in enumerate(client.rides):
        if r["status"] in FINAL:
            if r["delete_pending"] and 0 < abs(now - r["delete_next_at"]) < MARGIN_S:
                out.append(i)
            continue
        age = now - r["queued_at"]
        for d in (c["give_up_after_other_5xx_days"], c["keep_if_only_429_503_network_days"]):
            if abs(age - d * 86400) < MARGIN_S:
                out.append(i)
        if 0 < abs(now - r["next_at"]) < MARGIN_S:
            out.append(i)
    return out
