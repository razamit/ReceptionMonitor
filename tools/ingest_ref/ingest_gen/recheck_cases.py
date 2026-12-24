"""The kinds of the server re-check (docs/plans/2026-12-23-server-recheck.md, sections 4 and 5):

- `honest`: a ride the privacy filter makes of a random recording, as it is;
- `recheck`: the same with zero to two tampers (tampers.py);
- `broken`: a ride of the filter with one rule switched off (switched_off.py), one that the right
  filter does not make.

A case is one upload: its chunks and the finish, in the format of the validation cases. Beside
the model's answers it holds:

- `refused_by`: the letters of the rules of the plan that refuse the ride, for the counts;
- `near`: the answers, [check or null, from, to], that the model gives when the position limits
  move by what the server's track can differ from the phone's (`moved_answers`), without the
  model's own answer. The harness counts a difference as rounding only when the database's
  answer is one of these;
- `facts`: for the reports: the filter's own stations of an honest ride, the labels of a broken one."""

from __future__ import annotations

import collections
import dataclasses
import itertools

from ingest_ref import checks, clock
from ingest_ref.model import Model
from ingest_ref.recheck_ends import EndLimits, rule_a0, rule_b, stations_pair
from ingest_ref.recheck_legs import rule_c, rule_d, rule_f, rule_g
from ingest_ref.recheck_track import Limits, RideTrack

from . import rides as R
from .recordings import honest_ride, rows_of, trace, upload_samples
from .sequences import BASE, Recorder
from .switched_off import SWITCHES, differing_rides, made_for, place
from .tampers import tamper

KINDS = ("honest", "recheck", "broken")
TRACK_M = 1.0  # the server's chainage differs from the phone's by at most 0.97 m
LINE_M = 1.5  # and its distance to a line by less than the 3 m of the simplified bundle
ON_TRAIN = ("train", "tunnel")
ON_FOOT = ("walk", "home", "platform", "indoors")


# ---- the answer of the model, and those beside it -----------------------------------------
class _Shifted(RideTrack):
    """Every step a little longer or shorter and every zone a little larger or smaller: rule G
    has no slack of its own that could be moved."""
    metres = zone_m = 0.0

    def step(self, i, j):
        s = super().step(i, j)
        return dataclasses.replace(s, metres=s.metres + self.metres)

    def stations_at(self, pos, grow_m):
        return super().stations_at(pos, grow_m + self.zone_m)


def _answer(track, ends):
    check, pair = checks.recheck(track, ends)
    return (check, *(pair or (None, None)))


def moved_answers(g, samples, cfg) -> list:
    """The other answers of the re-check with its limits moved by TRACK_M and LINE_M."""
    lim, ends = Limits.load(cfg), EndLimits.load(cfg)
    track = RideTrack.place(g, samples, lim)
    out = {_answer(track, ends)}
    own = next(iter(out))
    lines = [track.kept, *(RideTrack.place(g, samples, dataclasses.replace(lim, line_tol_m=lim.line_tol_m + d)).kept
                           for d in (-LINE_M, LINE_M))]
    for kept in [k for i, k in enumerate(lines) if k not in lines[:i]]:
        for e in (-TRACK_M, TRACK_M):
            limits = dataclasses.replace(lim, position_tol_m=lim.position_tol_m + e)
            out.add(_answer(RideTrack(g, samples, kept, limits), ends))
    if own[0] in (None, "C7"):
        for metres in (-2 * TRACK_M, 2 * TRACK_M):
            for zone_m in (-TRACK_M, TRACK_M):
                shifted = _Shifted(g, samples, track.kept, lim)
                shifted.metres, shifted.zone_m = metres, zone_m
                out.add(("C7", None, None) if rule_g(shifted) else (None, *(stations_pair(track, ends) or (None, None))))
    return sorted((list(a) for a in out - {own}), key=repr)


def refused_by(g, samples, cfg, **moved) -> str:
    """The rules that refuse the ride, each asked by itself: H stands for A, E and H, which look
    for one pair of stations together. A0 speaks alone, the others trust it. moved: values of
    Limits to use instead of the config's."""
    track, ends = RideTrack.place(g, samples, dataclasses.replace(Limits.load(cfg), **moved)), EndLimits.load(cfg)
    if rule_a0(track):
        return "0"
    letters = "" if stations_pair(track, ends) else "H"
    return letters + "".join(n for n, rule in zip("BCDFG", (rule_b, rule_c, rule_d, rule_f, rule_g)) if rule(track))


# ---- one upload ---------------------------------------------------------------------------
def _ride(rng, g, samples):
    header = {"schema_version": 1, "geom_version": g.geom_version, "platform": "ios", "app_version": "1.0.0",
              "os_version": "18", "filter_version": 1, "budget_profile": "light", "consent_version": 1,
              "device_maker": "Apple", "device_model": "iPhone16,2", "operator_mccmnc": "42502", "operator_source": "user",
              "started_hour": clock.started_hour_text(BASE - rng.randint(6, 30) * 3600),
              "duration_s": samples[-1]["t_offset_s"], "sample_count": len(samples), "test_bytes_down": 0, "test_bytes_up": 0}
    return {"ride_id": R.new_id(rng), "ride_secret": R.new_secret(rng), "header": header, "samples": samples}


def _sizes(rng, n):
    """Chunks of about equal size, at most 450 in each, so that chunk 0 backs the count."""
    k = rng.randint(-(-n // 450), max(-(-n // 450), min(4, n)))
    return [n // k + (i < n % k) for i in range(k)]


def make_recheck_case(kind, index, rng, g, cfg):
    tags, facts = [], {}
    if kind == "honest":
        rows, facts = honest_ride(rng, ["plain", "plain", "plain", "special", "signal", "long_run"])
        tags.append(f"from {facts['source']}")
    elif kind == "recheck":
        rows, facts = honest_ride(rng, ["plain", "plain", "special", "signal", "long_run"])
        names, rows = tamper(rng, g, rows)
        tags += names or ["no tamper"]
    else:
        rows, facts = broken_ride(rng, SWITCHES[index % len(SWITCHES)])
        tags.append(facts["switch"])
    samples = upload_samples(rows)
    ride, m = _ride(rng, g, samples), Model(cfg, BASE)
    rec, sizes = Recorder(m), _sizes(rng, len(samples))
    for body in R.chunks_of(ride, sizes):
        if rec.apply({"op": "chunk", "body": body})["http"] != 200:
            break
    else:
        rec.apply({"op": "finish", "body": R.finish_of(ride, len(sizes))})
    last = rec.events[-1]["expect"]["body"]
    letters = refused_by(g, samples, cfg)
    return {"start": BASE, "kind": kind, "tags": tags, "facts": facts, "refused_by": letters,
            "outcome": {"accepted": "accept", "quarantined": "soft", "invalid": "hard"}[last["status"]],
            "check": last.get("check"), "near": moved_answers(g, samples, cfg),
            "events": rec.events, "final": m.snapshot("rpc")}


# ---- rides of a filter without one rule -----------------------------------------------------
def broken_ride(rng, switch):
    """(rows, facts) of one ride that only the filter without this rule makes. Half of the
    recordings are made for the rule, half are random ones."""
    tries = collections.Counter()
    while True:
        if rng.random() < 0.5:
            source = "made for the rule"
            rec, labels, parts = made_for(rng, switch)
        else:
            source = "special" if switch in ("f7_chain", "missing_speed") and rng.random() < 0.5 else "plain"
            (rec, labels), parts = trace(rng, source), [f"random:{source}"]
        tries[source] += 1
        rides, published = differing_rides(rec, switch)
        if rides:
            break
    ride = rng.choice(rides)
    rows = rows_of(ride, labels)
    new = [published.get(s["tick"]) != place(s) for s in ride["samples"]]
    off = [(r, n) for r, n in zip(rows, new) if r["src"] == "gps" and r["label"] not in ON_TRAIN]
    return rows, {"switch": switch, "source": source, "parts": parts, "recordings": dict(tries),
                  "from": ride["from_station"], "to": ride["to_station"],
                  "off_s": longest_s(rows, lambda label: label not in ON_TRAIN),
                  "off_any": longest_off(rows),
                  "on_foot_s": longest_s(rows, lambda label: label in ON_FOOT),
                  "off_labels": dict(collections.Counter(r["label"] for r, _ in off)),
                  "off_and_not_in_the_right_filters_rides": sum(n for _, n in off),
                  "new": dict(collections.Counter(f"{r['label']} {r['src']}" for r, n in zip(rows, new) if n)),
                  "off_spans": off_spans(rows, new)}


def off_spans(rows, new) -> list:
    """Each stretch of gps samples in a row off the train: what the rider did, from and to when
    (offsets of the upload), the mean speed from its first to its last place, its samples, and how
    many of them the right filter does not publish."""
    gps = [(r, n) for r, n in zip(rows, new) if r["src"] == "gps"]
    out = []
    for on_train, group in itertools.groupby(gps, key=lambda x: x[0]["label"] in ON_TRAIN):
        if on_train:
            continue
        group = list(group)
        a, b = group[0][0], group[-1][0]
        seconds = b["t"] - a["t"]
        out.append({"labels": sorted({r["label"] for r, _ in group}), "t": [a["t"] - rows[0]["t"], b["t"] - rows[0]["t"]],
                    "mps": round(checks.chord_m(a, b) / seconds, 1) if seconds else None,
                    "gps": len(group), "new": sum(n for _, n in group)})
    return out


def longest_off(rows) -> dict:
    """The longest time off the train in samples of any source in a row, from the first of them to the
    last (offsets of the upload). It counts what the ride shows as interpolated samples while the
    phone had no fix, which `off_s` does not."""
    best, start = {"s": 0, "t": None}, None
    for r in rows:
        if r["label"] in ON_TRAIN:
            start = None
            continue
        start = r["t"] if start is None else start
        if best["t"] is None or r["t"] - start > best["s"]:
            best = {"s": r["t"] - start, "t": [start - rows[0]["t"], r["t"] - rows[0]["t"]]}
    return best


def longest_s(rows, wanted) -> int:
    """The longest time between gps samples in a row, all with a wanted label."""
    longest, start = 0, None
    for r in rows:
        if r["src"] != "gps":
            continue
        if wanted(r["label"]):
            start = r["t"] if start is None else start
            longest = max(longest, r["t"] - start)
        else:
            start = None
    return longest
