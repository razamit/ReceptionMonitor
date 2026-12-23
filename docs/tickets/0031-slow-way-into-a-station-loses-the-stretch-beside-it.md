# 0031: a train slower than 29 km/h just before or after a station loses the stretch beside it

Status: open, for after v1's filter ports or with real recordings. Found by the third W04 review
(`docs/reviews/W04-round3-review.md`, finding 6 and part H3). Decided: the way out is refused.

## Symptom
A train that is slower than 8 m/s outside a station zone on its way in or out loses the part
of the ride beside that station. A ride of one stretch between two stations is lost whole.

## Evidence
F5 step 3 keeps a slow stretch only as a track stop, and a track stop may not touch a station
zone. A crawl that starts outside a zone and ends inside it is no track stop, so the leg is cut.
Older than the third round.

Measured on 600 rides, Binyamina on the coast line, 5 tick phases (`h3_way_in.py entry`). The
rules are copies outside the model, each on top of today's F5 rule 2:
- **in**: between two fast stretches, the fixes up to the first one in a zone may be slow under
  the track stop conditions;
- **in+end**: also when no fast stretch follows (the last arrival);
- **out**: in+end and the mirror image for the way out.

| Rides | Today | in | in+end | out (refused) |
|---|---|---|---|---|
| all 600: whole / split / shortened / lost | 129 / 78 / 213 / 180 | 258 / 52 / 110 / 180 | 431 / 96 / 66 / 7 | 469 / 66 / 58 / 7 |
| all 600: published | 43 % | 56 % | 89 % | 91 % |
| station on the way, 7.5 m/s to the platform (60) | 0 whole, 44 % | 60 whole | 60 whole | 60 whole |
| the same at 5 m/s (60) | 0 whole, 43 % | 58 whole | 58 whole | 58 whole |
| the same at 3 m/s (60) | 0 whole, 41 % | 0 whole, 41 % | 56 split, 86 % | the same |
| one stretch, Atlit to Binyamina (180) | 180 lost | 180 lost | 173 whole, 7 lost | the same |
| a stop of 300 s 30 to 100 m before the zone (15) | 4 whole | 15 whole | 15 whole | 15 whole |
| slow way out, 5 and 7.5 m/s (30) | 2 whole, 28 split | the same | the same | 30 whole |
| a stop of 300 s 30 to 100 m past a zone (15) | 5 whole | 5 whole | 5 whole | 15 whole |

What each rule would publish that is not published today (`attack`, `leave`; the worst of 5
phases, seconds off the train or in a car):

| Trip | Today | in | in+end |
|---|---|---|---|
| a car beside the track, slower than 29 km/h from 100 m to 3 km before a zone until 100 m into it | the part after the zone | the whole trip, slow part 105 to 415 s; 500 s and more is cut | the same |
| dropped by a car 300 to 600 m before the zone, a walk along the track into it, picked up by a car inside | 0 | the walk and the wait, 255 to 570 s | the same |
| the same, then a train from the platform, walking | 0 | 0 | the car ride and the walk up to the zone, 70 to 425 s |
| the same, running or cycling (3.5 and 5 m/s) | 0 | the run and the wait, 190 to 580 s | the same |
| a car stops 300 or 440 s at a home 20 m before a zone, 25 m from the track, and drives on | 0 | 305 and 445 s | the same |
| a car comes home 20 m before a zone and stays; one fix drifts into the zone after 60, 300 or 460 s | 0 | 0 | **60, 300 and 460 s at the home** |
| a car comes home 150 m before a zone; after 200 s a walk into the zone | 0 | 0 | 200 s at the home and the walk |
| train to Atlit, a taxi along the track, 300 s at a place 50 to 100 m before the Binyamina zone, run or cycle in, the next train | the two train rides | **one ride with the 300 s in it** | the same |
| the same walking, 200 s | the two train rides | the same | the taxi ride with the 200 s and the walk |
| 400 s at 15 m before the zone, a walk in, 165 s inside it, on by car | 0 | 585 s | the same |

The way out publishes 70 to 215 s of a rider's walk along the track after getting off, and 20 to
200 s of waiting where a car picks the rider up, in 5 of 5 phases.

## Why it matters
Slow arrivals are where a phone in a train most likely has a slow fix. How often real trains
crawl into a station is not known: there is no recording in the repo.

## Scope to decide
- **Refused**: the way out, in any form. It shows where a train rider walks after getting off.
- Leave it as it is. Rides are lost, nothing leaks.
- `in` alone: sound for a rider who stays on the train, gives back about a quarter of the loss.
  It takes away the protection the last 50 m before a zone have today, by accident.
- `in+end`: gives back most, but leaks a home at a zone edge as measured. Not before the end
  rule is narrower (more than one fix inside the zone, steady progress toward it) and attacked
  again.
- Either rule changes SPEC.md, the model, fixtures and both ports, so it needs a plan check and
  a full review. Before that: GPS scatter and missing fixes on the way in, stations at a
  junction or with a carried zone, underground stations, another line than coast, and real
  recordings of slow arrivals.
