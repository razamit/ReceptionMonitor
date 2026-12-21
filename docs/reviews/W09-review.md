# W09 review: Android recorder core

Reviewer: Fable 5.2, standard review, read only. Scope: `git diff 22f5610^1 22f5610 -- android .github`.
Paths below are under `android/core-recorder/src/main/java/com/rzailabs/receptionmonitor/recorder/`
unless they start with `app/` or `.github/`.

Checks run: `./gradlew test` passed (exit 0, 22 s, 39 of 67 tasks from the build cache, so
part of the result is cached). Everything else is from reading the code. Nothing ran on a
device or emulator, so the Android 14 to 16 foreground service behaviour is judged from
the manifest and code only.

Verdict: 0 blockers, 6 should-fix, 8 notes. The manifest is right for decision 2: service
not exported, type `location`, `FOREGROUND_SERVICE_LOCATION`, fine and coarse, no
background location, started only by `RecorderLauncher.start(activity)`. Tick slots are
anchored to the start on `elapsedRealtime`, so there is no drift. The manager's mutex and
finally-block design holds up.

## Should-fix

1. **Service can miss a recording that ends at once and stay in the foreground.**
   `service/RecorderService.kt:84-93`. The service leaves the foreground only after it
   has seen a `Recording` status (`sawRecording`). StateFlow is conflated and the
   collector runs on the main thread. Failure case: battery under 10 percent, rider
   presses Start. Tick 0 runs immediately on the Default dispatcher and returns
   `LOW_BATTERY` (`session/RecordingSession.kt:114`). If the main thread is busy (the
   permission dialog closing, first composition), the collector sees only `Idle`,
   `sawRecording` stays false, and the service keeps its "Starting" notification and the
   wake lock for up to 5 h 10 min on a nearly empty battery. The screen shows Idle; only
   the notification's Stop ends it. Same for `appendTick` returning false on tick 0.
   Fix: in `handleStart`, after `manager.start()` returns, set `sawRecording = true` and
   call `stopRecordingService()` if `status.value` is already `Idle`. Add a service test
   with a low battery fake.

2. **A cancelled `start()` leaves the status at `Starting` for the life of the process.**
   `session/RecordingManager.kt:64, 91-94`; caller `service/RecorderService.kt:68-74`.
   `start()` runs in the service's `lifecycleScope`. If the service is destroyed while
   `closeInterrupted` or `createRecording` is suspended, the CancellationException is
   rethrown and `_status` stays `Starting`. `onDestroy` (line 108) only handles
   `Recording`. The Start button needs `IDLE` (`app/.../ui/RecorderViewModel.kt:25`), so
   the rider cannot start again until the process dies. A row created just before the
   cancel also stays open until the next start. Fix: run the body of `start()` in
   `withContext(NonCancellable)` or set `Idle(ERROR)` on cancellation; in `onDestroy`
   also treat `Starting`. Add a manager test that cancels the caller during a slow
   `createRecording`.

3. **A store failure while closing a recording crashes the app.**
   `session/RecordingManager.kt:132-139`. `store.finishRecording` in the finally block is
   not caught. The job runs in the app scope (`app/.../AppContainer.kt:23`,
   `SupervisorJob` with no exception handler), so a `SQLiteFullException` or any Room
   error there becomes an uncaught exception. Failure case: storage full; `appendTick`
   throws, is mapped to `ERROR`, then `finishRecording` throws too and the process dies
   with the foreground service. Fix: catch and log in the finally block (the row is
   closed as interrupted at the next start) and give the scope a
   `CoroutineExceptionHandler`. Test with a fake store that throws on finish.

4. **Paths that stop the service without `startForeground` after `startForegroundService`.**
   `service/RecorderService.kt:49, 55-58`. The platform crashes the app when a service
   started with `startForegroundService` stops before calling `startForeground`. Both
   paths are hard to reach today, because `RecorderLauncher.start` checks the permission
   first, but `startForeground` at line 60 is also not guarded: a `SecurityException` or
   `ForegroundServiceStartNotAllowedException` (start delivered after the app lost its
   visible state on a slow phone) is an uncaught crash. Fix: wrap line 60 in try/catch,
   record `Idle(ERROR)`, stop; in the no-permission path call `startForeground` only when
   allowed, otherwise accept the stop but never reach it (keep the launcher check and
   document it).

5. **Raw GPS is purged only at process start.** `app/.../ReceptionMonitorApp.kt:22`,
   `session/RecordingManager.kt:117-120`. Plan section 2 promises 7 days. A rider who
   records once and never opens the app again keeps precise raw tracks on the phone
   indefinitely; a long-lived process also never purges. This is a privacy notice claim.
   Fix: also purge at the end of every recording, and schedule a daily WorkManager job
   (can ship with W11 or W12; file a ticket now so the notice is not written first).

6. **Purge and list order depend on the wall clock.** `store/RecorderDao.kt:59-69`.
   Failure case: the phone's date is wrong at Start (1970 after a battery pull, or a
   date set ahead later). `started_wall_ms < cutoff` then deletes the ticks of a ride
   recorded minutes ago at the next process start, before the filter and upload ran.
   Fix: purge only recordings that are also processed (a flag W11 sets), or require
   `ended` plus a sanity bound; at least skip rows whose `started_wall_ms` is implausible.

## Notes

7. `service/RecorderService.kt:54-75, 77-82`: a Start that arrives while a Stop is in
   flight queues behind it, then `handleStop` stops the service while the new recording
   starts. It ends as `service_destroyed` or hits finding 2. The UI makes this a window
   of milliseconds. Fix with finding 2: stop the service in `handleStop` only if the
   status is still `Idle`.

8. `location/GpsLocationSource.kt:37`: with location turned off in system settings the
   request succeeds and no fix ever arrives; the recording runs 30 min and ends
   `no_fix_from_start`. Check `LocationManagerCompat.isLocationEnabled` at Start and tell
   the rider (W15).

9. `store/RecorderDao.kt:19-24, 50`: every tick updates the `recordings` row, so
   `observeRecordings()` re-queries the whole list every 5 s while the screen is open.
   Small today; cap the list or observe counts separately when the list grows. The
   `recordings` table itself is never pruned.

10. Battery: wake lock plus 5 s GPS for the whole ride is what the plan asks. The wake
    lock timeout (`service/RideWakeLock.kt:19`) and the 5 h stop bound it. Light Doze
    with the screen off on a moving train is not verified; tick gaps should be read from
    the first device ride (plan section 12).

11. Play review: the manifest fits decision 2. Still needed before the closed test, and
    not part of W09: the foreground service type declaration for `location` in Play
    Console (with a video), and a prominent in-app disclosure before the location
    prompt, since `app/.../ui/StartRideCoordinator.kt:28-38` asks for permissions with
    no prior explanation.

12. `service/RecorderServiceTest.kt:45-53` checks permissions on the library manifest,
    not the merged app manifest. W10 (NetMonster) or W13 can merge in `READ_PHONE_STATE`
    unnoticed. Add the same assertion to an `app` test.

13. `.github/workflows/ci.yml` android job has never run. The `platforms;android-37.0`
    package name and the sdkmanager path are unverified on a GitHub runner.

14. Test gaps besides the tests named above: `GpsLocationSource` and
    `AndroidDeviceStateSource` have no test (Robolectric shadows exist for both); no test
    for a second `ACTION_START` while recording, for `ACTION_STOP` with nothing running,
    for a location flow that throws (missing GPS provider), for the notification's Stop
    action, or for a wall clock change during a recording. `RecorderServiceTest` waits on
    real time, which can flake on a loaded CI machine. The plan's W09 S2 (device run with
    the screen off) is still open, as the report says.
