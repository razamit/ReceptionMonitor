"""Checks of the export output against the W30 model's publication view, used after every
nightly and weekly run of a replay."""

from __future__ import annotations

import datetime as dt

from schemas import errors

DAY_PART = {"05-10": "morning", "10-15": "midday", "15-20": "evening", "20-05": "night"}


def model_record(rec: dict) -> dict:
    """The model's public record in the words of the public files."""
    out = dict(rec)
    out["period"] = rec["period"].replace("-M", "-")
    out["day_part"] = DAY_PART[rec["day_part"]]
    out["trust"] = "attested" if rec["trust"] == 2 else "unattested"
    return out


def without_route(rec: dict) -> dict:
    return {k: v for k, v in rec.items() if k not in ("route_id", "line_ids")}


def withheld(m) -> set:
    """Released rides whose file the model no longer lists (filter version not allowed)."""
    pub = m.publication.public["ride_files"]
    return {rid for rid, r in m.server.rides.items() if r["status"] == "published" and rid not in pub}


def after_nightly(rp):
    m = rp.m
    pub = m.publication.public
    # no ride is public before its batch, and a deleted ride's file is gone the same night
    assert rp.ride_file_ids() == set(pub["ride_files"])
    ids = rp.private_ids()
    files = m.snapshot("rpc")["files"]
    assert ids["archive"] == set(files["archive"])
    assert ids["staged"] == set(files["staged"]) | withheld(m)
    # every private object is recorded (no orphan survives a nightly run)
    keys = {k for (k,) in rp.db.rows("select object_key from app.ride_objects")}
    assert set(rp.private.keys()) == keys


def after_weekly(rp):
    m = rp.m
    pub = m.publication.public
    after_nightly(rp)
    index = rp.public_json("rides/index.json")
    ids = [r["ride_id"] for r in index["rides"]]
    assert ids == sorted(ids)  # ride_id order is random, so the list shows no upload order
    got = {r["ride_id"]: without_route(r) for r in index["rides"]}
    want = {rid: model_record(r) for rid, r in pub["rides"].items()}
    assert got == want
    for rid, rec in ((r["ride_id"], r) for r in index["rides"]):
        assert rp.public_json(f"rides/{rid}.json")["ride"] == rec
    fs = rp.public_json("field_stats.json")
    fields = {}
    for row in fs["rows"]:
        fields.setdefault(row[0], {})[row[1]] = row[2]
    assert fields == {f: v for f, v in pub["field_stats"].items() if v}
    assert rp.public_json("tombstones.json")["ride_ids"] == pub["tombstones"]
    rel = [{"batch": b, "rides": n} for b, n in rp.db.rows("select batch, rides from app.releases order by released_on")]
    assert rel == pub["releases"]
    # a deleted ride leaves no trace in any file but the tombstone list
    deleted = set(m.server.tombstones)
    for key, data in rp.tree().items():
        if key == "tombstones.json" or key.startswith("geometry/"):
            continue
        text = data.decode()
        assert not any(rid in text for rid in deleted), key
        assert not errors(key, data), errors(key, data)
    route_counts(rp, index["rides"])
    segment_counts(rp, index["rides"])
    medians(rp, index["rides"])


def _periods(rec):
    out = ["all", rec["period"]]
    if "-W" in rec["period"]:
        y, w = rec["period"].split("-W")
        thursday = dt.date.fromisocalendar(int(y), int(w), 4)
        out.append(f"{thursday.year}-{thursday.month:02d}")
    return out


def _cells(rec):
    for period in _periods(rec):
        for platform in (rec["platform"], "all"):
            for trust in ("all", "attested") if rec["trust"] == "attested" else ("all",):
                yield period, platform, trust


def route_counts(rp, records):
    """route_stats `rides` equals a count over the visible ride records."""
    want = {}
    for r in records:
        if r["route_id"] is None:
            continue
        for period, platform, trust in _cells(r):
            k = (r["route_id"], period, r["network_group"], platform, trust)
            want[k] = want.get(k, 0) + 1
    got = {tuple(row[:5]): row[5] for row in rp.public_json("route_stats.json")["rows"]}
    assert got == want


def segment_counts(rp, records):
    """segment_stats rat_class 'all' `rides` equals a count over the visible ride files of
    the rides with a sample on the segment."""
    index = rp.public_json("index.json")
    if index is None:  # no release yet
        assert not records
        return
    gv = index["geom_version"]
    want = {}
    for r in records:
        if r["geom_version"] != gv:
            continue
        f = rp.public_json(f"rides/{r['ride_id']}.json")
        cols = f["samples"]["columns"]
        if "segment_id" not in cols:
            continue
        i = cols.index("segment_id")
        segs = {row[i] for row in f["samples"]["rows"] if row[i] is not None}
        for period, platform, trust in _cells(r):
            for s in segs:
                k = (period, trust, s, r["network_group"], platform)
                want[k] = want.get(k, 0) + 1
    got = {}
    for p in index["periods"]:
        for trust in ("attested", "all"):
            for row in rp.public_json(f"segment_stats/{p['id']}/{trust}.json")["rows"]:
                if row[2] == "all":
                    got[(p["id"], trust, row[0], row[1], row[3])] = row[4]
    assert got == want


# ---- medians recomputed from the public ride files ---------------------------------------
def quantile(values, q):
    v = sorted(values)
    pos = (len(v) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def _ride_values(rows):
    """One value per metric of one ride's samples (dict rows), as the SQL defines them."""
    pick = {
        "rsrp": [r["rsrp"] if r.get("rsrp") is not None else r.get("nr_ss_rsrp") for r in rows],
        "latency_ms": [r.get("latency_ms") if r.get("probe_ok") else None for r in rows],
        "down_kbps": [r.get("down_kbps") for r in rows],
        "up_kbps": [r.get("up_kbps") for r in rows],
    }
    out = {}
    for m, vs in pick.items():
        vs = [v for v in vs if v is not None]
        if vs:
            out[m] = quantile(vs, 0.5)
    return out


def _ride_shares(rows):
    """connected_share and nr_share of a ride: seconds to the next sample, at most 60."""
    secs = [min(b["t_offset_s"] - a["t_offset_s"], 60) for a, b in zip(rows, rows[1:])] + [0]
    total = sum(secs)
    if not total:
        return {}
    return {"connected_share": sum(s for s, r in zip(secs, rows)
                                   if r.get("in_service") and r.get("data_state") == "connected") / total,
            "nr_share": sum(s for s, r in zip(secs, rows) if r.get("rat") == "NR") / total}


def _close(a, b):
    return a is not None and abs(a - b) <= 1e-4 * max(1.0, abs(b))


def medians(rp, records):
    """Every count and median of route_stats except the dropout rate, and the
    latency and throughput ones of segment_stats, equals one recomputed from the ride
    files that are public now. So a deleted ride's values are in none of them."""
    index = rp.public_json("index.json")
    if index is None:
        return
    route, seg = {}, {}
    for r in records:
        f = rp.public_json(f"rides/{r['ride_id']}.json")
        rows = [dict(zip(f["samples"]["columns"], x)) for x in f["samples"]["rows"]]
        whole = {**_ride_values(rows), **_ride_shares(rows)}
        by_seg = {}
        for x in rows:
            if x.get("segment_id") is not None:
                by_seg.setdefault(x["segment_id"], []).append(x)
        per_seg = {s: _ride_values(xs) for s, xs in by_seg.items()} if r["geom_version"] == index["geom_version"] else {}
        for period, platform, trust in _cells(r):
            for m, v in whole.items():
                route.setdefault((r["route_id"], period, r["network_group"], platform, trust, m), []).append(v)
            for s, ms in per_seg.items():
                for m, v in ms.items():
                    seg.setdefault((period, trust, s, r["network_group"], platform, m), []).append(v)
    rs = rp.public_json("route_stats.json")
    for row in rs["rows"]:
        x = dict(zip(rs["columns"], row))
        for m in ("rsrp", "latency_ms", "down_kbps", "up_kbps", "connected_share", "nr_share"):
            want = route.get((*row[:5], m), [])
            assert x[f"{m}_n"] == len(want), (row[:5], m)
            assert _close(x[f"{m}_p50"], quantile(want, 0.5)) if want else x[f"{m}_p50"] is None, (row[:5], m)
    for p in index["periods"]:
        for trust in ("attested", "all"):
            f = rp.public_json(f"segment_stats/{p['id']}/{trust}.json")
            for row in f["rows"]:
                x = dict(zip(f["columns"], row))
                if x["rat_class"] != "all":
                    continue
                for m in ("latency_ms", "down_kbps", "up_kbps"):
                    want = seg.get((p["id"], trust, row[0], row[1], row[3], m), [])
                    assert x[f"{m}_n"] == len(want), (row[:4], m)
                    for q, name in ((0.5, "p50"), (0.1, "p10"), (0.9, "p90")):
                        got = x[f"{m}_{name}"]
                        assert _close(got, quantile(want, q)) if want else got is None, (row[:4], m, name)
