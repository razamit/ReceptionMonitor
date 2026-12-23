"""Question 3: the rule for two paths of equal length (SPEC.md, "Track graph") against the
model. The text says: take the path that goes over a junction first, in metres from the
start, and "the model adds up the edges from node to node, which gives both paths the same
double". Here: random steps over the two double joins of the real bundle, both ways. For
each the two candidate paths are written out by hand, the SPEC's choice is the one whose
junction comes first, and the model's choice is read from Bundle.step.

  <python> q3_path_tie.py [n per row]
"""
from __future__ import annotations

import random
import sys

import rc

B = rc.MERGED
N = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
# (line X, first join on X, second join on X, line Y, the m on Y joined to each)
PLACES = [("east", 42398.0, 42466.0, "petah-tikva", 0.0, 68.0),
          ("ayalon", 54218.0, 54222.0, "negev-west", 0.0, 4.0)]


def run(name, start_line, start_lo, start_hi, end_line, end_lo, end_hi, spec_first_exit, whole):
    """spec_first_exit: the m on the start line where the SPEC's path leaves it."""
    rng = random.Random(name)
    other = same = 0
    worst = 0.0
    for _ in range(N):
        a = (start_line, float(rng.randrange(int(start_lo), int(start_hi))) if whole else rng.uniform(start_lo, start_hi))
        b = (end_line, float(rng.randrange(int(end_lo), int(end_hi))) if whole else rng.uniform(end_lo, end_hi))
        length, stretches, visits = B.step(a, b)
        exit_m = visits[0][2]
        if exit_m == spec_first_exit:
            same += 1
        else:
            other += 1
            # how far apart are the two answers for a tick placed in the middle of the part that differs
    print(f"{name:46s} whole m {str(whole):5s}: as the text {same:6d}, the other path {other:6d}")


for x, x1, x2, y, y1, y2 in PLACES:
    for whole in (True, False):
        # from X before the first join to Y past the second: the text takes the join at x1
        run(f"{x} -> {y}", x, x1 - 3000, x1 - 1, y, y2 + 1, y2 + 3000, x1, whole)
        # from Y past the second join back to X before the first: the join met first is y2
        run(f"{y} -> {x}", y, y2 + 1, y2 + 3000, x, x1 - 3000, x1 - 1, y2, whole)

# how far apart the two paths lie: the points of X between its joins against line Y
for x, x1, x2, y, y1, y2 in PLACES:
    far = 0.0
    k = 0
    while x1 + k * 0.5 <= min(x2, B.by_id[x].verts[-1][2]):
        lat, lon = B.latlon((x, x1 + k * 0.5))
        m_y = y1 + k * 0.5
        lat2, lon2 = B.latlon((y, m_y))
        from privacy_ref.geo import point_distance
        far = max(far, point_distance((lat, lon), (lat2, lon2)))
        k += 1
    print(f"{x} {x1} to {x2} against {y} {y1} to {y2}: the same distance along is up to {far:.1f} m apart")
