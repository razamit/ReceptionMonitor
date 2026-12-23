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
    statistics(rp, index["rides"])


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


# ---- both statistics tables recomputed from the public ride files -------------------------
RAT_CLASS = {"NR": "5G", "LTE": "4G", "3G": "3G", "2G": "2G", "NONE": "none"}
SEGMENT_METRICS = ("rsrp", "latency_ms", "down_kbps", "up_kbps", "connected_share")
ROUTE_METRICS = (*SEGMENT_METRICS, "nr_share", "dropouts_per_100km")


def quantile(values, q):
    v = sorted(values)
    pos = (len(v) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def _medians(columns: dict) -> dict:
    """metric -> median of its values, without the metrics that have none."""
    kept = {m: [v for v in vs if v is not None] for m, vs in columns.items()}
    return {m: quantile(vs, 0.5) for m, vs in kept.items() if vs}


def _tests(rows) -> dict:
    return {"latency_ms": [r.get("latency_ms") if r.get("probe_ok") else None for r in rows],
            "down_kbps": [r.get("down_kbps") for r in rows], "up_kbps": [r.get("up_kbps") for r in rows]}


def _seconds(rows, hit=lambda r: True) -> int:
    """Seconds of the samples whose radio was read (rat is not null, ticket 0027)."""
    return sum(r["secs"] for r in rows if r.get("rat") is not None and hit(r))


def _connected_share(rows):
    """Connected seconds over those whose data state is known: "unknown" in service is not."""
    total = _seconds(rows, lambda r: not (r["in_service"] and r["data_state"] == "unknown"))
    return _seconds(rows, lambda r: r["in_service"] and r["data_state"] == "connected") / total if total else None


def segment_values(rows) -> dict:
    """One value per metric of one ride's samples on a segment, as the SQL defines them."""
    out = _medians({"rsrp": [r.get("rsrp") for r in rows], "nr": [r.get("nr_ss_rsrp") for r in rows], **_tests(rows)})
    nr = out.pop("nr", None)
    if "rsrp" not in out and nr is not None:
        out["rsrp"] = nr
    if (share := _connected_share(rows)) is not None:
        out["connected_share"] = share
    return out


def route_values(rows, events) -> dict:
    out = _medians({"rsrp": [r["rsrp"] if r.get("rsrp") is not None else r.get("nr_ss_rsrp") for r in rows], **_tests(rows)})
    if (share := _connected_share(rows)) is not None:
        out["connected_share"] = share
    if secs := _seconds(rows):
        out["nr_share"] = _seconds(rows, lambda r: r["rat"] == "NR") / secs
    km = sum(abs(b["track_km"] - a["track_km"]) for a, b in zip(rows, rows[1:])
             if a.get("rat") is not None and a["line_id"] == b["line_id"])
    if km >= 1:
        out["dropouts_per_100km"] = 100 * sum(e["kind"] == "dropout_start" for e in events) / km
    return out


def _close(a, b, metric):
    # track_km is public with 6 digits, so a distance summed from it is a little off
    rel = 2e-3 if metric == "dropouts_per_100km" else 1e-4
    return a is not None and abs(a - b) <= rel * max(1.0, abs(b))


def _equal(got: dict, want: dict, metrics, quantiles):
    """got: key -> public row as a dict; want: key -> metric values of each ride."""
    assert set(got) == set(want)
    for key, rides in want.items():
        row = got[key]
        assert row["rides"] == len(rides), key
        for m in metrics:
            vs = [r[m] for r in rides if m in r]
            assert row[f"{m}_n"] == len(vs), (key, m)
            for q, name in quantiles:
                x = row[f"{m}_{name}"]
                assert _close(x, quantile(vs, q), m) if vs else x is None, (key, m, name)


def statistics(rp, records):
    """Every row and number of route_stats and segment_stats equals one recomputed from the
    ride files that are public now. So the tables hold nothing that the ride files do not
    show: no value of a deleted ride, and no private field of a visible one (decision 29:
    a change between two weekly copies must not pin such a value on a ride)."""
    index = rp.public_json("index.json")
    if index is None:  # no release yet
        assert not records
        return
    route, seg = {}, {}
    for r in records:
        f = rp.public_json(f"rides/{r['ride_id']}.json")
        rows = [dict(zip(f["samples"]["columns"], x)) for x in f["samples"]["rows"]]
        for a, b in zip(rows, rows[1:] + rows[-1:]):
            a["secs"] = min(b["t_offset_s"] - a["t_offset_s"], 60)
        # a dropout starts at a sample that was read and out of service
        off = {x["t_offset_s"] for x in rows if x.get("in_service") is False}
        assert {e["t_offset_s"] for e in f["events"] if e["kind"] == "dropout_start"} <= off
        groups = {}
        if r["geom_version"] == index["geom_version"]:
            for x in rows:
                if x.get("segment_id") is not None:
                    for rat in ("all", RAT_CLASS[x["rat"]]) if x.get("rat") is not None else ("all",):
                        groups.setdefault((x["segment_id"], rat), []).append(x)
        whole = route_values(rows, f["events"])
        parts = {k: segment_values(xs) for k, xs in groups.items()}
        for period, platform, trust in _cells(r):
            if r["route_id"] is not None:
                route.setdefault((r["route_id"], period, r["network_group"], platform, trust), []).append(whole)
            for (s, rat), values in parts.items():
                seg.setdefault((period, trust, s, r["network_group"], rat, platform), []).append(values)
    rs = rp.public_json("route_stats.json")
    _equal({tuple(row[:5]): dict(zip(rs["columns"], row)) for row in rs["rows"]}, route, ROUTE_METRICS, [(0.5, "p50")])
    got = {}
    for p in index["periods"]:
        for trust in ("attested", "all"):
            f = rp.public_json(f"segment_stats/{p['id']}/{trust}.json")
            got.update({(p["id"], trust, *row[:4]): dict(zip(f["columns"], row)) for row in f["rows"]})
    _equal(got, seg, SEGMENT_METRICS, [(0.5, "p50"), (0.1, "p10"), (0.9, "p90")])
