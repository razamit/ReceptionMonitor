"""The twin of an uploaded ride (ingest_gen/twin.py): a ride of the unchanged filter has one, a ride
that the filter makes of no recording has none. The judge of `broken` takes a twin as the reason
why a ride may pass, so a twin given too freely would hide a fault."""

import copy
import random

import pytest

from ingest_gen.recordings import honest_ride, upload_samples, world
from ingest_gen.twin import SAME_M, twin_of

STAY_S = 300


@pytest.fixture(scope="module")
def honest():
    """Tel Aviv University to Ramla: 255 gps samples and 5 interpolated ones."""
    rows, facts = honest_ride(random.Random(9), ["plain"])
    return upload_samples(rows), (facts["from"], facts["to"])


def zones(pos, grow_m=0):
    return {st.id for st in world().bundle.stations for on in st.on if on["line"] == pos[0]
            and on["zone_m"][0] - grow_m <= pos[1] <= on["zone_m"][1] + grow_m}


def place(s):
    return world().bundle.nearest(s["lat"], s["lon"])[1:]


def with_a_stay(samples, at, seconds):
    """A stand of so many seconds at one gps sample, a fix every 5 s."""
    stand = [dict(samples[at], t_offset_s=samples[at]["t_offset_s"] + k, speed_mps=0.0) for k in range(5, seconds + 1, 5)]
    after = [dict(s, t_offset_s=s["t_offset_s"] + seconds) for s in samples[at + 1:]]
    return samples[:at + 1] + stand + after


@pytest.mark.parametrize("seed", [2, 7, 9, 10, 14])
def test_an_honest_ride_has_a_twin(seed):
    rows, facts = honest_ride(random.Random(seed), ["plain"])
    twin = twin_of(upload_samples(rows), (facts["from"], facts["to"]))
    assert twin.same, twin.why
    assert max(twin.gps_m, twin.other_m) <= SAME_M


def test_other_stations_give_no_twin(honest):
    samples, (a, b) = honest
    assert not twin_of(samples, (b, a)).same


@pytest.mark.parametrize("seconds, same", [(100, True), (STAY_S, False)])
def test_a_stay_in_a_station_zone(honest, seconds, same):
    samples, pair = honest
    at = next(i for i, s in enumerate(samples) if i > 20 and s["loc_source"] == "gps" and zones(place(s), -50))
    twin = twin_of(with_a_stay(samples, at, seconds), pair)
    assert twin.same is same, twin.why


@pytest.mark.parametrize("metres", [60, 300])
def test_a_moved_interpolated_sample(honest, metres):
    samples, pair = copy.deepcopy(honest[0]), honest[1]
    s = next(s for s in samples if s["loc_source"] == "interpolated")
    line, m = place(s)
    s["lat"], s["lon"] = (round(v, 5) for v in world().bundle.latlon((line, m + metres)))
    assert not twin_of(samples, pair).same


def test_an_extrapolated_sample(honest):
    samples = copy.deepcopy(honest[0])
    samples[-1] = {k: v for k, v in samples[-1].items() if k not in ("speed_mps", "accuracy_m")}
    samples[-1]["loc_source"] = "extrapolated"
    twin = twin_of(samples, honest[1])
    assert not twin.same and "F7" in twin.why
