"""Q3: the one-pass row test (recheck_track.Row) and `stretches` against a slow version written
from the plan's text alone: every part of the row, steps next to each other, with its number of
stretches counted from the start of that part.

usage: q3_row.py [rows]"""
import random
import sys

from kit import LIM  # first: sets the path

from ingest_ref.recheck_track import Row, Step, stretches  # noqa: E402


def count(steps):
    """Stretches of a part: steps on one line in one direction. A step without length has no
    direction and joins the stretch beside it; a step over a junction is a stretch of its own."""
    n, line, direction = 0, None, 0
    for s in steps:
        new = s.line is None or n == 0 or s.line != line or (s.direction and direction and s.direction != direction)
        if new:
            n, direction = n + 1, 0
        line = s.line
        direction = direction or s.direction
    return n


def slow_parts(steps, more_s):
    """For each step, whether a part that ends with it is slow for certain, and whether some part
    that ends with it lies on the limit (within a millionth of a metre: the sums are floats)."""
    e2, v = 2 * LIM.position_tol_m, LIM.min_speed_mps
    out, ties = [], []
    for j in range(len(steps)):
        lack = [v * (sum(s.seconds for s in steps[i:j + 1]) - 1 - more_s) - e2 * count(steps[i:j + 1])
                - sum(s.metres for s in steps[i:j + 1]) for i in range(j + 1)]
        out.append(max(lack) > 0)
        ties.append(any(abs(x) < 1e-6 for x in lack))
    return out, ties


def random_steps(rng):
    out = []
    for _ in range(rng.randint(1, 14)):
        seconds = rng.choice([1, 1, 2, 5, 5, 5, 6, 10, 15, 40])
        kind = rng.random()
        line = None if kind < 0.08 else rng.choice(["a", "a", "a", "b"])
        speed = rng.choice([0, 0, 0.5, 3, 6.5, 7.4, 7.9, 8, 8.4, 12, 30])
        metres = round(speed * seconds * rng.uniform(0.8, 1.2), 2)
        direction = 0 if line is None or metres == 0 else rng.choice([1, 1, 1, -1])
        out.append(Step(seconds, metres, line, direction))
    return out


def main(rows):
    rng, differ, slow, near, tied = random.Random(20261224), 0, 0, 0, 0
    for _ in range(rows):
        steps, more_s = random_steps(rng), rng.choice([0, 0, 0, 3.7, 26.0])
        row = Row(LIM, more_s)
        fast = [row.add(s) for s in steps]
        mine, ties = slow_parts(steps, more_s)
        slow += any(mine)
        if any(f == m and not t for f, m, t in zip(fast, mine, ties)):
            differ += 1
            if differ <= 3:
                print("differ:", steps, more_s, fast, mine)
        tied += any(f == m and t for f, m, t in zip(fast, mine, ties))
        if count(steps) != stretches(steps):
            near += 1
    print(f"{rows} rows, {slow} with a slow part, {differ} where Row and the slow version differ away from the limit, "
          f"{tied} where they differ on the limit itself, "
          f"{near} where `stretches` and the slow count differ")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 200000)
