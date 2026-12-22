# 0023: NI-4 property fails on an interpolated station visit (model and spec)

Status: open. Owner: W04 (spec section 5 and tools/privacy_ref `_cut_span`).

## Symptom
The NI-4 property fails on generated rides `p00119` (iOS, seed base 9,100,000) and `p00182`, `p00267`, `p00497` (Android, seeds 52300000 and 77700000) in both the
iOS port and the reference model's own `properties.ni4`. The NI-4 span misses fix 339,
which bounds an interpolated station visit (Kfar Chabad, ticks 334 to 336).

## Evidence
docs/reports/W19.md, "Port of W04 fix round".

## Why it matters
The filter output is right (it matches the model); the property definition is wrong,
so property runs with `PRIVACY_PROPERTY_DIR` set can fail on such draws, and CI nightly
runs would be flaky.

## Scope to decide
Fix the span definition in SPEC section 5 and `_cut_span`, add p00119 as an edge
fixture, rerun NI-4 on both platforms.
