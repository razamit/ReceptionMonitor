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
