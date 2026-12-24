# Privacy filter fixtures

The shared fixture set for the privacy filter (`schema/privacy/SPEC.md`). The Android
filter (W11) and the iOS filter (W19) must give the expected result for every case.
Written by the reference model; never edit by hand:

```
cd tools/privacy_ref
.venv/bin/python -m gen.make_fixtures            # write
.venv/bin/python -m gen.make_fixtures --check    # compare with the files here
```

- `manifest.json`: filter, params and geometry versions, the case list, and the rule
  coverage of the generated cases (traces that hit each rule's pass and fail outcome).
- `cases/gNNNN.json`: seeded random traces on the phone bundle of the geometry version
  in the manifest (`schema/geometry/<geom_version>/phone_bundle.json`). The last 20, from
  `g0300`, are journeys to or from Jerusalem Navon with no fix for the last (or first) 16 to
  17 km, most of them with a long F7 run (part `long_run:arrive` or `long_run:leave`).
- `cases/e-<rule>-<name>-<under|over>.json`: exact threshold cases, one just under and
  one just over each threshold, on a synthetic track.
- `cases/e-<rule>-<name>-at.json`: cases exactly on a threshold, on the equator bundles
  `synthetic.eq1` to `eq4`, where the distance formula is exact (SPEC.md section 5,
  "Exact cases"). Evaluate the formulas in the order SPEC.md writes them.
- `cases/e-f7-profile_over_junction_<below|above>_<arrive|leave>-over.json`: an F7 run from one line
  over a junction to an underground station on another, on `synthetic.4`
  (`tools/privacy_ref/privacy_ref/edge_round5.py`).
- `cases/e-real-<name>.json`: hand-made rides on the real phone bundle (`case.geometry`
  is the geometry version, `case.side` is `real`): a rider who leaves the train near an
  underground station, walks above a tunnel, or has iOS speeds missing.
- `cases/e-trackstop-<name>.json`: hand-made rides on the real phone bundle with a stop or
  a crawl on open track (F5 step 3, track stop), which must stay whole; the controls that
  must still be cut (600 s, a crawl over a junction, a home inside a station zone); and
  the generated traces of ticket 0024.
- `cases/e-stationstay-<name>.json`: a stay off the train in the zone of a station on the way
  (F5 rule 2): the moving fix before or after it lies outside the zone, fixes that jump, a
  walk between two platforms, a car that stands several times. `residual-*` and
  `break-120s-*` hold the stay in the ride on purpose.
- `cases/e-mutant-<name>.json`: rides that a filter with one small mistake gets wrong while it
  passes every other case (`tools/privacy_ref/gen/edge_mutants.py` says which mistake each one
  shows). Three of them, `e-mutant-airport-*`, differ only in `f7_start` and `f7_end`.
- `cases/e-f7run-*.json`: F7 runs of 16 to 17 km to and from Jerusalem Navon at 16, 19, 25 and
  40 m/s, with Stop on arrival and Start at departure (`fit`), and two runs shorter than the
  braking distance (ticket 0036). `cases/e-zone-end-*.json`: two rides past Rosh HaAyin North
  that a filter cuts in two when it rounds zone ends or reads geometry 2026-12-20.2
  (`tools/privacy_ref/gen/edge_f7_run.py`).
- `cases/e-turntie-*.json`: a turn-around whose last two fast fixes lie at one place, then 1,800 s
  at a home in another station's zone, none of it published (F5 rule 1); `*-one-fix-past-the-end`
  and `*-no-repeated-fix` are the controls. In `nahariya-way-back-starts-past-the-end` and
  `nahariya-second-visit-past-the-end` the way back starts with fast fixes at the same place: a
  filter in which the latest fix wins a tie fails them. `cases/e-line-end-*.json`: a tick placed past a
  line's end, before the junction (SPEC.md, "Position to coordinates"). Both from
  `tools/privacy_ref/gen/edge_turn_tie.py` and `edge_line_end.py`.
- `cases/e-stationclip-*.json`: F7 names a station that the leg has fixes in (the phone missed the
  ticks before the stop or after the start), so the ride is cut at those fixes
  (`tools/privacy_ref/gen/edge_station_clip.py`). The two `seed-*` cases are rides that a filter which cuts
  beside the extension tick drops. In `far-before-the-zone-arrive` the last station moves inward after
  F7 named it (ticket 0046).
- `cases/e-f7-mean_speed_added_in_tick_order_*`, `e-f7-tunnel_lengths_added_in_bundle_order-over` (on
  `synthetic.eq11`), `e-f5-junction_sign_*` (on `synthetic.5`) and `e-f10-too_long_and_too_short-over`: the order of
  a sum, the latitude of the junction sign, and which outcome wins (`privacy_ref/edge_round6.py`).
- `cases/e-junction-*.json`: rides over junctions where two lines run side by side (ticket
  0028): clean rides on whole routes and the three seeds that failed NI-4.
- `cases/e-trackwalk-<NNN>-<station>-<kind>-v<speed>-<seconds>s-<metres>m.json`: a train to
  a station, then a walk beside the track, with a car or the next train after it in most
  kinds. Every 23rd trace of the walk grid (`gen/edge_track_walk.py`, which lists the
  kinds). No walk sample outside a station zone may be published.
- `geometry/synthetic.N.json`, `geometry/synthetic.eqN.json`: the synthetic bundles the
  edge cases name in `case.geometry`. Same format as the phone bundle.

## Case file

```
{
"case": {"case_id", "kind": "generated"|"edge", "geometry", "seed"?, "parts"?, "rule"?, "side"?, "rules_hit"?},
"recording": {"filter_version", "geom_version", "wall_ms_at_t0", "ticks": [ one array per line ]},
"expected": {"status", "error"?, "legs": [...], "rides": [ {..., "samples": [ one array per line ]} ]}
}
```

A tick is `[t_ms]` without a fix, or
`[t_ms, lat, lon, acc_m, fix_t_ms, speed_mps, mock]`, where `speed_mps` null means the
field was absent. Corrupt cases (F11) may hold null or non-whole values on purpose.

A sample is `[tick, t_offset_s, lat, lon, loc_source, line, m, accuracy_m, speed_mps]`;
`line` and `m` (chainage, 2 decimals) are for debugging and are not uploaded;
`accuracy_m` and `speed_mps` are null when the sample has none.

Load the bundle named by `case.geometry` (the file in `geometry/` when there is one, else
`schema/geometry/<geometry>/phone_bundle.json`) and run the filter with
`schema/params.json`.

## Passing a case (SPEC.md section 5)

Equal: `status` (and `error` when `error`), each leg's `first_tick`, `last_tick`,
`outcome` and `f7_start` / `f7_end`, each ride's `from_station`, `to_station`,
`started_hour`, `duration_s`, `sample_count`, and each sample's `tick`, `t_offset_s`,
`loc_source`, `accuracy_m` and `speed_mps`. Within 0.00001 degrees: `lat`, `lon`.
Within 0.1 m: `lateral_p50_m`, `lateral_p90_m`.

Generated cases keep a margin on every threshold: a trace whose result changes when all
thresholds move by 0.05 m, 0.002 s or 0.002 m/s is redrawn. Positions near a station
zone end carry no such margin; the zone ends come from the bundle.
