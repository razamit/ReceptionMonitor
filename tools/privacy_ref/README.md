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
```

- `privacy_ref/geo.py`: distance formula, bundle, track graph, steps.
- `privacy_ref/classify.py`: F11 input checks, F1, F2, F8a line choice, F3 runs, P.
- `privacy_ref/legs.py`: F4 moving groups, F5 legs, station zones.
- `privacy_ref/ends.py`: F7, F8, F6.
- `privacy_ref/model.py`: `filter_recording`, F9, F10, F11.
- `privacy_ref/edge_cases.py`: one case just under and one just over every threshold,
  on the synthetic straight track of `privacy_ref/synth.py`.
- `privacy_ref/properties.py`: invariants and the non-interference replacements.
- `gen/`: the seeded trace generator and the fixture writer.

The geometry version is a parameter: `RM_GEOM_VERSION`, else `schema/geometry/LATEST`.
