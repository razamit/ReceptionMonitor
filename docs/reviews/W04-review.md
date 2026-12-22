# W04 review: privacy spec, reference model, fixtures

Reviewer: Fable 5.2, high effort, full review. Read only. Scope:
`git diff 624fbd7^1 624fbd7 -- schema/privacy tools/privacy_ref schema/params.json`,
plan section 4, the plan check and re-check, `docs/reports/W04.md`, geometry
2026-12-20.2. Runs in a scratch copy, `/tmp/w04rev`: 167 of 167 tests pass and
`make_fixtures --check` matches 366 files.

Verdict: F1 to F6 and F8 to F11 follow plan section 4 and the B1 fix (station to station
legs, reversal split, long stops, zones), and every threshold value and comparison
matches the plan. One blocker: F7 reopens B1 near an underground station.

## Findings

1. **Blocker. F7 applies to a rider who has left the train, so a ride runs past the
   station where they got off.** `schema/privacy/SPEC.md:205-233`,
   `tools/privacy_ref/privacy_ref/ends.py:16,54,60-62`. F is the leg's last on fix,
   moving or not; v averages walking fixes; the fit accepts any stretch with `v' <= 50`.
   Reach needs only 3 km of open track, so it holds from the eastern half of the Paatei
   Modiin platform (modiin m 1983 and up) to Modiin Center, and 3 km each side of Ben
   Gurion Airport, which has no tunnel in the bundle. Run on the model:
   - Train from Tel Aviv HaHagana to Paatei Modiin, a 900 m walk on inside the corridor
     to a home 60 m from the track, 300 s indoors without a fix, Stop. Expected: the
     ride ends at Paatei Modiin. Got: a ride to `modiin-center` (`f7_end` fit) holding
     69 gps samples snapped from m 2518 to 2994, which is the walk up to the home, and 52
     indoor samples placed in the tunnel.
   - No walk: 155 s without a usable fix after getting off, then off fixes. Got: a ride
     to `modiin-center`. With 140 s the result is right.
   - Mirror: 200 s indoors, a walk in the corridor to Paatei Modiin, the train to Tel
     Aviv. Got: a ride from `modiin-center` with 70 gps samples of the walk.

   Every invariant and NI-1 to NI-3 pass on these traces. Fix: F7 applies only when F
   belongs to the leg's last moving group (first group for a departure) or comes at most
   `f4_max_fix_gap_s` after it; v averages moving fixes only. Add the three traces as
   fixtures and a generator part "get off at a surface station within reach, then lose
   the fix".

2. **Should-fix. F7 counts a missing speed as 0, so the extension outlasts the
   arrival.** `SPEC.md:110,221-224`, `ends.py:54`. Airport to Navon at 44 m/s, true
   arrival about 405 s after the last fix. Extension with every speed present: 370 s.
   With 20 percent of fixes without speed (20 seeds): median 480 s. With 40 percent:
   median 715 s, maximum 1,075 s. The extra ticks are samples taken off the train,
   published at tunnel positions. Fix with finding 1: average only fixes that
   have a speed.

3. **Should-fix. iOS speed -1: not a blocker.** `SPEC.md:110,167`, `legs.py:71`. The
   filter fails closed and follows plan F1. But F4 needs three fixes in a row with a
   speed. Same ride, 20 seeds each: 40 percent of fixes without speed, a ride is found
   in 19 of 20; 60 percent, 11 of 20; 80 percent, 1 of 20; 90 percent, none. Every
   second fix without speed gives no ride. How often an iPhone does this is
   unverified. Fix: add "share of usable fixes without speed" to W23 and to plan section
   12, show it on the summary screen, and if it passes about 10 percent derive speed
   from the P change between on fixes at most 15 s apart (a new filter version).

4. **Should-fix. NI-1 to NI-3 are true but do not show what the question asks.**
   `SPEC.md:372-408`, `properties.py:14-83`. I found no counterexample. They cover
   fixes more than 100 m plus accuracy from the track, rejected fixes and other runs. The output does depend on dropped points, as
   the spec says. The points behind B1 are the dropped ticks inside the corridor of the
   same run and the no-fix stretch beside it. No property covers them, and finding 1
   lives there. Add two checks.
   - Ground truth: the generator labels every tick (train, walk, car, home, indoors);
     no kept sample may come from a tick labelled walk, home or indoors, and both
     stations must belong to the drawn journey. Today the model's output is the only
     expectation.
   - NI-4, which also replaces "filtering twice": cut the recording to the span from the
     first tick of the start station visit to the last tick of the end station visit,
     plus the F7 stretch, and require the same upload. Tried on the 154 fixture rides:
     152 unchanged; the other two are F7 at Ben Gurion Airport.

   Also run NI on every generated case with a ride, not every third
   (`gen/make_fixtures.py:101`).

5. **Should-fix. A kept ride can break invariant 3 and the server's C3.**
   `SPEC.md:287-288`, `ends.py:132-133`. When F7 applied and no extension tick lands in
   the zone, the 300 m rule is skipped. Synthetic track, a tick gap of 60 s before the
   profile ends: the ride is kept with its last sample 450 m short of U's zone, and
   `check_invariants` reports it. The server would hard reject it. Fix: apply the 300 m
   rule there too, else fall back to F6.

6. **Should-fix. The coverage count hides rules with almost no traces.**
   `gen/make_fixtures.py:36-42`. Per tag in the 300 cases: F3 gap 1, F3 no path 0, F5
   stop split 4, `no_peak` 0, `too_long` 0, F7 fit 1 although 33 cases draw
   `stop_early_tunnel`. Assert 10 per tag. F3 no path needs a synthetic bundle with an
   unconnected line.

7. **Should-fix. `check_invariants` skips invariants 4 and 5**, though its docstring
   says 1 to 5 (`properties.py:86-117`).

8. **Should-fix. The documented test command reads 20 of the 300 generated fixtures**
   (`tests/test_fixtures.py:33`). M33 and M46 pass pytest and fail only the full
   `--check` (3.5 min). CI must run `--check`.

9. **Notes.**
   - Stop pressed early: the fit formula is right (16.6 km in 420 s gives 44.2 m/s). Its
     guards are the problem (finding 1), and its 1,200 s cap is untested (M41).
   - F2 (`SPEC.md:116`): a fix far from the track whose nearest track is deep tunnel is
     "no fix", never "off", as the plan words it. Around Navon the F7 stretch therefore
     never ends on an off fix. Say so in the spec.
   - F9 (`SPEC.md:299`): say that `tick` stays on the phone. It shows how long before
     the ride Start was pressed.
   - By design, but costly: two off-track outliers in a row, or a tick gap of about 15 s
     at a zone edge, lose one stretch, which between the airport and Navon is the whole
     ride (g0113, g0222). Paatei Modiin to Modiin Center, 4.8 km, is always `too_short`.
   - Generator against the finding 10 list: every part is present. Thin: noise sigma 3
     to 12 m (plan: 5 to 30), the road 100 to 300 m away only before the train, the bus
     above a random tunnel only after the ride, a bridge fix only by chance.
   - Model: 900 lines, not 200, but readable. Its pruned nearest-track search equals
     plain brute force on 3,000 random points. `leg.groups` (`legs.py:128`) includes a
     group that straddles a split, which can flip the F7 heading after an outlier
     reversal.

## Mutation runs

68 one-line mutants, each in its own copy. Caught 49, missed 19. Of the 49: 36 fail a
unit or edge test, 11 only the fixture sample inside pytest, 2 only the full fixture
set. The list is `/tmp/w04rev/scripts/mutants.py` (scratch).

| Rule | Mutants | Caught | Missed |
|---|---|---|---|
| F1 | M01-M06 | 5 | M03 fix from the future accepted |
| F2 | M07-M12 | 3 | M07, M09, M11 (equality) |
| F3 | M13-M16 | 4 | |
| F8a, P | M17-M19 | 2 | M17 (equality) |
| F4 | M20-M25 | 4 | M23 (equality); M24 off-fix-between rule skipped |
| F5 | M26-M32 | 6 | M30 (equality) |
| Zones | M33-M34 | 1 | M34 meeting point given to the farther station |
| F7 | M35-M48 | 7 | M36-M40 (equality); M41 fit without the 1,200 s cap; M47 departure stretch ignores the previous leg's extension |
| F8, F6 | M49-M56 | 6 | M53 same-station check skipped; M54 (equality) |
| F10 | M57-M59 | 2 | M58 (equality) |
| F9, F11, speed | M60-M68 | 9 | |

Thirteen misses change only `<=` to `<` (or the reverse) on a computed distance, time
or speed; the edge cases stand 0.01 off each threshold, so equality is never met. Six
are real gaps: M03, M24, M34, M41, M47, M53. M53 looks unreachable without F7 at both
ends. Skipped rules, swapped zones (M50, M51, M56) and wrong roots or signs (M19, M42,
M44) are caught. M50 and M51 were run against the unit and edge tests only.

## Not checked

The Android and iOS filters, the server's C1 to C5 and device behaviour.

## Re-check (2026-12-22)

Reviewer: Fable 5.2, high effort, fresh. Read only. Scope: the fix diff
`git diff 0b1bec0^1 0b1bec0` (spec, model, params, report, ticket 0021) and ticket 0023.
Runs in a scratch copy of HEAD a277a8d, `/tmp/w04recheck`: 264 of 264 tests pass and
`make_fixtures --check` matches 417 files. Trace scripts: `/tmp/w04recheck/scripts`.

Verdict: the fix round does what it says. Blocker 1 is fixed for a rider on foot. One
new blocker, not caused by the fix round: F5, F6 and F8 publish what a rider does off
the train between two station zones, and can end a ride at a station the rider never
went to. Ticket 0023 is that defect, not a wrong property.

### The first findings

| # | Finding | Now |
|---|---|---|
| 1 | Blocker, F7 after leaving the train | Fixed. The three reviewer traces end at Paatei Modiin. A grid of 5,940 traces (walk 0 to 2,800 m at 1.4 to 12 m/s, 60 to 1,200 s indoors, dark arrival, off fixes or Stop, half or all later speeds missing): no ride to Modiin Center, no off-train sample. Left over: a vehicle, see finding R3 |
| 2 | F7 counted a missing speed as 0 | Fixed. Airport to Navon, 20 seeds each, 0, 20 and 40 percent of fixes without speed: the extension is 365 s every time |
| 3 | iOS speed -1 and F4 | F7 part fixed (derived speed). F4 part open by choice, ticket 0021 item 1 |
| 4 | NI and ground truth | Checks added and run on every generated ride of the fixture set. Not run by `gen/platform_cases.py`, and on fresh seeds the model fails both (finding R1) |
| 5 | F6 300 m rule skipped after F7 | Fixed. 70 s of ticks missing before a Navon arrival: the ride is dropped (`one_station`), no kept ride breaks invariant 3 |
| 6 | Coverage per tag | Not fixed, ticket 0021 item 2 |
| 7 | `check_invariants` skipped 4 and 5 | Fixed (read in the code) |
| 8 | pytest reads 20 of 300 fixtures | Not fixed, ticket 0021 item 3. No CI job runs `--check` yet |
| 9 | Notes | F2 and F9 done in the spec. The others are in ticket 0021 item 5 |

The conductor's two cases hold. A fix above the middle of Tunnel 3 is "no fix" up to
100 m plus accuracy from the line and off beyond it (108 m no fix and 109 m off at
accuracy 8, 149 m and 151 m at accuracy 50). The F6 300 m check with F7 is finding 5.

### New findings

R1. **Blocker (old rule, outside the fix diff). A leg publishes everything between the
first and the last station zone it touches, and an interpolated tick counts as a
touch.** `SPEC.md` F5 ("a leg keeps all ticks of its range, slow ones included"), F6
steps 1 and 2, F8; `ends.py` `clip`. Ticket 0021 item 4 knows the walk to the next
station and calls it "no home is exposed". Two cases below go further.

- No usable fix after getting off, then a fix beside any track. Hof HaCarmel to Kiryat
  Haim by train, 10 min with the phone in a bag, then at home 40 m from the track past
  Kiryat Motzkin: a ride to `kiryat-motzkin` with 42 interpolated samples from the walk.
  Mirror: a ride from `kiryat-motzkin`. Savidor, 7 min in a taxi without a fix, home
  60 m from the Ayalon line at Holon: a ride Herzliya to `holon-junction` with 67
  interpolated samples through HaShalom and HaHagana. The rider never went to those
  stations and the server's C1 to C4 as the plan words them would pass the rides.
- A break of journey. Hof HaCarmel to Binyamina, a walk 500 m past the zone end beside
  the track, 5, 12 or 25 min there, back, the next train to Hadera West: one ride that
  holds 60, 144 or 300 gps samples at coast m 71700 and 289 walk samples. Indoors
  125 m from the track (accuracy 30, class no fix): 144 interpolated samples at the
  same point. The published ride shows where the rider stayed. The stop split does not
  apply because not every fix lies in the station zone.
- Known from ticket 0021 item 4, confirmed: off at Kiryat Haim and on along the track
  at 1.4, 3.5 or 6 m/s gives a ride to `kiryat-motzkin` with 87, 35 or 20 samples of
  the walk, run or bike; Savidor to HaShalom on foot gives 55. A home between the two
  zones with 35 m of GPS noise gives 191 samples at the home (none at 15 and 25 m).

Every invariant passes on all of these. The model's own checks do not: see ticket 0023
below. A rule that ends a leg at its last moving fix and starts it at its first
(ticket 0021 item 4) removes the first and third group. The break of journey needs one
more rule, such as dropping the ticks between two moving groups when the stretch lasts
more than a set time and holds a tick outside every station zone. Both change expected
outputs, so they belong before the platform ports are final.

R2. **Ticket 0023 (NI-4 fails on p00119): the property is right and the ride is
wrong.** Reproduced: seed 9219000, journey Navon to Ben Gurion Airport. The last train
fix is tick 307 at the airport platform. Ticks 308 to 338 have no fix (the climb out).
Fix 339, labelled home by the generator, lies 13 m from the Lod line at m 3797, 511 m
past Kfar Chabad's zone. F8 interpolates 308 to 338 along 7.9 km of track at about
50 m/s, ticks 334 to 336 land in Kfar Chabad's zone, and F6 ends the ride there. The
model publishes Navon to `kfar-chabad` with 26 samples from the climb out. Its own
`ground_truth` says "station kfar-chabad not on the journey"; `platform_cases.py` does
not run that check, which is why only NI-4 showed it. NI-4 fails because the ride does
depend on a fix after the end station, the rider's home. Widening the span to fix 339
would make the property pass and hide that. Do not add p00119 as a fixture with this
output. On 600 fresh traces (seed bases 9,100,000 and 7,300,000, 276 with a ride) this
is the one failure of ground truth and NI-4. It is the first group of R1.

R3. **Should-fix. F7 takes any motion of 8 m/s or more for the train.** After the
train to Paatei Modiin and 80 s in the zone:
- A bus at 9, 12 or 16 m/s along the track and on above the tunnel, the rider gets off
  at m 5600 and walks away: F7 fit, a ride to `modiin-center` with 95, 76 or 62
  off-train samples. At 7.5 m/s the ride ends at Paatei Modiin. Same class as the car
  of plan section 4; no place is shown.
- A car at 9 or 12 m/s whose fix is lost at speed (m 3000, 4000 or 4500, then 900 s
  without a fix), or that turns off at speed and parks 126 m from the track with
  accuracy 30: F7 profile, a ride to `modiin-center` whose last gps sample is within
  56 m of the place the car left the corridor. With 20 s of parked fixes the ride ends
  at Paatei Modiin. This needs a fix lost while moving, so I rate it below R1.

R4. **Should-fix. Five mutants of the new rules.** 13 one-line mutants: pytest catches
8. Only the full `--check` catches "tail check on the last fix only" and "arrival
heading from the group that starts at G". Nothing catches "zone rule checks F only,
not the path", "departure heading from the group that ends at G" and "derived speed
over 5 s, not the real gap". Add edge cases; run `ground_truth` and NI-4 in
`platform_cases.py`.

R5. **Notes.**
- A car on the real Ayalon and Highway 1 (OpenStreetMap geometry, 63.6 km, Glilot to
  Jerusalem and back, 27 and 15 m/s, accuracy 8 and 40): no ride. 158 of 471 ticks are
  within 100 m of a track. The Ayalon part (University to HaHagana) comes out
  `too_short`; a longer drive inside the corridor would be the known car ride.
- Train to the airport, then a bus on Highway 1 to Jerusalem or back to Tel Aviv: the
  road passes 619 m from the station, the run ends, no bus sample is kept.
- A train that stands 300 s in Tunnel 3, or runs at 22 m/s inside it: the ride holds
  only on-train ticks, at wrong tunnel positions, and the last ticks are dropped.
- 20 m/s before Tunnel 3 and 44 m/s inside: 52 samples taken while leaving Navon are
  published at tunnel positions (fit), 78 when the rider then walks above the tunnel
  (profile). Positions are made up, so no place is shown; the radio data is wrong.
- F7 cannot reach Navon from before Tunnel 1: the last possible fix there is 20,966 m
  from the station and `f7_max_track_m` is 20,000. Without a fix in the 168 m or 293 m
  gap between Tunnels 1, 2 and 3 the airport to Navon stretch gives no ride. Check it
  on the first Jerusalem ride.
- Two dead-reckoned fixes 200 m off the line inside Tunnel 3 (accuracy 30) drop the
  airport to Navon ride (ticket 0021 item 6).

### Not checked

The Android and iOS filters, the server checks (C1 to C4 were read in the plan, not
run), device behaviour, and how often a phone loses its fix for minutes after a ride.
The first review's 68 mutants were not rerun.

## Re-check 2 (2026-12-22)

Reviewer: Fable 5.2, high effort, fresh. Scope: `git diff f7648b7^1 f7648b7`.
Scratch copy of HEAD f7648b7 in `/tmp/w04recheck2` (scripts in `scripts`): 660 of 660
tests pass, `make_fixtures --check` matches 621 files. About 350 new traces on the real
bundle; the named ones also ran on the model before the round.

Verdict: blocker R1 is fixed. No new blocker. The price is honest rides: one slow
moment outside a station costs a stretch, sometimes the whole ride (N1).
Two older defects stop `gen.platform_cases` on fresh seeds (N4).

### Blocker R1

Fixed. A ride ends only at a zone that a real fix of its leg touched, and the leg
reaches that fix only through steps at 8 m/s or more, or of at most 15 s inside one
station. No off-train sample in:

| New trace | Traces | Result |
|---|---|---|
| Platform 20 or 480 s at Binyamina, slow walk out, 900 s at a home up to 1,425 m past the zone; 2 with a car afterwards | 14 | ends at Binyamina |
| Bus from the Kiryat Haim zone with a bus stop or 6 m/s between the zones | 4 | ends at Kiryat Haim |
| Car crawling out of the Savidor zone, then 22 m/s on the Ayalon | 2 | ends at Savidor |
| Light rail at 5 to 14 m/s above Tunnel 4 after Navon | 9 | Airport to Navon |
| GPS jitter of 25 to 60 m with made-up speeds at Kiryat Haim | 240 | ends at Kiryat Haim |
| 240 to 900 s without a fix, then a car outside every zone | 3 | ends at Savidor |
| Walk past the Binyamina zone, a stay, the train back | 2 | two rides |
| Phone left on the train past the rider's station | 1 | train samples only |

### Still published, no worse than before the round

A vehicle that reaches another station zone at 8 m/s or more on every step (plan
section 4, "what F6 does not solve"): a bus from inside the Kiryat Haim zone through
Motzkin's, 16 off-train samples, 118 after a 540 s wait in the zone; a car from inside
the Savidor zone on the Ayalon, 102; 240 or 600 s without a fix after Savidor, then
car fixes at speed inside the HaHagana or Holon zone, 48 or 120 interpolated samples
(R1's taxi, fix back 30 s earlier).

### Findings

N1. **Should-fix, data loss. Five seconds below 8 m/s outside a station zone cut the
ride.** The model before the round kept every ride below whole.
- Hof HaCarmel to Hadera West at 36 m/s, 258 samples: a 20 s signal stop between
  Atlit and Binyamina, or 7.5 m/s for 300 m, gives no ride (both pieces `too_short`).
  At 30 m/s: two rides, 137 of 301 samples.
- No ride at all: Airport to Navon and back with a 60 s stop or 6 m/s for 300 m
  (`one_station` twice); Netanya to Hadera West likewise.
- Hof HaCarmel to Navon, 867 samples: 6 m/s for 300 m after the airport ends the ride
  at the airport (621). 25 s without a fix at every station stop: three rides, 620.

The generator has no signal stops, so the report's 149 to 130 understates it.
Proposed, with its own grid: keep a slow stretch when none of its fixes
and neither neighbouring moving fix is in a station zone (nobody leaves a train
there), and a slow tail into the first zone after a moving fix outside every zone.

N2. **Should-fix, privacy, not new. A stay inside a station zone in mid-ride is
published.** Home inside the Kiryat Haim zone (m 21100, 60 m from the track), 240 s
there, then a car at 12 m/s through Motzkin's zone: a ride to Kiryat Motzkin with 48
gps samples at m 21100. `f5_station_stop_split_s` at about 180 (now 600) removes it.

N3. **Should-fix. A step without a fix is a train step whenever its average is 8 m/s.**
Binyamina, 300 or 600 s indoors without a fix, the next train first seen 5 to 13 km
on: one ride with 60 or 120 interpolated samples from the stay, positions made up.
SPEC F5 step 3 says "never published": correct it, or cap such a step on open track.

N4. **Should-fix, both older than this round. `gen.platform_cases` stops on fresh
seeds:** both bases tried here and the two seeds the Android port found. The model
before the round gives the same rides. Two causes:
- Twin ids. `hamifratz-central` (coast) and `hamifratz-central-emek` (emek) are one
  place, the only such pair. Seed 21720000: the train arrives on emek, 35 s on foot
  at the platform, then a car whose first fixes at 14 m/s snap to coast inside the
  twin's zone. F6 ends the ride at the twin and keeps the arrival zone: 7 walk
  samples at emek m 206. Up to 10 min on foot inside that zone can be published this
  way, nothing outside it. Seed 31676000 (base 31400000, case 276): same ids, train
  samples only. Fix: one station id with two `on` entries, as Lod has.
- Line sign. `_advance` signs a line at its first use in the run, from the last piece
  of the step. When the fix before a junction is snapped past it (7 m at ayalon and
  rehovot, seed 64808000, base 64800000 case 8; 301 m at coast and karmiel, seed
  14488000), the step back flips the sign and the junction becomes a reversal split.
  That depends on fixes long before the leg, so NI-4 fails; all samples are train. It
  loses honest rides too: the return trip of 14488000 recorded alone gives no ride.

Neither is a privacy blocker. Both change expected outputs: fix before the ports are
final.

### Not checked

The Android and iOS filters, the server checks, real devices, mutants.
