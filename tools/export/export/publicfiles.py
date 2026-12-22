"""The public files of schema/public/v1, built from rows of the api views. Pure functions:
same rows in, same bytes out. No clock, no randomness, no ride ID outside ride records.

Choices where the format is silent (docs/reports/W24.md):
- Numbers from real and double columns keep 6 significant digits.
- A ride file lists t_offset_s and every sample column with at least one value, in the
  order of the ride schema.
- A server dropout event (start and duration) becomes dropout_start and dropout_end; the
  end carries the line and km of the last sample at or before it. no_data events stay
  private (the samples show the data state). Events carry no from or to values.
- Rows are sorted by their key columns; periods are listed "all", months, then weeks.
- field_stats.json is an addition to v1 (schema field_stats.schema.json, index entry
  files.field_stats).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCHEMA_DIR = REPO / "schema" / "public" / "v1"
GEOMETRY_DIR = REPO / "schema" / "geometry"
GEOMETRY_FILES = ("routes.json", "lines.geojson", "stations.geojson", "segments.geojson",
                  "ATTRIBUTION.md")

META = {"format_version": 1, "fake": False}
TRUSTS = ("attested", "all")
SEGMENT_METRICS = ("rsrp", "latency_ms", "down_kbps", "up_kbps", "connected_share")
ROUTE_METRICS = ("rsrp", "latency_ms", "down_kbps", "up_kbps", "connected_share", "nr_share",
                 "dropouts_per_100km")
SEGMENT_COLUMNS = ["segment_id", "network_group", "rat_class", "platform", "rides"] + [
    f"{m}_{s}" for m in SEGMENT_METRICS for s in ("n", "p50", "p10", "p90")]
ROUTE_COLUMNS = ["route_id", "period", "network_group", "platform", "trust", "rides"] + [
    f"{m}_{s}" for m in ROUTE_METRICS for s in ("n", "p50")]
FIELD_COLUMNS = ["field", "value", "rides", "latency_ms_p50", "down_kbps_p50", "up_kbps_p50",
                 "rsrp_p50", "sinr_p50"]
RECORD_KEYS = ("ride_id", "route_id", "line_ids", "from_station", "to_station", "period",
               "day_part", "network_group", "platform", "trust", "schema_version",
               "geom_version", "duration_s", "sample_count", "test_bytes_down", "test_bytes_up")


def _schema(name):
    return json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text())


NETWORK_GROUPS = _schema("common")["$defs"]["network_group"]["enum"]
SAMPLE_COLUMNS = _schema("ride")["properties"]["samples"]["properties"]["columns"]["items"]["enum"]


def num(x):
    if isinstance(x, float):
        if math.isnan(x) or math.isinf(x):
            return None
        return float(f"{x:.6g}")
    return x


def dumps(obj) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode()


# ---- rides ---------------------------------------------------------------------------------
def public_record(row: dict) -> dict:
    out = {k: row[k] for k in RECORD_KEYS}
    out["ride_id"] = str(row["ride_id"])
    out["line_ids"] = list(row["line_ids"] or [])
    for k in ("schema_version", "duration_s", "sample_count", "test_bytes_down", "test_bytes_up"):
        out[k] = int(out[k])
    return out


def staged_payload(samples: list[dict], events: list[dict]) -> dict:
    """The public part of a ride, written to the private store by the nightly job before
    its samples are deleted. samples and events are api view rows of one ride."""
    samples = sorted(samples, key=lambda s: s["idx"])
    cols = [c for c in SAMPLE_COLUMNS
            if c == "t_offset_s" or any(s.get(c) is not None for s in samples)]
    rows = [[num(s.get(c)) for c in cols] for s in samples]
    out_events = []
    for e in sorted(events, key=lambda e: e["idx"]):
        kind = e["kind"]
        if kind == "no_data":
            continue
        base = {"line_id": e["line_id"], "track_km": num(e["track_km"])}
        if kind == "dropout":
            out_events.append({"t_offset_s": e["t_offset_s"], "kind": "dropout_start", **base})
            if e["duration_s"] is not None:
                end = e["t_offset_s"] + e["duration_s"]
                at = [s for s in samples if s["t_offset_s"] <= end]
                last = at[-1] if at else None
                out_events.append({"t_offset_s": end, "kind": "dropout_end",
                                   "line_id": last["line_id"] if last else None,
                                   "track_km": num(last["track_km"]) if last else None})
        else:
            out_events.append({"t_offset_s": e["t_offset_s"], "kind": kind, **base})
    order = {"dropout_end": 0, "rat_change": 1, "cell_change": 2, "dropout_start": 3}
    out_events.sort(key=lambda e: (e["t_offset_s"], order[e["kind"]]))
    return {"samples": {"columns": cols, "rows": rows}, "events": out_events}


def ride_file(record: dict, staged: dict) -> dict:
    return {**META, "ride": record, "samples": staged["samples"], "events": staged["events"]}


def rides_index(records: list[dict]) -> dict:
    return {**META, "rides": sorted(records, key=lambda r: r["ride_id"])}


def tombstones(ride_ids) -> dict:
    return {**META, "ride_ids": sorted(str(r) for r in ride_ids)}


# ---- statistics ----------------------------------------------------------------------------
def period_sort_key(p: str):
    return (0, "") if p == "all" else ((2, p) if "-W" in p else (1, p))


def period_kind(p: str) -> str:
    return "all" if p == "all" else ("week" if "-W" in p else "month")


def segment_stats(rows: list[dict], geom_version: str, periods: list[str]) -> dict:
    """segment_stats/<period>/<trust>.json for every period and trust (empty files too, so
    every period the index lists has its files)."""
    cells = {}
    for r in rows:
        key = (r["period"], r["trust_level"])
        rk = (r["segment_id"], r["network_group"], r["rat_class"], r["platform"])
        cells.setdefault(key, {}).setdefault(rk, {})[r["metric"]] = r
    out = {}
    for period in periods:
        for trust in TRUSTS:
            out_rows = []
            for rk, ms in sorted(cells.get((period, trust), {}).items()):
                if "rides" not in ms:
                    continue
                row = list(rk) + [int(ms["rides"]["ride_count"])]
                for m in SEGMENT_METRICS:
                    x = ms.get(m)
                    n = int(x["ride_count"]) if x else 0
                    row += [n] + ([num(x["p50"]), num(x["p10"]), num(x["p90"])] if n else [None] * 3)
                out_rows.append(row)
            out[f"segment_stats/{period}/{trust}.json"] = {
                **META, "geom_version": geom_version, "period": period, "trust": trust,
                "columns": SEGMENT_COLUMNS, "rows": out_rows}
    return out


def route_stats(rows: list[dict], geom_version: str) -> dict:
    cells = {}
    for r in rows:
        rk = (r["route_id"], r["period"], r["network_group"], r["platform"], r["trust_level"])
        cells.setdefault(rk, {})[r["metric"]] = r
    out_rows = []
    for rk, ms in sorted(cells.items(), key=lambda kv: (kv[0][0], period_sort_key(kv[0][1]), kv[0][2:])):
        if "rides" not in ms:
            continue
        row = list(rk) + [int(ms["rides"]["ride_count"])]
        for m in ROUTE_METRICS:
            x = ms.get(m)
            n = int(x["ride_count"]) if x else 0
            row += [n, num(x["p50"]) if n else None]
        out_rows.append(row)
    return {**META, "geom_version": geom_version, "columns": ROUTE_COLUMNS, "rows": out_rows}


def field_stats(rows: list[dict]) -> dict:
    out_rows = sorted(([r["field"], r["value"], int(r["ride_count"]), num(r["latency_med"]),
                        num(r["down_kbps_med"]), num(r["up_kbps_med"]), num(r["rsrp_med"]),
                        num(r["sinr_med"])] for r in rows), key=lambda x: (x[0], x[1]))
    return {**META, "columns": FIELD_COLUMNS, "rows": out_rows}


def periods_of(segment_rows: list[dict], route_rows: list[dict]) -> list[str]:
    ps = {"all"} | {r["period"] for r in segment_rows} | {r["period"] for r in route_rows}
    return sorted(ps, key=period_sort_key)


def index(release: dict, geom_version: str, periods: list[str]) -> dict:
    return {**META,
            "release": {"batch": release["batch"], "released_on": release["released_on"]},
            "geom_version": geom_version, "data_license": "CC-BY-4.0",
            "geometry_license": "ODbL-1.0",
            "periods": [{"id": p, "kind": period_kind(p)} for p in periods],
            "trust_levels": list(TRUSTS), "network_groups": list(NETWORK_GROUPS),
            "files": {"geometry": f"geometry/{geom_version}/",
                      "segment_stats": "segment_stats/{period}/{trust}.json",
                      "route_stats": "route_stats.json", "rides_index": "rides/index.json",
                      "ride": "rides/{ride_id}.json", "tombstones": "tombstones.json",
                      "field_stats": "field_stats.json"}}


def geometry_files(geom_version: str) -> dict:
    """geometry/<version>/<file> -> bytes, copied unchanged (ODbL)."""
    d = GEOMETRY_DIR / geom_version
    return {f"geometry/{geom_version}/{f}": (d / f).read_bytes() for f in GEOMETRY_FILES
            if (d / f).is_file()}
