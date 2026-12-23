"""Question 3, path tie: the one place where the model's sums can differ in the last bit.
On ayalon the line's end (54221.9) is a node between the two joins (54218 and 54222), so
one path adds 3.9 and 0.1 where the other adds 4. Both are exact until a sum passes a power
of two. Here the distance to the first join is drawn just below 2^k.

  <python> q3_path_tie_binade.py
"""
import random

import rc

B = rc.MERGED
rng = random.Random(7)
for name, start_line, join, sgn, end_line, end_m, spec_exit in (
        ("ayalon -> negev-west", "ayalon", 54218.0, -1, "negev-west", 900.0, 54218.0),
        ("negev-west -> ayalon", "negev-west", 4.0, +1, "ayalon", 53000.0, 4.0)):
    for k in range(3, 15):
        same = other = 0
        for _ in range(2000):
            x = 2.0 ** k - rng.uniform(0.0, 4.0)      # metres from the start to the first join
            a = (start_line, join + sgn * x)
            if not 0 <= a[1] <= B.by_id[start_line].length_m:
                continue
            visits = B.step(a, (end_line, end_m))[2]
            if visits[0][2] == spec_exit:
                same += 1
            else:
                other += 1
        print(f"{name}, {2 ** k - 4} to {2 ** k} m before the first join: as the text {same}, the other path {other}")
