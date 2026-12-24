# Tests of the W0025 review, half two (rules C, D, F, G, the finish, the judges)

All of them read a local database with the W0025 migrations on port 56622 (`DSN` in `geo.py`) and
change nothing in it: what they write is rolled back or sits in temp tables. Run them from this folder with the Python of `tools/ingest_ref/.venv`.

| File | What it does |
|---|---|
| `geo.py` | the reviewer's own track graph and zones, read from `app.track`, `app.junctions`, `app.station_lines`; not from the derived relations and not from the model |
| `mymodel.py` | the reviewer's own reading of rules C, D, F and G, brute force, on exact positions |
| `dbrun.py` | sends a ride as `app.ride_position[]` to `app.leg_recheck` and `app.slow_stretch_s` |
| `fuzz.py <seed> <count> <seconds>` | random rides on the coast line, database against `mymodel.py` |
| `s1_rides.py` | the rides of findings 1 and 2 |
| `planted_station_gap.py` | a planted fault in rule C, in a transaction that is rolled back |
| `geocheck.py` | `app.track_step` against the shortest path of `geo.py`, 1,500 pairs per version |
| `zones.py` | the zones of `app.station_lines` against the phone bundle of each version |
| `s2_finish.py [version]` | rides through `rpc.ingest_chunk` and `rpc.finish_ride`, each answer against `schema/v1/response.schema.json`; default version 2026-12-20.1 |
| `s2_version.py` | the same samples with the three geometry versions in the header |
| `s2_paths.py` | empty and tiny rides at the rules, then faults planted before the finish: a rule that answers null, one that raises, a missing config value |
| `twolines_find.py` | finding 3, step 1: every position of 5 decimals that keeps two lines, written to `/tmp/rv-legs/cand.json` |
| `twolines.py <version>` | step 2: how far apart the kept positions lie by track and how the zones see them; writes `/tmp/rv-legs/res.<version>.json` |
| `twolines_phone.py` | step 3: which of them lie on a phone bundle line |
| `s2_junction.py`, `s2_junction2.py`, `s2_junction3.py` | the rides of finding 3 through the RPCs, and finding 1 with the soft check C4 |
| `o1_stored.py [seconds] [shard/shards]` | O1: the stored expected rides through the model's rules with `position_tol_m` as configured and at 0, 1 and 2; no database |
| `o1_honest.py <seed> <count> <seconds>` | O1: the same on random honest rides of the generator |
| `s3_judge_prefix.py`, `s3_slow_end.py` | `older_filters.judge` and `ingest_gen/slow_end.py` on made-up input |
| `s3_predicates.py [seconds]` | `older_predicates.look` on today's rides and on rides joined by hand over a break |
