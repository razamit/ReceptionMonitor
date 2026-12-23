# W04 third round review (decision 24, ticket 0028, 180 s station stop)

Reviewer: Fable 5.2, high effort, fresh. Scope: `git diff 2d49a0d..1089d3f` on branch
fix3-w04-track-stops, without the generated fixtures. The code under review was not changed.

Status: **S1 (privacy) done. S2 (honest-ride loss, mutants, spec against model against port
list) not done.** No final verdict yet. Interim verdict after S1: do not merge before finding 1
is fixed.

My scripts are in `docs/reviews/W04-round3-tests/` (`rt.py` is a trace kit written for this
review; it does not use `tools/privacy_ref/gen`). Run each from the repo root with
`tools/privacy_ref/.venv/bin/python docs/reviews/W04-round3-tests/<script> [part]`.

## What I ran (S1)

| Check | Command | Result |
|---|---|---|
| The model's test suite | in `tools/privacy_ref`: `flock /tmp/rm-heavy.lock .venv/bin/python -m pytest -q tests` | 1086 passed (109 s) |
| G1, zones on lines that run side by side | `geo_zone_gaps.py` | 1 place, harmless (below) |
| G2, the junction table from the raw bundle | `geo_junction_arms.py` | 23 of 23 signs equal to the model's, both orders |
| A1, track stop leak | `a1_track_stop_leak.py` (grid, slow, chain, sparse, rider) | residual (a) as the report says, wording too mild (finding 3) |
| A2, stay inside a station zone | `a2_station_stay.py` (break, leave, home, sweep, random) | finding 1 |
| A4, change of line at a junction | `a4_junction_change.py` (dark, fixes, walk, straight) | residual (b) as the report says without a fix; finding 2 with fixes |

Not run in S1: `make_fixtures --check`, the fresh seed bases, a grid for "exit at a station,
walk out of the zone and come back" (only the break of journey in A2 covers an exit and
return so far).

## Findings

### 1. Blocker, privacy. A stay inside a station zone has no time limit when the last fast fix before it or the first fast fix after it lies outside the zone

The report says a stay inside the zone of a station on the way is published for at most
180 s ("Two older leaks", and SPEC.md F5 step 3 "(3)"). That holds only when F5 rule 2
fires, and rule 2 asks that every on fix from G's last to H's first, both included, is in
the station. G's last and H's first are fast fixes (speed field of 8 m/s or more). When one
of them lies outside the zone, rule 2 does not apply, and F5 step 3 then accepts any number
of fixes inside one station zone as "the train standing at a station" (15 s apart, same
station, no limit). The mechanism is older than this round (the limit was 600 s), but this
round's fix for N2 rests on it.

It needs nothing unusual. Enough is one of:
- the phone has no fix for the first 40 s after the next train starts (the train is past the
  zone before the first fix; `sweep`: 0 s published at 35 s, the whole stay at 40 s and more);
- the fixes have no speed while the train leaves or arrives (iOS -1, an Android fix without
  speed), from 50 m before the zone edge;
- by itself with random single fix loss: 1 of 300 traces at 15 % loss.

Measured (`a2_station_stay.py break leave home`):
- Train Hof HaCarmel to Binyamina, a stay on the platform with fixes, the next train to
  Netanya. Clean: two rides, 0 platform samples for 240 to 3,600 s. With no speed on the
  approach, or no fix or no speed while leaving: **one ride Hof HaCarmel to Netanya with the
  whole stay in it, 600 s (120 samples) and 3,600 s (720 samples)**.
- N2's case, a home 60 m from the track inside the Kiryat Haim zone, by car from the
  HaMifratz zone and on to Akko: plain, 240 s and more are cut. With no fix or no speed while
  the car leaves: **240, 1,800 and 3,600 s at the home are published** (48, 360, 720 gps
  samples at the home's place on the track).

The only limits left are the 3,600 sample cap and that the person goes on at train speed in
the same direction. Fix idea (not done here): bound the standing itself, such as a split when
the on fixes placed in one station span more than 180 s between two fast fixes, wherever
those two lie. It changes SPEC.md, the model and expected outputs, so it should land before
the ports.

### 2. Should-fix, privacy. At HaMifratz a walk between the two platforms is published for up to 525 s, not 180 s

Report, "Turn-arounds": with fixes on the platforms a missed change happens at HaMifratz
only, in 4 of 50 positions, with platform samples "for at most 180 s (F5 rule 2)".
`a4_junction_change.py walk`: the rider comes from Yokneam, walks in a straight line with a
fix every 5 s from where the train stopped to where the next is boarded, waits 60 s, and
goes on to Akko.
- Walking at 1.4 m/s: 1 of 25 positions is one ride Yokneam to Akko with **105 samples
  (525 s) of the walk and the wait** (from emek m 306 to coast m 25515, a walk of 452 s, all
  fixes within 100 m of a line).
- Running at 3.5 m/s: 2 of 25, 54 and 51 samples (270 and 255 s).
- Jumping between the platforms (`fixes`, as the report's positions): 0 of 75 here, at all
  three stations. HaHagana and Tel Aviv University: 0 of 100 with a walk.

So the leak at HaMifratz is rarer than the report's 4 of 50 for a real walk, but when it
happens it holds far more than 180 s: rule 2 did not fire (I did not trace which fix broke
it; it is the weakness of finding 1 together with the turn-off rule). Recheck after
finding 1 is fixed.

### 3. Note. Residual (a) is measured correctly; its wording is too mild

`a1_track_stop_leak.py`: my numbers agree with the report's.
- Length: a stop of up to 470 s is published whole (94 samples), 475 s and more is cut. Two
  or three stops in one stretch add up (460 s published, 480 s cut).
- Distance: 24 m at accuracy 4, 28 m at accuracy 8, 35 m at 15, 40 m at 20 to 50. Nothing at
  41 m or more.
- A fix every 15 s is enough (30 real fixes carry 88 samples); every 20 s is cut.
- After a real train ride to Binyamina and a car from the station: 300 s at 10 m, 455 s at
  27 m and 465 s at 10 m published; 480 s and 30 m (accuracy 8) cut.

What the wording misses:
- It is not only "a stop or a slow walk". Anything under 8 m/s (29 km/h) counts: a bike, a
  scooter, a car in a jam. At 7.9 m/s the slow part covers **3.7 km of track in 470 s**, all
  published. The owner should hear "any movement slower than 29 km/h for up to 8 minutes".
- The limit is per stretch between two stations. A car from Hof HaCarmel to Netanya with a
  450 s stop in each of the five stretches is **one ride with 2,250 s of stops** (450
  samples) and passes the server's C7 (longest slow stretch 455 s). The report says this
  ("not per ride"); the owner's summary should carry the number.

### 4. Note. Geometry checks pass

- G1: a fix placed on a second line beside a station would not see the station, since the
  track stop's zone test and F6 look at zones of the fix's own line. Every station zone that
  has another line within 100 m has a zone on that line too. The one hit, Rosh HaAyin North
  on petah-tikva m 70 to 160 against the clamped end of east, is inside the station's own
  petah-tikva zone and harmless.
- G2: the junction sign, computed from the raw JSON without the model, equals the model's
  for all 23 entries, in both orders, and also with a 5 m and a 500 m window. The smallest
  |cosine| at 50 m is 0.948 (rehovot 0 / south 755). The lines stay within 100 m of each
  other for 60 to 2,000 m (sharon and coast); the report says "some for 1.5 km".

### 5. Note. A track stop beside a junction is cut when a fix is placed on the other line

A car 20 m beside the coast line whose stop ends at m 76420, just past the east line's
junction (m 76368): its next fixes are placed on east, the "one line" condition fails, the
leg is cut. Less is published, so no privacy issue. For S2: how often an honest train
stopped near a junction is cut by this.

## Residual (b) without a fix, my numbers

`a4_junction_change.py dark`: no fix on the platform and for D metres on both sides.
- HaHagana (Lod side to Bat Yam): one ride for 60 s with D of 700 m and more, 120 s from
  1 km, 180 s from 1.5 km, 300 s from 2 km. 600 s and more: never (the report has 600 s at
  4 km; my trains stop at Holon Junction inside the dark part, which costs time).
- HaMifratz (Yokneam to Akko): 60 s from 300 m, 180 s from 700 m, 300 s from 1.5 km, 600 s
  at 4 km.
- Tel Aviv University (Herzliya to Petah Tikva): 60 s from 1 km, 300 s from 3 km.
- In every one of these the ride holds train samples and 25 to 208 interpolated samples
  along the track, none from the platform. The report's description is right for this part.

## Still to do (S2)

- Honest rides: long holds between stations, single track waits, a hold at the entry signal
  that ends as a crawl into the zone, stops in tunnels, weak GPS during a stop (sideways
  scatter against the 40 m limit, losses over 15 s), slow zones near 8 m/s, changes of
  train, turn-backs, all routes of `routes.json` both ways with noise over every junction.
- The cost of 180 s (report: about 2 %) with dwell times of my own, and which rides are
  lost when a side of the split is under 5 km.
- My own mutants in a throwaway clone.
- SPEC.md against the model against the port list against `schema/params.json`, line by
  line. Read so far without a mismatch: F5 step 3 track stop, the sum and its reset, F5
  rule 1 split tick, the junction sign and the turn-off conditions, same place, C7.
- The exit and return grid, and `make_fixtures --check`.
