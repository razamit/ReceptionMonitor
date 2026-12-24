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
