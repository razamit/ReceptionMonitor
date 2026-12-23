# 0038: a phone whose position jumps between two places at every tick can publish a long stay beside open track

Status: open. Owner: the privacy filter, after the first real recordings.
Source: docs/reviews/W04-round3-recheck.md, finding 4 and "Question 6" (branch review-w04-round3c).

## Symptom
On open track a stay is cut after 480 s. A step of 40 m or more along the track in 5 s counts as
train movement in either direction, so a position that jumps to and fro at every tick never counts
as a stay, and the whole stay is published.

## Evidence
- Ordinary GPS error cannot do it: 0 of 5,100 traces (random walk with a pull back, sigma 5 to 30 m,
  also heavy tails and sigma 45 and 60 m, homes 30 to 90 m from the track, stays of 485 to 1,800 s).
- Two places 60 m or more apart, changed at every tick: 100 of 100 published whole, 137 of 450 when
  the vehicle brakes and pulls away as a real one does. Changed at 98 ticks of 100: 3 to 9 %. At 9
  of 10: 0 of 1,000.

## Why it matters
A stay at a home beside the track is what the filter exists to hide. No phone is known to behave
like this for 8 minutes, and no real recording has been looked at yet.

## Scope to decide
- Look in the first real recordings for runs of steps of 40 m or more that change direction at every
  tick, above all indoors and between high buildings.
- If they exist, adopt the closing rule that was tried in a copy: a step back is not a train step. It
  publishes 0 s in all 300 leaking traces. It changes F5 step 3 in SPEC.md, the model, both apps and
  the fixtures.
- Its price, measured: 1 of 1,800 built honest rides is lost whole (one fix 77 m behind the last one
  and 54 m from the track). Of 781 stored cases 10 change: nine only gain a leg and lose no ride, and
  `e-f5-line_sign_after_fix_past_junction-over` loses an honest ride of 221 samples, because a fix
  snapped 300 m past a junction makes the next step a step back. So the rule needs an exception for a
  step over a junction first.
