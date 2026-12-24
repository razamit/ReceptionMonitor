# Privacy filter reference model

A plain Python model of `schema/privacy/SPEC.md`, written for clarity, not speed: brute
force distance to every track segment, no index, no streaming. It writes the expected
output of the shared fixtures in `schema/fixtures/privacy/` and of the generated cases
the platform CI compares against. The Android (W11) and iOS (W19) filters must not port
it; they implement the spec and compare.

```
cd tools/privacy_ref
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q tests          # model tests
.venv/bin/python -m gen.make_fixtures        # regenerate schema/fixtures/privacy/
.venv/bin/python -m gen.make_fixtures --check   # full comparison (about 6 min); CI must run it
```

- `privacy_ref/geo.py`: distance formula, bundle, track graph, steps.
- `privacy_ref/classify.py`: F11 input checks, F1, F2, F8a line choice, F3 runs, P.
- `privacy_ref/legs.py`: F4 moving groups, F5 legs, station zones.
- `privacy_ref/ends.py`: F7, F8, F6.
- `privacy_ref/model.py`: `filter_recording`, F9, F10, F11.
- `privacy_ref/edge_cases.py`: one case just under and one just over every threshold,
  on the synthetic straight track of `privacy_ref/synth.py`.
- `privacy_ref/edge_exact.py`: cases exactly on each threshold (equator bundles, where
  the formula is exact) and cases for rules found unkilled by the review's mutants.
- `privacy_ref/properties.py`: invariants, ground truth, NI-1 to NI-4.
- `gen/`: the seeded trace generator and the fixture writer; `gen/edge_real.py` holds
  hand-made cases on the real bundle, `gen/near_underground.py` the "left the train near
  an underground station" part, `gen/long_run.py` the journeys to and from Navon with a long
  F7 run. `gen/airport_passes.py` draws and checks recordings with F7 at one or both ends of a
  leg around the airport: `python -m gen.airport_passes --count 1500 --seed-base N`.

The geometry version is a parameter: `RM_GEOM_VERSION`, else `schema/geometry/LATEST`.
