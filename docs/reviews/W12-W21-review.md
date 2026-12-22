# W12 (Android upload) and W21 (iOS upload): full review

Reviewer: Fable 5.2, high effort, 2026-12-22. Did not write this code. Reviewed on
`main` at `fac8c5b` (holds "Merge W12" `39f51b7` and "Merge W21" `1f2fcaa`).

Status: **S1 (privacy and deletion) done by reading. S2 and S3 not done.** The context
guard stopped this run before any test, fault injection or mutation run was started.
Every finding below says "read": none was confirmed by running code yet. The handoff
names the runs that are still owed.

Known and not repeated here: ticket 0027 (samples without a radio reading).

## Summary

| Class | Count |
|---|---|
| Blocker | 2 (both iOS) |
| Should-fix | 11 |
| Note | 10 |

Android: no blocker found by reading. The switch, the consent gate, the recording gate
and the delete rules read as the report says. iOS: the queue rules match the model by
reading, but the app around the queue has no switch and no consent gate, and a delete
that cannot be saved is shown as done.

## Blockers

### B1. iOS has no upload switch, no consent gate and no recording gate (read)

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

### B2. iOS: a delete that cannot be saved is shown as done, and the ride comes back (read)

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
flight in every case, and show the failure. Owed: a fault injection test with a store
whose `saveState` throws (see handoff).

Android in the same situation: the database write throws before anything changed, the
list still shows the ride, and the exception is uncaught in `viewModelScope`
(`UploadsViewModel.kt:59`), which ends the app. Honest, but see note N9.

## Should-fix

1. **iOS never releases a 426 hold (read).** `UploadQueue.appUpdated()`
   (`UploadQueue.swift:112`) has no caller in `ios/App` or in the sources (grep). A ride
   that met 426 waits until it expires at 30 days, also after the rider updated the app,
   and a delete call answered 426 stays owed for good. Android: `UploadSettings.onNewVersion`
   with the version code. Needs a stored last version on iOS and a test.

2. **Android: a chunk can leave after the rider pressed Delete (read).**
   `UploadQueue.kt:144-151` picks the body under the lock and releases it; `send`
   (`:164-166`) sets `inFlight` only after `async` started. A `userDelete` (`:71-82`)
   that runs in between marks the ride deleted and finds no request to cancel, then the
   chunk is sent. The delete call is still owed (`attempted` was stored in the same
   lock), so the server ends without the ride, but plan section 2 ("a delete cancels the
   requests in flight first") and the "no chunk after a delete" property do not hold in
   that window. The replay tests cannot reach it: they are single threaded. Fix: check
   the ride's status again inside `send` once `inFlight` is set, or set `inFlight` under
   the lock. Owed: a test that forces the order with a dispatcher hook.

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

9. **iOS keeps the chunk and finish bodies of final rides for good (read).**
   `removeBodies` is called only from `userDelete` and a settled delete
   (`UploadQueue.swift:108`, `:217`). Uploaded, refused and expired rides keep their
   filtered positions on the phone with no end date, while raw ticks go after 7 days.
   Android drops them when a ride turns final (`UploadQueue.kt:194`, `:203`, `:212`).

10. **iOS: a kill right after a settled delete leaves a stuck entry (read).**
    `UploadQueue.swift:210-217` removes the delete body at once, while the state is
    saved only at the next request or the end of the pass. After a kill in between, the
    file says `deletePending` and the body is gone, so `hand` (`:225`) answers "no
    answer" on every run: "Deleting from the server" for good, nothing sent. Save before
    removing the files. Owed: fault injection.

11. **Android release builds take any ingest address from a Gradle property (read).**
    `android/core-upload/build.gradle.kts:6-15` accepts `http://` for every build type
    and suggests keeping the key in `~/.gradle/gradle.properties`. A release built on
    such a machine carries the developer address. With http the platform blocks the
    requests (rides wait, then expire); with a developer https address real rides go to
    the wrong server. Require https for release and fail the release build otherwise.
    Checked: the merged release manifest of today's 08:06 build has no
    `networkSecurityConfig`, no cleartext flag and is not debuggable; the debug one has
    the config; `~/.gradle/gradle.properties` on this server has no such key.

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
  disk. They are never sent (the ride is final).
- N9. Android: a database failure during Delete is uncaught in `viewModelScope`
  (`UploadsViewModel.kt:59`) and ends the app.
- N10. Logs (grep over `android/core-upload/src/main`, the app's upload files,
  `ios/ReceptionCore/Sources/ReceptionUpload`, `ios/App`): one log line,
  `UploadWorker.kt:31`, with the exception class name only. No HTTP logging
  interceptor, no print or logger call on iOS. No ride ID, secret or body in a log line.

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

## Not checked

- Nothing was run: no test suite, no fault injection, no mutation run, on either
  platform. S2 and S3 are open in full.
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
- Platform differences against the model beyond what reading showed (S3).

## Phone test list (so far, from reading)

Android:
- Switch off, address set: no request in a capture over a day, across app start,
  recording end and reboot. Delete with the switch off still goes out.
- Delete while a chunk is in flight on a slow link; kill the app during upload and during
  a delete; reboot between retries; Doze for a night with a ride due.
- Two works at once (`upload-now` and `upload-later`): no chunk sent twice.
- Wall clock changed forward and back, then reboot: rides keep their age.
- Release build: no cleartext, no debug network config.

iOS:
- First build on the Mac at all (the transport and the app were never compiled).
- Upload chain while suspended; `handleEventsForBackgroundURLSession`; an answer that
  arrives after the app was ended is taken from the journal at the next launch.
- Delete while a background task of that ride runs, also after an app relaunch: the task
  is cancelled and no chunk follows.
- A delete handed over while offline, app closed: does the system deliver it when the
  network returns.
- Phone locked while a task reads its body file (data protection class).
- Headers on the wire (language, user agent) and a redirecting host.
- Full disk during Delete (B2) and a kill right after a delete answer (should-fix 10).
