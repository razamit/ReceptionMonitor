"""Brute force versions of the server checks C1 to C5 (plan section 4, "Server re-check").
Each check returns None when it passes, else the check name. Geometry, distance formula
and station zones are those of tools/privacy_ref, the same as the phones use.

Model definitions where the plan is silent (see INTERFACE.md):
- C3: the first sample lies within `c3_max_overshoot_m` of a station zone (track distance
  to the nearer zone end, 0 inside), and the last sample within that distance of a zone
  of another station. from_station and to_station are the pair with the least summed
  distance, then bundle order. A station whose zone holds a sample of the ride, more than
  `c1_max_track_distance_m` inside, is no candidate: the phone's F6 keeps no tick in the
  start or end station (W06 fix round, review finding 2).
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
from privacy_ref.legs import zone_distance  # noqa: E402

from . import clock, schema  # noqa: E402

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
    if body["seq"] == 0 and not near_stations(g, samples[0], sc["c3_max_overshoot_m"]):
        return "C3"
    return None


def near_stations(g: Bundle, sample, limit_m) -> dict:
    """{station_id: (track distance to its zone, bundle index)} within limit_m."""
    _, line, m = g.nearest(sample["lat"], sample["lon"])
    pos = (line, m)
    out = {}
    for st in g.stations:
        if all(_too_far(g, sample, on, limit_m) for on in st.on):
            continue
        d = zone_distance(g, pos, st.id)
        if d is not None and d <= limit_m:
            out[st.id] = (d, st.index)
    return out


def _too_far(g, sample, on, limit_m):
    """Shortcut only: a zone whose ends and platform are all further away by chord than
    limit_m plus the zone length cannot be within limit_m by track."""
    line = g.by_id[on["line"]]
    lo, hi = on["zone_m"]
    for end in (lo, hi, on["m"]):
        lat, lon = line.point_at(end)
        if project_on_segment(sample["lat"], sample["lon"], lat, lon, lat, lon)[0] <= \
                limit_m + (hi - lo):
            return False
    return True


# ---- whole ride, at finish ------------------------------------------------------------
def ride_samples(ride) -> list:
    return [s for seq in sorted(ride["chunks"]) for s in ride["chunks"][seq]["samples"]]


def in_zone(g, positions, station_id, tol_m) -> bool:
    """Any position (line, m) more than tol_m inside a zone of the station."""
    st = next(s for s in g.stations if s.id == station_id)
    return any(line == on["line"] and on["zone_m"][0] + tol_m <= m <= on["zone_m"][1] - tol_m
               for line, m in positions for on in st.on)


def stations_pair(g, samples, limit_m, tol_m=None):
    first = near_stations(g, samples[0], limit_m)
    last = near_stations(g, samples[-1], limit_m)
    if tol_m is not None:
        pos = [g.nearest(s["lat"], s["lon"])[1:] for s in samples]
        first = {k: v for k, v in first.items() if not in_zone(g, pos, k, tol_m)}
        last = {k: v for k, v in last.items() if not in_zone(g, pos, k, tol_m)}
    pairs = [(d1 + d2, i1, i2, s1, s2) for s1, (d1, i1) in first.items()
             for s2, (d2, i2) in last.items() if s1 != s2]
    if not pairs:
        return None
    best = min(pairs)
    return best[3], best[4]


def finish_hard_checks(ride, cfg):
    """C2 across chunks and C3 at both ends. Returns (check or None, (from, to))."""
    header = ride["header"]
    samples = ride_samples(ride)
    offs = [s["t_offset_s"] for s in samples]
    if any(b <= a for a, b in zip(offs, offs[1:])) or offs[-1] != header["duration_s"]:
        return "C2", None
    g = bundle(header["geom_version"])
    sc = cfg["server_checks"]
    pair = stations_pair(g, samples, sc["c3_max_overshoot_m"], sc["c1_max_track_distance_m"])
    if pair is None:
        return "C3", None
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
