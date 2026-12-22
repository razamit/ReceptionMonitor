# 0028: a line gets the wrong direction when it runs beside another before their junction

Status: done in the spec, the model and the fixtures (W04 report, section "Ticket 0028": junction
table, turn-arounds, seeds, mutants). Open: the ports, W11 and W19 (port list item 5). Found by the
fresh-seed runs of the third W04 fix round.

## Symptom
A ride over a junction is taken for a turn-around there. It is split in two, ends early or
is lost. Which of these happens depends on what the recording holds before the ride, so
NI-4 fails. No sample from off the train was published in any of these cases.

## Evidence
Cause: progress P (SPEC.md F3) gives a line its direction from the first stretch on it. At
some junctions the two lines run side by side for up to 300 m. A fix there can be placed on
the new line behind the junction: the step goes along a1 to its m 0 and then from ayalon 5786
to 6059, away from Savidor, while the train goes to Savidor. Ayalon then counts backwards,
and the next fix looks like a turn.

- 9217000 (case 117 of base 9,100,000), a1 to ayalon: whole recording Kfar Chabad to Savidor
  (right), cut to the span Kfar Chabad to HaHagana.
- 77787000 (case 87 of base 77,700,000), emek and coast at HaMifratz: the whole recording has a
  false turn there, the cut has none.
- 65001000 (case 201 of base 64,800,000), ayalon and a1: whole recording HaHagana to Ben Gurion
  Airport (right), the cut has no ride.
- 3 of 2,500 fresh cases. Clean rides on the routes, both ways: 2 of 18 are split at HaHagana
  (Beer Sheva North to Akko and to Ahihud; false turn at ayalon 6101).
- Older than the third round: the model of commit 2d49a0d splits the same two clean rides at
  HaHagana. On the three seeds it passes NI-4, but on 9217000 and 65001000 it loses rides from the
  whole recording too.

## Why it matters
Honest rides are split or lost. `gen.platform_cases` stops at such a case, so a CI run of 500 new
cases fails now and then (3 of 5 bases here) for a reason that is not in the platform filter.

## Scope to decide
- Take the direction of a line from the geometry of the junction (do both lines run the same way
  there) and not from the first stretch. Every one of the 23 junction entries has to be checked,
  also those where trains really turn off to both sides. It changes SPEC.md, both ports and
  fixtures, so it is a round of its own.
- Not advised: widening NI-4's span to the first fix on each line. The property would pass and the
  rides would still be split.

## Result (2026-12-22)
- The direction is carried over a junction by a sign from the junction's geometry, with one
  exception for a turn-off over a curve the bundle lacks.
- Known gap, kept: a rider who turns back at a junction station onto the other line, with no fix
  around the change (at HaMifratz also with fixes at the far ends of the platforms), gets one ride
  in place of two. The part without a fix is interpolated. Limits and measurements in the report.
- A new geometry version must be checked: `tests/test_junctions.py` asks that all lines meet along
  each other and counts the junctions.
