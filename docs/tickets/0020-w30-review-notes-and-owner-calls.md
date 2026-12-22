# 0020 W30 review notes and one owner call

Status: open. Filed 2026-12-22 from docs/reviews/W30-review.md, blocker 4 (plan change
for the owner) and notes 12 to 17. The fix round (docs/reports/W30.md, "Fix round")
fixed the four blockers and all seven should-fix findings; these items are left.

## Symptom

- Owner call, small pair rule. The model now follows the plan text: a ride is held
  when its station pair has under 5 rides in its own batch, decided once. A batch of 5
  late uploads on one pair still goes out as (pair, week) cells of 1 or 2 rides when
  the rides happened in different weeks. The reviewer recommends counting per pair and
  public period instead. That is a plan change.
- Note 12: the replay hash is freed when the original ride is deleted, so an exact copy
  of a deleted released ride is accepted (`tests/test_states.py` asserts this today).
- Note 13: in `admission.py`, unattested pressure ignores total use. With 65 attested
  and 5 unattested rides, an attested phone gets 2 a day and an unattested one 6.
- Note 14: archive bytes are checked with chunk 0's size only, so admitted rides can
  overshoot the share.
- Note 15: the purge RPC of plan section 5 is not modelled; what a purged phone sees is
  undefined.
- Note 16: "clock jumps change nothing" needs a queue clock that survives a reboot. The
  scripts model app kills only, and INTERFACE.md does not name the clock.
- Note 17: W05 `rides` has no `period` column, and the public record has no route. W24
  also needs a column for the small pair decision (`period_rule`).
- W06 and W07 briefs: the reviewer asked that both briefs say admission runs inside
  `ingest_chunk` with `p_addr_key`, `p_attested` and `p_gzip_bytes`. INTERFACE.md
  section 1 ("Who owns which check") now says so; the briefs were not edited.

## Evidence

docs/reviews/W30-review.md, blocker 4 and notes 12 to 17.

## Why it matters

The small pair rule and the replay hash are privacy and data quality choices that W24
and W06 will copy from the model. Notes 13 and 14 decide who gets in on a busy day. A
purged or rebooted phone needs a defined behaviour before W12 and W21 ship.

## Scope to decide

- Owner: per pair and batch (plan text, now modelled) or per pair and public period.
- Notes 12 to 15: model first, at W28 (limits) or before W06 S3 (replay, purge).
- Note 16: pick the clock in W12 and W21 and add a reboot step to the scripts.
- Note 17 and the briefs: the conductor, before W06 S1 fixes its RPC signature.

## Added by the W30 re-check (2026-12-22), for W24
The small pair decision freezes at the first due run even when nothing is released.
Probed: 5 rides decided `week`, 3 deleted, a (pair, week) cell of 2 goes public. W24
must re-check the cell size at release time (after deletions), with a test.
