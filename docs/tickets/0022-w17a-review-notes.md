# 0022 W17a review notes left after the fix round

Status: open. Filed 2026-12-22 from docs/reviews/W17a-review.md, notes 11, 12, 14 and
15, and two checks only a real phone can do. The fix round (docs/reports/W17a.md, "Fix
round") fixed all nine should-fix findings, note 10 (guide gaps) and note 13 (clipData).

## Symptom

- Note 11, RTL: the three GPS lines in `res/values/strings.xml` start with Latin "GPS",
  so Compose may lay the Hebrew sentence out left to right. Start them with a Hebrew
  word or U+200F. Not seen on a screen.
- Note 12: elapsed time and fix age refresh once per tick (5 s).
- Note 14: `ui/RideListViewModel.kt`: if summarising throws (store errors), the row
  shows "filter running" forever and the filter re-runs on every list emission.
- Note 15: `StartRideCoordinator.prompt` is lost on rotation; `AppRoot` has no
  `BackHandler` on the policy page.
- Device check: the "don't ask again" detection (a denial within 300 ms with the
  rationale flag false) and the Approximate to Precise upgrade path need one check on a
  real phone, Android 11 and later.
- Device check: the auto-end notification (channel "recording_ended", high importance)
  and the red card on the Ride tab have only been checked by build and unit tests.

## Evidence

docs/reviews/W17a-review.md, notes 11 to 15 and should-fix 8.

## Why it matters

None of these loses a ride. RTL and the list row are what the owner sees; the
permission path decides whether a rider ends up on the settings page by mistake.

## Scope to decide

Fold the UI items into W15/W17 with the Paper designs; run the two device checks on the
first field ride or the next one.
