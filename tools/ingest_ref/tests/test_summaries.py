"""Events, segment rows and ride values of a processed ride, with ticket 0027's rule: a
sample without a radio reading is unknown, never "no service"."""

import pytest

from ingest_ref import summaries as S


def smp(t, state="on", **kw):
    """on: LTE in service with data; off: no service; nodata: in service, no data; unread: in
    service, data state unknown; None: the radio was not read. Positions run 100 m a sample
    from km 10."""
    s = {"t_offset_s": t, "line_id": "coast", "track_km": 10 + t / 50, "segment_id": f"coast-{int(10 + t / 50)}"}
    if state is not None:
        s.update({"on": {"rat": "LTE", "in_service": True, "data_state": "connected"},
                  "nodata": {"rat": "LTE", "in_service": True, "data_state": "disconnected"},
                  "unread": {"rat": "LTE", "in_service": True, "data_state": "unknown"},
                  "off": {"rat": "NONE", "in_service": False, "data_state": "disconnected"}}[state],
                 transport="cellular")
    s.update(kw)
    return s


def run(*states):
    return [smp(5 * i, st) for i, st in enumerate(states)]


def spans(samples):
    return [(e["kind"], e["t_offset_s"], e["duration_s"]) for e in S.events(samples)]


def test_three_samples_without_a_reading_are_no_dropout():
    """The case of docs/reports/W12.md: it became a 15 s dropout."""
    ride = run("on", None, None, None, "on")
    assert S.events(ride) == []
    v = S.ride_values(ride)
    assert (v["seconds"], v["dropouts"], v["connected_share"]) == (5, 0, 1.0)
    row, = S.all_rows(ride).values()
    assert (row["sample_count"], row["seconds"], row["no_service_s"], row["no_data_s"]) == (5, 5, 0, 0)


def test_a_dropout_ends_at_the_first_unknown_sample_when_service_is_back_after_it():
    assert spans(run("on", "off", None, None, "on")) == [("dropout", 5, 5)]


def test_a_dropout_seen_again_after_the_unknown_stretch_is_the_same_one():
    ride = run("on", "off", None, None, "off", "on")
    assert spans(ride) == [("dropout", 5, 20)]  # one event, never two
    v = S.ride_values(ride)
    assert (v["dropouts"], v["seconds"]) == (1, 15)
    assert sum(r["no_service_s"] for r in S.all_rows(ride).values()) == 10  # not the 10 s nobody saw


def test_a_dropout_first_seen_after_an_unknown_stretch_starts_there():
    assert spans(run("on", None, None, "off", "off", "on")) == [("dropout", 15, 10)]


def test_a_dropout_that_runs_into_unknown_to_the_end():
    assert spans(run("on", "off", None, None)) == [("dropout", 5, 5)]
    assert spans(run("on", "off", "off")) == [("dropout", 5, 5)]  # last sample of the ride


def test_no_data_follows_the_same_rule_and_the_two_kinds_never_join():
    assert spans(run("nodata", None, "nodata", "on")) == [("no_data", 0, 15)]
    assert spans(run("off", None, "nodata", "on")) == [("dropout", 0, 5), ("no_data", 10, 5)]


def test_no_radio_or_cell_change_across_an_unknown_sample():
    a = smp(0, cell_id=1, pci=1)
    b = smp(5, cell_id=2, pci=2, rat="NR")
    assert [e["kind"] for e in S.events([a, b])] == ["rat_change", "cell_change"]
    assert S.events([a, smp(5, None), {**b, "t_offset_s": 10}]) == []


def test_a_radio_class_row_never_counts_an_unknown_sample():
    ride = run("on", None, "off")
    assert {k[1]: r["sample_count"] for k, r in S.class_rows(ride).items()} == {"4G": 1, "none": 1}
    assert S.all_rows(ride)["coast-10"]["sample_count"] == 3


def test_tests_in_an_unknown_sample_count_in_the_ride_and_the_all_row_only():
    ride = run("on", None, "on")
    ride[1].update(probe_ok=True, latency_ms=90, down_kbps=500)
    assert S.all_rows(ride)["coast-10"]["latency_med"] == 90
    assert S.ride_values(ride)["down_kbps_med"] == 500
    row, = S.class_rows(ride).values()
    assert (row["probe_count"], row["latency_med"], row["down_test_count"]) == (0, None, 0)


def test_a_ride_that_is_all_unknown():
    ride = run(*[None] * 20)
    ride[3].update(probe_ok=True, latency_ms=70)
    assert S.events(ride) == [] and S.class_rows(ride) == {}
    assert {k: (r["seconds"], r["no_service_s"]) for k, r in S.all_rows(ride).items()} == {"coast-10": (0, 0), "coast-11": (0, 0)}
    v = S.ride_values(ride)
    assert (v["sample_count"], v["seconds"], v["track_km"]) == (20, 0, 0)
    assert v["connected_share"] is None and v["nr_share"] is None and v["latency_med"] == 70
    assert S.dropouts_per_100km(v) is None  # not "0 dropouts"


def test_shares_and_distance_are_of_the_known_part():
    ride = [smp(0, rat="NR"), smp(5), smp(10, None), smp(60, None), smp(100, "off"), smp(150)]
    v = S.ride_values(ride)
    # known: 0 to 5 NR, 5 to 10 LTE, 100 to 150 out of service; unknown: 10 to 100
    assert v["seconds"] == 60
    assert v["nr_share"] == pytest.approx(5 / 60) and v["connected_share"] == pytest.approx(10 / 60)
    assert v["track_km"] == pytest.approx(1.2)
    assert S.dropouts_per_100km(v) == pytest.approx(100 / 1.2)


def test_a_gap_counts_at_most_60_seconds():
    assert S.ride_values([smp(0), smp(300), smp(305)])["seconds"] == 65


# ---- data state unknown: the radio was read, the data state was not ------------------------
def test_an_unread_data_state_is_service_and_no_missing_data():
    ride = run("on", "unread", "unread", "on", "on")
    assert S.events(ride) == []
    v = S.ride_values(ride)
    assert (v["seconds"], v["connected_share"], v["nr_share"], v["track_km"]) == (20, 1.0, 0.0, pytest.approx(0.4))
    row, = S.all_rows(ride).values()
    assert (row["seconds"], row["no_service_s"], row["no_data_s"], row["data_unknown_s"]) == (20, 0, 0, 10)
    assert S.segment_connected_share(row) == 1.0
    assert S.class_rows(ride)[("coast-10", "4G")]["data_unknown_s"] == 10


def test_the_share_of_data_time_leaves_unread_data_time_out_of_the_total():
    ride = run("on", "unread", "nodata", "off", "on", "on")  # 5 s each, the last one 0
    ride[1]["rat"] = "NR"
    v = S.ride_values(ride)
    assert v["connected_share"] == pytest.approx(10 / 20)  # on, on of on, nodata, off, on
    assert v["nr_share"] == pytest.approx(5 / 25)  # the radio type was read all the time
    row, = S.all_rows(ride).values()
    assert S.segment_connected_share(row) == pytest.approx(10 / 20)


def test_a_ride_whose_data_state_was_never_read_has_no_data_share():
    ride = run(*["unread"] * 6)
    v = S.ride_values(ride)
    assert (v["seconds"], v["connected_share"], v["nr_share"], v["dropouts"]) == (25, None, 0.0, 0)
    assert S.segment_connected_share(*S.all_rows(ride).values()) is None


def test_a_no_data_run_looks_past_an_unread_data_state():
    assert spans(run("nodata", "unread", "nodata", "on")) == [("no_data", 0, 15)]
    assert spans(run("nodata", None, "unread", "nodata", "on")) == [("no_data", 0, 20)]
    assert spans(run("nodata", "unread", "on")) == [("no_data", 0, 5)]
    assert spans(run("nodata", "unread", "unread")) == [("no_data", 0, 5)]
    assert spans(run("unread", "unread", "nodata", "on")) == [("no_data", 10, 5)]
    assert spans(run("nodata", "unread", "off", "on")) == [("no_data", 0, 5), ("dropout", 10, 5)]


def test_a_dropout_ends_at_an_unread_data_state_because_service_was_seen():
    assert spans(run("off", "unread", "off", "on")) == [("dropout", 0, 5), ("dropout", 10, 5)]
    assert spans(run("off", None, "unread", "off", "on")) == [("dropout", 0, 5), ("dropout", 15, 5)]
    assert spans(run("off", "unread", "nodata", "on")) == [("dropout", 0, 5), ("no_data", 10, 5)]


def test_out_of_service_with_an_unknown_data_state_is_a_dropout():
    ride = [smp(0), smp(5, "off", data_state="unknown"), smp(10)]
    assert spans(ride) == [("dropout", 5, 5)]
    row, = S.all_rows(ride).values()
    assert (row["no_service_s"], row["data_unknown_s"]) == (5, 0)
    assert S.ride_values(ride)["connected_share"] == pytest.approx(0.5)


def test_radio_and_cell_changes_do_not_need_the_data_state():
    a = smp(0, "unread", cell_id=1)
    assert [e["kind"] for e in S.events([a, smp(5, "unread", cell_id=2, rat="NR")])] == ["rat_change", "cell_change"]
