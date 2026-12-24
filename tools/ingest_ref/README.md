# Ingest reference model

A plain Python model of plan section 5 (ride states, server checks C1 to C5 and C7, the ingest
function's limits) and the publication and client queue rules of sections 2 and 4,
written for clarity, not speed. W06, W07, W12, W21 and W24 are tested against it with
the fixtures in `schema/fixtures/ingest/` and with cases generated from the same seeds.
The geometry, distance formula and station zones come from `tools/privacy_ref`.

```
cd tools/ingest_ref
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q tests                 # model tests
.venv/bin/python -m ingest_gen.make_fixtures        # regenerate schema/fixtures/ingest/
```

- `ingest_ref/model.py`: the interface, `Model.apply(event)` and `Model.snapshot(view)`.
- `ingest_ref/server.py`: ride states (RPC level). `checks.py`: C1 to C5 and C7,
  with the rules of the re-check in `recheck_*.py`. `schema.py`: v1
  schemas. `admission.py` (inside ingest_chunk, W06): breaker, rides per address,
  budgets. `gate.py` (the function, W07): request limit, payload cap.
- `ingest_ref/publication.py`: nightly staging and the weekly release.
- `ingest_ref/client.py`, `scripts.py`: the phone's upload queue and the script runner.
- `ingest_ref/concurrency.py`: every serial order of a group of concurrent calls.
- `ingest_gen/`: seeded rides, mutations, sequences, limits, histories, client scripts,
  concurrency groups and the fixture writer.
