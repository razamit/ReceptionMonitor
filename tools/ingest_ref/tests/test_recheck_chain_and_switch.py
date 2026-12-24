"""Rules S1 and J of ticket 0050 (docs/plans/2026-12-24-server-recheck-zone-edge.md, sections 4 and
5), each limit from both sides. S1: a chain step does not start from a fix at rest. J: a step keeps
its line. Random rides against the slow model are in test_recheck_random_edges.py."""

import pytest

from ingest_ref.recheck_legs import chain_steps
from ingest_ref.recheck_track import Limits, RideTrack, moving_groups

from recheck_rides import GPS, INTER, along, go, placed, refused_by, samples_on, stand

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


# ---- J: line b leaves line a at km 50, so x metres after it the two places lie 2x apart ---
def both(x):
    """A place just after the junction, on both lines."""
    return [("a", 50000 + x), ("b", x)]


def at_the_switch(lim, seconds, speed, x=21, lines=both, on="b"):
    """A train to the junction, a stand of `seconds` there with a sample every 5 s, the train on. Its
    first fast sample still keeps line a: a track stop of the filter lies on one line."""
    rows = along(0, 49250, (4, 5, 150, 30))
    rows += [(25 + s, lines(x), speed, GPS) for s in range(0, seconds + 1, 5)]
    t = rows[-1][0]
    start = 0 if on == "b" else 50000
    rows.append((t + 5, both(x + 40), 30, GPS))
    return placed(lim, rows + [(t + 5 + 5 * k, (on, start + 150 * k), 30, GPS) for k in range(1, 5)])


@pytest.mark.parametrize("on", ["a", "b"])
def test_a_stand_after_a_switch_is_a_stand(lim, on):
    """At 21 m the longest pair is 42 m in 5 s, which is a train."""
    assert refused_by(at_the_switch(lim, 470, 0, on=on)) == "" and refused_by(at_the_switch(lim, 480, 0, on=on)) == "C"
    assert refused_by(at_the_switch(lim, 1000, None, on=on)) == "CG"
    assert refused_by(at_the_switch(lim, 600, 9, on=on)) == "" and refused_by(at_the_switch(lim, 605, 9, on=on)) == "G"
    for x in (4, 17, 60):
        assert refused_by(at_the_switch(lim, 1000, 0, x=x, on=on)) == "CG", x


def test_which_pairs_of_lines_count(lim):
    def step(first, second, sources=(GPS, GPS)):
        s = placed(lim, [(5 * k, pos, None, src) for k, (pos, src) in enumerate(zip((first, second), sources))]).step(0, 1)
        return s.metres, s.line
    a, b = [("a", 50021)], [("b", 21)]
    assert step(both(21), both(21))[0] == 0 and step(both(21), both(30))[0] == 9
    # the later sample does not keep the line of the earlier one: a change of line, as the filter makes it
    assert step(a, b) == step(b, a) == (42, None)
    assert step(both(21), a) == step(both(21), b) == (42, None)
    # it keeps it: the earlier sample had one line only, and the filter stays on that
    assert step(a, both(21)) == (0, "a") and step(b, both(21)) == (0, "b")
    # F8a does not hold for an interpolated sample
    for sources in ((GPS, INTER), (INTER, GPS), (INTER, INTER)):
        assert step(a, both(21), sources) == step(both(21), both(21), sources) == (42, None), sources


def test_a_train_that_changes_lines_passes(lim):
    before = along(0, 49250, (4, 5, 150, 30))  # to 49,850
    for near in ([], [(25, both(20), 30, GPS)], [(25, both(20), None, GPS), (30, [("b", 170)], None, GPS)]):
        t = (near or before)[-1][0]
        after = [(t + 5 * k, ("b", 170 + 150 * k), 30, GPS) for k in range(1, 5)]
        assert refused_by(placed(lim, before + near + after)) == "", near


def test_a_stand_after_a_switch_is_no_moving_group(lim):
    """Three fast speed fields at rest: 84 m by the longest pairs, more than the 60 m of a group."""
    fields = [0, 9, 9, 9, 0]
    assert moving_groups(placed(lim, [(5 * k, both(21), v, GPS) for k, v in enumerate(fields)])) == {}
    ride = placed(lim, [(5 * k, both(21), None, GPS) for k in range(9)])
    assert chain_steps(ride, True) == [False] * 8 and refused_by(ride) == "C"
