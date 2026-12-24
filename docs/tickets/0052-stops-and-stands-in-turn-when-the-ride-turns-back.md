# 0052: stops and stands in turn pass the server check when the ride turns back between them

Status: open, a question to decide. Owner: the server re-check (ticket 0025).
Source: docs/reviews/W0025-fix-review.md, finding 9 (branch review-w0025-fix).

## Symptom
A ride that stops for 470 s, then stands for 175 s at a station's edge, then stops for 470 s again, and so on, passes the
server check when three fast samples go 42 m back and forth between each stop and the next stand. Every stay keeps its own
limit (480 s and 180 s), but nothing limits how many follow each other at nearly the same place.

## Evidence
Seen by the reviewer, not run again for this ticket: 1,760 s within 44 m of track passed, once with every sample 2 m outside the zone and
once with the stands 1 m inside it. The finish accepted the first one. The unchanged filter publishes neither: it splits a leg where two moving groups
differ in direction (SPEC.md F5, rule 1).

`docs/plans/2026-12-23-server-recheck.md` lists that rule under "not visible" in rule C, with the remark that a check gains little, and gives no number. The
same ride passed before the fix of ticket 0050 too.

## Why it matters
It is half an hour at one place in a published ride. But the hops need 42 m in 5 s both ways, which is a vehicle or made-up places. Our own apps
never send it, and a client that makes up its places can send a false train ride just as well.

## Scope to decide
- Leave it, and put the number into the plan's "Limit of any server check".
- Or look for a sign of a reversal that the server can surely see, such as two moving groups on one line in opposite
  directions, and measure it on honest rides first. The samples between the groups may be cut (F6), so a plan has to say why
  no honest ride is refused.
