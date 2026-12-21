# 0011: Android must not count unconfirmed upload bytes (W13 parity)

Status: open. For W13 (android/core-nettest), before field ride 1 if possible.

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
