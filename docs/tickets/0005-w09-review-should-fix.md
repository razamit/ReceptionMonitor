# 0005: W09 review should-fix items 1 to 6 (Android recorder lifecycle)

Status: closed (branch fix-android-lifecycle), except the daily job of item 5, now ticket 0012.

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

## Fixed (branch fix-android-lifecycle)

1. `RecorderService.handleStart` sets `sawRecording` once `start()` returns and leaves the
   foreground when the status is already Idle. Test:
   `RecorderServiceTest.recordingThatEndsAtTickZeroLeavesTheForeground` (battery 5 percent).
2. `RecordingManager.start` runs its body in `NonCancellable` once past the wait for an
   ending recording, so the status is never left at Starting; `onDestroy` also stops a
   Starting recorder. Test: `RecordingManagerTest.cancelledStartDoesNotLeaveStarting`.
3. `finishRecording` and the purge are caught in both end paths and passed to a new
   `onError` hook (AppContainer logs it); the app scope has a `CoroutineExceptionHandler`.
   Tests: `storeFailureOnFinishDoesNotThrow`, `storeFailureWhenTheSessionEndsByItselfDoesNotThrow`.
4. `startForeground` is wrapped; on a `RuntimeException` the manager records
   `Idle(ERROR)` (`startRefused()`) and the service stops. The no-permission path records the
   same and documents that `RecorderLauncher.start` keeps it unreachable. `handleStop` stops
   the service only when the status is Idle (note 7). Test:
   `startWithoutPermissionRecordsAnError`. The refused `startForeground` itself is not
   reproducible in Robolectric.
5. Purge at the end of every recording. Test: `everyRecordingEndPurgesOldTicks`. The daily
   WorkManager job is ticket 0012.
6. The purge needs an end time on or after 2026-01-01 (`RideStore.MIN_PLAUSIBLE_WALL_MS`),
   end and start before the cutoff; no purge when the phone's date is before that floor,
   or (at the end of a ride) when wall and monotonic time parted by more than 1 hour in
   the ride. Tests: `RoomRideStoreTest.purgeKeepsRidesWithImplausibleDates`,
   `RecordingManagerTest.noPurgeWithAnImplausibleOrJumpingWallClock`. Left open: a date set
   far ahead between rides, then a process start, can still purge a ride not yet uploaded;
   the W11 processed flag closes that (ticket 0012).
