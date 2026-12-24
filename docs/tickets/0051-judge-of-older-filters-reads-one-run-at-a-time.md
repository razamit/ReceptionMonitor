# 0051: the judge of the older filters looks for a stay in one run at a time

Status: open. Owner: the harness of the server re-check (ticket 0025).
Source: docs/reviews/W0025-review-legs.md, finding 4 (branch review-w0025-legs). A note, not a fault of the server.

## Symptom
The mode `prefix` uploads rides of older privacy filters and judges each ride the database takes with predicates of its own
(`supabase/harness/older_predicates.py`). `Seen.stay` looks for a stay of more than 180 s in a station zone. It goes over
`Seen.stretches`, which end where a run of on fixes ends. So a stay that is spread over two runs is not found.

## Evidence
Seen by the reviewer on a ride made by hand; not run again for this ticket. Stored recording `g0190`: today's filter makes two rides,
to Sderot and from Sderot, 1,700 s apart. Between them lie 43 on fixes, all in Sderot's zone, in two runs. A ride made from both rides and
those 43 fixes holds fixes in one zone 1,690 s apart with no moving fix between. F5 rule 2 condemns that; `look` condemns
nothing, because each run holds less than 180 s in the zone.

## Why it matters
No stored filter makes such a ride, since a leg stays inside one run. If an older filter did and the database took the ride, `prefix` would
print it under "not condemned" and would not count it as a failure.

## Scope to decide
- Let `stay` go over the fixes of the whole ride, and end a stay at a moving fix and not at the end of a run. Then run `prefix` again.
- Or leave it, and say in `older_predicates.py` that a ride over two runs is not judged for a stay.
