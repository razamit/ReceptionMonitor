"""Finding 1 of the re-check, a fix idea tried without touching the model: F5 rule 1 never
splits before G's last fix. split_legs is copied here with that one line added and put in
place of the model's for this process; then the rows of q1_attacks.py that leak run again.

Usage: q1_fix_idea.py [geometry version]
"""
import q1_attacks
from privacy_ref import legs, model


def split_legs(run, groups, infos, bundle, p, hits):
    splits = []
    for g, h in zip(groups, groups[1:]):
        if g.direction != h.direction:
            span = [k for k in run.fixes if g.fixes[0] <= k <= h.fixes[-1]]
            best = max(span, key=lambda k: (run.P[k] * g.direction, -k))
            if best in h.fixes and best not in g.fixes:
                best -= 1
            best = max(best, g.fixes[-1])  # the added line: G's fixes all stay before the split
            splits.append(best)
            continue
        stop = legs._station_stop(run, g, h, infos, bundle, p)
        if stop is not None:
            splits.append(stop)
    bounds = [run.fixes[0]] + [s + 1 for s in splits]
    ends = splits + [run.fixes[-1]]
    out = []
    for first, last in zip(bounds, ends):
        for leg in legs.train_stretches(run, groups, infos, bundle, p, first, last, hits):
            legs._check_progress(leg, run, infos, p, hits)
            out.append(leg)
    return out


model.split_legs = split_legs
print("with the fix idea in place:")
for fn in (q1_attacks.nahariya_turn, q1_attacks.same_fix, q1_attacks.beit_shean):
    fn()
