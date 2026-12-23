# W0025 model review (rules A to H in the reference model)

Fresh reviewer, Fable 5.2 high. Branch `review-w0025-model`, code at 0e1b9ea. Scripts in
`docs/reviews/W0025-model-tests/`. No product code, plan or fixture was changed.

| Stopping point | State |
|---|---|
| S1: Q1 (honest rides) | **done**, this commit |
| S2: Q2 (faulty filters), Q3 (text against code), verdict | **not done**. Q3 has notes from the reading. Q2 has a script that runs and one small run that nobody has looked into. See "Left for S2" |

## Q1. Is there a ride that the filter publishes and the rules refuse?

**None found for rules A to H.** The current privacy model made 3,065 rides from recordings of my own. 3,062 passed the
whole finish (`checks.recheck`), each with the filter's own station pair. The other 3 were refused by C2 alone, see "C2
and two ticks in one second". 1,404 rides have an F7 run, at least 60 a run at both ends. They are written as the apps
write them: positions at 5 decimals, whole second offsets, the speed at 2 decimals half even (`WireRounding.kt`), so a
speed of 7.995 reaches the server as 8.0.

### What ran

Python of `tools/ingest_ref/.venv` (main checkout), `-B`, one process per script, two at a time.

| Family | Script | Rides | With a run | Refused by A to H |
|---|---|---|---|---|
| 1. The stored recordings of `/tmp/rm-seeds` (the first 750) as another phone would have made them: ticks late by up to 9 s and some by 16 to 65 s; pairs of ticks 1 to 2 s apart; accuracy 20 to 50 m with that much position error; speeds missing (all after a point, every second one, in rows, as -1); a speed field that reads low by a factor; three of these at once | `q1_phones.py` | 976 | 290 | 0 |
| 2. Fresh journeys of `gen.scenarios` (plain, signal, special, long_run), seeds 770000000 and up, with a tick loop of my own in place of the generator's even one. The phone is where the journey puts it at the time of the tick. Styles: late, bunched, coarse, and a speed field that lags 4 s behind | `q1_fresh.py` | 995 | 229 | 0 |
| 3. F7 runs built by hand at all three underground stations: the airport from Tel Aviv, Navon from the airport, Modiin Center with a tick gap over Paatei Modiin, and Navon to the airport with a run at each end. Varied: F from 4 m outside the zone to the 3 km and 20 km limits, mean speed 8.1 to 59 m/s, the last one or two chain fixes without a speed or mixed, the dark time from 0.35 to 1.3 of the profile (so the profile and the fit, also fits slower than 8 m/s), ticks even, late or bunched, and a hole of 45 s in the dark ticks | `q1_runs.py` | 989 | 885 | 0 |
| 4. Trains over every junction of the generator's routes (26 stretches, both ways), with a stand at a signal near the junction (90 to 465 s), stands of up to 175 s at the stations on the way, position error of 2 to 14 m in every direction, speeds missing in rows, ticks even, late or bunched | `q1_junctions.py` | 105 | 0 | 0 |

About ten recordings of the Navon family fall into two of its slices, so family 3 counts about three rides twice.

`cover.py` counts in the same process how often the rides reach the branches that changed in S3 (`RM_COVER=1`, on 570 of
the rides above): 283 runs through rule B, 139 with a chain sample without a speed and 12 where the group needs more
than three samples; `hold` above 0 on 165 candidate paths; 76 parts that pass rule C only as a track stop; 14 rides
with 150 to 180 s in one zone; 71 rides with a sample that keeps two lines; 106 rides with a step under 3 s.

**Not reached by any ride: rule B's last sentence**, where the gps samples end before a group is reached and the
innermost one must lie within 15 s of the ride's other end. It needs a ride whose far end is cut inside the group of G
with at most two of its fixes left, so F lies within two fixes of the other station's zone and the run is nearly the
whole ride. On this network no station is that close to a place F7 can start from (Paatei Modiin is, and F7 step 2
excludes it). The sentence holds by the argument below, but only tests on hand placed rows cover it.

### Why no output fails, rule by rule

I went through each rule against `privacy_ref` before running anything, not against the plan's own reasons.

- **Every moving fix of the filter in the ride is a visible moving sample.** A filter group is on fixes next to each
  other, 15,000 ms apart at most, each with a speed of 8 or more, so it lies inside one server row. Whole, it has three
  samples and `sum(L) >= |dP| - 1.5`. Cut by F6, what is left starts at the ride's first gps sample (the fixes of a
  group are next to each other, and the ride starts at the tick after `a`). A leg never cuts a group, but for the turning
  fix that two groups share, which ends a leg. So the server's parts are parts of the filter's ranges between two
  groups, and what holds for such a range holds for each part of it.
- **`L` is never below the filter's own step by more than 1.5 m.** The uploaded point lies on the filter's line, so
  that line is kept, and the step takes the longest pair. `|dP|` is never above the filter's step length. On one line in
  one direction the errors of the ends cancel, and 2e is four times what one stretch can lose.
- **B.** The chain fixes are the filter's (F7 step 1), each within 15 s and with a field of 8 or a P change of 8 m/s,
  so rows without a speed pass. The walk reaches the first fix of G's group, or the ride's cut end as above.
- **A.** On this network the path that leaves F in its heading is the shortest path: every place F7 can start from
  lies on a stretch without a junction between it and the station (read from the junction list and the 3 km and 20 km
  limits). A5: a profile cruises at v >= 8 and is below 8 m/s only in its last 64 m, inside the zone. The stand of a
  short run is below `hold` for v up to 60. A fit below 8 m/s cruises at `dist / v` or more, so it loses about 1 s
  against 8 m/s before it reaches the zone, where `hold` is 26 s.
- **C.** A step of more than 15 s between two fixes of a leg is a train step by P (a stand and a track stop both ask
  for 15 s). Rows: each step has `|dP| >= 8 s`, and the floors lose under 1 s for the whole row. Track stops: the
  server's stop is the filter's or a part of it, and k parts with true times of 480 s together have at most
  `480 + k - 1` whole seconds, which is what the code allows.
- **D.** F5 rule 2 measures the same samples between the same two groups. Two groups with different directions are
  split by rule 1, which leaves the fixes between them in no leg.
- **F.** The share by floored offsets is off by less than `1 / D`. No sample lies between two samples one second apart,
  so `D - 1` is never 0 where it divides.
- **G.** Slow steps by position outside zones come from a track stop (480 s), the stand of a short run (under 28 s)
  and single steps next to them. The rest is ticket 0032's family (settled).

### C2 and two ticks in one second (outside A to H; weight medium; a ticket, no rule change)

Two kept ticks less than a second apart can get the same `t_offset_s`. Then C2 ("offsets rise") refuses the whole ride.
This is the old C2, not a rule of this work, and the re-check never sees such a ride.

- Measured: with 3 percent of the ticks 150 to 950 ms after the one before, 76 of 94 rides were refused, all by C2
  alone (`q1_fresh.py plain under1 783000000 200`). One such pair in a ride is enough. The 3 refused rides of family 1
  are the same thing: my change of the tick times left pairs under a second apart.
- Can a phone do it? Android's `RecordingSession.loop` takes a tick, then picks the next slot as
  `max(slot + 1, ceil(elapsed / tick))`. After a stall that ends just before a slot boundary the next tick follows at
  once. It needs a tick that is almost 5 s late, so it is rare, and the comment in that loop says stalls happen. I did
  not read the iOS loop and ran no app code.
- Ticket 0040 asks whether the server should refuse close samples. This is the other side: it already refuses the
  closest ones, and the ride is lost.
- Smallest fix, on the phone: the recorder takes no tick less than 1,000 ms after the last one. SPEC.md and the server
  stay as they are.

### Known and kept (not a finding)

The plan's exception for A5: a mean speed field above 60 m/s over the last 12 moving fixes with F under 3.6 km from
the station. `hold` grows with v, so such a ride is refused. I built none.

## Q3. Text against code: notes from the reading (not finished)

Read with the plan's section 1 beside the four files. **No place found where the code does what the text forbids.**
Below are the places where the text leaves a choice that the code makes, so S6 can go either way. Each needs a sentence
in the plan. Not yet checked: the "Slacks" paragraph line by line against `kept_lines` and `stations_within`, and the
`Row` class against a slow version of my own.

| # | Rule | Text | Code | Risk for S6 |
|---|---|---|---|---|
| 1 | B | "three (`f4_min_fixes`) samples in a row" with 60 m | at least three: all fast samples in a row from F, or from the last sample without a speed, with `L` added up over all of them | high. A window of exactly three refuses an honest train at 9 m/s with ticks 2 s apart (three samples span 36 m) once the walk meets a slow sample farther in |
| 2 | B | "On the way each sample" meets 1 to 3 | the sample that completes the group is tested for the group first and needs no neighbour inward | medium |
| 3 | C, track stop | "added to the earlier track stops" | only parts that failed "train steps" count as stops. A part that passes as train steps adds nothing, as in SPEC.md F5 | high. Counting every part on open track refuses honest rides |
| 4 | Parts | "those before the first and after the last moving sample" | the part includes that moving sample, and a part needs two gps samples | low |
| 5 | G | section 1: a rule that allows something grows the zone by e | C7 uses the zones as they are, no e either way | low, but say it |
| 6 | A | "a candidate end station U must meet all of these" | 2 to 5 are tested for each pair of a kept position of F and a track point of U. The station passes when one pair passes all four | medium |
| 7 | A4 | says nothing about kept lines | fails only when the least distance of the outer sample is above the greatest of the inner one by more than 2e | low |
| 8 | H | silent on which pair wins | least summed distance to the two zones, then bundle order of from, then of to (docstring of `checks.py`) | medium: another order gives another station on a tie |
| 9 | C, track stop | "since the last gps sample in a zone" | among the gps samples up to b, the part's own included, zone grown by e on any kept line. A stop counts when its last sample comes after that one | low |

Also seen: `stations_within` takes `min()` over `zone_distance`, which is `None` when no path exists, and raises on a
bundle with a line that cannot be reached. The real bundles are connected. Model only.

## Q2. Faulty filters: script ready, results not judged

`q2_faulty.py` holds 34 changes of the privacy model, one at a time: a threshold with the wrong unit or missing, a rule
left out, and three older behaviours. It makes fresh journeys with the generator's ground truth, takes the rides that
differ from the right filter's, sends them through the finish, and for those that pass measures the longest time of
samples away from the train and the stations the journey never touched.

One run on 36 recordings (12 per scenario) shows that the script works. It is **not a result**. What it printed, for
the next reviewer to check and not to quote:
- "F6 keeps the ticks in the end stations" and "F6 cuts at the first tick": all 37 different rides refused by H.
- "every step is a train step" and "track stop without a time limit": one ride each refused by C and G; one more
  differs, passes, and is not harmful by the labels.
- "F4 missing speed moves": 5 differ, all pass, one with 420 s off the train by the labels (seed 782000010). Not looked
  at.
- "F7 profile as before ticket 0036": 3 differ and pass. Expected under 3.6 km, where the old stand is inside `hold`.
  The generator's long runs were not in this small set.
- "F8 by tick number": 14 of 15 pass. The interpolated samples are a little off, inside rule F's slack.
- "F2 no tunnel rule": 2 differ, both pass. The plan has no rule against a gps sample deep inside a tunnel, which no
  filter output has. Not looked at further.
- The `wrong` station column also fires on rides of the right filter's kind (a car beside the track after the train),
  so it must be compared with the right filter's own rides before it means anything.

## Left for S2

1. Q2: run `q2_faulty.py` in slices of about six mutants with 60 recordings per scenario, fix the `wrong` column as
   said, add recordings made for the switches that gave nothing (`near_underground`, `missing_speed`, long runs), and
   look at each ride that passes with more than 180 s off the train.
2. Q3: finish the two unchecked places, then turn the table into the sentences the plan needs.
3. Verdict. Nothing in Q1 speaks against going on to SQL. Rows 1 and 3 of the Q3 table should be in the plan before
   S6 is written from it.
