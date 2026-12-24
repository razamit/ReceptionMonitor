# Plan: the server re-check follows the current privacy filter

Tickets 0025 and 0032, server check C7. Written 2026-12-23, revised the same day after the plan check
(`docs/reviews/W0025-plan-check.md`). Plan only, no code yet. A risky unit (privacy): the finished work gets a full
review by a fresh helper.

**Goal.** A modified client must not get a walk, a taxi or a stay near a station published as a train ride. No ride
that the filter in `schema/privacy/SPEC.md` can produce from an honest recording may be refused beyond what the spec
already accepts.

**Limit of any server check.** The server sees positions, speeds and times that the client wrote. A client that
invents all of them consistently cannot be caught. What the checks stop is real movement sent with the filter off,
changed or old. Rules B, C and D trust the uploaded speed; A, E, F, G and H do not, and G (C7) bounds what a forged
speed can gain outside the station zones. Inside a zone nothing bounds it (settled): a client that writes a speed of 9
can publish a stay there for as long as a ride may last, 3,600 samples and 18,000 s. C4's 1,200 s does not stop it,
because a little position noise restarts C4's stop.

One more limit is stated here and not closed: a vehicle beside the track that never reaches 15 m/s. The filter drops
a leg whose fastest moving fix is under 15 m/s (F5). The server cannot ask the same of a ride, because F6 can cut the
fast fixes of an honest leg out of it. So a client without that limit gets a vehicle at 8 to 15 m/s published: a car
at 14 m/s for 550 s from Akko to Nahariya passed rules A to H and C4 (`docs/reviews/W0025-model-review.md`, Q2,
family V3). Ticket 0043 holds the question of a soft check.

*(S7)* Two more limits were accepted by the owner on 2026-12-24 (decisions 35 and 36). They are still open to the full review.
Numbers and rides: `docs/reports/W0025.md`, sections S7b, S7c and S7c-2.

**1. A ride that the right filter also makes, from another recording.** The upload does not show the distance to the track,
the time inside a second, or the fixes that F6 cut off. When a recording exists from which the unchanged filter publishes
the same ride, no check of the upload can refuse it without refusing an honest rider. So an app with a broken filter can get
a vehicle at 8 m/s or more beside the track published, with the stops that SPEC.md F5 ("What is still published") allows: 41 of
1,000 rides of broken filters, up to 3,150 s long. The judge of `broken` takes such a ride only when it has built that
recording from the upload alone (`ingest_gen/twin.py`).
Beside it, a ride may pass **within the position slack**: the model takes it, and refuses it with `position_tol_m` 0. That was
1 ride of 1,000, a step of 37 m where the filter wants 40. The slack counts for each stretch in one direction. With a
sample every second and places that go to and fro by 2 m or more, it adds up: a stand of 590 s on open track passes, and
in a station zone without speeds one of 1,200 s (model only). That is ticket 0040. Both apps tick every 5 s.

**2. A slow end.** At each end of the ride, by itself, interpolated samples of at most 15 s, with no gps sample among
them, may be slower than a train. 15 s is `f4_max_fix_gap_s`: the gap rule of C asks only steps with `D > 15`. Two rides of
older filters show it, e-trackwalk-575 and e-trackwalk-598: three samples on the track, 15 s and 49 m after the last train
fix. It is accepted as it really is, and rule C stays: the samples start at a train fix that is published anyway, lead
along the track, and show no gps fix off the train and no stay. The close-by case below ends just inside a station zone.
Only an app with an outdated filter makes them. `prefix` prints these rides by name and passes. How far the limit reaches:
- *Both ends.* Each end counts alone. One recording with a dark walk before and after the train gives one ride of filter
  2205a57^ with 15 s at each end, 30 s in all, and the database takes it.
- *A place close by.* The samples lead towards the next real fix. When that fix comes 16 s after the last train fix, just
  inside the zone, the last published sample is 1 s and 4 m from it. The upload does not show that it is near.
- *What the times give away.* The pace of the samples is the distance to the next fix divided by the time to it. The
  distance is at least the way to the zone, so the pace shows a least time without a fix (575: 19 s), not a place.

*(Ticket 0050)* The fix for stands at the edge of a station zone leaves more limits. All of them, with numbers and arguments, are in
`docs/plans/2026-12-24-server-recheck-zone-edge.md`, sections 2, 4 and 5. The main ones:
- **A stand of up to 180 s within 3 m outside a zone's edge** counts as a stand in the station, also right after a track stop.
- **A track stop up to 3 m inside a zone.** Between fast samples it may last 480 s and not 180. An honest signal stop 1 m outside looks the same.
- **A sample every 1 or 2 s at a zone's edge.** Every second, a stand there has no hard limit; every 2 s only when its places move by 2 m or more.
  Ticket 0040. Both apps tick every 5 s.
- **Kiryat Motzkin and Kiryat Haim**, 207 m apart: a ride may end or begin with a stand of up to 180 s in the nearer one. The
  unchanged filter publishes the same.
- **A last (first) gps sample at rest without a speed**, at most 15 s after a fast one, counts as F7 chain, and the 15 s of limit 2 may
  follow it. Both apps send a speed with nearly every fix.

## 0. First: the F7 profile fix (ticket 0036)
Until that fix a run stood at F for minutes and then went at up to 130 m/s. Branch `fix4-w04-f7-profile` changes SPEC.md
F7 step 6 to "cruise at v, then brake". It is merged into this branch before S1 starts. Two things here depend on it:
- Rule A5 (a run keeps train speed) is true only with the new profile.
- C7 needs no exception for runs, so rule G is SPEC.md section 5 as written, and both apps keep invariant 7. A fitted
  run under 480 m can be slower than 8 m/s, but only for its own length, under 70 s. Checked: 53 such rides (v' down to
  6.98 m/s), 52 of them with a track stop of 460 s before the run. None refused, longest C7 stretch 465 s.

The numbers marked **[S3]** were measured in S3 with the model itself, on the merged leg rule (7510af9, 826 stored cases).

## 1. The checks
**Notation.** Samples in upload order. `D` is the difference of two `t_offset_s`. `L` is the track distance of two
samples on the ride's own geometry.
Two gps samples are **next to each other** when no other gps sample lies between them in the upload. The interpolated
samples between them do not count: the filter gives every tick between two fixes a position, so the two stand for
fixes next to each other in the leg. "Gps samples in a row", "the next gps sample" and "a gps step" are all meant
this way. A gps step goes from one gps sample to the next: `D` is the difference of their two offsets and `L` the
track distance of their two positions, and the samples between them take no part in it. The visible moving groups,
the parts and rules B, C, D and E look at gps samples only. A sample of another source enters only where a rule names
it: the run in A, the ride's outer sample in B and in the gap rule of C, and rules F, G and H.

**Slacks, used everywhere.**
- *Time.* Offsets are floored. If the true time is `x`, then `D < x + 1` and `D > x - 1`. For whole limits this is
  sharper than the "plus 1 s" of the ticket: a true time of at most 15 s always gives `D <= 15`, and `D > 180` proves
  a true time above 180 s. So "at most" limits need no slack. Only a speed uses `D - 1`.
- *Position.* The server projects a point with 5 decimals onto the full resolution track, the phone worked on the
  bundle simplified at 3 m. With every bundle line placed on the full track (124,319 points per version, all three
  versions) the chainage differs by at most 0.97 m. New value `position_tol_m` [3] in `server_checks`, called `e`.
- *Line.* A sample keeps every line within `line_tol_m` [4] of its nearest distance. The same scan: the phone's own
  line is at most 3.78 m from the point, so 4 m can never drop it. It is up to 1.95 m farther than the nearest line, so
  the 1.5 m of the first version did lose it (`ayalon` km 6.188, beside `a1`). At 4 m, 150 of the 124,319 points
  keep more than one line.
- **A rule refuses only when it fails for every kept line.** So `L` in a speed test is the longest over the kept lines
  of both samples; a sample counts as in a zone, where that allows something, when one kept line is in it; and as in a
  zone, where that refuses, when all are.
- *A step keeps its line (rule J, ticket 0050).* `L` of a step between two gps samples next to each other is the longest over their pairs of
  kept positions, but a pair on two different lines counts only when the later sample does not keep the line of the earlier one. So does F8a: an
  on fix stays on the line of the one before it while that line is less than 15 m farther than the nearest, and here it is at most
  10.8 m farther. A step with a sample of another source takes the longest of all pairs.
- *What two kept lines cost.* Of the positions a phone can upload (on its bundle line, 5 decimals), 98 outside
  every zone keep two lines, up to 42.0 m apart by track, six of them 34 m or more: after the switches at `coast` km 76.368 and
  `a1` km 6.814. Rule J keeps a stand there from looking fast. The one place with more, up to 845 m (40 m of `ayalon` and `a1` beside each
  other), lies inside a station zone, where rule D counts the time without using `L`. *(The first version said that no place outside the zones has more
  than 32 m. Its scan took points on the full track.)*
- *Zones.* A rule that allows something because a sample is in a zone grows the zone by `e`; a rule that refuses
  because of it shrinks the zone by `e`. Rule G is the one exception: it takes the zones as they are.
- *Same place.* All rules see the merged stations of `f6_same_place`. Today a ride from `hamifratz-central` to
  `hamifratz-central-emek` passes C3; the filter never makes one.

**"Slow for certain"**, one step: `L + 2e < 8 * (D - 1)`, with 8 from `f4_min_speed_mps`.
**A row of steps is slow for certain** when any part of it, steps next to each other, has
`sum(L) + 2e * k < 8 * (sum(D) - 1)`, where k is the number of stretches in that part. A stretch is steps on one line in
one direction. One pass finds the worst part (the best sum so far, as for a maximum subarray).
- *(S2)* A step of length 0 has no direction and belongs to the stretch beside it, whichever way that goes. So the best
  sum is kept for each direction the last stretch can have. If a zero step counted as "forward", a ride against the
  chainage would get a new stretch, and 2e, at each of them. A step over a junction is a stretch of its own.
- *(S2)* The line of a step is that of its longest pair of kept positions, on a tie the pair nearest to the samples.
- *Why no train step of the filter is ever slow for certain.* Each has `|dP| >= 8 * seconds`, and `|dP| <= L`. Along
  one line in one direction the position errors cancel between neighbours, so only the two ends of a stretch count.
- 2e for each step, as in the first version, let 6.9 m/s through for ever. Now 7 m/s fails after 14 s. Testing every
  part and not only the whole row matters too: a fast stretch after the slow one would pay for it.

**Visible moving group**: gps samples in a row, each with `speed_mps >= 8`, each at most 15 s after the one before, at
least 3 of them, with a summed `L` of at least 60 m less `2e` for each stretch. A row that holds the first or last gps
sample of the ride counts with any length, because F6 may have cut the rest.
A row ends at a gps sample with a speed under 8 or without one, which is in no row, and at a step of more than 15 s
to the next gps sample, which starts a new row. An interpolated sample between two gps samples never ends a row, so a
phone that gets a fix at every second tick has groups like any other. The `L` that is summed is that of the row's gps
steps. "Any length" means both limits: a row that holds the first or last gps sample of the ride needs neither three
samples nor the 60 m.
Every moving fix of the filter (F4) that is in the ride is in such a group. The reverse is not true, which only makes
the server milder.

**Parts.** Rules C and D look at the same parts of the ride: the gps samples from one visible moving sample to the
next, where the two are not in one group; those before the first and after the last moving sample; and the whole ride
when it has none. A part holds both of its end samples: the part before the first moving sample ends with that sample,
and the part after the last one starts with it. A part needs two gps samples or more; a single one is no part. Each
part lies inside one pair of moving fixes of the filter, or is F7 chain.

**No gps sample** (SPEC.md F9 allows it: last fix in the start zone, next one in the end zone). Rules B, D, E and the
parts of rule C have nothing to look at and pass. Rule F and the gap rule of C take the ride's first and last sample as x
and y. *(S2: the text let all of C pass, so an even ride of interpolated samples at 5 m/s met only C7. An honest one is
part of one train step of the filter, two fixes in two zones, and that has 8 m/s or more.)* "NULL refuses" (section 3) must
not refuse such a ride.

All failures of rules A to F are `C3`, as the ticket says. Rule G is `C7`. A refusal is final (422).

### A. F7 run
**A0.** Extrapolated samples lie only in one row at the start and one row at the end of the ride, and the sample next to
such a row is a gps sample, called F. Today's functions check this, and both are replaced.

For a run at the end (a start is the mirror image), a candidate end station U must meet all of these. The end station
is chosen among the stations that pass, not nearest first.

Condition 1 is asked of U once. Conditions 2 to 5 are asked of a pair: one kept position of F and one track point of
U, of which a station has one for each line it is on. The path of 2 and 3 and the `d` of `hold` go from that position
of F to that track point by the shortest path, not to the edge of the zone. The distances of 4 and 5 are track
distances to the same track point. U passes when one pair passes all of 2 to 5. Two pairs that each pass a part of
them do not add up.

1. U is underground, and the last sample is within 300 m + `2e` of its zone (C3).
2. The shortest path from F to U is at most `f7_max_track_m` [20000] + `2e`, with at most `f7_max_open_m` [3000] +
   `2e` outside tunnels.
3. The path from F to U meets no zone of another station (zones shrunk by `e`). This replaces `app.in_other_zone`,
   which looks at samples only.
4. The distance to U never grows from F outward by more than `2e` from one sample to the next.
   Where a sample keeps more than one line, every kept line of every sample of the run counts, F included: 4 fails only
   when the least distance of the outer sample is more than `2e` above the greatest distance of the inner one, and the
   metres of a step in 5 are the greatest distance of the inner sample less the least of the outer one.
5. The steps of the run, from F outward, are not slow for certain as a row, with `hold` more seconds: the limit is
   `8 * (sum(D) - 1 - hold)`. With d the path length of rule 2 less `2e`,
   `hold = (sqrt(d / 60) - sqrt(60))^2` for d < 3,600, else 0. *(S3)* The metres of a step are how much nearer U it comes,
   the greatest over the kept lines, below 0 when it goes back, and the whole run is one stretch.
- *(S3) Why progress and not length.* By length, each turn is a new stretch with 2e of slack. A run that went 5 m to and
  fro every second for 550 s passed A to G. The profile only goes forward, so for an output both are the same. Rule 4 now
  refuses alone only where `hold` is above 0; on a longer run rule 5 refuses the same step.
- *Why no output fails 1 to 4.* A run is kept only when F7 set U or an extension tick lies in U, and both need the 300
  m rule. Conditions 2 and 3 are F7 step 2. Positions along the profile never go back. F7 takes the shortest path that
  leaves F in its heading; the server takes the shortest path. They are the same path on the real network: 313
  qualifying positions of F (every 100 m, both headings), no difference. S4 turns this scan into a check per geometry
  version.
- *Why no output fails 5.* **[S3]** F7 step 6 cruises at v >= 8 and brakes at 0.5 m/s2, so it is slower than 8 m/s only
  in the last 64 m, and the ride ends at least 366 m before U's track point, at the zone. Two kinds of run are slower,
  and `hold` covers both. When `d < v^2` there is no cruise and the train stands at F for `(sqrt(d / v) - sqrt(v))^2`
  seconds; `hold` is that value at v = 60. And a fit (step 5) of such a run can cruise below 8 m/s when d < 480. 95,642
  random profiles (both modes, v from 8 to 60) never lagged more than `hold`; the 53 slow fits of section 2 all pass.
- *Exception for 5*: a speed field above 60 m/s on average over 12 fixes, on a run under 3.6 km. That is a broken sensor.
- *Rule 3 has no ride of its own today.* On all three versions every F whose path meets another zone also fails rule 2
  or rule E. It stays for a later geometry and is tested on its function.

### B. F7 chain
*(S3: rewritten.)* From F inward, one gps sample after the other, until a group is reached. **The group is reached**
at the first sample with `speed_mps >= 8` where the samples with such a speed in a row up to it, counted from F or
from the first such sample farther in than the last sample without a speed, are at least three (`f4_min_fixes`) and
the `L` of all their steps, summed, is at least 60 m (`f4_min_advance_m`) less `2e` for each stretch. All of them
are summed, however many: this is not a window of the last three. Rule B makes this test itself and does not take
the visible moving groups of rule C, because there F's row counts with any length. The sample that completes the
group is tested for nothing else: it needs no gps sample farther in, and 2 and 3 are not asked of it. Each sample
before it, F included,
1. has a speed of 8 or more, or no speed; a slower one fails;
2. is at most `f4_max_fix_gap_s` [15] s from the next gps sample inward;
3. and no row of the steps whose outer sample has no speed is slow for certain. A sample with a speed ends the row.

When the gps samples end before a group is reached, the innermost one must be at most 15 s from the ride's sample at the
other end.
- *Why no output fails.* These are the chain fixes of F7 step 1 down to G, and G lies in a moving group of at least 3
  fixes with gaps of at most 15 s. When G or a part of its group is not in the ride, F6 cut the next fix, so it lies at or
  before the last tick in the start station, and the first kept tick comes after it.
- *Why all of them and not three.* A train at 9 m/s with a fix every 2 s covers 36 m in three samples, less than the
  54 m that 60 m less `2e` asks on one stretch. A window of three never reaches a group, and the ride fails at the
  first slow sample farther in. Summed over all, the group is reached at the fourth or fifth sample.
- *What it stops*: a taxi beside the line without a fix, then a few fixes before Tunnel 3 and a run to Navon.
- *What was wrong before S3.* The rule asked for 3 samples in F's row, of any kind, and of a missing speed only that F's
  own step is not slow for certain. Four rides passed the whole finish: 130 s on the platform of the airport without
  speeds and then on to Navon, the same with a sample every second (one step of 1 s is never slow for certain), a stop of
  300 s in front of Tunnel 3 followed by a single fast fix, and three fixes without speeds after 1,000 s without one. The
  filter makes no run in any of them.

### C. Train steps and track stops
Since the third round a leg may hold a **track stop** (up to 480 s slow on open track). Inside a moving group the filter
goes by the speed field, so a step there can be slow by position in an honest ride. A part passes when one of these
holds:
1. **Train steps.** Every step is one of:
   - both samples in one station (zone grown by `e`) and `D <= 15`;
   - *F7 chain*: every gps step from here to the end of the ride has `D <= 15` and an outer sample with a speed of 8
     or more, or no speed; no row of these steps without a speed is slow for certain; the inner sample of this step has a speed of 8
     or more, or none *(rule S, ticket 0050)*; and the outer sample of this step has a speed. The mirror image counts at the start;
   - any other step. Each row of these is not slow for certain. A step of the first two kinds ends the row and does
     not count in it.
2. **Track stop.** The part lies between two moving samples a and b; every step has `D <= 15`; one line is kept by all
   samples; the stretch between their smallest and largest chainage on it meets no station zone (shrunk by `e`); and
   the time from a to b, added to the earlier track stops since the last gps sample in a zone (grown by `e`), is at
   most `f5_track_stop_max_s` [480] plus 1 s for every earlier stop in the sum.

**Which parts are stops, and the sum.** *(Ticket 0050.)* The parts are taken in upload order. A part whose steps are train steps (1) and
whose held time (D) is at most 180 s in every station is no stop and adds nothing to the sum, also on open track. Only a part
that fails one of the two is tested by 2. When it does not pass there, the ride fails: C when the steps are not train steps, else D.
When it does, the part is a **stop** of `D(a, b)` seconds, the difference of the offsets
of its first and last sample. Let z be the last gps sample before a and in no earlier stop that is
in a station zone grown by `e` on at least one kept line. The earlier stops in the sum are the stops whose last
sample comes after z, and all earlier stops when the ride has no such z. With n of them, the part passes when its own
seconds plus theirs are at most `f5_track_stop_max_s` [480] + n.
- *Why the stops' own samples do not count for z.* A track stop touches no zone, so in the filter none of its fixes starts the sum
  again. When they did here, two stops of 470 s passed, the first one 1 m outside a zone.
- *Why only a part that fails 1 counts.* A part can be minutes of fast travel, for example gps samples without a
  speed between two groups. If every part on open track counted, two such parts would add up to more than 480 s and
  an honest ride would fail.
- *Why n.* Offsets are floored, so k stops with true times of 480 s together can show up to 480 + k - 1 whole seconds.

And for every step, moving or not: `D > 15` and slow for certain fails (the gap rule). At the ride's ends the outer
interpolated sample counts as a neighbour here, as in rule F.
- *Why no output fails.* F5 step 3 keeps two moving fixes in one leg only for train steps or a track stop. The
  server's part is a part of the filter's, and each condition holds for a part when it holds for the whole. A track
  stop lies outside every zone, so F6 keeps all of it or none. A chain step without a speed is tested by position in the
  filter too (F7 step 1), so it belongs in the row; leaving it out would let a whole ride without speeds pass as chain.
- *The chain also counts in a ride without a run.* F7 can apply and F6 still end the ride at an earlier station, with
  chain fixes left in it. Do not tighten this.
- *Not visible*: off fixes, the distance to the track before snapping, rule F5.1 (reversal), and the 2,000 m and 15 m/s
  limits of a leg. The direction of the groups is visible on a single line, but a check gains little, since the filter
  publishes both halves of such a trip as rides of their own.

### D. Stay in a station zone (F5 rule 2)
*(Rewritten with ticket 0050: the first version took only the samples in the shrunk zone, and nobody counted a stand in the 3 m inside an
edge.)* A gps step inside a part is a **stand step of S** when `D <= 15`, both samples lie in the zone of S grown by `e` (each on at
least one kept line), S is the only station for which that holds, and the step is not chain with a speed (C.1). The **held
time** of a station S in a part is the greatest less the least of these offsets:
- of every gps sample in the zone of S shrunk by `e` on every kept line. None when the part is F7 chain from end to end: every
  step is chain towards the same end, with or without a speed;
- of both samples of every stand step of S that is slow for certain by itself.

In each part the held time of every station is at most `f5_station_stop_split_s` [180] s, or the part is a track stop (C.2, with the sum).
- *(S2) Why the chain tests its steps without a speed as a row, and not one by one.* A step of 1 s is never slow for certain
  by itself. A ride with a sample every second and no speeds was chain from end to end, so rule D left it out, and a stay
  of 2,400 s in the zone of Caesarea passed every rule A to G. The filter asks 8 m/s of each such step (F7 step 1), so the
  row test of "slow for certain" refuses no output.
- *Why no output fails.* The filter saw a step that is slow for certain slow. It kept it in the leg as part of a track stop, and then C.2 passes, or as a
  stand with both fixes in one zone, and D1 leaves only S for it. So every offset belongs to a fix in S, and above 180 s the filter
  splits the leg there. The whole argument is in the plan of ticket 0050, section 1. Longest stay seen in an honest ride: 175 s. **[S3]**
- *Still possible, as SPEC.md F5 says*: several stands under 180 s with fast fixes between them.

### E. Station before the target
When a run ends (starts) at U, no gps sample of the ride lies in a zone (shrunk by `e`) of a station near U. The relation
`app.station_near` is derived from the geometry at import; today it holds one row, Paatei Modiin near Modiin Center.
- *Why no output fails.* F7 step 2 asks it of all on fixes of the leg and the chain.
- It looks at samples, so it misses a ride that starts at the near station itself. Today such a ride is under 5 km and C4
  holds it back.

### F. Interpolated samples (F8)
An honest one lies on the path between its two gps neighbours x and y, at the share of the time. With `u` the offset
difference from x to the sample s:
- `|L(x, s) - L(x, y) * u / D| <= L(x, y) / (D - 1) + 2e`, and the same measured from y. It fails when it fails for every
  pair of kept lines of x and y, the same pair for all samples between them. A sample s passes with one of its own
  kept lines, the same one for both measures.
- Before the first gps sample (after the last one) the ride's outer sample takes the place of the missing neighbour.
- *Why no output fails.* The floors move the share by less than `1 / (D - 1)`. A cut end leaves a part of a straight,
  even movement, which is even as well. In no honest ride did the error pass `L / (D - 1)`.

### G. C7, the longest slow stretch
SPEC.md section 5 as it stands: by position only, steps between samples of any source with `L < 8 * D`, both outside
every zone; a run of them longer than `c7_max_slow_stretch_s` [600] s fails. SPEC.md gets one sentence (S8): where a
sample keeps more than one line, the step is slow, and the sample outside the zones, only when that holds for all.

Rule G uses no `e`. The zones are taken as they are, neither grown nor shrunk, and the step test is `L < 8 * D`
without slack. The stretch is counted in offsets, from the first sample of its first slow step to the last sample of
its last one.

- *Named exception*: ticket 0032, a crawl of more than 600 s whose speed field reads 8 or more. Rules C and D let it
  pass, so C7 is the only check that refuses it. All five options of that ticket fit this plan: 1 to 4 change nothing
  here, option 5 is a config value or a small change in one function. The choice stays with the owner.

### H. C3 as it stands
- The 300 m limit gets `2e`, since exactly 300 m is allowed on the phone. *(S3)* So does the C3 of chunk 0, and both take
  the nearest of the kept lines.
- *(Ticket 0050)* A station U is ruled out by a sample of any source `e` inside its zone on every kept line (before: 10 m). It is ruled out too
  when some part has a stand step of U that is slow for certain by itself (D), and that part does not meet C.2 with its own seconds alone (at most
  480, no sum). F6 publishes no sample in a zone of the ride's own end stations, so in an output such a step belongs to a track stop.
- `app.in_station_zone` (no sample inside the end stations) stays, on merged stations. `from_station` and
  `to_station` then hold the merged id, as on the phone; S5 checks that `app.ride_route` (W24) still finds the route.
- The F7 span check (1,200 + 1 s) stays.
- *The pair.* Each station that passes at the start is paired with each that passes at the end, the two being
  different after merging. The pair with the least sum of the two distances from the ride's outer samples to the
  zones wins. On equal sums the pair whose `from` comes first in the bundle's order of stations wins, then the one
  whose `to` does. *(S5)* The SQL orders by station id, byte by byte: the bundle holds its stations in that order in
  all three versions.
- *No path (S5).* A kept position without a path to a station is not near it, a pair without a path fails A2 to A5, and
  a chain step without one fails B. So a ride on a line that cannot be reached is refused. Nothing raises.

## 2. What the prototype showed
The honest rides below are from the model of S2 and S3. The rest of this section is from a throwaway Python version of rules
A to G (`/tmp/rm-recheck-plan/p4.py`, not committed; the C3 pair of rule H is not in it), with all rules on.

**Honest rides: none refused, and the server finds the filter's own station pair for each.** **[S3]**

| Set | Rides |
|---|---|
| stored expected rides on real geometry | 502, 76 with a run |
| stored expected rides on the small synthetic geometries | 167, 26 with a run |
| 5,710 fresh recordings, eight seed bases | 3,848, 1,179 with a run |
| the generator's `special` (near an underground station) and `signal` kinds, 300 seeds each | 346, 26 with a run |
| F7 sweep to and from Ben Gurion Airport and Navon: F, speeds of 8.1 to 60 m/s, stretch lengths, late ticks | 1,436, 1,092 with a run |
| the same with one speed all the way | 272, all with a run |
| fitted runs with v' below 8 m/s (down to 6.98), most with a track stop of 460 s before the run | 53 |
| two neighbouring stations with fixes only in their zones, so no gps sample at all | 69 |

The longest C7 stretch was 465 s, and the server's chainage was at most 0.73 m from the filter's. None of these rides is of
ticket 0032's kind; a test makes one, and G alone refuses it.

No stored or fresh ride has a run whose F's row is shorter than 3, so that case needs a test of its own.

**Tampered rides.** Every ride of the table in section 5 was refused, and by the rule the table names, except the one
for H, which was not run then. S3 has both rides for H, and its own list of tampered rides. The checker's rides of findings 1, 2, 3, 6 and 8 are among them. Honest neighbours of the
limits pass: a track stop of 465 s, and 590 s at 1 m/s with a speed field of 9.

**Filters with one rule switched off** (finding 9; 350 fresh recordings):

| Switched off | Rides that differ from the right filter's | Refused |
|---|---|---|
| F5 rule 2 (180 s in a zone) | 18 | 18, all by D |
| F5 step 3 (train steps) | 7 | 4, by C |
| F7 step 1 (the chain) | 2 | 1, by B |
| missing speed counts as moving | 8 | 0 |

By the generator's labels, 11 of the 12 that passed hold only samples on the train. The other has 124 s of a vehicle
beside the track at 18 m/s and a short walk in Ramla's zone, which SPEC.md F5 accepts and the right filter publishes
too. All three rides with more than 180 s of gps samples off the train were refused. The last two switches gave no bad
ride at all, so S7 must feed them recordings made for them (`near_underground`, `missing_speed`).

**Older filters** on the stored recordings, rides that differ from today's expected ones:

| Filter | Differ | Refused |
|---|---|---|
| before the first fix round (2205a57^) | 262 | 188 |
| before the second round (f7648b7^1) | 200 | 148 |
| before the third round (f7648b7) | 66 | 36, all by rule D |

The rest were looked at by case name only: mostly honest rides that the older filter cut differently. S7 must sort
them with the predicates of section 5.

**The price of trusting the speed field**: the 1 m/s walk with a speed field of 9 passes rules A to F. C7 refuses it at
660 s and lets 590 s pass.

## 3. SQL design
Four migrations written by hand, after 20261223200000. None edits an applied file.

**`20261223300000_w0025_geometry_relations.sql`**
- `app.track_nodes` (line ends and junction points; *(S4)* 57 or 58 per version).
- `app.track_node_dist` (from node, to node, length, `prev_node`), at most 3,364 rows per version. `prev_node` is the node before
  the last one on the shortest path. One search per start node fills both.
- `app.station_near` (station, target).
- `app.derive_geometry(p_version)` fills all three. *(S4)* `station_near` needs `f7_max_track_m` and `f7_max_open_m`,
  which `filter_recheck` gets in the next migration, so 300100 calls it for each version present, after the values. A
  later migration that changes one of the two must derive every version again; the mode `near` finds one that did not.
  `app.import_geometry` is replaced with the same body plus this call at the end, so a later geometry gets it too.
- `app.track_candidates(p_geom_version, p_lat, p_lon)` returns **every** line within `line_tol_m` of the nearest distance,
  with chainage and distance. It reads the lines with `st_dwithin` at `c1_max_track_distance_m` + `line_tol_m` (C1 has
  passed, so the nearest line is within the first of these) and keeps those within `line_tol_m` of the least.
  `app.track_nearest` returns one line only and stays for its other callers.
- `app.track_step` keeps its signature and reads the node table instead of running a search in PL/pgSQL.
- `app.track_path(p_geom_version, line a, m a, line b, m b)` returns the stretches (line, from m, to m) in order, for rules
  A2, A3 and `near`. On one line that is one stretch. Otherwise it takes the best of the at most four pairs of a node
  next to a and a node next to b, then walks back from b's node over `prev_node` until a's. Two nodes on one line give a
  stretch; two joined by a junction give none. The open length is the stretches less the tunnel ranges. *(S4)* Each row
  has its open metres too. No row means a path without length or no path: rule A asks `track_step` first and refuses
  NULL, and rule A3 looks at F's own position beside the rows, as the model does.
- *(S4)* The server's tunnel ranges are in whole metres, the phone's in 0.1 m, so each tunnel end on a path moves the
  open length by up to 0.5 m. On the runs of F7 it is at most 0.7 m, well within the `2e` of rule A2.

**`20261223300100_w0025_recheck_config.sql`**
- `filter_recheck` gains `f4_max_fix_gap_s` 15, `f4_min_fixes` 3, `f4_min_advance_m` 60, `f5_station_stop_split_s`
  180, `f5_track_stop_max_s` 480, `f7_max_track_m` 20000, `f7_max_open_m` 3000 and `f6_same_place`. It stays a
  hand-written row, compared by the harness. `position_tol_m`, `line_tol_m` and `c7_max_slow_stretch_s` arrive with
  `config_v1` (below).
- `app.require_config()` lists every new key, those three included.
- The check on `app.ride_stubs.check_name` allows `C7`. It must come before the function that answers C7, or the stub
  insert fails.

**`20261223300150_w0025_ride_positions.sql`** *(S5: split off for its size)*,
**`20261223300200_w0025_recheck_ends.sql`** and **`20261223300300_w0025_recheck_legs.sql`**

| Function | File | State |
|---|---|---|
| `app.ride_positions(p_geom_version, p_samples)` | positions | new: offset, source, speed, kept lines and chainages per sample, as an array of `app.ride_position`; one `track_candidates` per sample. *(S5)* It takes the samples and not a ride id, so tests and the harness need no ride in the tables |
| `app.station_places`, `app.place_lines` | positions | *(S5)* new: the merged stations of `f6_same_place`, their zones and track points |
| `app.position_step`, `app.steps_slow(...)` | positions | new: the step of two samples, and the row test, for A5, B and C |
| `app.near_stations`, `app.in_station_zone` | positions | *(S5)* replaced: places and kept lines in place of one point |
| `app.filter_recheck_f7` | ends | replaced: rules A and E for one end and one candidate station; *(S5)* returns the names of the conditions that fail |
| `app.filter_recheck_chain` | ends | *(S5)* new: rule B for one end; it does not depend on the station |
| `app.filter_recheck_ends` | ends | replaced: A0, B, then the C3 pair over candidates that pass A and E |
| `app.filter_recheck_points` | ends | *(S5)* replaced: the C3 of chunk 0 with the same limit and lines |
| `app.in_other_zone` | ends | dropped, rule A3 covers it |
| `app.ride_route` | ends | *(S5)* replaced: a merged id finds a route that stops at another station of the place |
| `app.position_places`, `app.chain_length` | legs | *(S6)* new: the zones of every sample; the length of the F7 chain from one end |
| `app.leg_recheck(...)` | legs | new: rules C, D, F; *(S6)* returns the names of those that fail |
| `app.slow_stretch_s(...)` | legs | new: rule G |
| `app.finish_check` | both | replaced: C2, C3 (ends); the second file adds the legs and C7, in this order |

Rules read positions from one array, so no point is projected twice. Every comparison is wrapped so that NULL refuses,
as in the W06 fix round; a ride without gps samples is a case of its own before that. Each file ends with the revoke
block.

**Cost.** The W06 review measured the finish of 3,600 samples locally at 1.9 s in three runs and **14.4 s in a fourth**.
The statement timeout is 8 s, and a ride that always times out is retried and then lost. New work: one
`track_candidates` per sample, the same work `snap_ride` does once, and one pass over the array. The node table matters
for a hostile ride that changes line at every sample: the present search would run 3,599 times. S6 times the whole
`rpc.finish_ride`, 3,600 samples, honest and hostile, ten runs each with the first one on a fresh connection, and
reports the slowest run and the share of `ride_positions`. It also looks for the 14.4 s (first run, `explain (analyze,
buffers)`, another load on the machine) and says so if it cannot find it. Stop and report if any run passes 4 s.
*(S6b)* Measured with `supabase/harness/time_finish.py`: honest up to 13.8 s, hostile up to 19.9 s before, at most 3.2 s
after. The 14.4 s are a nested loop of the ride with itself, for the statistics of `app.samples` expect one row for a new
ride. `20261223300400_w0025_finish_cost.sql` takes that join out of `rpc.finish_ride` and `app.snap_ride`, and
`track_node_dist` got the lines and chainages of its nodes, so `track_step` is one index look. No rule changed.

**Config v1.** The generator names the file after `params_version`, which is still 1, and `check` compares that one
file. The practice on main is to write a generated file again under its old timestamp while nothing is deployed (W24
fix round, 873a3e2; ticket 0027 for the contract). So S1 writes `20261221000800_config_v1.sql` again with the
generator, on top of main's version. Local databases need a reset. Once something is deployed, the way is
`params_version` 2 and a new migration.

**Contract.** `C7` is a new value of `check` in `schema/v1/response.schema.json`. It breaks no phone: Android acts on the
HTTP code when it cannot read a body, and iOS never reads `check`. It does break Android's test over the response
fixtures, so the schema, its fixture and the enum `FailedCheck` go in one commit. The generated contract migration
holds request bodies only and does not change.

## 4. The reference model gets the same rules
New modules in `tools/ingest_ref/ingest_ref/`. Without them the random comparisons break: a `long_stop` ride, which the
model quarantines (C4), is refused by rule C on the server, and a moved interpolated sample fails rule F.

The model is written from this plan and SPEC.md, brute force, with the phone bundle and `privacy_ref.geo`. The SQL is
written by other helper runs that do not copy it. The two use different track geometry, so a case where a value lies
within `2e` of a limit is not compared; the harness counts those cases and fails above 2 percent.

A ride where two passing station pairs have sums within `4e` of each other (rule H, "The pair") is not compared either:
the two geometries can put the two pairs the other way round. The harness counts these rides, on their own.

Two new kinds of random rides:
- `recheck`: honest rides from the privacy generator (`gen.scenarios`, filtered by the model) with zero to two tampers
  from the list in section 5.
- `broken`: the same recordings through the privacy model with one rule switched off. This source does not come from
  the plan, so it can show a gap in the plan itself. The switches: F5 rule 2 (180 s in a zone), F5 step 3 (train
  steps), F7 step 1 (the chain), and a missing speed counted as moving. A ride equal to one of the right filter is left
  out. The generator's labels say what must be refused: more than 180 s of gps samples in a row off the train. What
  passes is listed with its labels in the report.

## 5. Tests
**pgTAP** (new files 15 to 17, main has 12 to 14 already):
- 15, geometry relations: `station_near` holds exactly the Modiin row for each version; `track_step` equals the old
  search on 200 pairs of positions; `track_path` adds up to `track_step` on the same pairs and returns the zone it
  crosses (rule A3); `track_candidates` returns both lines at `ayalon` km 6.188; every table is closed to all roles.
- 16, rules A, B, E, H and test 09 rewritten: 09 asserts today that a run to Hadera West passes. Its F7 rides move to
  the `a1` line (Navon and the airport).
- 17, rules C, D, F, G: for each limit one ride just inside and one just outside; a ride without a gps sample passes.
- 11 gains the new config keys in its list of missing values.

**Tampered rides that must be refused**, through `rpc.finish_ride`. Those with a star are refused by this rule alone, so
they fail when it is switched off:

| Rule | Ride | Code |
|---|---|---|
| A0 | * 300 s standing marked `extrapolated` in the middle, then fast, mean over 8 m/s | C3 |
| A0 | * a run next to an interpolated sample | C3 |
| A1 | * F7 run to Hadera West (review F1) | C3 |
| A2 | * F 21 km before Navon; F with 3.5 km of open track before the airport | C3 |
| A4 | a run that turns back 100 m (A5 too); * a run of 1 km that turns back 60 m *(S3)* | C3 |
| A5 | * a walk of 490 s marked as a run; * a run that jumps ahead and then stands 400 s; * a run that goes 5 m to and fro every second *(S3)* | C3 |
| B | * 600 s before F at a mean of 25 m/s (review F2) | C3 |
| B | * one gps sample, * two, and * three without speeds *(S3)*, after 1,000 s without a fix (plan check 1) | C3 |
| B | *(S3)* * 130 s on the platform of the airport without speeds, then to Navon; * the same with a sample every second; * a stop of 300 s and one fast fix before the run | C3 |
| C | * 600 s at 1 m/s between two stations, then the train (review F4); * 490 s slow; * two of 300 s | C3 |
| C | * a bike at 5 m/s into a zone; a taxi, 600 s without a fix | C3 |
| C | * an e-bike at 6.9 m/s without speeds; * 200 s of it with 50 m/s after it (plan check 6) | C3 |
| C | * the gap rule: 60 s of slow interpolated samples before the first gps sample; * 570 s at 7 m/s without a gps sample | C3 |
| D | * 300 s on the platform of a station on the way; * 2,400 s in a zone without speeds (plan check 2); * the same with a sample every second | C3 |
| E | * a run to Modiin Center with a gps sample in Paatei Modiin and F beyond its zone | C3 |
| F | * 300 s standing marked `interpolated`, then fast, mean over 8 m/s | C3 |
| G | * 11 minutes at 1 m/s with a speed field of 9 | C7 |
| H | * HaMifratz to HaMifratz on the Emek line | C3 |

**Stored privacy fixtures** (`run_privacy_fixtures.py`):

| Mode | Runs | Passes when |
|---|---|---|
| `expected` | all expected rides on real geometries (502 on 7510af9 **[S3]**) | none is refused |
| `raw` | unchanged | far traces are refused |
| `prefix` | three older filters, each with the `params.json` of its commit | see below; *(S8)* a slow end ("Limit of any server check") is printed and passes |
| `config` | all keys of `filter_recheck` | equal to `params.json` |
| `near` (new) | `station_near`, the tunnel ranges, the path scan of rule A and the line scan of section 1, per version | equal to the model; no own line lost |
| `legs` (new, *(S6)*) | made and stored rides, rules C, D, F and G on the same positions, per version | equal to the model, but for ties of floats |
| `ends` (new, *(S5)*) | generated rides at every limit of A, B, E and H, per version | every part of the answer equal to the model; rounding differences named and counted |

`prefix` baselines: 2205a57^ (before round 1), f7648b7^1 (before round 2) and f7648b7 (before round 3). The ticket's
other name for the second one, 60ffd50^, is wrong: it already holds round 2's leg rule and gives the same 66 rides as
f7648b7. A ride must be refused when a predicate in the harness, written from SPEC.md and not from the SQL, says so: a
slow F, a stay of more than 180 s, a slow stretch into a zone. The other rides are listed, not judged. All three have
the old F7 profile, so their runs can also fail A5.

**Random comparison**: `run_model_cases.py recheck --count 1000` and `broken --count 1000`, answer and check equal to the
model, plus 1,000 fresh honest rides with no refusal but 0032. The kinds `validation`, `sequences`, `limits` and
`concurrency` run again, since every ride passes the new rules.

**Mutants**: each limit moved, each rule off, each `coalesce` dropped, 20 or more; a survivor gets a test. *(S8)*
`supabase/harness/run_mutants.py` applies them to copies of the database; the lists are in `mutants_track.py`,
`mutants_ends.py` and `mutants_legs.py`. The tests for survivors are pgTAP 18 (the pieces) and 19 (rides). CI runs pgTAP
and no random kind, so a mutant that only a random run catches counts as a survivor.

## 6. Merge order
1. `fix4-w04-f7-profile` into this branch. It writes the privacy fixtures again.
2. main into this branch: it holds w0027 already (c9071c2), with migrations up to 20261223100000. Main's `config_v1`
   differs, so `gen_data_migrations.py check` runs after the merge. The ingest fixtures are generated again on top of
   w0027's, never merged by hand.
3. When the leg rule goes to main, **only `params.json` and `config_v1`** from S1 go with it (its first commit, 12b6536),
   and 97ce0b5 from S0. Without the first the `database` job is red, because `config_v1` lacks the C7 key. Without the
   second the `schema` job is red: its test wants a number for every filter value, and `f6_same_place` is a list.
4. Everything else stays on this branch until after S8 and the full review. Between S3 and S6 the ingest fixtures hold
   answers that the SQL cannot give yet. CI does not run `run_model_cases.py`, so nothing on main would show it.

w0027 and this work replace no function in common. Files both change: `ingest_gen/mutations.py`, `ingest_gen/rides.py`,
`ingest_gen/cli.py`, `INTERFACE.md` and `schema/fixtures/ingest`.

## 7. Stages
Each is one helper run under about 150k tokens, `concurrent: no`, and ends with passing tests and a commit. S1 starts
after steps 1 and 2 of section 6.

**S1. Config and contract.**
- *Files*: `schema/params.json` (`position_tol_m` 3, `line_tol_m` 4), `20261221000800_config_v1.sql` by the generator:
  first commit, the one that may go to main. Then `schema/v1/response.schema.json`, a C7 answer in
  `schema/scripts/make-fixtures.mjs` with its fixture, `FailedCheck` in Android's `WireEnums.kt`,
  `tools/ingest_ref/INTERFACE.md`, the check table in section 4 of the v1 plan, and `schema/fixtures/ingest` by
  `make_fixtures`: those fixtures hold a copy of the config, so every change of a config key changes them.
- *Tests*: `npm test` in `schema`, `./gradlew :core-model:test`, `gen_data_migrations.py check`, `supabase test db`.
- *End state*: C7 is a known name everywhere; no rule uses it.

**S2. Model, the rules along the ride.**
- *Files*: `ingest_ref/recheck_track.py` (kept lines, parts, visible groups, the row test) and `ingest_ref/recheck_legs.py`
  (C, D, F, G); `tests/test_recheck_legs.py` with the rides of section 5 for these rules, and `tests/test_recheck_random.py`,
  random rides against a slow model of the same text (`tests/recheck_slow.py`).
- *End state*: tests pass; pure functions, nothing calls them yet.

**S3. Model, the ends, and the switch.**
- *Files*: `ingest_ref/recheck_ends.py` (A, B, E, H), the finish in `ingest_ref/checks.py`, `tests/test_recheck_ends.py`,
  ingest fixtures generated again.
- *Tests*: all of `tools/ingest_ref`. The model refuses no stored expected ride and no ride of 1,000 fresh ones except
  0032. Every number marked **[S3]** is measured and written into this plan (done).
- *End state*: the model is the reference; the database does not match it until S6, and the report says so.

**S4. Geometry relations and config in SQL.**
- *Files*: migrations 300000 and 300100, pgTAP 15 and 11, the `near` and `config` modes of `run_privacy_fixtures.py`.
  *(S4)* Also `supabase/harness/geometry_checks.py` (the mode `near`), the table list in pgTAP 01, and the ingest fixtures,
  which copy `filter_recheck` with the config.
- *Tests*: `supabase test db`, both modes on all three versions.
- *End state*: the tables are filled, `track_step` reads them, no check has changed.

**S5. The ends in SQL.**
- *Files*: migrations 300150 and 300200 (A, B, E, H), pgTAP 16 and 09.
- *Tests*: `supabase test db`, `expected` refuses nothing, `raw` passes, `app.ride_route` finds the merged station.
- *End state*: a false run is refused; the rules along the ride are still open.

**S6. The rules along the ride in SQL, and the cost.**
- *Files*: migration 300300 (C, D, F, G and `finish_check`), pgTAP 17.
- *Tests*: `supabase test db`, `expected`, `raw`, and the measurement of section 3 with no run above 4 s.
- *End state*: the server applies every rule.

**S7. Comparison.**
- *Files*: the `recheck` and `broken` kinds in `ingest_gen/`, `run_model_cases.py`, the three baselines of `prefix`.
- *Tests*: every random kind against the model, `prefix`, `broken` with its list of what passes.
- *End state*: model and database agree, or a ticket names each difference.
- **Done** *(S7a, S7b, S7c-1, S7c-2)*; `prefix` ends with exit code 0 since S8-0, where the slow end was accepted. What
  differs from the text above:
  - `broken` has a judge of its own. A passing ride with more than 180 s off the train needs a reason, shown for that ride:
    another recording, or the position slack. New files: `ingest_gen/twin.py`, `ingest_gen/slow_end.py`.
  - `prefix` has a fourth predicate, past a station (F7 step 2). It lives in `older_filters.py` and `older_predicates.py`.
  - The counts of rides that differ are 313, 268 and 126, not 262, 200 and 66: cases were added and changed since.
  - Ticket 0049: one gps fix that jumps along the track makes C4 quarantine an honest ride.

**S8. Mutants and records.**
- *Files*: tests for surviving mutants; the C7 sentence in SPEC.md section 5 with `slow_stretch_s`; the reasons for a
  rejection on the public method page, English and Hebrew (a long slow stretch, a stay near a station on the way), after
  the owner has read the text; the report `docs/reports/W0025.md`; tickets 0025 and 0032.
- *Tests*: every command of section 5 is in the report with its count.
- *End state*: ready for the full review by a fresh helper, then the merge to main.

## 8. Open questions for the owner
None from this plan. Ticket 0032 stays open with the owner; nothing here waits for it.

## 9. Where each finding of the plan check went

| Finding | Section | Different from the checker's proposal |
|---|---|---|
| 1 | 1 B | yes: the rule follows the chain to a moving group (S3; before that it counted the samples of F's row) |
| 2 | 1 Parts, D | no |
| 3 | 1 A0 | no |
| 4 | 1 Line | 4 m confirmed by a full scan, with the price of "every kept line" measured |
| 5 | 0, 1 A5, 1 G, 7 S3 and S5 | partly: `hold` stays as it was, but A5 tests every part of the run, so a stand after a jump fails |
| 6 | 1 "slow for certain", C | yes: 2e for each stretch is not enough alone. The chain exempted steps without a speed, and a fast stretch paid for a slow one |
| 7 | 1 No gps sample | no |
| 8 | 5 table | rule A3 has no ride of its own on today's network, so its function is tested |
| 9 | 4 `broken`, 2 | no |
| 10 | 3 | no |
| 11 | 3 Contract, 7 S1 and S8 | no |
| 12 | 6 | no |
| 13 | 7 | eight stages: the model and the SQL are each split in two |
| 14 to 17 | Limit of any server check; 1 C (twice); 1 E | no |
