"""Rules S1 and J of ticket 0050 (docs/plans/2026-12-24-server-recheck-zone-edge.md, sections 4 and
5), each limit from both sides. S1: a chain step does not start from a fix at rest. J: a step keeps
its line. Random rides against the slow model are in test_recheck_random_edges.py."""

import pytest

from ingest_ref.recheck_legs import chain_steps
from ingest_ref.recheck_track import Limits, RideTrack

from recheck_rides import INTER, along, go, placed, refused_by, samples_on, stand

A, B = 71300, 81100  # Binyamina's zone ends at km 71.175, Hadera West's starts at 81.236


@pytest.fixture(scope="module")
def lim(cfg):
    return Limits.load(cfg)


# ---- S1 ---------------------------------------------------------------------------------
def rest_at_the_end(g, lim, speed, seconds=15, every_second=False, fix=True, mirror=False):
    """Binyamina to Hadera West. The last gps sample stands `seconds` after the last fast one, then
    come the 15 s of interpolated samples that decision 36 accepts. Without `fix` only those."""
    train = go(A, B)
    if every_second:  # speeds at every second fix, the last fast one among them
        train = [(m, v if (len(train) - k) % 2 else None, source, dt) for k, (m, v, source, dt) in enumerate(train)]
    m, v, source, _ = train[-1]
    if fix:
        train[-1] = (m, v, source, seconds)
        train.append((m, speed, source, 5))
    samples = samples_on(g, "coast", train, stand(m, 15, source=INTER))
    if mirror:
        samples = [{**s, "t_offset_s": samples[-1]["t_offset_s"] - s["t_offset_s"]} for s in reversed(samples)]
    return RideTrack.place(g, samples, lim)


@pytest.mark.parametrize("mirror", [False, True])
def test_a_last_sample_at_rest_is_no_chain(g, lim, mirror):
    """The table of the plan's check, finding 5. A last sample at rest without a speed stays open."""
    def answer(speed, **kw):
        return refused_by(rest_at_the_end(g, lim, speed, mirror=mirror, **kw))
    assert answer(0) == "C" and answer(7.9) == "C" and answer(8) == ""
    assert answer(None) == "" and answer(None, seconds=16) == "C"
    assert answer(0, every_second=True) == "C" and answer(None, every_second=True) == ""
    assert answer(None, fix=False) == ""


def test_the_inner_sample_ends_the_chain(lim):
    ride = placed(lim, along(0, 5000, (2, 5, 150, 30), (1, 5, 150, 7), (2, 5, 150, 30)))
    assert chain_steps(ride, True) == [False] * 3 + [False, True]
    assert chain_steps(ride, False) == [True, True, False, False, False]
    ride = placed(lim, along(0, 5000, (2, 5, 150, 30), (1, 5, 150, None), (2, 5, 150, 8)))
    assert chain_steps(ride, True) == chain_steps(ride, False) == [True] * 5
