# 0029: a held ride can show the week it was uploaded

Status: open. Owner or conductor call before `EXPORT_ENABLED`. Found in the W24 fix round
(docs/reports/W24.md, "The other public files").

## Symptom

A ride on a rare station pair (under 5 rides in its batch) is held, and its public period is
only the month. In about 4 of 7 months, the held rides of the month's last ISO week come out
one weekly run after the other held rides of that month. Whoever keeps the weekly copies
then knows the upload week of exactly the rides whose week we meant to hide.

## Evidence

`docs/reviews/W24-tests/attack_other_files_diff.py`, line H. The rule is plan section 4 ("waits
for the first release after the calendar month of its receipt has ended") and the code
follows it: `app.weekly_release` lets a held ride go when the month of its batch has ended.
A ride of the last week is not due until Monday plus 14 days, which can be a run later.
Example: April 2027 ends on a Friday. Held rides of the earlier weeks go out on 3 May, those
of the week of 26 April on 10 May.

## Why it matters

The upload is usually on the day of the ride. The month was chosen for these rides because
the week, the pair and the part of the day can point to one commuter.

## Scope to decide

Proposal: a held ride goes out only when every week of its month is due, so all held rides of
a month leave in the same run, at most one week later than today. In SQL, replace
`today >= (app.batch_month(d.received_date) + interval '1 month')::date` by
`app.batch_month(today - 7) > app.batch_month(d.received_date)`; the same line in
`tools/ingest_ref/ingest_ref/publication.py`; new publication fixtures, test 13, a dated note
in the plan. Rides that are staged late, or whose filter version returns, can still come out
alone later; that stays.
