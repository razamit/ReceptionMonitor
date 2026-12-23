"""publicfiles.py alone: no database."""

import json
import random
import time

import pytest
from export import publicfiles as P
from export.stores import OBJECT_KEY, LocalStore, new_key, pack, unpack
from schemas import errors


def s(idx, t, **kw):
    return {"idx": idx, "t_offset_s": t, "line_id": "L1", "track_km": 1.0 + idx, **kw}


def e(idx, kind, t, d=None):
    return {"idx": idx, "kind": kind, "t_offset_s": t, "duration_s": d, "line_id": "L1", "track_km": 2.0}


def test_payload_lists_only_columns_with_a_value_and_is_order_independent():
    samples = [s(0, 0, rsrp=-90.0), s(1, 10, latency_ms=33.3333333), s(2, 20, probe_ok=False)]
    events = [e(0, "cell_change", 10), e(1, "dropout", 10, 10), e(2, "no_data", 12, 3)]
    out = P.staged_payload(samples, events)
    assert set(out["samples"]["columns"]) == {"t_offset_s", "line_id", "track_km", "rsrp", "latency_ms", "probe_ok"}
    assert out["samples"]["columns"][0] == "t_offset_s"
    assert P.staged_payload(samples[::-1], events[::-1]) == out
    assert [(x["kind"], x["t_offset_s"]) for x in out["events"]] == [
        ("cell_change", 10), ("dropout_start", 10), ("dropout_end", 20)]
    assert out["events"][-1]["track_km"] == 3.0  # the last sample at or before the end


def test_an_unread_sample_has_null_in_the_radio_columns():
    """Ticket 0027: null, never NONE or false. A ride that was never read has no such column."""
    group = {"rat": "NONE", "in_service": False, "data_state": "unknown", "transport": "none"}
    unread = dict.fromkeys(group)
    out = P.staged_payload([s(0, 0, **group), s(1, 5, **unread), s(2, 10, **group), s(3, 15, **unread)],
                           [e(0, "dropout", 0, 15)])
    rows = [dict(zip(out["samples"]["columns"], x)) for x in out["samples"]["rows"]]
    assert [{k: x[k] for k in group} for x in rows] == [group, unread, group, unread]
    assert [(x["kind"], x["t_offset_s"]) for x in out["events"]] == [("dropout_start", 0), ("dropout_end", 15)]
    assert P.staged_payload([s(0, 0, **unread)], [])["samples"]["columns"] == ["t_offset_s", "line_id", "track_km"]


def test_dropout_without_an_end():
    out = P.staged_payload([s(0, 0)], [e(0, "dropout", 0, None)])
    assert [x["kind"] for x in out["events"]] == ["dropout_start"]


def test_payload_drops_unknown_columns():
    """A column the view might gain by mistake never reaches a file."""
    out = P.staged_payload([s(0, 0, lat=32.1, lon=34.8, cell_id=77)], [{**e(0, "cell_change", 0), "to_value": "77"}])
    assert "77" not in json.dumps(out) and "lat" not in json.dumps(out)


@pytest.mark.parametrize("x,want", [(1 / 3, 0.333333), (float("nan"), None), (float("inf"), None), (7, 7), (None, None),
                                    (True, True), (123456789.0, 123457000.0)])
def test_num(x, want):
    assert P.num(x) == want


def test_period_order():
    ps = ["2027-W02", "2027-03", "all", "2026-W53", "2026-12"]
    assert sorted(ps, key=P.period_sort_key) == ["all", "2026-12", "2027-03", "2026-W53", "2027-W02"]


def test_statistics_do_not_depend_on_row_order():
    rng = random.Random(3)
    seg, route = [], []
    for period in ("all", "2027-W12", "2027-03"):
        for platform in ("android", "ios", "all"):
            for metric, n in (("rides", 4), ("rsrp", 3), ("latency_ms", 0)):
                base = {"period": period, "network_group": P.NETWORK_GROUPS[0], "platform": platform,
                        "trust_level": "all", "metric": metric, "ride_count": n, "p50": -90.5 if n else None}
                seg.append({**base, "geom_version": "2026-12-20.2", "segment_id": "l1:0001", "rat_class": "all",
                            "p10": -99.0, "p90": -80.0})
                route.append({**base, "route_id": "haifa-jerusalem"})
    periods = P.periods_of(seg, route)
    files = P.segment_stats(seg, "2026-12-20.2", periods)
    table = P.route_stats(route, "2026-12-20.2")
    for _ in range(5):
        rng.shuffle(seg)
        rng.shuffle(route)
        assert P.segment_stats(seg, "2026-12-20.2", periods) == files
        assert P.route_stats(route, "2026-12-20.2") == table
    row = dict(zip(P.ROUTE_COLUMNS, table["rows"][0]))
    assert (row["rides"], row["rsrp_n"], row["rsrp_p50"]) == (4, 3, -90.5)
    assert (row["latency_ms_n"], row["latency_ms_p50"], row["up_kbps_n"]) == (0, None, 0)
    # attested has no rows, and still has a file for every period the index lists
    assert files["segment_stats/2027-W12/attested.json"]["rows"] == []


def test_index_and_empty_files_are_valid():
    idx = P.index({"batch": "2027-W12", "released_on": "2027-04-05"}, "2026-12-20.2", ["all", "2027-03", "2027-W12"])
    for key, obj in (("index.json", idx), ("rides/index.json", P.rides_index([])), ("tombstones.json", P.tombstones([])),
                     ("route_stats.json", P.route_stats([], "2026-12-20.2"))):
        assert errors(key, P.dumps(obj)) == []
    assert [p["kind"] for p in idx["periods"]] == ["all", "month", "week"]


def test_no_file_of_values_by_phone_or_sim():
    """Decision 29: the format has no field_stats.json, and the index may not name one."""
    idx = P.index({"batch": "2027-W12", "released_on": "2027-04-05"}, "2026-12-20.2", ["all"])
    assert "field_stats" not in idx["files"]
    idx["files"]["field_stats"] = "field_stats.json"
    assert errors("index.json", P.dumps(idx)) != []
    assert not list(P.SCHEMA_DIR.glob("field_stats*"))


def test_private_objects_carry_no_time_and_random_names():
    a, b = pack({"x": 1}), pack({"x": 1})
    assert a == b and unpack(a) == {"x": 1}
    assert a[4:8] == b"\0\0\0\0"  # gzip mtime


def test_private_names_do_not_come_from_the_clock(monkeypatch):
    """Plan section 13, item 13; review finding 19, P09. With every clock standing still a
    name made from the time would repeat; a counter would leave most positions fixed."""
    for name in ("time", "monotonic", "perf_counter"):
        monkeypatch.setattr(time, name, lambda: 1_800_000_000.0)
        monkeypatch.setattr(time, f"{name}_ns", lambda: 1_800_000_000_000_000_000)
    keys = [new_key("staged") for _ in range(500)]
    monkeypatch.undo()
    assert len(set(keys)) == 500 and all(OBJECT_KEY.match(k) for k in keys)
    names = [k.removeprefix("staged/").removesuffix(".json.gz") for k in keys]
    assert all(len({n[i] for n in names}) == 16 for i in range(32))


def test_local_store(tmp_path):
    st = LocalStore(tmp_path / "s")
    st.put("rides/a.json", b"1")
    st.put("b.json", b"2")
    assert st.keys() == ["b.json", "rides/a.json"] and st.keys("rides/") == ["rides/a.json"]
    st.delete("rides/a.json")
    st.delete("rides/a.json")
    assert st.keys() == ["b.json"] and st.get("rides/a.json") is None
    for bad in ("../x", "/etc/x", "", "a/../../b"):
        with pytest.raises(ValueError):
            st.put(bad, b"")
