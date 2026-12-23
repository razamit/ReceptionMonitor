# Export jobs (W24)

`nightly` stages finished rides in the private store and removes files of deleted rides.
`weekly` releases one batch and writes the public files of `schema/public/v1`. What each
does, step by step, is in the docstrings of `export/nightly.py` and `export/weekly.py`.

```
cd tools/export
python -m export nightly --private DIR --public DIR
python -m export weekly  --private DIR --public DIR
```

- `RM_DB_URL` (privileged) and `RM_EXPORTER_DB_URL` (role exporter) default to the local
  Supabase stack. A database on another machine is refused without `--r2`, which is a stub
  until the accounts exist.
- The exporter password needs the same care as `RM_DB_URL`: that login reads the samples of
  every ride that waits for staging, beside its ride ID, within a day of upload. In
  production both addresses live only in the GitHub Environment `export`.
- `requirements.txt` is what the two workflows install: the driver alone, pinned by hash
  for Python 3.12 (its first lines say how to write it again). The tests use
  `requirements-test.txt`.
- Output is one fixed line. No ride ID, count or database message, because the logs of the
  public repo are public. `--verbose` prints tracebacks, for local runs only.
- Before the first release there is no `index.json`. The other files exist and are empty.

Tests need the local stack and empty its ride tables. They use the environment of
`tools/ingest_ref` with `requirements-test.txt` from here, and the W30 model. CI runs them
in the job "Export jobs and reference model"; there a missing database is an error, not a
skip:

```
../ingest_ref/.venv/bin/python -m pytest -q tests                        # 3 histories of each kind
RM_REPLAY_HISTORIES=20 RM_REPLAY_SEED=100 ... -m pytest -q tests/test_replay.py
../ingest_ref/.venv/bin/python tests/seed_export.py --out /tmp/rm-export  # generated rides, real jobs
```

The website on such an export: `web/playwright.export.config.ts`.
