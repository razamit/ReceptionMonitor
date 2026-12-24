# Check of the plan "a stand at the edge of a station zone"

Plan: `docs/plans/2026-12-24-server-recheck-zone-edge.md`, commit 0f04a22. Checked 2026-12-24 by a fresh helper (Opus 5.6),
before any code. "Seen run" means: a recording through the unchanged reference filter, then the ride through my own Python version of
the rules, written from the plan's text. The server's track was built from `lines.geojson`, so the difference between the two
tracks is in it, unless a line says otherwise. No database was used. Geometry 2026-12-20.3.

**Verdict: go, with changes.** One honest ride is refused by the words of D2 (finding 1), and one sentence repairs that. Finding 2
proposes a simpler D2 that repairs it too and needs no new migration. H, S and J held against everything I tried.

## C1. The zone edge

### 1. Blocker by the plan's first bar, one sentence to repair: D2 can count more time than the filter saw
- **The plan's sentence.** "The held time of S is the greatest of these offsets less the least", and in the proof "So the held time is
  never longer than the time between the first and last fix in S".
- **Why it is wrong.** The proof shows two things: the filter has a fix in S at or *before* the forward offset, and one at or *after* the
  backward offset. So the forward offset is safe as a start and the backward one as an end. The plan also uses the forward offset as an end
  and the backward one as a start, and nothing in the proof covers that. A row can become slow only with a step that lies wholly outside
  the real zone but inside the grown one. The forward offset then comes after the filter's last fix in S.
- **The ride, seen run.** Binyamina to Hadera West. In the zone of Caesarea 35 fixes without a speed go to and fro at 9 m/s. Then
  a step of 2 s and 2.5 m, one of 5 s and 41 m to 0.1 m outside the zone, and one of 0.29 s and 2.4 m. All are train steps. The filter's fixes
  in the zone span 177 s, and it publishes one ride of 102 samples. The backward offset is 262 and the forward one 267, so D2 counts
  182 s and D refuses the ride. Today's rules pass it.
- **How far it reaches.** It needs two ticks less than 0.5 s apart: both fixes lie within 4 m of each other and still
  make 8 m/s. The filter takes such ticks. Neither app records them, both keep 1,000 ms between ticks (`MIN_TICK_GAP_MS`,
  `minTickGapMs`). So no rider of ours loses a ride, but the bar and the proof are about the filter.
- **Change.** "The forward offset counts only as a start and the backward offset only as an end; a sample surely in the zone counts as
  both. The held time of S is the greatest end less the least start." With it the same ride passes, and every reviewers' ride I ran
  is still refused. The planner's throwaway (`max(v) - min(v)`) has the same fault, so its table could not show it: its ticks were 1 to 10 s.

### 2. Should change: single steps in place of rows, the simplest version that meets both bars
- **The plan's sentence.** "when a row of stand steps of S is slow for certain: read the part forward ... Read the part backward ...", the new
  function `app.stand_rows` with a binary search from each end, and the migration 300250.
- **Argument.** With a sample every 5 s, one stand step is slow for certain by itself below 26 m (`L + 2e < 8 * (D - 1)`), and with one
  every 3 s below 10 m. The filter then has *both* fixes of that step in S, or the part is a track stop. The proof is one line and has no
  direction to get wrong.
- **Change.** D2, second bullet: "the offsets of both samples of every stand step of S that is slow for certain by itself". H.2: "some part has a
  stand step of U that is slow for certain by itself, and ...". D1 loses its last sentence. No `stand_rows`, no new migration, no binary search,
  no cost at the finish: `leg_recheck` has the seconds, metres and stations of every step already.
- **What is lost, seen run** (stand of 1,000 s, 0.5 m inside, on the way; R = refused):

  | Sample every | places move by | rows | single steps |
  |---|---|---|---|
  | 1 s | 0 or 1 m | R | **passes** |
  | 1 s | 2 m | passes | passes |
  | 2 s | 0 or 1 m | R | R |
  | 2 s | 2 m | R | **passes** |
  | 3 or 4 s | 0 to 4 m | R | R |

  So only clients with a sample every 1 or 2 s gain. Point 2 of section 3 leaves them open in part anyway, and ticket 0040
  closes them with a least spacing of samples. With 5 s, stands of 185 to 3,000 s from 2 m before to 2 m inside, with and without speeds, to and fro by 3.4 m,
  and 10, 30 and 1,150 s at the end get the same answer from both.
- If ticket 0040 may stay open for long, keep the rows with the change of finding 1. Both are sound then.

### 3. Should change, text only: at some ends another stand passes too
- **The plan's sentence.** "At the ride's ends this is the only stand that passes", and for the owner "at the first and last station no other stay
  passes".
- **The ride, seen run.** Akko to Kiryat Haim, the last gps samples a stand of 175 s in the zone of Kiryat Motzkin, 1, 50 or 90 m
  inside. H rules out Kiryat Motzkin, Kiryat Haim is 207 m farther and within the 306 m, so the ride passes as one to Kiryat Haim with a
  stand on the way. 185 s are refused by D. It passes today as well.
- **It cannot be refused.** The unchanged filter publishes the same: train, a stand of 170 s 1 m inside Kiryat Motzkin, a tick gap of 14 s, then a
  fast fix in the zone of Kiryat Haim. The ride ends with the stand (seen run).
- **Change.** Add to section 3: "Where the next station's zone is less than 306 m away (today only Kiryat Motzkin and Kiryat Haim) a ride may end or
  begin with a stand of up to 180 s in the nearer one." And to the text for the owner: "with one exception, two stations 207 m apart".

### 4. Note: at 19 of the 152 zone edges the edge is the end of the line
"An honest signal stop 1 m outside looks the same" is not true there, since nothing lies outside. At Beer Sheva Center, Lod, Rosh HaAyin
North and HaHagana the end of a line is 0 to 29 m from the platform's centre, and every fix beyond the end is placed on it. I tried it at
Rosh HaAyin North: 300 and 450 s, 1 m before the end of `east`, are refused by D (the samples next to the stand lie surely in the zone, or the
part has no line in common). Concluded, not run: at a terminus it needs a jump over the whole zone within 15 s on both sides.
No change of the rule; the sentence should say "at an edge that is not the end of a line".

## C2. Rules S and J

### 5. Choice, not a fault: S2 is sound, but S1 alone closes nearly all of finding 6
- **Seen run**, Binyamina to Hadera West, a last gps sample at rest 15 s after the last fast one, then the 15 s of decision 36:

  | Ride | today | S1 alone | S2 alone | both |
  |---|---|---|---|---|
  | last sample with speed 0 | passes | C | C | C |
  | last sample without a speed | passes | **passes** | C | C |
  | speeds at every second fix, last sample with 0 | passes | C | **passes** | C |
  | speeds at every second fix, last sample without one | passes | passes | passes | passes |
  | only the accepted 15 s | passes | passes | passes | passes |

- S1 is one condition in the chain function. S2 needs the *sure group*: eight conditions, a loop in the SQL and in both models, and five of the
  eight mutants of S.
- **Proposal.** S1 alone, and in "Left open": "A last sample at rest without a speed still passes, 15 s and then the 15 s of decision 36. Both apps
  send a speed with nearly every fix." What is lost is the second line of the table. If that is too much to leave open, keep S2 as written.

### 6. Note: the numbers in J's proof are too small, the conclusion holds
"it is at most 4 m from it on the server's track, and at most 3 m of simplification come on top". The 4 m count from the *nearest*
line, and the phone's own line can itself be up to 3.78 m away. So the bound is 4 + 3.78 + 3 = 10.8 m, not 7. That is still below the 15 m of
F8a. Measured on 309,809 uploaded places (every 2 m, 5 decimals): at most 7.07 m. Put the 10.8 m in the text.

### 7. Note: beside the switch J leaves a little open
"Left open: nothing for positions the app uploads." The long pair still counts when the later sample does not keep the earlier one's other
line. Seen run at 21 m along `east`, a sample every 5 s, 1,150 s: at rest C and G refuse. Going to and fro by 4 to 20 m, C refuses and G is silent.
By 26 m both are silent, while the same 26 m on plain track is refused. Not worth a rule. The sentence should say "nothing for a stand; places that go
to and fro by 26 m beside the switch pass".

## C3. The work plan

### 8. Should change: files the table does not name
- `SPEC.md` section 5, server check C7. It says that with more than one kept line a step is slow "only when that holds for all of them". J changes
  that for G. The table says only invariant 9 gets a sentence.
- `tools/ingest_ref/tests/recheck_rides.py`: `refusals` finds the stations by `passes_through` and asserts that this agrees with `stations_pair`. With
  `stood` it does not agree any more. Also `test_recheck_ends.py`, `test_recheck_legs.py` and `test_recheck_honest.py`, which use it.
- `tools/ingest_ref/INTERFACE.md`: the C3 item of the W06 fix round (10 m inside, `c1_max_track_distance_m`) and item 15 (the order of the rules).
- `supabase/tests/09_filter_recheck_f7.test.sql` calls `app.filter_recheck_ends` with two arguments, and `18_recheck_pieces` in
  `w0025-server-recheck` calls `leg_recheck`, whose result changes. The plan names 16, 17, 19 and 20.
- `finish_check` in 300200 calls `filter_recheck_ends` too. 300300 replaces it, but the file should be right by itself: pass `'{}'` there.

### 9. Should change: tests that pass while the rule is wrong
- *Model against slow model.* Both are written from the plan's text, so both would hold the fault of finding 1 and agree. Only honest rides show
  it, and the edge generator has ticks of 1 to 10 s. Add the ride of finding 1 as a fixed test, and ticks of 200 to 900 ms to the generator.
- *J in the Python model.* The model's track is the phone bundle. There the place 21 m along `east` keeps **one** line, on the server's track
  two (both seen run). So a model test at the real switch passes with J on or off. The tests at the switch belong in pgTAP. In Python J needs
  rides from `placed`, with two lines given by hand, as `test_recheck_random.py` does.
- *With finding 2:* tests for a step of 25.9 and 26.1 m in 5 s, and "at least 2 percent" for D and H.2 as planned. *With rows kept:* also at least 1
  percent of rides with a row that is slow only as a whole, else the random rides cannot tell rows from single steps.
- *Mutants.* With rows kept: "forward offset also as an end" and "backward offset also as a start". Both must fail.

### 10. The claims about migrations and order hold
- The last migration of main is 20261223200000. No branch has a number after 20261223300400. Five branches hold 300200 and 300300, all with the same
  text. So editing in place is safe. 300400 comes after them and only calls `finish_check`, whose signature stays.
- `mutants_track.py` quotes the text of `position_step` in four places. J must update those too, after the merge as the plan says.
- `w0025-server-recheck` (4f997df) does not hold the two S8 commits with the records and the method page, this branch does. The merge before Z2 brings both
  together; Z1 does not depend on it.
- The estimate of 3.5 s for the finish is only needed with rows. With finding 2 there is no new work per sample.

## Attacked without breaking it
- **Random honest rides aimed at the proofs**, 706 rides, 375 of them with the odd stretch inside the ride: stands only inside one zone, track stops 0.02 to 4 m outside
  an edge (up to 478 s), fast fixes to and fro over an edge, steps at 8.03 m/s, gaps of exactly 15 s, ticks from 250 ms, missing and odd speeds, both ways,
  often at Kiryat Haim and Kiryat Motzkin and at line ends. No ride was refused by D2 as written, as changed in finding 1, or with single steps. The server
  found the filter's own pair every time. For 569 of these rides the server's track was the phone bundle, for 137 the full track.
- **S**: 133 honest rides with an F7 run to or from Navon and chains of up to 9 odd fixes (speed field of 8 at rest or going back, no speed at 8.05 m/s, gaps of 14, 14.999 and
  15 s). S shortens the server's chain in every one, none was refused.
- **H.1**: 309,809 places, geometry .3: chainage at most 0.93 m off, the phone's own line never lost and at most 3.74 m away. 3 m is enough.
- **H.2, D2**: every place with two lines inside a zone (only `ayalon` beside `a1` at HaHagana) has both lines in the same station. No two zones on a line are
  nearer than 207 m, so "S is the only station" never fails today.
- **By argument, no fault found**: the restart of the 480 s sum (a track stop has no fix in a zone, also not a or b); H.2 with F7 chains; sure groups lie in one
  moving group also after a turn; an off fix always shows as an interpolated sample; J's "previous on fix" is the earlier upload also after F6 cuts, dropped fixes
  and at the first fix of a leg.
- **Gaps**: a stand cut in pieces by fast steps (D2 spans them); edge and end; a stand partly deeper than 3 m; a stand with chain steps in it.

## Not checked
- Nothing ran on a database: no SQL, no pgTAP, no finish time. The statement that two rides of pgTAP 19 change their answer is read, not run.
- The planner's table of measurements, the broken filters and the three older filters were not run again.
- The scans and rides used geometry 2026-12-20.3 only. For .1 and .2 only the zones were compared.
- F7 at Modiin Center, and rides with a run at both ends.
