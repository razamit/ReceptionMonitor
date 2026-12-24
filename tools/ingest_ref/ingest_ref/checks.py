"""Brute force versions of the server checks C1 to C5 and C7 (v1 plan section 4, "Server
re-check"; the rules of C3 and C7 in docs/plans/2026-12-23-server-recheck.md, section 1).
Each check returns None when it passes, else the check name. Geometry, distance formula
and station zones are those of tools/privacy_ref, the same as the phones use.

Model definitions where the plan is silent (see INTERFACE.md):
- C3 at chunk 0: the first sample lies within `c3_max_overshoot_m` plus twice
  `position_tol_m` of a station zone (track distance to the nearer zone end, 0 inside).
- C3 at finish: the rules A to F and H of the re-check. from_station and to_station are the
  pair with the least summed distance, then bundle order, of the stations that pass them
  (recheck_ends.py); stations of one place (`f6_same_place`) are one station. The rules along
  the ride are in recheck_legs.py. Stands at the edge of a zone:
  docs/plans/2026-12-24-server-recheck-zone-edge.md.
- C7: rule G, the longest slow stretch.
- Chunk 0 backs its declared count: the header's sample_count may be at most
  `max_chunks` times the samples of chunk 0, or `max_samples_per_chunk`, whichever is
  larger; else `limits` (W06 fix round, review finding 6).
- C4 speed is the chord between consecutive samples over their offset difference. Progress
  is the shortest track path from the first to the last sample. A stop is a run of
  consecutive steps each slower than STOP_SPEED_MPS; its length runs from its first to its
  last sample.
- C5 asn consistency: of the samples whose asn_group is set and not "other", more than
  half name a group other than the ride's network group. Skipped when the ride's group is
  "other"."""

from __future__ import annotations

import functools
import hashlib
import json

from .paths import SCHEMA, bundle_path  # first: puts tools/privacy_ref on sys.path

from privacy_ref.geo import Bundle, project_on_segment  # noqa: E402

from . import clock, schema  # noqa: E402
from .recheck_ends import EndLimits, rule_a0, rule_b, stations_pair, stations_within  # noqa: E402
from .recheck_legs import rule_c, rule_d, rule_f, rule_g  # noqa: E402
from .recheck_track import Limits, RideTrack  # noqa: E402

STOP_SPEED_MPS = 0.5


@functools.lru_cache(maxsize=None)
def bundle(geom_version: str) -> Bundle:
    return Bundle.load(bundle_path(geom_version))


@functools.lru_cache(maxsize=None)
def operators():
    o = json.loads((SCHEMA / "operators.json").read_text())
    return {p["mccmnc"]: p for p in o["plmns"]}, set(o["network_groups"])


def network_group(mccmnc: str) -> str:
    plmn = operators()[0].get(mccmnc)
    return plmn["network_group"] if plmn else "other"


def chord_m(a, b) -> float:
    return project_on_segment(a["lat"], a["lon"], b["lat"], b["lon"], b["lat"], b["lon"])[0]


def five_decimals(x) -> bool:
    return abs(x * 1e5 - round(x * 1e5)) < 1e-6


# ---- one chunk ------------------------------------------------------------------------
def chunk_checks(body, header, stored_samples: int, now: int, cfg) -> str | None:
    """Hard checks of one new chunk, in order: schema, limits, C2, C1, C3. `header` is the
    stored header (or the chunk's own at seq 0)."""
    if not schema.valid("chunk", body):
        return "schema"
    samples = body["samples"]
    if header["platform"] == "ios" and any(
            f in s for s in samples for f in schema.android_only_sample_fields()):
        return "schema"
    if not all(five_decimals(s["lat"]) and five_decimals(s["lon"]) for s in samples):
        return "schema"
    if stored_samples + len(samples) > header["sample_count"]:
        return "limits"
    pr = cfg["per_ride"]
    if body["seq"] == 0 and header["sample_count"] > max(pr["max_samples_per_chunk"],
                                                         pr["max_chunks"] * len(samples)):
        return "limits"
    sc = cfg["server_checks"]
    if body["seq"] == 0:
        start, ok = clock.parse_started_hour(header["started_hour"])
        if not ok or start > now or now - start > sc["c2_max_age_days"] * clock.DAY_S:
            return "C2"
        if samples[0]["t_offset_s"] != 0:
            return "C2"
    offs = [s["t_offset_s"] for s in samples]
    if any(b <= a for a, b in zip(offs, offs[1:])) or offs[-1] > header["duration_s"]:
        return "C2"
    g = bundle(header["geom_version"])
    if any(g.nearest(s["lat"], s["lon"])[0] > sc["c1_max_track_distance_m"] for s in samples):
        return "C1"
    if body["seq"] == 0 and not stations_within(RideTrack.place(g, samples[:1], Limits.load(cfg)),
                                                EndLimits.load(cfg), 0):
        return "C3"
    return None


# ---- whole ride, at finish ------------------------------------------------------------
def ride_samples(ride) -> list:
    return [s for seq in sorted(ride["chunks"]) for s in ride["chunks"][seq]["samples"]]


def finish_hard_checks(ride, cfg):
    """C2 across chunks, then C3 and C7 as docs/plans/2026-12-23-server-recheck.md has them.
    Returns (check or None, (from, to))."""
    header = ride["header"]
    samples = ride_samples(ride)
    offs = [s["t_offset_s"] for s in samples]
    if any(b <= a for a, b in zip(offs, offs[1:])) or offs[-1] != header["duration_s"]:
        return "C2", None
    return recheck(RideTrack.place(bundle(header["geom_version"]), samples, Limits.load(cfg)), EndLimits.load(cfg))


def recheck(track: RideTrack, ends: EndLimits):
    """The rules of the re-check on a ride that passed C2. A0 comes first: the others trust it."""
    if rule_a0(track):
        return "C3", None
    pair = stations_pair(track, ends)  # H, with A and E
    if pair is None or any(rule(track) for rule in (rule_b, rule_c, rule_d, rule_f)):
        return "C3", None
    if rule_g(track):
        return "C7", None
    return None, pair


def soft_checks(ride, cfg) -> list:
    """Names of the soft checks that fail (C4, C5)."""
    sc = cfg["server_checks"]
    header = ride["header"]
    samples = ride_samples(ride)
    g = bundle(header["geom_version"])
    failed = []
    fast = stop = False
    run_start = None
    for a, b in zip(samples, samples[1:]):
        v = chord_m(a, b) / (b["t_offset_s"] - a["t_offset_s"])
        fast = fast or v > sc["c4_max_speed_mps"]
        if v < STOP_SPEED_MPS:
            run_start = a["t_offset_s"] if run_start is None else run_start
            stop = stop or b["t_offset_s"] - run_start > sc["c4_max_stop_s"]
        else:
            run_start = None
    p1 = g.nearest(samples[0]["lat"], samples[0]["lon"])
    p2 = g.nearest(samples[-1]["lat"], samples[-1]["lon"])
    step = g.step((p1[1], p1[2]), (p2[1], p2[2]))
    short = step is None or step[0] < sc["c4_min_progress_m"]
    if fast or stop or short:
        failed.append("C4")
    if not c5_ok(header, samples, sc):
        failed.append("C5")
    return failed


def c5_ok(header, samples, sc) -> bool:
    mccmnc = header["operator_mccmnc"]
    plmns, groups = operators()
    if not mccmnc.startswith(sc["c5_mcc"]) or mccmnc not in plmns:
        return False
    group = plmns[mccmnc]["network_group"]
    if group not in groups:
        return False
    if group == "other":
        return True
    named = [s["asn_group"] for s in samples if s.get("asn_group") not in (None, "other")]
    return sum(1 for a in named if a != group) * 2 <= len(named)


# ---- hashes ---------------------------------------------------------------------------
def chunk_hash(body) -> str:
    """Idempotency hash: canonical JSON of the chunk without the secret."""
    b = {k: v for k, v in body.items() if k != "ride_secret"}
    return hashlib.sha256(json.dumps(b, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode()).hexdigest()


def content_hash(samples) -> str:
    """Replay hash over offsets and positions: lines "t,lat_e5,lon_e5\\n" in order."""
    text = "".join(f"{s['t_offset_s']},{round(s['lat'] * 1e5)},{round(s['lon'] * 1e5)}\n"
                   for s in samples)
    return hashlib.sha256(text.encode()).hexdigest()
