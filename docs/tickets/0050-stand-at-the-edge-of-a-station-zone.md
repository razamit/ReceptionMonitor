# 0050: the server puts no limit on a stand at the edge of a station zone

Status: done. Built, compared, reviewed and merged to main on 2026-12-24 with W0025. What stays open: the plan, section 2, and tickets 0040 and 0052.
Source: the two halves of the full review of W0025, finding 1 in both, finding 6 of the ends and finding 3 of the legs (branches review-w0025-ends and review-w0025-legs).

## Symptom
A ride with gps samples that stay for a long time between the edge of a station zone and 3 m inside it passes rules
A to H. The same holds at the first and last station of the ride.

## Evidence
- Coast line, Caesarea's zone starts at 73532 m. A fix every 5 s, speed 0: a stand of 1,150 s at 73533 is accepted, 3,000 s to and fro
  between 73530.3 and 73533.7 too. At 73537 rule D refuses it, at 73527 rule C.
- 1,150 s of gps samples 1 m inside the zone of the ride's last or first station are accepted, and 175 s at 8 m inside.
- Two stops of 470 s on open track pass when the first one lies within 3 m of a zone: its own samples start the sum of rule C again.
- Cause: rule C grows the zone by 3 m, rule D shrinks it by 3 m, rule G takes it as it is, and rule H rules a station out only by a
  sample 10 m inside. Each is right by itself; together nobody counts the time.

- Two smaller gaps of the same kind, handled in the same plan as rules of their own. *A slow end with a fix at rest*: 15 s after the last
  train fix a gps sample at rest, then 15 s of interpolated samples, 30 s in all, passes rule C as F7 chain (ends review, finding 6).
  *A stand just after a switch*: the position keeps two lines up to 42 m apart by track, so a phone at rest looks fast, and 1,195 s at
  `east` 21 m after `coast` km 76.368 are accepted (legs review, finding 3).

## Why it matters
It is a stay of a real person at a real place, and it needs only an app with an outdated or faulty filter. The filter in the
apps today never publishes such a ride. It is rare: about 450 m of track in all, with the phone at nearly the same place all the time.

## Scope to decide
Nothing for the owner. The rule, its proof, the measurements and the work are in
`docs/plans/2026-12-24-server-recheck-zone-edge.md`. A fresh helper checks the plan before any code.
What stays open after it is in section 2 there; the part with a sample every second belongs to ticket 0040.

## State on 2026-12-24
Built in the reference model and in SQL (migrations 20261223300150, 300200 and 300300, changed in place), as three rules:
- *The zone edge*: rule D counts single steps that are surely slow and lie in reach of one station, 180 s; a track stop of 480 s is the
  only other way; rule H rules a station out by a sample 3 m inside it (it was 10 m) or by such a step.
- *S*: a step at the end of the ride is F7 chain only when its inner sample is fast too, or has no speed.
- *J*: the step between two gps samples keeps the line of the earlier one while the later one is near it.

The rides under "Evidence" are refused now, and stored as fixtures `named-edge-way` and `named-edge-end`. With the model: no difference in
a rule. 1,000 honest rides: none refused. Numbers: docs/reports/W0025.md, section Z3.

Review: docs/reviews/W0025-fix-review.md (branch review-w0025-fix, commit 9137c17). Verdict: merge after fixes, text only, no blocker. The
text is in the plan (sections 1, 2 and 5). Its finding 9, stops and stands in turn, is ticket 0052. The judges of the harness were not part
of that verdict; their review is separate.
