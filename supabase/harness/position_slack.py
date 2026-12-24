"""How much of the position slack a ride needs, for the reason "within the position slack" of
recheck_checks.py. It explains a ride that has this reason already and gives none.

`position_tol_m` is an error of every place. The row test of rule C allows it twice for each stretch,
that is for steps next to each other on one line in one direction (recheck_track.Row). So a small
value can carry a long row, and the smallest value alone says little: `slack_of` also names the row
that needs it, with its steps and stretches."""

from __future__ import annotations

import dataclasses
from unittest import mock

from rpcdb import REPO  # noqa: F401  first: puts tools/ingest_ref on sys.path

from ingest_ref import recheck_legs  # noqa: E402
from ingest_ref.recheck_track import Limits, RideTrack, Row, parts, stretches  # noqa: E402

STEP_M = 0.5


def slack_of(g, samples, cfg, refused_by) -> str:
    """For a ride that the model takes, and refuses with position_tol_m 0. refused_by: as in
    ingest_gen/recheck_cases.py."""
    limits, k = Limits.load(cfg), 0
    while refused_by(g, samples, cfg, position_tol_m=k * STEP_M):
        k += 1
        if k * STEP_M > limits.position_tol_m:
            return f"taken with {limits.position_tol_m:g} m only"
    below = (k - 1) * STEP_M
    letters = refused_by(g, samples, cfg, position_tol_m=below)
    ride = RideTrack.place(g, samples, dataclasses.replace(limits, position_tol_m=below))
    row = row_that_c_refuses(ride) if "C" in letters else []
    text = f"taken from {k * STEP_M:g} m on; with {below:g} m rule {letters} refuses it"
    if not row:
        return text
    steps = [ride.step(i, j) for i, j in row]
    first, last = row[0][0], row[-1][1]
    return (f"{text} for {sum(s.metres for s in steps):.0f} m from {ride.t[first]} to {ride.t[last]} s, where the slack adds up over "
            f"{len(row)} gps steps ({last - first} steps of any source), {stretches(steps)} times 2 position_tol_m")


def row_that_c_refuses(ride) -> list:
    """[(i, j)], the gps steps of the first row that rule C refuses, cut to the part of it that
    needs the most slack. Empty when it refuses no row."""
    for i, j in recheck_legs._neighbours(ride):
        if ride.t[j] - ride.t[i] > ride.limits.max_fix_gap_s and ride.slow(i, j):
            return [(i, j)]
    slow = recheck_legs.legs(ride).slow
    chains = [dict(zip(ride.gps, recheck_legs.chain_steps(ride, end))) for end in (False, True)]
    for part in parts(ride) if slow else []:
        if not slow.endswith(f" from {ride.t[part.samples[0]]} to {ride.t[part.samples[-1]]} s"):
            continue
        seen = []

        class Seen(Row):
            def clear(self):
                super().clear()
                seen.clear()

            def add(self, step):
                seen.append(step)
                return super().add(step)

        with mock.patch.object(recheck_legs, "Row", Seen):
            if recheck_legs._train_steps(ride, part, *chains):
                return []  # a track stop that is too long
        at = {id(step): pair for pair, step in ride._steps.items()}
        return [at[id(step)] for step in max((seen[k:] for k in range(len(seen))), key=lambda s: _needs_m(ride, s))]
    return []


def _needs_m(ride, steps):
    """The position_tol_m with which these steps are no longer slow for certain."""
    lacks = ride.limits.min_speed_mps * (sum(s.seconds for s in steps) - 1) - sum(s.metres for s in steps)
    return lacks / (2 * stretches(steps))
