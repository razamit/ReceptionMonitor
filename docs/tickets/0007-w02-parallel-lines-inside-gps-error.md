# 0007: W02 parallel lines 25 to 34 m apart, inside GPS error

Status: open. From docs/reviews/W02-review.md finding 5 (should-fix).

## Symptom
Some lines run beside each other closer than a phone GPS fix can tell apart. A first
fix there snaps to whichever line is nearer, which can be the wrong one.

## Evidence
- `geometry/rmgeo/line_router.py:17` sets `OWNED_DISTANCE_M = 20`, so track 25 m to
  34 m from an earlier line is not treated as shared.
- sharon runs 1.2 km within 25 m of coast.
- a1 runs its first 400 m within 34 m of ayalon and crosses it (the HaHagana platform
  track; the a1 to ayalon junction itself was fixed in 2026-12-20.2 by setting
  `JUNCTION_MAX_M` to 45 m).
- Dropped free runs (lod 705 m, sharon 518 m) leave real track up to 32 m from any
  line.

## Why it matters
The on-phone filter (W04) and the server snap use the nearest line. A wrong line for
the first fixes of a ride, or along these stretches, puts samples on the wrong
segment and can break path distance across a junction.

## Scope to decide
Either write these ambiguous km ranges into the manifest and the phone bundle so W04
can treat them as "either line" and resolve with the next fixes, or raise the owned
distance to about 35 m and re-check every line end and junction. The first keeps the
geometry as is and moves the rule into the filter spec.
