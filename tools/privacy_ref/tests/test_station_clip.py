"""F6 with F7 at an end (docs/reviews/W11-leg-port-review.md, S1), invariant 9, and the rules of
privacy_ref/edge_round6.py. A wrong filter here is the model as it was."""

import json

import pytest

from gen import airport_passes, edge_station_clip
from privacy_ref import edge_cases, ends, geo, model
from privacy_ref.geo import Bundle, scales
from privacy_ref.legs import station_at
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version
from privacy_ref.properties import check_invariants, f7_failures, in_own_end_zone, ni4

GEOM = latest_geom_version()
BUNDLE = Bundle.load(bundle_path(GEOM))
ROUND6 = {"f7-mean_speed_added_in_tick_order_arrive-over", "f7-mean_speed_added_in_tick_order_leave-over",
          "f7-tunnel_lengths_added_in_bundle_order-over", "f5-junction_sign_from_a_to_b-under",
          "f5-junction_sign_from_b_to_a-under", "f10-too_long_and_too_short-over"}


def _checked(rec, bundle, params):
    debug = []
    r = filter_recording(rec, bundle, params, None, debug)
    assert check_invariants(rec, bundle, params, r) + f7_failures(debug) == []
    assert ni4(rec, bundle, params, r, debug) == []
    return r


def _round6(name):
    return edge_cases.build(next(c for c in edge_cases.CASES if c["id"] == name))


@pytest.mark.parametrize("c", edge_station_clip.CASES, ids=lambda c: c["id"])
def test_station_clip(c, params):
    rec, _, check = c["build"](BUNDLE, GEOM)
    r = _checked(rec, BUNDLE, params)
    assert check(r), edge_station_clip.outline(r)


def test_the_two_names_of_the_same_stop_give_the_same_ride(params):
    """A phone that has the ticks before the stop publishes the same ride as one that misses them."""
    tk = edge_station_clip.Way(BUNDLE)
    edge_station_clip.stand_at_the_stop(tk)
    missed = filter_recording(tk.recording(GEOM), BUNDLE, params)
    del tk.ticks[-1]
    tk.t = tk.ticks[-1]["t_ms"]
    tk.none(25)
    full = _checked(tk.recording(GEOM), BUNDLE, params)
    assert json.dumps(full["rides"]) == json.dumps(missed["rides"]) and len(full["rides"]) == 1


@pytest.mark.parametrize("name", sorted(ROUND6))
def test_round6(name, params):
    rec, bundle, check = _round6(name)
    r = _checked(rec, bundle, params)
    assert check(r), r["legs"]


def test_invariant_9_sees_a_sample_in_the_end_station():
    zone = next(on["zone_m"] for st in BUNDLE.stations if st.id == "ben-gurion-airport" for on in st.on)
    ride = {"from_station": "tel-aviv-hahagana", "to_station": "ben-gurion-airport",
            "samples": [{"tick": k, "line": "a1", "m": m} for k, m in enumerate((zone[0] - 1, zone[0], zone[0] + 1))]}
    assert in_own_end_zone(ride, BUNDLE) == [2]
    assert in_own_end_zone(dict(ride, to_station="paatei-modiin"), BUNDLE) == []


@pytest.mark.parametrize("kind", ["family", "free"])
def test_airport_passes(kind, params):
    """A few new recordings with F7 at one or both ends; gen/airport_passes.py draws thousands."""
    with_f7 = 0
    for seed in range(910_000_000, 910_000_060):
        made, _ = airport_passes.build(BUNDLE, seed, kind)
        if len(made.ticks) >= 10:
            r = _checked(airport_passes.recording(made, GEOM), BUNDLE, params)
            with_f7 += any("f7_start" in leg or "f7_end" in leg for leg in r["legs"])
    assert with_f7 >= (10 if kind == "family" else 5)


# ---- mistakes that the new cases fail ----------------------------------------------------------
def _failing(params):
    return {n for n in ROUND6 if not (lambda rec, b, check: check(filter_recording(rec, b, params)))(*_round6(n))}


def test_a_filter_with_a_corrected_sum_fails(params, monkeypatch):
    monkeypatch.setattr(ends, "add_up", sum)
    assert _failing(params) == {n for n in ROUND6 if "mean_speed" in n}
    monkeypatch.setattr(geo, "add_up", sum)
    assert _failing(params) == {n for n in ROUND6 if "added_in" in n}


def test_a_filter_that_adds_from_the_other_end_fails(params, monkeypatch):
    real = geo.add_up
    for module in (ends, geo):
        monkeypatch.setattr(module, "add_up", lambda values: real(list(values)[::-1]))
    assert _failing(params) == {n for n in ROUND6 if "added_in" in n}


@pytest.mark.parametrize("line,fails", [(0, "from_b_to_a"), (2, "from_a_to_b")])
def test_a_filter_that_takes_the_latitude_of_the_line_it_comes_from_or_goes_to_fails(line, fails, params, monkeypatch):
    def wrong(self, line_a, m_a, line_b, m_b):
        key = (line_a, m_a, line_b, m_b)
        kx, ky = scales(self.latlon(key[line:line + 2])[0])
        (ax, ay), (bx, by) = self._way(line_a, m_a, kx, ky), self._way(line_b, m_b, kx, ky)
        return 1 if ax * bx + ay * by >= 0 else -1
    monkeypatch.setattr(Bundle, "junction_sign", wrong)
    # +1 is the sign by the latitude on 's': the line the train comes from on the way from a to b
    assert _failing(params) == {f"f5-junction_sign_{fails}-under"}


def test_too_short_before_too_long_fails(params, monkeypatch):
    real = model._ride

    def wrong(*args):
        ride, outcome, cut = real(*args)
        return ride, "too_short" if outcome == "too_long" else outcome, cut
    monkeypatch.setattr(model, "_ride", wrong)
    assert "f10-too_long_and_too_short-over" in _failing(params)


def test_the_stand_lies_in_the_zone(params):
    rec, _, _ = next(c for c in edge_station_clip.CASES if c["id"].endswith("stand-at-the-stop-arrive"))["build"](BUNDLE, GEOM)
    assert sum(t.get("fix", {}).get("speed_mps") == 0.0 for t in rec["ticks"]) == 32
    assert station_at(BUNDLE, ("a1", edge_station_clip.STAND_M)) == "ben-gurion-airport"
