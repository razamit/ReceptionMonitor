"""Behaviour of the rules on whole synthetic rides, invariants and non-interference."""

import json
import random

import pytest

from privacy_ref import edge_cases as E
from privacy_ref.model import filter_recording
from privacy_ref.properties import check_invariants, ni1, ni2, ni3
from privacy_ref.synth import Ticks


def run(tk, params, variant="synthetic.1"):
    rec = tk.recording(variant)
    return rec, filter_recording(rec, E.bundle(variant), params)


def new(variant="synthetic.1"):
    return Ticks(E.bundle(variant))


def home_walk(tk, line, m, lateral_from, lateral_to, n):
    for k in range(n):
        lat = lateral_from + (lateral_to - lateral_from) * k / max(1, n - 1)
        tk.on(line, m, lat, speed=1.4, acc=12.0)


def test_home_walk_ride_walk(params):
    tk = new()
    home_walk(tk, "s", 900, 800, 60, 40)  # home 800 m away, walk to the station
    E.a_to_c(tk)
    home_walk(tk, "s", 40100, 40, 900, 40)
    rec, r = run(tk, params)
    assert E.rides(r) == [("A", "C")]
    assert all(s["loc_source"] != "gps" or s["accuracy_m"] == 8.0 for s in r["rides"][0]["samples"])
    assert check_invariants(rec, E.bundle("synthetic.1"), params, r) == []


def test_return_trip_splits_at_reversal(params):
    tk = new()
    E.a_to_c(tk)
    E.go(tk, [40000 - 150 * k for k in range(261)])
    tk.dwell("s", 1000, 12, lateral=10)
    rec, r = run(tk, params)
    assert E.rides(r) == [("A", "C"), ("C", "A")]
    assert check_invariants(rec, E.bundle("synthetic.1"), params, r) == []


def test_branch_route_over_junction(params):
    tk = new()
    tk.dwell("s", 1000, 12, lateral=10)
    E.go(tk, E.ms_range(1000, 19900, 150), lateral=0.0)
    for m in E.ms_range(100, 15000, 150):
        tk.on("t", m, 5.0, speed=30.0)
    tk.dwell("t", 15000, 12, lateral=5)
    rec, r = run(tk, params)
    assert E.rides(r) == [("A", "T")]
    assert {s["line"] for s in r["rides"][0]["samples"]} == {"s", "t"}


@pytest.mark.parametrize("n", [1, 2, 3])
def test_outliers_along_track_do_not_split(n, params):
    tk = new()
    tk.dwell("s", 1000, 12, lateral=10)
    for i, m in enumerate(E.ms_range(1000, 40000, 150)):
        jump = 2000 if 120 <= i < 120 + n else 0
        tk.on("s", m + jump, 8.0, speed=30.0)
    tk.dwell("s", 40000, 12, lateral=5)
    rec, r = run(tk, params)
    assert E.rides(r) == [("A", "C")]


def test_departure_from_underground_station(params):
    tk = new()
    tk.none(120)  # Start pressed on the platform at U, in the tunnel
    E.go(tk, [47250 - 150 * k for k in range(int((47250 - 30000) / 150) + 1)])
    tk.dwell("s", 30000, 12, lateral=6)
    rec, r = run(tk, params)
    assert E.rides(r) == [("U", "B")]
    assert r["legs"][0]["f7_start"] == {"station": "U", "mode": "profile"}
    assert r["rides"][0]["samples"][0]["loc_source"] == "extrapolated"


def test_terminus_turnaround_in_tunnel(params):
    tk = new()
    E._approach(tk, 47250.0, 0)
    tk.none(150)  # arrive, wait 8 min underground, leave
    E.go(tk, [47250 - 150 * k for k in range(int((47250 - 30000) / 150) + 1)])
    tk.dwell("s", 30000, 12, lateral=6)
    rec, r = run(tk, params)
    assert E.rides(r) == [("A", "U"), ("U", "B")]
    assert r["legs"][0]["f7_end"]["station"] == "U" and r["legs"][1]["f7_start"]["station"] == "U"
    assert check_invariants(rec, E.bundle("synthetic.1"), params, r) == []


def test_stop_pressed_far_in_tunnel_falls_back(params):
    tk = new()
    E._approach(tk, 47250.0, 60)  # fit would need far more than 50 m/s
    rec, r = run(tk, params)
    assert E.rides(r) == [("A", "C")]


def test_no_fix_at_all(params):
    tk = new()
    tk.none(500)
    rec, r = run(tk, params)
    assert r == {"status": "ok", "legs": [], "rides": []}


def test_determinism_and_json_round_trip(params):
    tk = new()
    E.a_to_c(tk)
    rec, r1 = run(tk, params)
    r2 = filter_recording(json.loads(json.dumps(rec)), E.bundle("synthetic.1"), params)
    assert json.dumps(r1, sort_keys=True) == json.dumps(r2, sort_keys=True)


def _mixed(seed):
    rng = random.Random(seed)
    tk = new()
    home_walk(tk, "s", 900, 900, 50, 30)
    tk.none(rng.randint(0, 20))
    E.a_to_c(tk)
    for _ in range(rng.randint(5, 30)):
        tk.on("s", 40100, rng.uniform(150, 900), speed=1.0, acc=rng.uniform(5, 45),
              mock=rng.random() < 0.1, age_ms=rng.choice([0, 1000, 9000]))
    tk.none(rng.randint(0, 20))
    return tk


@pytest.mark.parametrize("seed", range(6))
def test_non_interference(seed, params):
    tk = _mixed(seed)
    b = E.bundle("synthetic.1")
    rec, r = run(tk, params)
    assert r["rides"]
    rng = random.Random(seed)
    base = json.dumps(r, sort_keys=True)
    got = filter_recording(ni1(rec, b, params, r, rng), b, params)
    assert json.dumps(got["rides"], sort_keys=True) == json.dumps(r["rides"], sort_keys=True)
    assert json.dumps(filter_recording(ni2(rec, b, params, rng), b, params), sort_keys=True) == base
    assert json.dumps(filter_recording(ni3(rec, b, params, rng), b, params), sort_keys=True) == base
