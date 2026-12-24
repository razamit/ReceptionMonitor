# 0025: Server re-check (C3 with F7) after the W04 second fix round

Status: open. Built and compared on branch `w0025-server-recheck`, not merged; the full review is running.
Owner: package W0025.
Source: docs/reviews/W06-review.md findings 3 and 4 (left out of the W06 fix round on
purpose: the spec was still changing on branch `fix2-w04-legs`, merged to main as
f7648b7 while the fix round ran).

## State on 2026-12-24
Plan: docs/plans/2026-12-23-server-recheck.md. Report: docs/reports/W0025.md. "Symptom" and "What the server must
follow" below are the ticket as filed, before the third fix round of the leg rule; where they differ, the plan holds.

Built, in the reference model and in SQL (migrations 20261223300000 to 20261223300400):
- Items 1 to 4 are rules A, B, C and E. New beside them: D (a stay of more than 180 s in a station zone), F (interpolated
  samples lie evenly between their neighbours) and G (C7, a slow stretch of more than 600 s), and track stops in C.
- The slacks differ from the ticket. Limits on a time have none, since offsets are floored. A distance has 3 m for
  each position (`position_tol_m`) instead of 10 m.
- "Near" is a relation built from the geometry (`app.station_near`).
- Item 5: the config has these keys and more, equal to params.json. Item 6: `prefix` runs three older filters. Item 7: the
  model in tools/ingest_ref has the same rules.

Compared:
- With the model: 1,000 honest, 3,000 tampered and 1,000 rides of broken filters, no difference. No honest ride was
  refused; 85 were quarantined by C4 (ticket 0049).
- 511 of 511 stored expected rides accepted, 563 of 563 far traces refused.
- Older filters: of 341 rides that break a rule 329 are refused, 12 pass under a stated limit.

Accepted limits: decisions 35 and 36, and "Limit of any server check" in the plan.

Left before this ticket closes:
1. ~~The mutants of stage S8, with tests for the survivors.~~ Done (report, S8-1).
2. The full review and its findings. Both halves are written (branches review-w0025-ends and review-w0025-legs). Their finding on
   the edge of a station zone is ticket 0050: built, compared with the model and reviewed on branch `fix-w0025-zone-edge-sql` (merge after fixes in the text, which are in).
3. The merge to main.
4. ~~The two new reasons for a rejection on the public method page.~~ Read and approved by the owner on 2026-12-24, in `web/src/content/pages`. Not deployed.

Not part of it, in tickets of their own: 0032, 0040, 0042, 0043, 0049, 0051 and 0052.

## Symptom
The server's F7 re-check (`app.filter_recheck_f7`, `app.filter_recheck_ends`,
`app.in_other_zone`; migrations 20261222100700 and 20261222100900) checks necessary
conditions of the first W04 fix round only. Rides the current filter would never produce
are accepted as `processed`:

- F1: a trailing run that ends at a station above ground (a run to Hadera West) passes;
  test 09 even asserts it.
- F2: F seen 600 s after the gps sample before it passes on its derived speed.
- F4: 10 minutes at 1 m/s between two stations, then the train, passes.
- A run to Modiin Center from a ride with a gps sample in Paatei Modiin's zone passes.

## What the server must follow (schema/privacy/SPEC.md on main, f7648b7)
Each is a condition the server can see on the uploaded samples. A failure is C3.

1. F7 target (review finding 3): the end station of a trailing run (start station of a
   leading run) is an underground station, F lies within `f7_max_track_m` [20000] m of
   it by track, and the run advances towards it (track position moves monotonically
   from F to the run's outermost sample in the direction of the station).
2. F7 step 1, chain gap: F comes at most `f4_max_fix_gap_s` [15] s (plus 1 s for floored
   offsets) after the gps sample before it, going inward; a derived speed over a longer
   gap does not count.
3. F5 step 3, train steps: between consecutive gps samples of a ride, every step either
   advances at `f4_min_speed_mps` [8] or more (track distance over seconds, with the
   same slack as today: plus 10 m, minus 1 s), or both samples lie in one station zone
   and are at most 15 s (plus 1 s) apart. Interpolated samples between them are skipped.
4. F7 step 2, station before the target: when a run ends (starts) at a station that has
   a *near* station (today only Modiin Center, with Paatei Modiin), no gps sample of the
   whole ride lies in a zone of that near station. `app.in_other_zone` reads only F and
   the run today. The "near" relation should come from the geometry (a table or a view
   built at import), not a list in SQL.
5. `app.config.filter_recheck` gains `f4_max_fix_gap_s` (15) and `f7_max_track_m` (20000);
   `app.require_config()` lists them; `run_privacy_fixtures.py config` compares them
   with params.json.
6. `run_privacy_fixtures.py prefix` gains the filter before the second fix round
   (tools/privacy_ref at 60ffd50^ or f7648b7^1) as a second baseline, and the expected
   mode is rerun on the new privacy fixtures of main (the W06 fix round ran on the
   fixtures of 6bba5dd).
7. The reference model (tools/ingest_ref checks.py) gets the same rules, or a note that
   its random rides carry no extrapolated samples and stay out of these rules.

Not visible to the server, so not checked: F6 "touches" (gps or extension tick, never an
interpolated one), off fixes, the leg's moving groups and G, and the F7 stretch's end.

## Evidence
docs/reviews/W06-review.md, fault injection F1 to F6; SPEC.md on main lines 174 to 300
(F4, F5 step 3, F7 steps 1 to 3); docs/reports/W04.md "Changes the platform filters must
follow, second round".

## Why it matters
Threat T6 (off-track or off-train data from a modified client) relies on the re-check.
Every gap here lets a modified client publish a walk, a taxi or a stop at another station
as a train ride. An honest phone never sends these rides, so the risk is tampering only.

## Scope to decide
Build items 1 to 6 in one package with pgTAP per rule and a run of all privacy fixtures
of main (expected, raw, prefix). Decide item 7 with the model owner.
