# W12 (Android upload): re-check of the fix round

Reviewer: Fable 5.2, high effort, 2026-12-22. Did not write the fixes. Scope: the fix
diff only, `git diff 37176e0..687e4d6 -- android .github docs/reports/W12.md`, against
the Android findings of `docs/reviews/W12-W21-review.md` (should-fix 2, 3, 4, 5, 11,
notes N2, N8, N9, N11) and decision 28.

Status: **S1 (questions 1 to 3, with runs) done. S2 (mutation run) not run: the context
guard stopped this helper after S1; the mutant list is at the end and in the handoff.**
"ran" means a test ran in a copy of `687e4d6`
(`/tmp/rm-recheck-android/repo`); "read" means by reading only. The new tests are in
`/tmp/rm-recheck-android/tests/`, named below.

## Result

| Class | Count |
|---|---|
| Blocker | 0 left, 0 new |
| Should-fix | 0 left, 1 new (R1) |
| Note | 4 new (R2 to R5) |

No finding of the review is left open on Android. No fix opened a new hole. R1 is an
older hole that the fix round's claim about a full disk does not cover.

## Runs

All in `/tmp/rm-recheck-android/repo` at `687e4d6`, `--no-daemon --max-workers=2`, each
as its own job under `/tmp/rm-heavy.lock`.

| Run | Result |
|---|---|
| `:core-upload:testDebugUnitTest`, as committed | 74 tests, 0 failed, 2 skipped (as the report says) |
| `:core-upload:testDebugUnitTest` with the 6 new tests | 80 tests, 0 failed, 2 skipped |
| `:core-recorder:testDebugUnitTest` with the 1 new test | 116 tests, 0 failed |
| `:app:testDebugUnitTest` with the 5 new tests | 71 tests, 2 failed: R1 (wanted behaviour, fails on the code), and one new test of mine that was wrong (its rides were queued at time 0, so the run gave them up for age and sent nothing). The 66 committed tests pass |
| `:app:testDebugUnitTest --tests '*RecheckWithdrawalTest*'` after correcting that test | 4 tests, 3 pass, 1 fails (R1) |
| `:core-recorder:testDebugUnitTest --tests '*FieldBuildFixtureMaker*'` in a checkout of `30e8b0f` | passes; wrote `recorder.db`, 36864 bytes, `user_version` 1 |

New tests, in `/tmp/rm-recheck-android/tests/` (each file says where it goes):

- `RecheckQueueTest.kt` (core-upload, 5 tests): a delete of one ride leaves the request
  of another ride alone; a rider delete does not cancel the delete call that is out; a
  withdrawal at every request of a run (9 points, 0 bad); a kill before and after every
  write of a withdrawal (4 points, 0 bad); the consent screen's list against a small
  server over every answer code (17496 cases, 0 bad).
- `RecheckRoomEndingTest.kt` (core-upload, 1 test): question 2.
- `FieldBuildFixtureMaker.kt` (runs in a checkout of `30e8b0f`) and
  `FieldBuildUpgradeTest.kt` (core-recorder, 1 test): the migration.
- `RecheckApps.kt`, `RecheckWithdrawalTest.kt` (app, 4 tests),
  `FieldBuildAppUpgradeTest.kt` (app, 1 test). The two `FieldBuild` tests need
  `RM_FIXTURE_DIR=/tmp/rm-recheck-android/fixture`.

## Findings of the review, one by one

| Finding | Fixed? | How checked |
|---|---|---|
| Should-fix 2, a chunk after Delete | Yes | Read `UploadQueue.exchange`: the request is picked, made as a job that has not started, and registered under the queue lock; it starts only after the lock is free. A delete needs the same lock, so it either comes first (nothing is picked) or finds the job and cancels it before or while it runs. Ran: the review's hook test passes, and `RecheckQueueTest` (two in-flight tests, the withdrawal sweep) |
| Should-fix 3, ID and code of a deleted ride | Yes | Read `UploadRow.showCode`, `statusText`. Ride ID and code show while a delete is owed and for `delete_failed`; a held delete has its own line |
| Should-fix 4, header of the recording | Yes | Read `RecordingOrigin`, `UploadCoordinator.headerFor`, `RoomRideStore`. Stored at the start of a recording, read back, used for consent, app and OS version. Maker and model stay those of now (same phone) |
| Should-fix 5, withdrawal (decision 28) | Yes, with R1 and the notes below | Read `AppContainer.withdrawConsent`, `UploadCoordinator`, `UploadSettings`, `UploadCycle`, `UploadManager.withdraw`, `UploadQueue.withdraw`. Ran: the fixer's `WithdrawTest`, `WithdrawalTest`, and the new sweeps and `RecheckWithdrawalTest` |
| Should-fix 11, release address | Yes | Read `core-upload/build.gradle.kts`: the release variant's field throws for a non-https address when the BuildConfig is made. The app has only `debug` and `release`. Not run here (the fixer's run and the CI step are the evidence) |
| N2, reboot clock | Yes | Read `QueueClock.kt:45`. See question 3 |
| N8, bodies of an ended ride | Yes | Read `QueueDao.updateState` (one Room transaction), `RoomQueueStore.update`. Ran: `RecheckRoomEndingTest` |
| N9, a failing delete ends the app | Yes | Read both view models: caught, a dialog says to try again |
| N11, generated cases in CI | Yes by reading | `.github/workflows/ci.yml`, job `android-upload`. Not run on GitHub, as the report says |

## Question 1: new holes

### R1 (should-fix, new). A withdrawal whose first write fails is taken as done

`PrefsUploadSettingsStore.setWithdrawn` and `PrefsConsentStore.setAcceptedVersion` call
`commit()` and drop its result. With a full disk `commit()` returns false and only the
copy in memory changes. In the running process all looks right: consent screen, uploads
off. When the process ends before another write of those files succeeds, the next
process reads the old files: consent given, uploads on, no withdrawal noted. The queued
rides then go out as if the rider had never withdrawn. The report's line "an app kill or
a full disk in between cannot let a ride out" holds for a failure between the steps, not
for a failure of the first step itself. The consent half of this is older than the fix
round. Fix: check the result of `commit()` in both stores and fail the withdrawal out
loud (the dialog for a failed delete can serve). Test:
`RecheckWithdrawalTest.aWithdrawalWhoseNoteDoesNotReachTheDiskDoesNotLookDone`. Ran
(the real app, a preferences folder that cannot be written): "threw false; in this
process consent false, uploads false; on disk for the next process: uploads on true,
withdrawal noted false, consent given true". How likely: the disk must be full at the
moment of withdrawing and the process must end before a later write of both files.

### Withdrawal, step by step (read, then ran)

The steps are: (1) `markWithdrawn`, one write that removes the switch time and sets
`withdrawal_pending`; (2) `consent.withdraw()`; (3) `finishWithdrawal` in the app scope:
every recording on the phone is marked prepared, then every ride that is not final is
ended, a partly sent one with a delete owed, and the request in flight is cancelled;
(4) the note is cleared.

- Kill after (1): the next start has consent still given, uploads off and the note set.
  The first step of every run (`UploadCycle.runOnce`) finishes the withdrawal, and the
  gate stays closed while the note is there (`UploadCoordinator.cycle`, `uploadsOn`).
  The rider finds the app still agreed to and withdraws again. Nothing is sent. See R2.
- Kill after (2) or inside (3): the same, with the consent screen showing.
- Full disk inside (3): `manager.withdraw` throws, the note stays, the gate stays
  closed, the worker retries (`UploadWorker` returns retry on an exception), owed deletes
  still go out in the same run.
- A run in progress: the gate is asked before every request, so nothing new starts
  after (1). The request that is out is cancelled in (3). When (3) fails before the queue
  step, that one request runs to its end; the ride is ended with a delete owed on the
  next try. See R3.
- Agreeing again right after: the gate is `enabled && !withdrawalPending`, so a switch
  set on again while (3) has not worked sends nothing. After (3) no ride of before is
  left that is not final, and every recording of before is marked prepared.
- Partly sent rides: ended with reason `withdrawn` and a delete owed; the delete goes out
  with uploads off.
- A recording still running: it is in the list of (3) from its first row on, so it is
  marked prepared, and `MainActivity` stops the recorder. A second guard is the switch
  time: it is removed in (1), and only recordings that start after the rider switches on
  again are eligible.

Ran: `RecheckQueueTest.aWithdrawalAtAnyRequestOfARunLetsNothingElseOut` (the withdrawal
lands while request k of a three ride run is out, k = 1 to 9: nothing but delete calls
leaves afterwards, every ride not fully uploaded ends `deleted`/`withdrawn`, the server
holds none after the next run, uploaded rides stay);
`aKillAtAnyWriteOfAWithdrawalIsMadeUpForByTheNextTry` (4 points, clean);
`RecheckWithdrawalTest.withdrawingDuringARunAndAgreeingAgainAtOnceSendsNothingMore` (the
real app container, a chunk held on the wire, then withdraw, agree and switch on at
once: the requests are that chunk and later one delete call, nothing else);
`aRecordingStillRunningAtTheWithdrawalIsNeverQueued` (a recording open at the withdrawal
and ended after it is not queued even with a switch time of 0; the control
`theRecordingIsQueuedWhenNothingWasWithdrawn` shows the same recording is sent
otherwise).

### R2 (note). A kill between the first and second step half-applies the withdrawal

After a kill between `markWithdrawn` and `consent.withdraw()` the app still shows
consent as given. The unsent rides are dropped by the next run and uploads are off, so
nothing leaves, but the rider is not told and has to withdraw again to get the consent
screen. Swapping the two steps would be worse (consent gone, rides still queued and
uploads on), so the order is right; a line in the code or the report would do.

### R3 (note). A failing withdrawal lets the one request in flight finish

`UploadManager.withdraw` first marks the recordings (one write each) and then calls the
queue. A database failure there leaves the request in flight alone until the retry. At
most one chunk or finish. Calling `queue.withdraw()` first, or cancelling the request in
flight before any write, closes it.

### R4 (note). A ride refused after a part was sent gets no delete call on withdrawal

`UploadQueue.withdraw` skips final rides. A ride `rejected` with an HTTP code after
chunk 0 was stored (for example chunk 1 answered 400) owes no delete, also before the
fix round. Decision 28 says a partly sent ride gets a delete call. The server drops an
unfinished ride after 24 hours, and the ride is on the consent screen's list with
Delete, so the rider can still do it.

### R5 (note). A recording made after agreeing again can be marked prepared by a late retry

When step (3) keeps failing, the rider agrees again and records a new ride, the retry
that finally works marks that new recording prepared too, and it is never sent. Safe
side; rare.

### A delete against a request that is about to start (read, then ran)

No window found. The cases walked through: a delete before the pick (nothing picked); a
delete after the lock is free and before `await` (the job has not started and never
runs); a delete during the dispatch of the job (cancelled before its first line); a
delete while `transport.send` runs (cancelled, the answer is dropped, note N1 of the
review still applies to bytes already on the wire); a delete after the answer and before
it is handled (the final check in `upload` drops the answer); a rider delete of a ride
whose owed delete call is out (not cancelled, the answer counts). Overlapping runs are
kept out by `UploadManager.runLock`, as before. Ran: the review's
`noChunkLeavesAfterADeleteThatLandsBeforeTheRequestIsRegistered` and the many threads
test pass; `RecheckQueueTest.aDeleteOfOneRideLeavesTheRequestOfAnotherRideAlone` and
`aRiderDeleteDoesNotCancelTheDeleteCallThatIsOut` pass.

### The "Uploaded rides" entry on the consent screen (read, then ran)

- Nothing else is reachable: `ConsentScreen` shows either the consent form or
  `UploadedRidesView`, which has Back, the cards and the delete dialog. No tab, no
  switch, no Start. `UploadedRidesScreenTest` (the fixer's, real activity) asserts that.
- No upload can start from there: Delete calls `UploadCoordinator.deleteUpload`, which
  asks for a run; the run's gate has no consent, so it sends owed deletes only.
- The list is `QueuedRide.mayBeOnServer`. Read against every way a ride ends: listed for
  `uploaded`, `delete_failed`, any owed delete, a ride refused or given up after a chunk
  was handed over until its delete is confirmed, and a ride not final that was handed
  over. Not listed: never handed over, a delete the server confirmed (200, 404, 410),
  and a ride the server itself reported gone (410 on an upload call). The one case the
  server can hold that is not listed is note N1 of the review (a cancelled chunk 0 that
  arrives after the delete call), unchanged. Ran:
  `RecheckQueueTest.everyRideTheServerHoldsIsOnTheConsentScreensList`: one ride through
  every mix of answers to chunk 0, chunk 1, finish and delete (200, 400, 404, 410, 426,
  429, 500, 503, no answer; delete also 403), with no rider action, a delete or a
  withdrawal, checked after each run and after 31 days: 17496 cases, in none does the
  small server hold a ride that is not on the list.

### Database migrations on a phone with the field build `30e8b0f` (ran)

- Upload queue: the field build has no `core-upload` module and no queue database
  (`git ls-tree 30e8b0f android/`). The new build makes it new at version 1. The fix
  round did not change the queue schema (`1.json` untouched, one DAO method added).
- Ride store: version 1 to 2 by Room's automatic migration, three nullable columns. The
  entities and `1.json` did not change between the commit that added the schema
  (`68fafb0`) and `30e8b0f`, so the committed file is the field build's schema. The tick
  JSON format did not change either (`core-model` diff: only `RadioReading.NOT_READ` and
  the assembler). The fixer's `RecorderMigrationTest` builds version 1 from the
  committed file.
- Ran, with a database written by the field build's own code:
  `FieldBuildFixtureMaker` in a checkout of `30e8b0f` wrote three recordings through
  that build's `RoomRideStore` (one finished with 6 ticks, one without a fix and one
  without a radio reading; one left open as after a process death; one with purged
  ticks). `FieldBuildUpgradeTest` opens that file with the code of `687e4d6`: version 2,
  all three recordings, every tick and reading as written, no origin; the open one is
  closed by the housekeeping call; a new recording keeps its origin; an old one can be
  deleted; all of it holds after closing and opening again.
  `FieldBuildAppUpgradeTest` starts the whole app on that file: the housekeeping at app
  start migrates and closes the open recording, the queue is new and empty, the switch
  is off, a run with the switch on prepares none of the old recordings, a run with a
  switch time of 0 takes them through the prepare step without an error (the queue stays
  empty and nothing is sent; 6 and 3 ticks give no ride), a withdrawal runs to its end, and an old recording can be deleted.
- Not covered: a database with a write-ahead log left by a kill (the fixture was closed
  cleanly), and the real phone.

## Question 2: the removed override and the split doubles

Compared `/tmp/rm-review-upload/tests-for-fix/android/` with the committed files.
`ReviewMutationKillTest.kt` is byte for byte the same. `ReviewFaultInjectionTest.kt` plus
`ReviewFaults.kt` hold the same lines as the original (sorted line diff): the only
differences are two imports, the package line, three comment lines, and the
`dropUploadBodies` override of `FaultyStore`, which went with the interface method.

What the removal changes: the sweeps run on the in-memory store, where "status and bodies
in one write" now holds by construction, so they can no longer see a store that writes
the two apart. That property now rests on Room alone (`QueueDao.updateState`,
`@Transaction`). The fixer's `RoomQueueStoreTest` checks that the bodies go with the same
call, not that a failure between the two statements undoes the first.
`RecheckRoomEndingTest.anEndingWhoseBodiesCannotBeDroppedChangesNothing` checks that on
Room with a trigger that fails the body delete. Ran: "threw true, status queued, chunks
2", and after the trigger is gone the ending works and keeps the delete body. So no real
failure was tested away, but the committed suite would not notice a store that stops
using one transaction; `RecheckRoomEndingTest` is worth taking over. The lower counts in
the report (58 kill points, 18 full disk points) follow from one write per ending.

## Question 3: N2, the reboot limit

`QueueClock.kt:45`: across a reboot queue time moves by the wall clock difference,
limited to 0 at the low end and one day plus the new uptime at the high end. By reading:

- Rides are kept longer on the phone: a phone that is off for N days more than once adds
  one day per reboot. The 30 and 14 day limits become "30 or 14 days of counted time".
  The server refuses rides older than 30 days by its own clock, so a ride kept too long
  is refused there (final, bodies dropped), not published late.
- Backoff and Retry-After: no request goes out early. Every wait is at most one day
  (the last backoff step, and Retry-After is read as at most a day), so the day one
  reboot adds covers any wait: retries and owed deletes are not later than before.
  Deletes are never given up, so none is lost.
- The uptime term matters: without it a phone that rebooted and then ran for days before
  the queue first looked would lose those days. With it, uptime since boot is counted in
  full. A wall clock set far ahead before a reboot now costs at most one day plus uptime,
  where it used to expire every ride.
- Not harmed: the weekly release on the server, the raw tick purge (it uses the wall
  clock of the recorder, not this clock), the order of deletes.
- `releaseNotBefore` comes from the server, so nothing shown to the rider moves.
- Unchanged and not from this fix: when the boot count cannot be read and the new uptime
  is longer than the old one, the reboot is not seen and only the uptime difference
  counts (`sameBoot`).

No harm found beyond rides kept longer and waits that can be longer by the off time.

## S2: mutation run, prepared, not run

Not started. Planned as one switched build: `fun M(id: Int) = Integer.getInteger("rm.mutant", 0) == id`
in `core-upload` (the app module sees it), one runner test per module that sets the
property, runs the module's test classes with JUnitCore on a daemon thread with a time
limit, and notes the first failing test per mutant. Mutants of `core-upload` that survive
its own tests also run against the app tests. The whole `core-upload` suite takes about
6 s, so 30 mutants fit one job. Leave out of the app runner: the R1 test (fails by
design) and the two `FieldBuild` tests.

| No. | Where | Change |
|---|---|---|
| 1 | `UploadQueue.withdraw` | final rides are ended too (no `!r.status.final`) |
| 2 | `UploadQueue.withdraw` | partly sent rides stay (`&& !r.attempted`) |
| 3 | `UploadQueue.delete` | reason is always `user` |
| 4 | `UploadQueue.delete` | a withdrawn ride owes no delete (owe only for `user`) |
| 5 | `UploadQueue.delete` | `waitingUpdate` kept |
| 6 | `UploadQueue.delete` | the request in flight is not cancelled |
| 7 | `UploadQueue.delete` | a delete call in flight is cancelled too (no `it.call != DELETE`) |
| 8 | `UploadQueue.delete` | the request of any ride is cancelled (no `it.order == r.order`) |
| 9 | `UploadQueue.exchange` | the job starts at once (`CoroutineStart.DEFAULT`); expected equal in effect, and the review's hook test may hang on it |
| 10 | `UploadQueue.exchange` | `inFlight` is set after the lock is free and the job started (the old window) |
| 11 | `UploadQueue.upload` | an answer handled after the ride ended is applied (no final check after the exchange) |
| 12 | `InMemoryQueueStore.update` | a final ride keeps its bodies |
| 13 | `RoomQueueStore.update` | `ended = false` |
| 14 | `RoomQueueStore.update` | two calls without a transaction (`dao.updateRide`, then `dao.dropUploadBodies`) |
| 15 | `QueueClock` | no upper limit (`maxOf(0L, w - a.wallMs)`) |
| 16 | `QueueClock` | limit without the uptime (`coerceIn(0L, MAX_OFF_MS)`) |
| 17 | `QueueClock` | limit of the uptime only (`coerceIn(0L, e)`) |
| 18 | `QueueClock` | no lower limit (`minOf(w - a.wallMs, MAX_OFF_MS + e)`) |
| 19 | `mayBeOnServer` | `DELETED` is always listed |
| 20 | `mayBeOnServer` | `DELETED` is never listed |
| 21 | `mayBeOnServer` | `UPLOADED` is not listed |
| 22 | `mayBeOnServer` | `DELETE_FAILED` is not listed |
| 23 | `mayBeOnServer` | `REJECTED` without the `deletePending` alternative |
| 24 | `mayBeOnServer` | `REJECTED` without `&& reason != REASON_EXPIRED` |
| 25 | `mayBeOnServer` | `REJECTED` without `attempted &&` |
| 26 | `mayBeOnServer` | the last branch is false |
| 27 | `UploadCycle.runOnce` | the gate is read before `finishWithdrawal` |
| 28 | `UploadCycle.runOnce` | a failing `finishWithdrawal` is thrown at once |
| 29 | `UploadManager.withdraw` | no `markPrepared` |
| 30 | `UploadCoordinator.cycle` (app) | the gate ignores `withdrawalPending` |
| 31 | `UploadCoordinator.dropWithdrawnRides` (app) | the note is cleared before `manager.withdraw` |
| 32 | `PrefsUploadSettingsStore.setWithdrawn` (app) | the switch time is not removed |
| 33 | `AppContainer.withdrawConsent` (app) | no `markWithdrawn` |
| 34 | `UploadCoordinator.headerFor` (app) | the origin is ignored |
| 35 | `AppContainer` (app) | `origin = { null }` at the recording manager |

Expected by reading: 8 and 7 survive the committed tests and are killed by
`RecheckQueueTest`; 14 survives the committed tests and is killed by
`RecheckRoomEndingTest`; 35 survives (no test starts a recording through the app's
`RecordingManager` and looks at the stored origin). None of this was run.

## Not checked

- S2, the mutation run.
- A ride store with a write-ahead log left behind by a kill.
- A real phone, WorkManager timing, the release build task with an http address.
- The CI jobs on GitHub.
- iOS (out of scope).
