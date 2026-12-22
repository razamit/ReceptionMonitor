# W12 (Android upload) and W21 (iOS upload): full review

Reviewer: Fable 5.2, high effort, 2026-12-22. Did not write this code. Reviewed on
`main` at `fac8c5b` (holds "Merge W12" `39f51b7` and "Merge W21" `1f2fcaa`).

Status: **S1 (privacy and deletion, by reading) and S2 (baseline runs, fault injection,
concurrency, process death) done. S3: the Android mutation run, the differences from the
model and the final phone test list are done; the iOS mutation run is not finished
(mutants 1 to 20 of 69 done).** A finding marked "ran" was confirmed by a test that ran in a
copy of `fac8c5b` (`/tmp/rm-review-upload/repo`); "read" means by reading only. The S2
section below lists the runs and the test files the fix round can take over.

Known and not repeated here: ticket 0027 (samples without a radio reading).

## Summary

| Class | Count |
|---|---|
| Blocker | 2 (both iOS) |
| Should-fix | 13 (12 is new from S2, 13 from S3) |
| Note | 11 (N11 is new from S3) |

Android: no blocker found by reading. The switch, the consent gate, the recording gate
and the delete rules read as the report says. iOS: the queue rules match the model by
reading, but the app around the queue has no switch and no consent gate, and a delete
that cannot be saved is shown as done. S2 confirmed B2 and should-fix 2, 9 and 10 by
running, added should-fix 12, and dropped nothing. Both existing suites pass, also on 500
fresh model cases.

## Blockers

### B1. iOS has no upload switch, no consent gate and no recording gate (read; the conductor confirmed it in the code)

- `ios/App/ReceptionMonitor/Coordinators/UploadCoordinator.swift:51-58`: `runOnce`
  calls `manager.submitPending` and then `queue.run()` at launch, on every activation,
  after a recording ends and on the wake timer. Nothing is asked first.
- `ios/ReceptionCore/Sources/ReceptionUpload/Manager/RideUploadManager.swift:41-60`:
  `submit` checks the recording state, the filter and the operator, nothing else.
- `ios/ReceptionCore/Sources/ReceptionUpload/Queue/UploadQueue.swift:140`: `run()` has
  no "deletes only" mode and no gate asked before each request (Android:
  `UploadQueue.run(uploads, mayUpload)` and `UploadGate`).
- `ios/project.yml:41`: every build carries the placeholder address
  `https://rm-api.rzailabs.com/functions/v1/ingest`, so "no ingest address" never holds
  on iOS.

Scenario: W22 adds the operator picker. From that build on, every ended recording still
on the phone (raw ticks live 7 days) is filtered and sent at the next launch, with no
setting to stop it, including recordings made before a consent screen existed on iOS,
and also while a new recording runs, so upload traffic lands inside the measurement.
Today the only thing that holds uploads back is `meta.operatorMccmnc == nil`
(`RideUploadManager.swift:78`), which is not a privacy control.

Android for comparison: switch off by default, consent, no recording running, and only
recordings started after the switch went on (`UploadCycle.kt:15`, `UploadCoordinator.kt:61-75`).

Needed: the same four rules on iOS, in the core (so Linux tests cover them), and a run
mode that sends only owed deletes. Not checked: where iOS takes `meta.consentVersion`
from and whether recording itself is gated on consent (W22 scope by the report).

### B2. iOS: a delete that cannot be saved is shown as done, and the ride comes back (ran)

- `UploadQueue.swift:99-109`: `userDelete` changes the entry in memory first, then
  `try save()`. When the save throws (disk full is the realistic case; the state file is
  rewritten whole and atomically, so it needs free space), the function leaves before
  `transport.cancel`, so the request in flight is not cancelled either.
- `UploadCoordinator.swift:62`: `try? await queue.userDelete(...)` drops the error, then
  `refresh()` reads the in-memory state, so My rides shows "Deleted" or "Deleting from
  the server".
- While the disk stays full the delete call cannot go out: `hand` saves before every
  request (`UploadQueue.swift:224`) and the pass aborts.
- After the next launch the queue loads the old file: the ride is `queued` or
  `uploading` again and its chunks and finish are sent.

So a failed delete is shown as done, and a deleted ride is sent after a restart. Needed:
save first and change memory only on success (or roll back), cancel the request in
flight in every case, and show the failure.

Ran (`ReviewFaultInjectionTests.aDeleteThatCannotBeSavedIsNotShownAsDoneAndTheRideDoesNotComeBack`):
chunk 0 out, disk full, Delete pressed. `userDelete` threw, `rides()` then showed
`deleted` with a delete owed, `transport.cancel` was not called, the run ended `aborted`.
A queue opened again on the same folder sent chunk 0, chunk 1 and finish, shows
`uploaded`, and the server holds the ride. The sweep
`aFullDiskAtAnySaveNeverShowsADeleteThatDoesNotHold` (disk full from each state save of
three rider stories until the restart) ends badly at 19 of 22 points: at every save up
to the one in `userDelete` the ride shows as deleted and is `uploaded` or `rejected`
again after the restart; at the last save of each story it is should-fix 10 by another
road.

Android in the same situation: the database write throws before anything changed, the
list still shows the ride, and the exception is uncaught in `viewModelScope`
(`UploadsViewModel.kt:59`), which ends the app. Honest, but see note N9. Ran
(`ReviewFaultInjectionTest.aFullDiskAtAnyWriteNeverShowsADeleteThatDoesNotHold`, 23
points): no point shows a delete that does not hold. The 3 points the test flags are a
`dropUploadBodies` that throws after the status was stored: the ride is deleted for
good, `userDelete` still throws, and the request in flight is not cancelled (see N8).

## Should-fix

1. **iOS never releases a 426 hold (read; grep rerun, one hit, the definition).** `UploadQueue.appUpdated()`
   (`UploadQueue.swift:112`) has no caller in `ios/App` or in the sources (grep). A ride
   that met 426 waits until it expires at 30 days, also after the rider updated the app,
   and a delete call answered 426 stays owed for good. Android: `UploadSettings.onNewVersion`
   with the version code. Needs a stored last version on iOS and a test.

2. **Android: a chunk can leave after the rider pressed Delete (ran).**
   `UploadQueue.kt:144-151` picks the body under the lock and releases it; `send`
   (`:164-166`) sets `inFlight` only after `async` started. A `userDelete` (`:71-82`)
   that runs in between marks the ride deleted and finds no request to cancel, then the
   chunk is sent. The delete call is still owed (`attempted` was stored in the same
   lock), so the server ends without the ride, but plan section 2 ("a delete cancels the
   requests in flight first") and the "no chunk after a delete" property do not hold in
   that window. The replay tests cannot reach it: they are single threaded. Fix: check
   the ride's status again inside `send` once `inFlight` is set, or set `inFlight` under
   the lock. Ran (`ReviewFaultInjectionTest.noChunkLeavesAfterADeleteThatLandsBeforeTheRequestIsRegistered`,
a dispatcher that runs `userDelete` on the dispatch of the `async` in `send`): the
order was "userDelete returned", then "sent chunk 0"; the ride is `deleted` with the
delete owed. The window is a few instructions wide, so it is rare on a phone. Six
threads running and one deleting through `UploadManager` (30 rides) never overlapped a
request or sent an answered one twice.

3. **Android My rides hides the ride ID and deletion code as soon as a ride is deleted
   on the phone (read).** `UploadViews.kt:57` hides both for every `DELETED` row, also
   while `deletePending` is true, and `:72` shows "Waiting for an app update" in place of
   "deleting from the server" when a delete is held by 426. A rider whose delete cannot
   reach the server (weeks offline, held call) has no code left for the form on the
   privacy page. iOS keeps both until the server confirmed. Show them while a delete is
   owed.

4. **Android header says the consent, app and OS version of the moment of preparing,
   not of recording (read).** `AppContainer.kt:133-142` (`headerContext`) reads
   `consent.currentVersion`, `BuildConfig.VERSION_NAME` and the device now;
   `HeaderBuilder.kt:30-36` writes them. A ride recorded under consent text 1, prepared
   after the rider agreed to text 2, is sent as consent 2. iOS takes these from the
   recording's meta (`RideUploadManager.swift:77-85`). Store them with the recording.

5. **Withdrawing consent keeps unsent rides in the queue (read).** Android
   `MainActivity.kt` `onWithdraw` only switches uploads off. Rides already queued, or
   partly sent, stay and go out when the rider later agrees again and switches uploads
   on. Decide and write down: on withdrawal drop unsent rides and owe a delete for partly
   sent ones, or keep today's behaviour and say so in the consent text. iOS has no
   withdrawal path at all (B1).

6. **iOS: deleting a recording does not delete its rides (read).**
   `MyRidesView.swift:47-49` calls `RidesViewModel.delete`, which holds only the ride
   store (`AppCoordinator.swift:57`). The rides stay in the queue and on the server.
   Android deletes them (`MainActivity.kt` `deleteRide`, `UploadManager.deleteRecording`).

7. **iOS sends headers Android does not, and follows redirects (read).** Neither
   transport sets `Accept-Language` or `User-Agent` (`UploadTransport.swift:71-78`,
   `BackgroundUploadTransport.swift:27-32`), so URLSession adds the phone's language list
   and a user agent with the app build and system versions to every upload. The language
   list is not in the consent text and can single a phone out in gateway logs. URLSession
   also follows redirects, and a background session always does, so a 307 or 308 from the
   host would post the body (ride ID, code, positions) to another host. Android sends no
   language header and refuses redirects (`HttpTransport.kt:88`). Set fixed headers; for
   redirects the hosted address must never redirect (phone test). Not checked on a
   device or with a capture.

8. **iOS retries and owed deletes run only while the app is open (read).**
   `UploadCoordinator.swift:47-82`. A delete that met 429, 5xx or no network is not
   tried again until the rider opens the app; a ride accepted earlier can reach its
   weekly release in that time. The W21 report lists the missing `BGAppRefreshTask` as
   open; for deletes it should not stay open. Whether the background session delivers a
   handed-over delete by itself after the app is closed needs a phone test.

9. **iOS keeps the chunk and finish bodies of final rides for good (ran).**
   `removeBodies` is called only from `userDelete` and a settled delete
   (`UploadQueue.swift:108`, `:217`). Uploaded, refused and expired rides keep their
   filtered positions on the phone with no end date, while raw ticks go after 7 days.
   Android drops them when a ride turns final (`UploadQueue.kt:194`, `:203`, `:212`).
    Ran (`finalRidesKeepNoChunkOrFinishBody`): `chunk-0`, `chunk-1` and `finish` are
    still in the ride folder after `uploaded`, after a 400 and after expiry.

10. **iOS: a kill right after a settled delete leaves a stuck entry (ran).**
    `UploadQueue.swift:210-217` removes the delete body at once, while the state is
    saved only at the next request or the end of the pass. After a kill in between, the
    file says `deletePending` and the body is gone, so `hand` (`:225`) answers "no
    answer" on every run: "Deleting from the server" for good, nothing sent. Save before
    removing the files. Ran (`aKillAtAnyEffectStillEndsInACleanDelete`: a kill before
    and after every store write and request of three rider stories, 80 points): 6 end
    badly, all of them this one (after `removeBodies`, or before the save that follows
    it, in each story): the delete is still owed after 8 more days of daily runs and no
    delete call was sent in them. The other 74 points end clean. The same sweep on
    Android (68 points) has no stuck delete.

11. **Android release builds take any ingest address from a Gradle property (read).**
    `android/core-upload/build.gradle.kts:6-15` accepts `http://` for every build type
    and suggests keeping the key in `~/.gradle/gradle.properties`. A release built on
    such a machine carries the developer address. With http the platform blocks the
    requests (rides wait, then expire); with a developer https address real rides go to
    the wrong server. Require https for release and fail the release build otherwise.
    Checked: the merged release manifest of today's 08:06 build has no
    `networkSecurityConfig`, no cleartext flag and is not debuggable; the debug one has
    the config; `~/.gradle/gradle.properties` on this server has no such key.

12. **iOS: a chunk can leave after the rider pressed Delete (ran; new in S2).** The
    twin of number 2. The queue actor is free while `transport.send` runs
    (`UploadQueue.swift:228`), and both transports know a request only once its task
    exists: `HTTPUploadTransport.swift:43` registers it inside the continuation, and
    `BackgroundUploadTransport.swift:108-125` first awaits `session.allTasks`. A
    `userDelete` in that stretch saves, calls `cancel`, which finds no task
    (`HTTPUploadTransport.swift:49`, `BackgroundUploadTransport.swift:130`), and removes
    the body files; then the task starts and the chunk goes out. On the background
    transport the stretch is as long as `session.allTasks` takes. The delete call is
    owed and follows in the next pass, so the server ends without the ride. Ran:
    `noChunkLeavesAfterADeleteThatCameBeforeTheRequestStarted` (a transport that starts
    late: My rides showed `deleted`, one cancel call, then chunk 0 left) and
    `theHTTPTransportSendsNoChunkOfARideAfterItsCancel` (the real URLSession transport
    on a stub protocol: a chunk handed over after `cancel` was sent and answered 200).
    Fix: the transports refuse chunk and finish of a ride once `cancel` was called for
    it (the queue never sends them again), and still send the delete call.

13. **iOS takes any Retry-After as it comes (read; new in S3).**
    `UploadTransport.swift:43-49` takes the longer of the body's `retry_after_s` and the
    `Retry-After` header with no upper limit, and `Double("inf")` parses.
    `UploadRules.swift` uses it for uploads and for delete calls. A 429 or 503 from
    anything between the phone and the function (gateway, proxy, captive portal) with a
    large value holds an owed delete for that long, and deletes are never given up, so
    "Deleting from the server" can stay for good. Android reads more than a day as a
    day (`HttpTransport.kt:58-59`, `MAX_RETRY_AFTER_S`). Do the same on iOS. Test
    written, not yet run: `ReviewRetryAfterTests` in
    `tests-for-fix/ios/ReviewMutationKillTests.swift`.

## Notes

- N1. Both platforms and the model: a chunk 0 that was cancelled or timed out on the
  phone can reach the server after the delete call. The delete answers 200 and stores
  nothing (no ride yet), then chunk 0 opens the ride. The server holds it up to 24 hours
  until housekeeping; it is never finished, so never published. The phone shows
  "Deleted". Worth a line in the privacy text or a second delete call some minutes later.
- N2. Queue time across a reboot differs: Android adds the wall clock difference
  (`QueueClock.kt:42`), iOS adds nothing (`QueueClock.swift`). On Android a wall clock
  correction between the last queue run and a reboot can expire every ride at once
  (data loss, and a delete call for each ride already started). Review note 16 is open.
  Ran (`aWallClockSetAheadBeforeARebootDoesNotGiveUpFreshRides`): a change of 31 days
  while the phone runs moved queue time by 0; the same change with no queue clock read
  before a reboot moved it by 31 days, and two rides five minutes old ended
  `rejected`, `expired`, each with a delete owed.
- N3. Both, by the model's rule: any 4xx outside the list is final and the bodies are
  dropped. A gateway 401, 403 or 408 on the hosted address (the apps send no
  Authorization header) would refuse every ride for good on first contact. Test the
  hosted function before the switch is offered.
- N4. Both: a 200 without a readable body counts as stored, and for finish as uploaded
  with no answer (`UploadQueue.kt:185-195`, `UploadRules.swift` case 200).
- N5. iOS drops a leg the builder refuses without an entry, and shows "Too short" when
  all were refused (`RideUploadManager.swift:50-59`); Android shows a refused entry with
  its reason. iOS fills chunk 0 first and refuses a ride whose chunk passes a cap;
  Android splits evenly and tries more chunks. Both meet the server's chunk 0 rule.
- N6. iOS "Copy ID and code" writes to the general pasteboard with no local-only or
  expiry option (`MyRidesView.swift:27`), so Universal Clipboard can carry the deletion
  code to the rider's other devices.
- N7. Android keeps ride ID, secret and delete body in `upload_queue.db` for good, also
  after the server confirmed the delete; iOS drops the code then.
- N8. Android `userDelete` writes the status and drops the bodies in two transactions
  (`UploadQueue.kt:77-78`); a kill in between leaves the bodies of a deleted ride on
  disk. They are never sent (the ride is final). Ran (Android kill sweep, 2 of 68
  points): the two chunk bodies stay for good, nothing removes them later. When
  `dropUploadBodies` throws, `userDelete` also leaves before it cancels the request in
  flight (`UploadQueue.kt:81`).
- N9. Android: a database failure during Delete is uncaught in `viewModelScope`
  (`UploadsViewModel.kt:59`) and ends the app.
- N10. Logs (grep over `android/core-upload/src/main`, the app's upload files,
  `ios/ReceptionCore/Sources/ReceptionUpload`, `ios/App`): one log line,
  `UploadWorker.kt:31`, with the exception class name only. No HTTP logging
  interceptor, no print or logger call on iOS. No ride ID, secret or body in a log line.

- N11. The generated client cases run in no CI job. `.github/workflows/ci.yml` has no
  step that sets `INGEST_CLIENT_CASES` or calls
  `ios/ReceptionCore/scripts/client-queue-cases.sh` (its header says "CI: 500 per run,
  10,000 nightly"), and no job runs the Swift package at all. On Android 9 of 72
  mutants are caught only by generated cases (S3).

## What S1 checked, and how

Read in full: both briefs and reports, plan sections 2, 4 (time, deletion, consent) and
5, `INTERFACE.md`, `client.py`, `scripts.py`, `DECISIONS.md`; Android `UploadQueue`,
`QueuedRide`, `QueueStore`, `Transport`, `UploadManager`, `UploadService`, `UploadCycle`,
`UploadWorker`, `QueueClock`, `PrefsClockAnchors`, `QueueDatabase`, `RoomQueueStore`,
`HttpTransport`, `ChunkBuilder`, `HeaderBuilder`, `RideKeys`, the app's
`UploadCoordinator`, `UploadSettings`, `AppContainer`, `ReceptionMonitorApp`,
`UploadsViewModel`, `UploadViews`, the W12 diff of `MainActivity`, `RidesScreen`,
`SettingsScreen`, the manifests and backup rules; iOS `UploadQueue`, `UploadRules`,
`QueueEntry`, `QueueClock`, all four transport files, `RideUploadManager`,
`UploadStore`, `ChunkBuilder`, `PreparedRide`, `UploadParams`, and the app's
`UploadCoordinator`, `AppCoordinator`, `MyRidesViewModel`, `MyRidesView`, `AppDelegate`,
`Info.plist`.

Held up by reading: the Android backup rules exclude every domain; Android sends only
stored bodies with two fixed headers, no cookies, no cache, no redirects; iOS has no
App Transport Security exception, so plain http cannot leave a device; with no ingest
address Android builds no upload service and schedules no work; with the switch off an
Android run sends owed deletes only; delete answers follow the model on both platforms
(200, 404, 410 end it, 426 waits, 429, 5xx and no answer retry, other codes give
`delete_failed`, which both apps show as failed with the code and the form).

## S2: what was run

All in `/tmp/rm-review-upload/repo`, a copy of `fac8c5b`. No product file was changed
for S2.

| Run | Result |
|---|---|
| iOS `swift test --filter ReceptionUploadTests` (Docker, swift:6.4) | 31 tests in 7 suites pass |
| iOS `ClientQueueModelTests` with 500 generated cases, seed 771122 | 500 cases, 0 failures (172 s) |
| Android `:core-upload:testDebugUnitTest` with the same 500 cases | 38 existing tests pass, 1 skipped (`LocalStackE2eTest`, no stack given) |
| iOS review tests, 9 | 2 pass, 7 fail as expected: B2 (2 tests), should-fix 9, 10 (2 tests), 12 (2 tests) |
| Android review tests, 6 | 2 pass, 4 fail as expected: should-fix 2, N2, N8 (2 tests) |

The review's tests state the wanted behaviour, so each failing one should pass after
its fix. Each prints lines starting with `OBSERVED` that say what the code did.

- `/tmp/rm-review-upload/tests-for-fix/ios/ReviewFaultInjectionTests.swift` (goes in
  `ios/ReceptionCore/Tests/ReceptionUploadTests/`), with `run-on-fac8c5b.log`. It brings
  a `Fuse` (ends the process before or after effect number k), a `FaultyStore` (the real
  file store behind the fuse, plus a full disk from save k) and a `WireTransport` (keeps
  what left the phone and which rides a small server holds).
  - `aDeleteThatCannotBeSavedIsNotShownAsDoneAndTheRideDoesNotComeBack`: B2. Fails.
  - `aFullDiskAtAnySaveNeverShowsADeleteThatDoesNotHold`: B2 at every save. Fails, 19 of 22.
  - `aKillAtAnyEffectStillEndsInACleanDelete`: process death, 80 points. Fails, 6 (should-fix 10).
  - `aKillRightAfterAConfirmedDeleteDoesNotLeaveADeleteOwedForGood`: should-fix 10 alone. Fails.
  - `finalRidesKeepNoChunkOrFinishBody`: should-fix 9. Fails.
  - `noChunkLeavesAfterADeleteThatCameBeforeTheRequestStarted`: should-fix 12 at the
    queue, with the test's own late-start transport. Fails. It passes only if the queue
    itself closes the window; with a fix in the transports, keep the next test instead.
  - `theHTTPTransportSendsNoChunkOfARideAfterItsCancel`: should-fix 12 at the real
    transport. Fails.
  - `aDeleteThrough429AndNoNetworkWaitsAndEndsConfirmed`: passes (Retry-After of two
    hours and the next backoff step are waited out, three delete calls, nothing else).
  - `deletingAWaitingRideDuringARunSendsNothingOfIt`: passes.
- `/tmp/rm-review-upload/tests-for-fix/android/ReviewFaultInjectionTest.kt` (goes in
  `android/core-upload/src/test/kotlin/com/rzailabs/receptionmonitor/upload/queue/`),
  with `run-on-fac8c5b.xml`. Same `Fuse`, `FaultyStore`, `Wire`.
  - `noChunkLeavesAfterADeleteThatLandsBeforeTheRequestIsRegistered`: should-fix 2. Fails.
  - `aKillAtAnyEffectStillEndsInACleanDelete`: 68 points. Fails, 2 (N8).
  - `aFullDiskAtAnyWriteNeverShowsADeleteThatDoesNotHold`: 23 points. Fails, 3 (N8: the
    delete holds, but `userDelete` throws after it was stored).
  - `aWallClockSetAheadBeforeARebootDoesNotGiveUpFreshRides`: N2. Fails. It describes a
    known limit; take it over only if N2 is fixed.
  - `runsAndDeletesFromManyThreadsNeverOverlapOrRepeatARequest`: passes.
  - `aDeleteThrough429AndNoNetworkWaitsAndEndsConfirmed`: passes.

Two runs at once: on iOS the queue is one actor and a second `run()` is coalesced (the
existing `overlappingRunsCoalesce` passes); on Android `UploadManager.runLock` holds, as
the many threads test shows. Both replay drivers do the rider's delete on a fresh queue
object with no request out, so the model cases never reach should-fix 2 or 12.

## S3: mutation run

Method: one build per platform of the copy with a switch around each changed rule
(`Mutation.active` on Android, the `RM_MUTANT` environment value on iOS), so each mutant
is one rule changed in `UploadQueue.kt` and `QueueClock.kt`, or in `UploadQueue.swift`,
`UploadRules.swift` and `QueueClock.swift`. With no mutant active both suites pass
(Android: 11 tests of `ClientQueueModelTest` and `UploadManagerTest`; iOS: 31 tests).
The mutant numbers are the same on both platforms where the rule exists. The list of
mutants is in `/tmp/rm-review-upload/mut/mutate_android.py` and `mutate_ios.py`.

### Android: done

72 mutants against `ClientQueueModelTest` (40 committed cases and the 500 generated
cases of seed 771122) and `UploadManagerTest`. Raw result:
`/tmp/rm-review-upload/mut/android.txt`.

| Result | Count | Mutants |
|---|---|---|
| Killed by the tests a plain `./gradlew test` runs | 39 | 1, 2, 4, 8, 11 to 17, 19 to 22, 26 to 30, 32 to 36, 39, 42, 44 to 47, 49, 50, 52 to 54, 57, 72, 78 |
| Killed only by the 500 generated cases | 9 | 6, 7, 18, 23, 31, 37, 38, 40, 51 |
| Survived: a test is missing | 21 | 3, 5, 9, 10, 24, 25, 41, 43, 48, 55, 58, 66 to 71, 73, 76, 79, 80 |
| Survived: equal in effect | 3 | 56, 74, 75 |

The 9 in the second row are caught only when `INGEST_CLIENT_CASES` names a case file,
and no CI job sets it (note N11). Some of them hang on very few cases: 23 and 37 on 1 of
500, 6, 7 and 38 on 2, 51 on 3.

Survivors that need a test. Each is now killed by one test of
`ReviewMutationKillTest.kt` (20 tests, all pass on `fac8c5b`; ran against every survivor,
result in `tests-for-fix/android/mutation-kill-run.txt`):

| Mutant | Rule that can change unnoticed | Test that catches it |
|---|---|---|
| 3 | A rider delete of a ride that already owes its delete owes it again: the wait the server asked for starts over and the call moves to the end of the order | `aRiderDeleteOfARideThatAlreadyOwesItsDeleteKeepsTheRetryTime` |
| 5 | A ride given up before any chunk was handed over owes a delete, so a call names a ride the server never saw | `aRideGivenUpBeforeAnyChunkWasHandedOverOwesNoDelete` |
| 9 | No final check before the request is picked (`UploadQueue.kt:146`): a delete between the run's check and the pick is ignored | `aDeleteBetweenTheRunsCheckAndThePickOfTheRequestSendsNothing` |
| 10 | An answer handled after the rider deleted is applied (`:156`): the deleted ride turns `uploading` again | `anAnswerHandledAfterTheRiderDeletedChangesNothing` |
| 24, 25 | A delete answered 404 or 410 ends in `delete_failed` | `aDeleteAnswered404Or410IsDone` |
| 41 | A ride is given up at the age limit and not after it | `aRideExactlyAtTheAgeLimitIsStillTried` |
| 43 | A ride given up while it waited for an app update keeps waiting, and its delete call is held until an update | `aRideGivenUpWhileWaitingForAnUpdateSendsItsDelete` |
| 48 | Owed deletes go out in queue order | `owedDeletesGoOutInTheOrderTheyBecameOwed` |
| 55 | `run(uploads = false)` still uploads (`:108`) | `aRunWithUploadsOffSendsOnlyOwedDeletes` |
| 58, 67, 68, 69, 70 | Chunk and finish bodies stay after a rider delete, `uploaded`, a 410, a refusal, giving up for age. No Android test looks at the bodies of a final ride at all | `aRideDeletedByTheRiderKeepsNoChunkOrFinishBody`, `anUploadedRideKeepsNoChunkOrFinishBody`, `aRideTheServerDeletedKeepsNoChunkOrFinishBody`, `aRefusedRideKeepsNoChunkOrFinishBody`, `aRideGivenUpForAgeKeepsNoChunkOrFinishBody` |
| 66, 79, 80 | Queue time across a reboot (`QueueClock.kt:42`, `:49`): off time not counted, a wall clock set back subtracts, the boot count ignored. No committed test reboots the Android clock | `theTimeThePhoneWasOffIsCounted`, `aWallClockSetBackAcrossARebootDoesNotMoveQueueTimeBack`, `aNewBootIsSeenEvenWhenTheUptimeIsLonger` |
| 71 | The next due time leaves out owed deletes, so no wake is asked for a delete that waits for its retry | `theNextDueTimeIncludesTheRetryOfAnOwedDelete` |
| 73 | The next due time counts rides that wait for an app update | `aRideWaitingForAnUpdateAsksForNoWake` |
| 76 | A second delete call of a ride starts its backoff where the first one ended | `aSecondDeleteCallStartsItsBackoffFromTheFirstStep` |

Equal in effect, no test asked:

- 56 (`mayUpload` not asked per ride, `:110`): the ask before each request (`:143`)
  stops the same request. The one difference: a ride past its age is given up in the
  run in which the gate closed and not in the next open one.
- 74, 75 (`appUpdate` does not move `nextAt` or `deleteNextAt` to now): a ride only
  starts to wait for an update at a moment its request was due, so both times are
  already in the past. Equivalent.

Why 24 and 25 survive 540 model cases: the generator never answers a delete with 404,
410 or 426 (`tools/ingest_ref/ingest_gen/scripts.py`, `DELETE_CODES`), and the model
server answers every delete 200. The three rules are in `client.py` and in both queues,
but only hand-written tests can reach them (426 has one on each platform).

### iOS: first pass not finished

The switched build passes with no mutant (31 tests). First pass is the committed suite
(`swift test --filter ReceptionUploadTests`, 40 model cases, about 26 s per mutant), one
process per mutant. Done so far, mutants 1 to 20:

| Result | Mutants |
|---|---|
| Killed | 1, 2, 4, 8, 11 to 17, 19, 20 |
| Survived the committed suite | 3, 5, 6, 7, 9, 10, 18 |

Still to do: mutants 21 to 54, 58 to 66 and 71 to 76 (the jobs were running when this
was written, logs in `/tmp/rm-review-upload/mut/ios/`), then the survivors against
generated cases (`/tmp/rm-review-upload/cases/client-targeted.jsonl`: the 54 cases that
kill a mutant on Android; the full 500 for the iOS-only mutants 59 to 66), then the iOS
twin of the kill tests. `tests-for-fix/ios/ReviewMutationKillTests.swift` is written
(11 tests for 3, 5, 10, 24, 25, 41, 43, 48, 71, 73, 76) and was never compiled.

Expected by reading, to confirm by the run: 9 is an equivalent mutant on iOS (nothing
suspends between the pass's check at `UploadQueue.swift:170` and the pick at `:191`);
6, 7 and 18 fall to generated cases as on Android; 10 survives because the existing
delete test answers the cancelled chunk with "no answer".

## Differences from the model

`client.py` against both queues, from S1, S2 and the mutants. None is a new blocker.

| Where | Model | Android | iOS |
|---|---|---|---|
| Rider delete while a request is out | cannot happen (one thread) | cancels the request; window of should-fix 2; an answer that still comes is dropped (`:156`, untested: mutant 10) | cancels through the transport; window of should-fix 12; same drop at `UploadQueue.swift:198` |
| Upload gate | none | `run(uploads, mayUpload)`; with the gate closed the age check is skipped too (`:108` to `:110`), so a ride is given up at the first run with the gate open | none (B1) |
| Queue time across a reboot | one clock | adds the wall clock difference (N2) | adds nothing |
| Retry-After | body field | longer of body and header, each read as at most a day (`HttpTransport.kt:58`) | longer of body and header, no upper limit (should-fix 13) |
| Bodies of a final ride | kept (`src`) | chunk and finish dropped | kept, except after a rider delete (should-fix 9) |
| A body that cannot be read | no such state | returns with no change (`:147`, `:219`): no backoff, an owed delete stays owed and unsent. Reachable only with a damaged database | counts as no answer and backs off (`:225`); after should-fix 10 this is the stuck delete |
| After a confirmed rider delete | entry stays | code and delete body kept (N7) | code and bodies dropped |
| Two runs at once | cannot happen | `UploadManager.runLock` | second run coalesced, `rerun` |
| The same ride or recording queued twice | no check | `preparedRecordings` | ride ID and recording checked in `enqueue` |
| Builder refusals, chunk split | not modelled | refused entry with reason, even split | leg dropped, chunk 0 filled first (N5) |
| Delete answered 404, 410, 426 | in the rules, never produced by the server or the generator | hand-written tests only (426), none for 404 and 410 before S3 | same |
| Finish answer | status | status and `release_not_before` | status |
| Time unit | whole seconds | whole seconds (floor) | Double |

## Not checked

- The iOS mutation run from mutant 21 on, the iOS survivors against generated cases, and
  the iOS kill tests and `ReviewRetryAfterTests` (written, never compiled). Should-fix
  13 is by reading only.
- Mutants were run one at a time, never two together. On Android the gate has three
  checks that cover for each other (55, 56, 57); only 57 is pinned by an old test.
- The Android kill tests use the in-memory store, not Room.
- Should-fix 1, 3, 4, 5, 6, 7, 8 and 11 and blocker B1 are by reading only. They sit in
  the app layer, the UI, the build file or on a device, where no test runs on this
  server.
- The iOS app target (`ios/App`) and `BackgroundUploadTransport` do not build on Linux,
  so should-fix 12 on the background transport is by reading; the queue side and the
  URLSession transport were run.
- Kill and full disk points were swept for one ride of two chunks in three rider
  stories, not for several rides or for a kill during `enqueue`.
- The type design proof that only filter output can be queued was read only at the
  surface (private constructors and internal factories of `KeptRide`, `KeptSample`,
  `KeptRides`, `PreparedRide`; `PackagedRide` has no public initializer). The tests
  `TypeDesignTest`, `ChunkBuilderTest`, `SourceGuardTests`, `OnlyFilterOutputTests` and
  the replay drivers were not read or run.
- `SampleAssembler`, `WireRounding`, the iOS `PackagedRide.header(from:)`, the Android
  test code and `LocalStackE2eTest`, the iOS `StorageProtection` and `LateResultJournal`
  tests.
- WorkManager timing and the iOS background session (cannot run here).
- Whether `rm-api.rzailabs.com` resolves today (not probed, to keep project details out
  of outside requests).

## Phone test list (final)

Android:
- Switch off, address set: no request in a capture over a day, across app start,
  recording end and reboot. Delete with the switch off still goes out.
- Switch off for more than 30 days with rides queued, then on: the rides are given up
  at once and no delete call goes out for a ride of which nothing was sent.
- Delete while a chunk is in flight on a slow link; kill the app during upload and during
  a delete; reboot between retries; Doze for a night with a ride due.
- Delete while offline, then close the app: the delete goes out by itself when the
  network is back (the wake time of an owed delete).
- Two works at once (`upload-now` and `upload-later`): no chunk sent twice.
- Wall clock changed forward and back, then reboot: rides keep their age. Phone off for
  some hours with a ride waiting for a retry: the retry comes on time.
- Release build: no cleartext, no debug network config.

iOS:
- First build on the Mac at all (the transport and the app were never compiled).
- Upload chain while suspended; `handleEventsForBackgroundURLSession`; an answer that
  arrives after the app was ended is taken from the journal at the next launch.
- Delete while a background task of that ride runs, also after an app relaunch: the task
  is cancelled and no chunk follows. Also when the chunk's answer arrives at the same
  moment: the ride stays deleted.
- A delete handed over while offline, app closed: does the system deliver it when the
  network returns.
- Phone locked while a task reads its body file (data protection class).
- Headers on the wire (language, user agent) and a redirecting host.
- Full disk during Delete (B2) and a kill right after a delete answer (should-fix 10).
- Delete pressed at the moment a chunk is handed to the background session, many
  times in a row with a capture running: no chunk after the tap (should-fix 12).
- A 503 with a Retry-After of several days on a delete call (a proxy in between): the
  delete is tried again within a day (should-fix 13).

Both, against the hosted function before the switch is offered:
- Delete of a ride the server does not hold: the answer, and "Deleted" on the phone.
- No 401, 403 or 408 from the gateway on a plain request (N3).
- App version too old: 426 on upload holds the ride, an update releases it (iOS:
  should-fix 1).

## Re-check of the iOS fix round

Reviewer: Fable 5.2, high effort, 2026-12-22. Did not write the fix. Scope: the fix diff
`8245221..4277a7f` (`ios`, `docs/reports/W21.md`; nothing changed in `schema` or
`.github`). Runs in a copy of `4277a7f` (`/tmp/rm-recheck-ios/repo`, removed at the
end). "ran" and "read" as above.

Status: **S1 done (findings, the two changed tests, the failed delete). S2 (mutation
run) only started: the switched build and the list of 76 mutants are ready, 2 mutants
ran, see the end of this section.**

Baseline (ran): `swift test --package-path ios/ReceptionCore` at `4277a7f`: 222 tests
pass (75 + 69 + 34 + 29 + 15). Kill sweep 100 points and full disk sweep 30 points, 0
bad.

### Result

No blocker left and no new blocker. Three new should-fix: R1, a hole the fix opened in
decision 28, and R2, the failed delete, are both closed by one patch of 20 lines (ran);
R7 is a missing test for the gate.

### Findings of the review, one by one

| Finding | Fixed? | How checked |
|---|---|---|
| B1 switch, consent, recording, only later recordings | Yes | read; ran `UploadCycleTests` and the new `RecheckGateAndDeleteTests` (below) |
| B1 gate before every request | Yes | ran: the gate closing after request n of 6, for every n, lets exactly n upload requests out, the owed delete always, no backoff, and the rest goes once later (`aGateThatClosesAfterAnyRequestLetsNoFurtherOneOut`). Consent ending or a recording starting between chunk 0 and chunk 1 stops the ride there (`consentOrARecordingBetweenTwoChunksStopsTheRide`). Switching off while a chunk is out cancels it (`switchingOffWhileAChunkIsOutCancelsIt`) |
| B1 placeholder address | Yes | read: `RM_INGEST_ENDPOINT: ""`, `UploadCycle.open` returns nil and makes no transport (test exists). `consent: { false }` in `AppCoordinator`, so this build sends nothing |
| B2 failed delete shown as done | Yes | ran: the reviewer's test and sweep pass; with a request about to start and a failing save the delete throws, the ride shows as it was, the request in flight is cancelled and nothing leaves in that process (`aDeleteThatCannotBeSavedStillStopsARequestAboutToStart`). What happens after a restart is R1 below |
| 1 (426 hold) | Yes | read; test exists |
| 5 (withdrawal, decision 28) | Yes in the core, with the hole R1 | ran: a withdrawal while chunk 0 of ride A is out and ride B waits cancels both, drops both, owes a delete for A only, refuses a ride that was being filtered, and agreeing again sends neither (`aWithdrawalDuringARunDropsBothRidesAndSendsOnlyTheDelete`). W22 still has to call it |
| 6 (recording delete) | Yes | read; test exists |
| 7 (headers, redirects) | Yes for the plain transport (tests on a socket). Background session: by reading only, a phone test |
| 8 (refresh task) | By reading only: Apple-only code, never built |
| 9, 10 | Yes | ran (reviewer's tests) |
| 12 (chunk after delete) | Yes | ran: the stop list refuses a request that comes in after `cancel`; the real URLSession test is unchanged and passes. `BackgroundUploadTransport` uses the same list by reading, not compiled here |
| 13 (Retry-After) | Yes | ran (reviewer's tests) |
| N6 (clipboard) | By reading only |

### New findings

**R1 (should-fix, ran). A withdrawal on a full disk is forgotten by a restart, and the
rides go out after the rider agrees again.** `UploadSettings.switchOff(withdrawing:)`
removes the settings file when it cannot be saved (`UploadSettings.swift`, `catch { try
store.clear() }`). That keeps the switch off, but it also drops `withdrawalPending`,
which then lives in memory only. `queue.withdrawConsent()` fails on the same full disk,
so the rides stay `queued` or `uploading` in the file. Same process, room again: the
next run finishes the withdrawal (ran, `aWithdrawalOnAFullDiskIsFinishedByTheNextRunOfTheSameProcess`).
App ended before that: after the restart nothing knows about the withdrawal, and once
the rider agrees again and switches uploads on, the phone sends `chunk 1, finish, chunk
0, finish` of the two rides from before the withdrawal and shows both as uploaded (ran,
`aWithdrawalOnAFullDiskSurvivesARestart`, fails on `4277a7f`). Decision 28 says this
must not happen. It needs a full disk at the withdrawal, an end of the app, and a new
consent, so it is rare, and `withdrawConsent()` did throw, so W22 can tell the rider.
The patch under "The failed delete" closes it.

**R2 (should-fix, ran): the failed delete, see "The failed delete" below.**

**R3 (note, ran). The gate answer and the stop are two steps.** The queue asks the
gate, then hands the request over; the transport takes its stop list ticket only when
the request arrives (`HTTPUploadTransport.send`, `BackgroundUploadTransport.send`). A
switch-off or a recording start whose `stopUploads` lands between the two finds nothing
to cancel, and that one chunk starts after it (`noRequestStartsAfterStopUploadsReturned`,
fails on `4277a7f`: one chunk left, the next gate question stopped the ride). One
request at most, of a ride the rider had agreed to send; the report already lists the
twin "the request in flight when a recording starts can still leave". For a delete or a
withdrawal the window is closed, since the ride goes on the stop list for good. To
close it for the switch too, the queue would take the ticket before it asks the gate
and pass it to `send`.

**R7 (should-fix, ran): no committed test holds "the gate before every request", see
the mutation run at the end.**

**R4 (note, read).** `RidesViewModel.delete` shows "This could not be deleted. Free
some space on the phone and try again." for every error, also for
`RideStoreError.stillRecording`.

**R5 (note, read).** While the gate is closed a ride past its age limit is not given up
(`pass` asks the gate before `expire`), so its delete call waits until the gate opens
again. Android does the same (mutant 56 above). The server drops unfinished rides by
itself.

**R6 (note, read).** A rider delete of a ride whose own delete call is in flight
cancels that call (`cancel(rideId:)` cancels every task of the ride). It is sent again
after the first backoff step. As before the fix.

### The two changed tests

Compared with the reviewer's file at `8245221` by diff: these two tests and nothing
else changed (two comment lines apart).

- `aKillRightAfterAConfirmedDeleteDoesNotLeaveADeleteOwedForGood`: the reason holds.
  The old line `log[n - 2] == "send delete"` described the order of the bug (answer,
  removal, save). The fix the review asked for puts the save in between. The test now
  states the new order and kills at five points around it, the old point among them;
  all five end clean (ran). The full kill sweep covers the same points anyway.
- `noChunkLeavesAfterADeleteThatCameBeforeTheRequestStarted`: the reason holds. The
  review itself puts the fix in the transports (should-fix 12, "the transports refuse
  chunk and finish of a ride once `cancel` was called"), so a fake transport that
  starts whatever it was handed cannot pass with any queue. The fake now asks the same
  `UploadStopList`. What the test still proves: the queue calls `cancel` before the
  request starts, and the list refuses it. What it no longer proves by itself: that a
  real transport uses the list. That is `theHTTPTransportSendsNoChunkOfARideAfterItsCancel`
  (unchanged, passes) for the plain transport, and nothing for the background one. No
  real failure was tested away.

### The failed delete

Today (ran, the reviewer's B2 test): the delete throws, My rides shows the ride as it
was and says "Not deleted", the transport blocks the ride for the rest of the process,
and after a restart the phone sends `chunk 0, chunk 1, finish` and shows `uploaded`
unless the rider deleted again. That is honest, and enough to close B2. It still sends
a ride the rider asked to delete, when the rider does not press Delete a second time.

There is a few-line way to keep the wish, tried in the copy
(`/tmp/rm-recheck-ios/tests/keep-the-wish-experiment.diff`, 20 added lines in
`UploadQueue.swift`):

1. In `markDeleted`, when the save failed: remove the ride's chunk and finish bodies
   (`store.removeBodies(rideId:keepDelete: true)`). Removing needs no free space, the
   same idea as `UploadSettingsStore.clear`. Without its bodies the ride can never be
   sent, in this process or after a restart.
2. In `init`: an entry that is not final and has no finish body is read as that
   delete: status `deleted`, reason `user`, a delete call owed when a chunk was ever
   handed over. No other path leaves a waiting ride without a finish body (enqueue
   writes the bodies before the state, and bodies are only removed after a final state
   was saved).

Ran with the patch: `RecheckKeepTheWishTests` (a partly sent and a never sent ride:
after the restart the ride shows `deleted`, the phone sends only the delete call, or
nothing), the reviewer's B2 test now prints "after a restart the phone sent [delete]
and shows deleted", the kill sweep (106 points) and the full disk sweep (33 points) end
with 0 bad, and all other tests of `ReceptionUploadTests` pass. The same patch closes
R1, since the withdrawal goes through `markDeleted`: after the restart both rides show
`deleted` and agreeing again sends only the one owed delete call.

With the patch the alert text should change: the ride will not be uploaded, and
pressing Delete again (or the next start) finishes it. An uploaded ride whose delete
could not be saved has no bodies to remove; it stays "Uploaded" with its Delete button,
which is right.

### New tests

In `/tmp/rm-recheck-ios/tests/`, to copy into
`ios/ReceptionCore/Tests/ReceptionUploadTests/`:

- `RecheckGateAndDeleteTests.swift`: 8 tests. 6 pass on `4277a7f`. Two state a wish and
  fail on `4277a7f`: `aWithdrawalOnAFullDiskSurvivesARestart` (R1, passes with the
  patch) and `noRequestStartsAfterStopUploadsReturned` (R3, a note; drop it if R3 is
  left as it is).
- `RecheckKeepTheWishTests.swift`: 2 cases, fail on `4277a7f`, pass with the patch.
- `keep-the-wish-experiment.diff`: the patch, against `4277a7f`.

### Not checked

- Anything Apple-only: `BackgroundUploadTransport` (its use of the stop list, the
  tasks of an earlier launch, `EventsDone`), the refresh task, the views, the
  pasteboard. Never compiled here.
- A kill between the saved delete and `transport.cancel` while a background session
  task of that ride from before is still held by the system: after the restart nothing
  cancels that task unless the gate is closed. Needs a phone.
- A launch before the first unlock, when the queue file cannot be read: `UploadCycle.open`
  throws, the coordinator keeps `cycle == nil` for the whole process.
- The end to end test against a local stack (not run in the fix round either).

### Mutation run (S2): started, 3 of 77 runs done

The context guard stopped this run after S1. Ready in `/tmp/rm-recheck-ios/mut/`:
`mutate_ios.py` (puts the `RM_MUTANT` switch around 76 rules in a copy of `4277a7f`),
`ios-mutants-recheck.diff` (the same as a diff), `ids.txt`, `imut.sh` (one `swift test
--skip-build` per mutant). The handoff names the steps and which old mutants were left
out and why.

Ran so far: the switched build compiles, and with no mutant active the committed suite
passes (75 tests). The two mutants for "the gate is asked before every request" both
**survive the committed suite** (75 tests pass with each):

| Mutant | Rule changed | Committed suite | New tests |
|---|---|---|---|
| 119 | `UploadQueue.upload` does not ask the gate before each chunk and finish (the question per ride in `pass` stays) | survives | killed by `aGateThatClosesAfterAnyRequestLetsNoFurtherOneOut` and `consentOrARecordingBetweenTwoChunksStopsTheRide` |
| 143 | `UploadCycle.runOnce` asks the gate once and gives the queue that answer for the whole run | survives | killed by `consentOrARecordingBetweenTwoChunksStopsTheRide` and `switchingOffWhileAChunkIsOutCancelsIt` |

Missing test, not equal in effect: with either mutant a ride whose first chunk left
goes on to its end after consent ended, the switch went off or a recording started.
The committed tests close the gate only between runs or while a held request is
cancelled. **R7 (should-fix): take `RecheckGateAndDeleteTests` over, so the rule B1
asks for is held by a test.** The other 74 mutants were not run.

