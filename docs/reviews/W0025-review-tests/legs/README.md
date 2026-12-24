# Tests of the W0025 review, half two (rules C, D, F, G)

All of them read a local database with the W0025 migrations on port 56622 (`DSN` in `geo.py`) and
change nothing in it. Run them from this folder with the Python of `tools/ingest_ref/.venv`.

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
