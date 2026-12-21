# 0005: W09 review should-fix items 1 to 6 (Android recorder lifecycle)

Status: open. Fix after W10 and W13 merge (they edit nearby files).

## Symptom and evidence
docs/reviews/W09-review.md, should-fix 1 to 6:
1. Recording that ends on tick 0 (low battery) leaves the service foreground with the
   wake lock held (RecorderService.kt:84-93).
2. Cancelled start() leaves status at Starting, so Start stays disabled
   (RecordingManager.kt:64, 91-94).
3. Uncaught finishRecording failure in a finally block crashes the app
   (RecordingManager.kt:132-139).
4. Unguarded startForeground, and a stop path without startForeground
   (RecorderService.kt:49-60).
5. Raw GPS purge runs only at process start; the 7 day promise fails if the app is
   never opened.
6. Purge keyed on wall clock can delete a fresh ride when the phone date is wrong
   (RecorderDao.kt:59-69).

## Why it matters
1 to 4 are crashes or stuck states on a real ride; 5 and 6 break a privacy promise
or lose data.

## Scope to decide
Fix all six with tests in one small fix run.
