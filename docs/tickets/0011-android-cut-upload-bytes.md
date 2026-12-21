# 0011: Android must not count unconfirmed upload bytes (W13 parity)

Status: closed (branch fix-android-lifecycle).

## Symptom and evidence
docs/reviews/W20-review.md, blocker 1: a cut upload reported the bytes handed to the
socket as sent. On a 50 kbit/s link the 256 KiB light body fits in the send buffer, the
answer never comes, and `up_kbps` came out near 419 instead of about 50. The iOS fix
round (docs/reports/W20.md, "Fix round") now reports, for any upload the Worker did not
answer with 204: `up_bytes` 0, `up_ms` the time to the cut, no `up_kbps`, plus
`test_err`. The handed over bytes still count for the Budget Manager. Android writes to
a socket the same way and has not been checked.

## Why it matters
It inflates upload speed in exactly the bad coverage the project measures (plan
section 3), and the two platforms would disagree on the same link.

## Scope to decide
Apply the same rule in W13's upload path with a test against a fake server that takes
the body and never answers.

## Fixed (branch fix-android-lifecycle)

`HttpThroughputTester` upload: only a 204 confirms bytes (`X-Received-Bytes`, or the whole
body when the header is missing). Any other end (cut, peer close, failure, 429, 5xx, any
other status) is `Transfer.unconfirmed`: `up_bytes` 0, no `up_kbps`, `up_ms` the time from
the request to the cut or failure, and `test_err` (`cut` when body bytes were handed over,
`timeout` when none were, else the failure). The handed over bytes are in the new
`Transfer.wireBodyBytes`, which the outcome's `wireBytes` uses for the Budget Manager.
This also covers W13 review should-fix 6 (a 429 or 5xx after the full body). Tests in
`HttpThroughputTesterTest`: `anUnansweredUploadReportsNoBytesAndNoKbpsButCountsForTheBudget`
(fake server reads the whole body, never answers), `aStalledUploadIsCutWithoutReportedBytes`,
`aRejectedUploadStillCountsItsBodyForTheBudget` (503, asserts `wireBodyBytes` and `wireBytes`).
