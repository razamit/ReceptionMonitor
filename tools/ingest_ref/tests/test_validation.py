"""Server checks C1 to C5: each mutation gives the expected result, and the exact
threshold cases sit on both sides of every limit."""

import copy
import random

import pytest
from privacy_ref.synth import beside

from conftest import NOW, R, status, upload
from ingest_gen.mutations import MUTATIONS, NAMED, mutate, run_upload
from ingest_ref import checks, clock, schema
from ingest_ref.recheck_ends import EndLimits, end_stations, stations_within
from ingest_ref.recheck_track import Limits, RideTrack
from ingest_ref.server import Server

EXPECT = {
    "none": ("accept", None), "off_track": ("hard", "C1"), "offset_order": ("hard", "C2"),
    "first_offset": ("hard", "C2"), "hour_minute": ("hard", "schema"),
    "hour_offset": ("hard", "C2"), "hour_future": ("hard", "C2"), "hour_old": ("hard", "C2"),
    "hour_date": ("hard", "C2"), "unknown_field": ("hard", "schema"),
    "bad_version": ("upgrade", None), "over_cap": ("hard", "schema"),
    "extra_samples": ("hard", "limits"), "duration_mismatch": ("hard", "C2"),
    "six_decimals": ("hard", "schema"), "late_android_field": ("hard", "schema"),
    "long_stop": ("hard", "C3"),  # rule C of the re-check; a stop reaches C4 no more
    "foreign_operator": ("soft", None), "asn_mismatch": ("soft", None),
    "partial_radio": ("hard", "schema"), "radio_stretches": ("accept", None), "no_radio": ("accept", None),
    "data_unread": ("accept", None),
    "edge_way": ("hard", "C3"), "edge_end": ("hard", "C3"),  # ticket 0050
}


@pytest.mark.parametrize("name", sorted({*MUTATIONS, *NAMED, "none"}))
def test_mutation_outcomes(name, cfg, g, ride_pool, rng):
    seen = set()
    for base in ("android", "ios"):
        if name in ("end_outside", "start_outside"):
            continue
        _, ride, sizes = mutate(rng, ride_pool[base], g, NOW, name)
        _, outcome, check = run_upload(Server(cfg, NOW), ride, sizes)
        seen.add((outcome, check))
    if name in EXPECT:
        assert seen == {EXPECT[name]}
    if name == "speed_jump":  # C4, or rule F when the jump leaves an interpolated sample uneven
        assert seen <= {("soft", None), ("hard", "C3")}


def test_a_speed_jump_is_soft_beside_gps_samples(cfg, g, rng):
    seen = {run_upload(Server(cfg, NOW), ride, sizes)[1:] for _ in range(12) for _, ride, sizes in [
        mutate(rng, R.make_ride(rng, g, start_epoch=NOW - 7200, max_m=9000), g, NOW, "speed_jump")]}
    assert seen == {("soft", None), ("hard", "C3")}


def test_seeded_rides_have_stretches_without_a_radio_reading(g):
    """Ticket 0027: the shared generator reaches them, and never sends a partial group."""
    unread = 0
    for seed in range(20):
        r = R.make_ride(random.Random(seed), g, start_epoch=NOW - 3 * 3600)
        for s in r["samples"]:
            have = sum(k in s for k in R.RADIO_GROUP)
            assert have in (0, 4) and schema.valid("sample", s)
            unread += have == 0
    assert unread > 20


def test_seeded_rides_have_unread_and_missing_data_states(g):
    seen = {}
    for seed in range(40):
        for s in R.make_ride(random.Random(seed), g, start_epoch=NOW - 3 * 3600)["samples"]:
            if s.get("in_service"):
                assert schema.valid("sample", s)
                seen[s["data_state"]] = seen.get(s["data_state"], 0) + 1
    assert seen["unknown"] > 20 and seen["disconnected"] + seen["suspended"] > 5


def test_trimmed_ends_fail_c3_unless_another_station_is_near(cfg, g, ride_pool, rng):
    results = set()
    for _ in range(12):
        for name, where in (("end_outside", "finish"), ("start_outside", "chunk0")):
            _, ride, sizes = mutate(rng, ride_pool["android"], g, NOW, name)
            _, outcome, check = run_upload(Server(cfg, NOW), ride, sizes)
            # W06 fix round: a station whose zone the ride passes through cannot be its end
            # (F6 keeps no tick there), so a trimmed end before such a station is C3 too.
            track, ends = RideTrack.place(g, ride["samples"], Limits.load(cfg)), EndLimits.load(cfg)
            usable = end_stations(track, ends, where == "finish")
            assert (outcome, check) in {("hard", "C3"), ("accept", None), ("soft", None)}
            assert (check == "C3") == (not usable)
            results.add(check)
    assert "C3" in results


def _at(g, ride, i, line, m, lateral=0.0):
    lat, lon = beside(g, line, m, lateral) if lateral else g.by_id[line].point_at(m)
    ride["samples"][i]["lat"], ride["samples"][i]["lon"] = round(lat, 5), round(lon, 5)


def test_c1_threshold(cfg, g, ride):
    _, line, m = g.nearest(ride["samples"][5]["lat"], ride["samples"][5]["lon"])
    for lateral, expect in [(9.0, "accept"), (11.0, "hard")]:
        r = copy.deepcopy(ride)
        _at(g, r, 5, line, m, lateral)
        assert abs(g.nearest(r["samples"][5]["lat"], r["samples"][5]["lon"])[0] - lateral) < 0.8
        assert run_upload(Server(cfg, NOW), r, [len(r["samples"])])[1] == expect


def test_c2_age_and_future(cfg, ride):
    start, _ = clock.parse_started_hour(ride["header"]["started_hour"])
    for now, expect in [(start, "accept"), (start - 1, "hard"),
                        (start + 30 * 86400, "accept"), (start + 30 * 86400 + 1, "hard")]:
        assert run_upload(Server(cfg, now), copy.deepcopy(ride), [len(ride["samples"])])[1] == expect


def test_c2_israel_offset_follows_dst(cfg, ride):
    summer = clock.from_local(2027, 7, 6, 12)
    r = copy.deepcopy(ride)
    r["header"]["started_hour"] = clock.started_hour_text(summer - 3 * 3600)
    assert r["header"]["started_hour"].endswith("+03:00")
    assert run_upload(Server(cfg, summer), r, [len(r["samples"])])[1] == "accept"
    r["header"]["started_hour"] = r["header"]["started_hour"].replace("+03:00", "+02:00")
    assert run_upload(Server(cfg, summer), r, [len(r["samples"])])[2] == "C2"


def _station_end(g, ride):
    """(line, zone end m, direction) of the first sample's station zone, the zone end the
    ride leaves from, and the sign of travel along the line."""
    s0, s1 = ride["samples"][0], ride["samples"][-1]
    _, line, m0 = g.nearest(s0["lat"], s0["lon"])
    _, _, m1 = g.nearest(s1["lat"], s1["lon"])
    sign = 1 if m1 > m0 else -1
    best = None
    for st in g.stations:
        for on in st.on:
            if on["line"] == line:
                end = on["zone_m"][1] if sign > 0 else on["zone_m"][0]
                d = (m0 - end) * sign
                if 0 <= d and (best is None or d < best[0]):
                    best = (d, end)
    return line, best[1], sign


def test_c3_start_threshold(cfg, g, ride):
    line, end, sign = _station_end(g, ride)
    ends = EndLimits.load(cfg)
    for past, expect in [(300.0, None), (305.0, None), (307.0, "C3")]:  # 300 m and twice 3 m of slack
        r = copy.deepcopy(ride)
        _at(g, r, 0, line, end + sign * past)
        if expect:  # keep the next station out of reach: only valid if none is near
            assert not stations_within(RideTrack.place(g, r["samples"][:1], Limits.load(cfg)), ends, 0)
        assert run_upload(Server(cfg, NOW), r, [len(r["samples"])])[2] == expect


def test_c4_thresholds(cfg, g, ride):
    smp = ride["samples"]
    i = len(smp) // 2
    for dt_s, expect in [(1199, []), (1201, ["C4"])]:
        r = copy.deepcopy(ride)
        s = r["samples"]
        for x in s[i + 1:]:
            x["t_offset_s"] += dt_s
        s.insert(i + 1, dict(copy.deepcopy(s[i]), t_offset_s=s[i]["t_offset_s"] + dt_s))
        # the soft checks alone: rule C of the re-check refuses both rides before them
        assert checks.soft_checks({"header": r["header"], "chunks": {0: {"samples": s}}}, cfg) == expect
    a, b = smp[i], smp[i + 1]
    d = checks.chord_m(a, b)
    for v, expect in [(59.0, "accept"), (61.0, "soft")]:
        r = copy.deepcopy(ride)
        s = r["samples"]
        new_dt = max(1, int(d / v + (0.5 if v < 60 else -0.5)))
        if (d / new_dt > 60) != (expect == "soft"):
            continue
        shift = new_dt - (b["t_offset_s"] - a["t_offset_s"])
        for x in s[i + 1:]:
            x["t_offset_s"] += shift
        r["header"]["duration_s"] = s[-1]["t_offset_s"]
        assert run_upload(Server(cfg, NOW), r, [len(s)])[1] == expect


def test_c5(cfg, ride):
    for mccmnc, expect in [("42502", "accept"), ("42530", "accept"), ("42599", "soft"),
                           ("31026", "soft")]:
        r = copy.deepcopy(ride)
        r["header"]["operator_mccmnc"] = mccmnc
        for x in r["samples"]:
            x.pop("asn_group", None)
        assert run_upload(Server(cfg, NOW), r, [len(r["samples"])])[1] == expect


def test_c5_asn_majority(cfg, ride):
    own = checks.network_group(ride["header"]["operator_mccmnc"])
    other = "pelephone" if own != "pelephone" else "cellcom"
    for n_other, expect in [(5, "accept"), (6, "soft")]:
        r = copy.deepcopy(ride)
        for k, s in enumerate(r["samples"]):
            s.pop("probe_err", None)
            s.pop("asn_group", None)
            s.pop("probe_ok", None)
            s.pop("latency_ms", None)
            s.pop("conn_reused", None)
            if k < 11:
                s.update(probe_ok=True, latency_ms=50, conn_reused=True,
                         asn_group=other if k < n_other else own)
        assert run_upload(Server(cfg, NOW), r, [len(r["samples"])])[1] == expect


def test_c4_short_ride_is_soft(cfg, g, rng):
    r = R.make_ride(rng, g, start_epoch=NOW - 3600, min_m=1500, max_m=4000)
    assert run_upload(Server(cfg, NOW), r, [len(r["samples"])])[1] == "soft"


def test_rejected_payload_leaves_only_stub(cfg, g, ride_pool, rng):
    for _ in range(20):
        name, r, sizes = mutate(rng, ride_pool["android"], g, NOW)
        s = Server(cfg, NOW)
        _, outcome, _ = run_upload(s, r, sizes)
        if outcome == "hard":
            assert not s.rides and not s.files["archive"] and list(s.stubs) == [r["ride_id"]]
            assert set(s.stubs[r["ride_id"]]) == {"check", "expires_at"}
