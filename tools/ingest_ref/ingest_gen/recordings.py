"""Recordings through the privacy filter, for the kinds `honest`, `recheck` and `broken`: the
random traces of tools/privacy_ref/gen with their ground truth, and the filter's rides as rows.

A row is one sample before the upload: `t` (offset in seconds), `lat`, `lon`, `pos` (line, m),
`src` (loc_source), `speed` and `acc` (None when not sent), and `label`, what the generator says
the rider did at that tick (None for a sample that no recording holds)."""

from __future__ import annotations

import functools

from ingest_ref.paths import SCHEMA, latest_geom_version  # first: puts tools/privacy_ref on sys.path

from gen.scenarios import World, build_trace  # noqa: E402
from privacy_ref.geo import Bundle  # noqa: E402
from privacy_ref.model import filter_recording  # noqa: E402
from privacy_ref.paths import bundle_path, load_params  # noqa: E402
from privacy_ref.properties import slow_stretch_s  # noqa: E402

assert SCHEMA
SOURCES = {"plain": {}, "special": {"special": True}, "signal": {"signal": True}, "long_run": {"long_run": True}}


@functools.lru_cache(maxsize=None)
def world() -> World:
    version = latest_geom_version()
    return World(Bundle.load(bundle_path(version)), version)


@functools.lru_cache(maxsize=None)
def params() -> dict:
    return load_params()


def trace(rng, source):
    """(recording, labels) of one random trace. The seed is drawn from the case's generator."""
    truth = {}
    rec, _ = build_trace(world(), rng.getrandbits(60), truth=truth, **SOURCES[source])
    return rec, truth["labels"]


def rows_of(ride, labels) -> list:
    return [{"t": s["t_offset_s"], "lat": s["lat"], "lon": s["lon"], "pos": (s["line"], s["m"]),
             "src": s["loc_source"], "speed": s.get("speed_mps"), "acc": s.get("accuracy_m"),
             "label": labels[s["tick"]]} for s in ride["samples"]]


def honest_ride(rng, sources):
    """(rows, facts) of one ride the right filter makes. facts: its stations, and its longest slow
    stretch as C7 measures it and as invariant 7 does (ticket 0032 is the difference)."""
    while True:
        source = rng.choice(sources)
        rec, labels = trace(rng, source)
        rides = filter_recording(rec, world().bundle, params())["rides"]
        if rides:
            break
    ride = rng.choice(rides)
    g, p = world().bundle.same_place(params()["filter"]["f6_same_place"]), params()["filter"]
    facts = {"source": source, "from": ride["from_station"], "to": ride["to_station"],
             "slow_s": slow_stretch_s(ride["samples"], g, p),
             "slow_without_fast_fix_s": slow_stretch_s(ride["samples"], g, p, fast_fix_ends=True)}
    return rows_of(ride, labels), facts


def upload_samples(rows) -> list:
    """The rows as samples of an upload, offsets from 0."""
    t0, out = rows[0]["t"], []
    for r in rows:
        s = {"t_offset_s": r["t"] - t0, "lat": round(r["lat"], 5), "lon": round(r["lon"], 5), "loc_source": r["src"],
             "rat": "LTE", "in_service": True, "data_state": "connected", "transport": "cellular"}
        if r["src"] == "gps":
            if r["acc"] is not None:
                s["accuracy_m"] = r["acc"]
            if r["speed"] is not None:
                s["speed_mps"] = r["speed"]
        out.append(s)
    return out
