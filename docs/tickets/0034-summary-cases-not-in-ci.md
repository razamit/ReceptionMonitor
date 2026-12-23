# 0034: run_summary_cases.py is not in CI

Status: open. Filed with ticket 0027 (docs/reports/T0027.md).

## Symptom

`supabase/harness/run_summary_cases.py` compares ride events, segment rows, ride values and
the public statistics with the reference model on random rides. It runs only when somebody
starts it by hand. `.github/workflows/ci.yml` does not name it.

## Evidence

`grep run_summary_cases .github/workflows/*.yml` finds nothing. The CI job "Database" runs
pgTAP only, and the job "Export jobs and reference model" runs the pytest suites of
`tools/ingest_ref` and `tools/export`.

## Why it matters

The rules for unread samples live twice, in `tools/ingest_ref/ingest_ref/summaries.py` and in
SQL. pgTAP checks chosen rides. The random cases reach the combinations: with one rule
changed on purpose (a dropout made to look past an unread data state) 12 of 60 cases
failed. A later migration that replaces `app.process_ride` or `app.stage_ride` can break a
rule and still pass CI.

## Scope to decide

- Where: a step in the export job, which already has the stack and the Python packages, or
  a job of its own. Run it on a fresh database or after pgTAP, because test 13 of pgTAP file
  04 fails after a harness run.
- How many cases, and whether the seed is fixed. A fixed seed never fails by chance; a seed
  per run finds more. The script prints which case failed, so either can be repeated. The
  time has not been measured on a CI runner.
- Log output: the export job hides assertion values, since they can hold ride IDs. The
  harness prints differences. Its rides are generated, but decide whether the same rule
  holds here.
- The other harnesses in `supabase/harness/` (`run_model_cases.py`, `run_http_cases.py`) are
  not in CI either. Decide them together.
