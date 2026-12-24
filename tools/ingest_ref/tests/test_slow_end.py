"""The check of the accepted limit on slow ends (ingest_gen/slow_end.py) takes the ride the limit was
written for, and nothing longer, nothing with a fix in it, nothing in the middle."""

import pytest

from ingest_gen.slow_end import slow_end_s


def ride(tail, step_s=5, speed=8.0):
    """Ten gps samples, then `tail` interpolated ones."""
    gps = [{"t_offset_s": 5 * k, "loc_source": "gps", "speed_mps": 20.0} for k in range(9)]
    gps.append({"t_offset_s": 45, "loc_source": "gps", "speed_mps": speed})
    return gps + [{"t_offset_s": 45 + step_s * k, "loc_source": "interpolated"} for k in range(1, tail + 1)]


def mirrored(samples):
    last = samples[-1]["t_offset_s"]
    return [dict(s, t_offset_s=last - s["t_offset_s"]) for s in reversed(samples)]


def ends(samples, held):
    """The answer at the end of the ride and at the start of the mirrored one: always the same."""
    n = len(samples) - 1
    out = slow_end_s(samples, held), slow_end_s(mirrored(samples), [n - i for i in held])
    assert out[0] == out[1]
    return out[0]


def test_fifteen_seconds_are_taken():
    assert ends(ride(3), range(9, 13)) == 15
    assert ends(ride(1), range(9, 11)) == 5


@pytest.mark.parametrize("tail, step_s", [(16, 1), (4, 4), (4, 5)])
def test_sixteen_seconds_or_more_are_not(tail, step_s):
    assert ends(ride(tail, step_s), range(9, 10 + tail)) is None


@pytest.mark.parametrize("speed", [1.5, 9.0, None])
def test_a_gps_sample_in_the_part(speed):
    samples = ride(3)
    samples[11] = {"t_offset_s": 55, "loc_source": "gps", "speed_mps": speed}
    assert ends(samples, range(9, 13)) is None


def test_an_extrapolated_sample_in_the_part():
    samples = ride(3)
    samples[12]["loc_source"] = "extrapolated"
    assert ends(samples, range(9, 13)) is None


def test_in_the_middle_of_the_ride():
    samples = ride(3) + [{"t_offset_s": 60 + 5 * k, "loc_source": "gps", "speed_mps": 20.0} for k in range(1, 5)]
    assert ends(samples, range(9, 13)) is None
    assert ends(samples, range(9, 14)) is None  # with the fix after it


@pytest.mark.parametrize("speed", [7.9, None])
def test_the_fix_beside_the_end_is_not_moving(speed):
    assert ends(ride(3, speed=speed), range(9, 13)) is None


def test_not_the_whole_end_and_nothing_at_all():
    assert ends(ride(3), range(9, 12)) is None
    assert ends(ride(3), [9, 10, 12]) is None
    assert ends(ride(3), [12]) is None
    assert ends(ride(3), []) is None
