# 0023: NI-4 property fails on an interpolated station visit (model and spec)

Status: open until the platforms port the second W04 fix round. Owner: W04.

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

## Correction (second W04 fix round, 2026-12-22)
The note above is wrong: NI-4 was right and the filter output was wrong. The ride on
p00119 ended at Kfar Chabad, a station the rider never reached, with 26 interpolated
samples from the climb out, because an interpolated tick counted as a station touch
and the leg ran on to a home fix beside the Lod line (re-check R2). Widening the span
to that fix would have hidden it. Fixed in the rule, not the property: legs now end at
their last moving fix and only real fixes touch a station (SPEC F5 step 3, F6). The
ride now ends at Ben Gurion Airport. NI-4's span moved to the leg's range for another
reason, given in SPEC section 5 and docs/reports/W04.md, "Second fix round".

## S4 rerun (2026-12-22)
`gen/platform_cases.py` on seed bases 9,100,000, 52,300,000 and 77,700,000: 500 of 500
each with invariants, ground truth and NI-4, after NI-4's span was widened over F5 splits
and back to F8a's line memory start (SPEC section 5; the leg range alone failed seeds
9120000 and 77735000 with correct rides). The old draws of p00119, p00182, p00267 and
p00497 pass too.

## Scope left
p00119 is an edge fixture (`e-recheck-p00119-navon-airport-then-home-on-lod-line`).
Rerun NI-4 on both platforms after they port the round; recheck the Android seeds
p00182, p00267 and p00497 with `gen/platform_cases.py`.
