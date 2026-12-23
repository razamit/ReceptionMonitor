# W24 re-check of the fix round: statistics, staging, weekly release

Reviewer: Fable 5.2, high effort, 2026-12-23. Code: branch `fix2-w24-release` at bebd9b4.
Looked at: commit 873a3e2 (S1) and `git diff 820d4ee..bebd9b4` (S2a, S2b, S3), not the
whole unit. The reviewer wrote none of it. Experiments ran in this worktree against the
local Supabase stack only.

Status: IN PROGRESS. Suites done. Sections marked "pending" wait for a run.

## Verdict

Pending the last runs. See "Findings".

## Suites (run once)

```
supabase db reset && supabase test db                                   # Files=13, Tests=428, PASS
cd tools/ingest_ref && .venv/bin/python -m pytest -q tests              # 123 passed
cd tools/export && ../ingest_ref/.venv/bin/python -m pytest -q tests    # 52 passed in 360 s
```

## Findings

Pending.

## Checked, by finding of the first review

Pending.

## Not checked

Pending.
