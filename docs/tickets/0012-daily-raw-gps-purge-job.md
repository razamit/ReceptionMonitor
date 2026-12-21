# 0012: Daily raw GPS purge job (W09 review should-fix 5, second half)

Status: open. For W11 or W12, before the privacy notice is written.

## Symptom and evidence
docs/reviews/W09-review.md, should-fix 5. Plan section 2 promises that raw GPS ticks are
deleted after 7 days. Since the ticket 0005 fix the purge runs at process start and at the
end of every recording (`RecordingManager.runSession`). A rider who records once and never
opens the app again still keeps that last ride's precise track on the phone until the next
process start.

## Why it matters
It is a privacy notice claim. Without a scheduled purge the notice must say "7 days after
your last use of the app", not "7 days".

## Scope to decide
Add a daily WorkManager job (no network, no charging constraint) that calls
`RecordingManager.housekeeping()`. WorkManager is not a dependency yet. Also decide how
the W11 "processed" flag joins the purge rule (review option one), so a ride the phone
stamped with a far future date is never purged before upload.
