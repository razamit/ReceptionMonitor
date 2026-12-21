# 0006: W18 review should-fix items (iOS recorder) and tick limit on both apps

Status: items 1, 2, 3, 4 and 6 fixed on branch fix-0006-ios (item 4 on iOS and Android,
with tests). Item 5 done in W19 (branch w19-ios-privacy): AppCoordinator passes
`CorridorFixJudge` (F1 and F2 "on") to the recorder; tests in `JudgeTests`.

## Symptom and evidence
docs/reviews/W18-review.md, should-fix 1 to 6:
1. Swipe delete can remove the running recording.
2. Launch recovery can close a recording between create and tick 0.
3. Folders with unreadable meta.json are never purged (breaks the 7 day promise).
4. A full 5 h recording stores 3,601 ticks against the 3,600 limit (check Android
   StopPolicy too).
5. End rules use F1 only; W19 must wire the corridor judge in AppCoordinator before
   any release.
6. File protection set on folders only, not files.

## Why it matters
Data loss, a broken privacy promise, and a schema limit breach on long rides.

## Scope to decide
One small fix run with tests; item 5 belongs to W19.
