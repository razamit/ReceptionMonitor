# T0027 on Android: a radio that was not read is not "no service"

Ticket 0027, decision 27, the rules in `T0027.md`, "For the apps". Branch `w0027-android`
from c9071c2.

Status: S1 (ticket 0027) and S2 (finding R1 of `docs/reviews/W12-recheck.md`, a failed
`commit()` when the rider withdraws consent) are done. S3 (findings 1, 5 and 6 of `docs/reviews/T0027-apps-review.md`, and the
upload switch on a full disk) is done. S2 and S3 have not had their review yet.

# S1: ticket 0027

## Behaviour now

| What the phone has | Before | Now |
|---|---|---|
| Sampler gave nothing (timeout, error) | `NONE`, `false`, `unknown`, `none` went out: a false dropout | No radio field goes out |
| No service state, no serving cell, data not connected | `in_service: false` | No radio field |
| In service (reported or proven), no network type found | `NONE` with `in_service: true`, with details | No radio field |
| Service state says no service | `NONE`, `false`, real `data_state` and `transport` | The same |
| Radio not read, operator known | The operator was lost with the reading | The operator stays in the tick |

The last row is not in the rules. More ticks count as not read now. Without this, a phone
that refuses the service listener could lose the operator on a whole ride, and the header
builder refuses a ride without an operator. If the identity read itself fails, the whole
sample is still null, as before.

## The path, step by step

| Step | "Not read" | "No service" |
|---|---|---|
| `RadioReadingBuilder.build` | null | reading with `NONE`, `inService` false |
| `RadioSample`, stored tick (`TickReadings.radio`) | null | the reading |
| Room, `ticks.readings_json` | no `radio` key | `radio` with `inService` false |
| Privacy filter (`KeptSample.readings`) | passed on unchanged | the same |
| `Sample`, chunk JSON | no radio field | the group of four |
| Status screen | a dash in every radio row | `NONE` and No |
| Debug export, `raw_ticks.jsonl` and `upload/ride_N.json` | no `radio`; no radio field | `radio`; the group |

No Room schema change and no migration: the readings are one JSON column, and `radio` could
already be absent there.

## Changes per file

Paths as shortened in `T0027.md`.

- `recorder/radio/RadioReadingBuilder.kt`: null without a service state and without proof
  (serving cell that is not too old, or data connected); null in service without a type.
  `NONE` from a listener is not a type. Comment rewritten.
- `recorder/radio/TelephonyRadioSampler.kt`, `recorder/readings/ReadingSources.kt`:
  `RadioSample.radio` is optional, and the network identity stays without it.
- `model/RawTick.kt`: `RadioReading.NOT_READ` removed.
- `model/Sample.kt`: the four fields are optional.
- `model/SampleAssembler.kt`: every radio field comes from the one optional reading. A stored
  reading with `NONE` while in service, from a build before this ticket, counts as not read.
- `app/src/debug/.../UploadPreviewBuilder.kt`, `ExportZipWriter.kt`: the note, its count and
  the README text of the export.

Tests: the three that asserted the old behaviour were turned (`ModelOutputTest`,
`ChunkBuilderTest`, `DebugExportTest`). `TelephonyRadioSamplerTest` follows the optional
reading. New: every Android row of the case table in `RadioReadingBuilderTest`; in the 3000
random readings of `SampleSchemaTest`, `NONE` exactly when out of service and `false` exactly
when the platform reported it; the identity without a reading; Room; the screen values; tests
and device values in an unread sample; a chunk with served, lost and unread samples; a ride
that was never read.

## Checks of S1

In `android/`, after `. ~/tools/env.sh`, each under `flock /tmp/rm-heavy.lock`, with
`--no-daemon --max-workers=2`.

| Command | Result |
|---|---|
| The new and turned tests on the old code, by class | 13 failed as expected: core-model 5 of 23 (both fixture tests among them), core-recorder 4 of 77, core-upload 3 of 9, app 1 of 11 |
| `./gradlew --continue :core-model:test :core-privacy:test testDebugUnitTest` | BUILD SUCCESSFUL, 0 failed in all modules, counts below |

| Module | Tests | Skipped |
|---|---|---|
| core-model | 23, `FixtureRoundTripTest` among them | 0 |
| core-privacy | 9 | 1 |
| core-nettest | 71 | 3 |
| core-recorder | 118 | 0 |
| core-upload | 76 | 2 |
| app | 67 | 0 |

Not run: release unit tests, `assembleDebug`, `assembleRelease`, the test against a local
stack (`LocalStackE2eTest`, skipped).

## Open

- Recordings the field build made before this change: a stored `NONE`, `false` that was only
  inferred looks the same as a reported one, so it cannot be repaired. By reading the code
  they are not sent: `UploadCoordinator.eligible` takes only recordings that started after the
  upload switch went on, and the field build had no uploads. The debug export still shows
  them as no service.
- Android 10 and its voice-only service state: fixed in S3.
- `transport` is `none` when the system call fails, as `T0027.md` notes. Not changed.

## What a device still has to show

- Whether the service state arrives before the first tick. If not, the first samples of a
  recording have no radio fields unless a serving cell is in the reading.
- How often a phone is in service with no type found (a VoWiFi call, a handover, a network
  type Android gives as unknown). Those ticks are now unknown.
- A tunnel: `in_service` false for the real loss, and the group back after it.
- Airplane mode: Android reports it as no service, so it counts as a dropout.

# S2: a withdrawal that is not on the disk (finding R1)

## Behaviour now

A withdrawal is two writes: the upload note (switch off, withdrawal pending), then the
consent file. Before, the result of both was dropped, so on a full disk the app looked done
and the next process had the old state.

| | When either write fails |
|---|---|
| Screen | Stays on Settings, with a dialog that says it was not saved and to try again. The consent screen does not show |
| Consent | Still shows as given, since that is what the next process reads |
| Uploads | Closed for the rest of this process, until a withdrawal is saved. The switch shows off. Switching it on does nothing but show the dialog again |
| Rides not fully uploaded | Dropped all the same, as far as the disk allows, with a delete call for a partly sent one. The request in flight is cancelled with them |
| Running recording | Stops, and is never queued |
| Retry | The background run tries to write "uploads off" again until it works. Only the rider's second tap withdraws the consent itself |

## The accepted limit

When neither the preferences nor the database can be written and the process then ends, the
phone comes back with the old state: consent given, uploads on, rides queued. The conductor
accepted this because the rider is told, uploads stay closed while the process lives, and
nothing looks done. The preferences file is not deleted as a fallback.
`theAppClosedWhileTheDiskIsStillFullComesBackWithTheOldState` pins it.

## Text for the owner's look review

String `withdraw_not_saved`, in a dialog with one OK button, like the one for a failed delete.

- Hebrew: ביטול ההסכמה לא נשמר, ולכן ההסכמה שלכם עדיין בתוקף. נסו שוב. אם זה קורה שוב, ייתכן שהאחסון בטלפון מלא וצריך לפנות מקום. בינתיים לא מתחילה אף העלאה חדשה, אבל אם האפליקציה תיסגר לפני שהביטול נשמר, ההעלאות עלולות להתחדש.
- English: Your withdrawal was not saved, so your consent still stands. Please try again. If this happens again, the phone may be out of storage and need some space freed. For now no new upload starts, but if the app closes before the withdrawal is saved, uploads may start again.

## Changes per file

Under `android/app/src/main/java/com/rzailabs/receptionmonitor/`.

- `PrefsWrites.kt` (new): `commitOrThrow()`.
- `upload/UploadSettings.kt`: the note and its removal throw when not written. A removal that
  fails puts the note back in memory, so the worker tries again. `markWithdrawn` switches off
  before it writes.
- `consent/ConsentManager.kt`: `withdrawalUnsaved` and `maySend()`. `accept()` ignores a failed
  write: the next process asks again.
- `AppContainer.kt`: the upload gate asks `maySend()`. The rides are dropped also when a write
  failed. A second tap after a saved withdrawal does nothing.
- `consent/ConsentViewModel.kt`, `ui/MainActivity.kt`, `ui/screens/SettingsScreen.kt`: the
  dialog, and the switch that stays off. The recorder is stopped either way.

## Where this left the proposed design

- `setAcceptedVersion` throws for every failed write, not only for a withdrawal. `accept()`
  catches it in one place, with the reason.
- The gate has a flag of its own, `withdrawalUnsaved`. In the proposal the closed gate rested on
  the pending note alone. That note is cleared once the rides are dropped, so with only the
  consent file failing a tap on the switch would have opened uploads again in the same process.
- The upload switch is held off while a withdrawal is not saved. Not in the proposal: without it
  the switch would show on while nothing is sent.
- The second tap guard in `withdrawConsent`: without it a second tap on a disk that has filled up
  says "not saved" about a withdrawal that is.

## Tests

The reviewer's: `RecheckQueueTest`, `RecheckRoomEndingTest`, `RecheckWithdrawalTest`,
`RecheckApps`, `FieldBuildUpgradeTest`, `FieldBuildAppUpgradeTest`. Changed in them: the header
comments, the fixture comes from the test resources instead of `RM_FIXTURE_DIR`, and the helper
that records a real ride moved to `RealRide.kt`, shared with `WithdrawalTest`.

Fixture: `core-recorder/src/test/resources/field-build-30e8b0f/recorder.db`, 36864 bytes, sha256
`1e1528e5eacbd68dae7946871784117eced7a0b6d931941ab6164e0d4ff7aa92`, one copy for both modules. All rows were listed before the commit: three
recordings named `done`, `open` and `purged`, nine ticks at 32.1 plus 0.001 per tick, 34.8, the
highest possible cell ID, battery 55. No real position, no device name, no identifier.

New: `WithdrawalNotSavedTest` (7, the real app container on real preference files),
`WithdrawFailedScreenTest` (2, the real activity), 3 in `ConsentViewModelTest`.

## Checks of S2

In `android/`, under `flock /tmp/rm-heavy.lock`, with `--no-daemon --max-workers=2`.

| Command | Result |
|---|---|
| `:app:`, `:core-upload:` and `:core-recorder:testDebugUnitTest` for the reviewer's classes, on the code before the fix | `RecheckWithdrawalTest.aWithdrawalWhoseNoteDoesNotReachTheDiskDoesNotLookDone` failed, as the reviewer found. The rest passed |
| The withdrawal and consent view model tests of the app (28), with one part of the fix broken at a time | 6 of 6 breaks caught, by 1 to 8 tests each: the gate without the flag, the note not put back, uploads off only after the write, no dropping after a failure, no second tap guard, the failed write ignored |
| `./gradlew --continue :core-model:test :core-privacy:test testDebugUnitTest assembleDebug` | BUILD SUCCESSFUL, 388 tests, 0 failed, 6 skipped |

| Module | Tests | Skipped | In the last run |
|---|---|---|---|
| core-model | 23 | 0 | up to date, nothing in it changed since S1 |
| core-privacy | 9 | 1 | up to date |
| core-nettest | 71 | 3 | up to date |
| core-recorder | 119 | 0 | ran |
| core-upload | 82 | 2 | ran |
| app | 84 | 0 | ran |

Not run: release unit tests, `assembleRelease`, `LocalStackE2eTest` (skipped), CI on GitHub.
The preference tests need a user that is not root, since root can write to any folder.

## Open after S2

- `setEnabledSince(null)` dropped the result of its write: fixed in S3.
- R5 of the re-check is a little wider: a removal of the note that fails is now tried again, and
  the retry marks recordings made in between as prepared, so they are never sent. Safe side, rare.
- R2, R3 and R4 of the re-check are unchanged.
- A full disk on a real phone was not tried. The tests use a folder that cannot be written, and a
  consent file that cannot be replaced.

# S3: Android 10, the upload switch on a full disk, two notes

## A. Android 10 (finding 1)

`ServiceSnapshot.voiceOnly` is set below Android 11. In the builder a voice-only "out of
service" counts as in service when data is `CONNECTED` on a mobile network type.

| Android 10, voice out of service | What goes out |
|---|---|
| Data connected on 2G, 3G, LTE or NR | The group, `in_service: true` |
| Data connected over Wi-Fi (IWLAN) or with an unknown type | `NONE`, `false` |
| Data in any other state, or not known | `NONE`, `false` |
| Any of the last two rows with a fresh serving cell | The same `NONE`, `false` |

When Wi-Fi is the default network and mobile data is connected too, the phone does have mobile
service: `in_service: true` with `transport: wifi`. From Android 11 nothing changed.

`PlatformServiceStateTest` runs on the platform code of SDK 29, 30 and 36, so Robolectric loads
two more platform files. CI has to download them too.

## B. The upload switch is not saved

| | Switching off fails | Switching on fails |
|---|---|---|
| Switch | Off | Stays off |
| Uploads | Closed at once, before the write | Never start |
| Rider | Dialog `upload_off_not_saved` | Dialog `upload_on_not_saved` |
| Retry | The background run, in the same step that finishes a withdrawal. It fails until the write works, so the worker comes back | The rider taps again |
| Queue | Kept. A switch is no withdrawal | Kept |
| Next process, if nothing was written | Uploads on, with the old switch time | Uploads off |

- **Switching on that fails:** the existing design has a case that goes the other way,
  `ConsentManager.accept()`, which holds for this process. It was not followed here: that one is
  followed by the consent screen in the next process, while a switch that uploads now and is off
  after a restart has nothing to tell the rider. So on needs to be on the disk first. The failed
  value is also taken out of memory. Otherwise the next write of the same file, such as the app
  version, would switch uploads on behind the rider's back.
- **Off, then on again:** on is tried. If it is saved, uploads open, and the new switch time
  leaves out what was recorded while they were off. If not, uploads stay closed and the dialog is
  again the one about switching off, since that is what can still go wrong.
- **So uploads do not stay closed for the whole life of the process in every case.** They do
  until the disk holds what the rider chose last. A withdrawal works the same way.
- **Switch and withdrawal both not saved:** the rides are dropped, the background run saves "off",
  and the gate stays closed until the withdrawal itself is saved, also if the switch goes on.
- **Accepted limit, as for a withdrawal:** if the process ends before any write worked, uploads
  are on again, and recordings made in between count as made with uploads on.
  `theAppClosedWhileTheDiskIsStillFullComesBackWithUploadsOn` pins it.

Reused from the withdrawal: `commitOrThrow()`, the step of the background run, and the dialog
(`WithdrawFailedDialog` is now `NotSavedDialog` with the text as a parameter). New:
`UploadSettings.switchOffUnsaved` and `saveSwitchOff()`. The withdrawal's own note could not be
used, since it drops the rides. The writes of the upload preferences run one at a time now, so
the worker cannot save a value that is about to be taken back.

### Texts for the owner's look review

Same dialog with one OK button as for `withdraw_not_saved`. The first says that the app tries
again instead of "try again", since the switch already shows off.

- `upload_off_not_saved`, Hebrew: כיבוי ההעלאות לא נשמר. האפליקציה תנסה לשמור אותו שוב. ייתכן שהאחסון בטלפון מלא וצריך לפנות מקום. בינתיים לא מתחילה אף העלאה חדשה, אבל אם האפליקציה תיסגר לפני שהכיבוי נשמר, ההעלאות עלולות להתחדש.
- `upload_off_not_saved`, English: Switching uploads off was not saved. The app will try to save it again. The phone may be out of storage and need some space freed. For now no new upload starts, but if the app closes before this is saved, uploads may start again.
- `upload_on_not_saved`, Hebrew: הפעלת ההעלאות לא נשמרה, ולכן ההעלאות נשארות כבויות. נסו שוב. אם זה קורה שוב, ייתכן שהאחסון בטלפון מלא וצריך לפנות מקום.
- `upload_on_not_saved`, English: Switching uploads on was not saved, so uploads stay off. Please try again. If this happens again, the phone may be out of storage and need some space freed.

## C. Findings 5 and 6

Ticket 0013 has the consequence: a timeout can hide a real loss of service. The README in the
export zip says that `false` in older recordings may also mean a missing service state.

## Checks of S3

In `android/`, under `flock /tmp/rm-heavy.lock`, with `--no-daemon --max-workers=2`.

| Command | Result |
|---|---|
| `:core-recorder:testDebugUnitTest`, the three classes for A, before the fix | 4 of 35 failed, as expected: 2 in `PlatformServiceStateTest`, 1 in `RadioReadingBuilderTest`, 1 in `SampleSchemaTest` |
| `:app:testDebugUnitTest`, the new `SwitchNotSavedTest` (9) and `SwitchFailedScreenTest` (3), before the fix | 12 of 12 failed |
| `DebugExportTest` without the new README line, in a run of 44 tests of the app | Only that test failed |
| The switch and withdrawal tests (19), with one part of B broken at a time | 7 of 7 breaks caught, by 1 to 9 tests each: off only after the write, a failed on not put back, on before it is saved, the flag kept after a saved on, no retry, a failed retry not reported, the rides of a withdrawal waiting for the switch |
| `./gradlew --continue :core-model:test :core-privacy:test testDebugUnitTest assembleDebug` | BUILD SUCCESSFUL, 405 tests, 0 failed, 6 skipped |

| Module | Tests | Skipped | In the last run |
|---|---|---|---|
| core-model | 23 | 0 | up to date |
| core-privacy | 9 | 1 | up to date |
| core-nettest | 71 | 3 | ran |
| core-recorder | 124 | 0 | up to date, ran whole after the fix of A |
| core-upload | 82 | 2 | up to date, nothing in it changed since S2 |
| app | 96 | 0 | ran |

Not run: release unit tests, `assembleRelease`, `LocalStackE2eTest` (skipped), CI on GitHub. The
one-at-a-time lock on the preference writes has no test of its own.

## Open after S3

- The retry runs in WorkManager, which waits for a network and stores its own work on the same
  disk. If that is full too, the next try is when another run is asked for, such as after a
  recording. The withdrawal has the same limit.
- Not tried on a device: a full disk, and an Android 10 phone. There, check that data stops being
  `connected` soon after a real loss of service. As long as it stays `connected`, the ticks go
  out as served.

# S4: fix round after the withdrawal review

Findings of docs/reviews/T0027-android-withdrawal-review.md.

## A. A retry inside the process, without a network (finding 1)

`upload/UnsavedRetry.kt` (new) is a loop in the scope of the app container. It sleeps until a switch
off or a withdrawal is not saved. Then it does the same step as the background run: save "uploads
off", and drop the rides of a withdrawal.

| | |
|---|---|
| Waits | 5, 10, 20 and 40 seconds, then one minute each, until it is saved |
| At once | When the rider leaves the app or comes back to it (`MainActivity.onStop`, `onStart`). The waits then start at 5 seconds again |
| On a disk that stays full | At most about one try a minute after the first 75 seconds, plus one for each time the app is left or opened. A try is one small preferences file; for a withdrawal also a look at the queue |
| Newer choice of the rider | Never overwritten: the loop looks again after each wait, and `saveSwitchOff` and a switch on share a lock |
| Stops | Once saved, or once the rider switched on and that is saved |
| Nothing unsaved | No timer and no write |
| Battery | No wake lock and no alarm. While the phone sleeps or Android freezes the process, the wait stands still or ends late |
| Thread | `Dispatchers.Default`, never the main thread |
| Second way | The WorkManager job is unchanged. After a save the loop asks for one more run, since a full disk may not have stored the first job and a delete may be owed |

Why this one: the loop covers every case the other ideas cover (a recording that starts, ticks or
ends) with one mechanism and no hook in the recorder. A recording keeps the process and the phone
awake, so the loop runs then too. The two calls in the activity are for the moments when waiting is
wrong: the rider was in the phone's settings to free space, or is about to close the app. The upload
gate needs nothing new, since every run already does this step before it asks the gate.

**The withdrawal of the consent itself is not retried.** The loop saves "uploads off" and drops the
rides, as the background run does. The dialog tells the rider that consent still stands and to try
again, and after it he may start a new recording. Withdrawing behind his back later would contradict
both. Until his second tap is saved nothing is sent in this process, and in the next one uploads are
off. If the owner wants the consent retried too, the text has to change with it.

The loop also finishes a withdrawal whose note is saved but whose rides could not be dropped, such as
after a database error or an app kill in between. Then something runs once a minute although the
switch is safe on the disk. The rides are still in the queue, so this is wanted.

### What still can go wrong

- The process ends while the disk is still full: accepted, as before.
- The process ends after the disk is free and before the next try: up to a minute, 5 seconds after
  the app was opened. Closing the app from its own screen tries first, but Android may end the
  process before that write is done.
- Android freezes a process in the background after a short time and may end it without waking it.
  If the space is freed while it is frozen, nothing is saved unless the rider opens the app again.
  The WorkManager job is the only other way then.

## B. Tests from the review (findings 1 to 4)

| Finding | Test | Fails when |
|---|---|---|
| 1 | `UnsavedRetryAppTest` (6, real container, no background run) and `UnsavedRetryTest` (7, virtual time) | see the table of breaks |
| 2 | `WithdrawalNotSavedTest.whenOnlyTheNoteCannotBeWrittenTheConsentFileIsLeftAlone` | the note's write result is dropped |
| 3 | `SwitchNotSavedTest.aSwitchOffThatIsNotSavedAsksForABackgroundRun` | a run is asked for only after a saved switch |
| 4 | `UploadSettingsLockTest` (2): the lock of `UploadSettings`, and the lock of `PrefsUploadSettingsStore` | that lock is removed |

- The reviewer's test for finding 1 asserted the fault: the ride is sent. It is taken over with the
  wanted end, as `aSwitchOffIsSavedOnceTheDiskIsFreeAlsoWithoutANetwork`. It waits for the retry before
  the process ends. In his version the process ends within milliseconds, which is the case above
  that no retry can save.
- His test for finding 3 counted jobs and could meet the run that the start of the app asks for. It
  waits for that one first.
- `ReviewExploreTest` is not taken over: it copies code of the container and takes a minute. It was
  run once on the new code, see below.
- `PhoneDisk.end()` cancels the scope of the app after a test, so a retry cannot go on in the next.

## C. Findings 5 to 8

In docs/tickets/0039-android-upload-switch-notes.md, not fixed. For finding 8 the ticket proposes a
fix without a change to stored data: when the switch goes on, the recordings on the phone count as
prepared. iOS compares the times in the same way.

## Checks of S4

In `android/`, under `flock /tmp/rm-heavy.lock`, with `--no-daemon --max-workers=2`.

| Command | Result |
|---|---|
| `:app:testDebugUnitTest` for `*UnsavedRetryAppTest` (5 tests then) and `*NotSavedTest`, before the fix | 23 tests, 4 failed as expected: all of `UnsavedRetryAppTest` except the one about a switch on. The tests for findings 2 and 3 passed, since they guard what is there |
| The switch, withdrawal, settings and screen tests, plus `ReviewExploreTest` at depth 5, on the new code | 55 tests, 1 failed: several requests at once made two tries. Fixed, and it passed in every later run. The exploration: 28623 nodes, 24572 full sequences, 10259 runs that sent, not cut by time, nothing found |
| `./gradlew --continue :core-model:test :core-privacy:test testDebugUnitTest assembleDebug`, on 57027dd | BUILD SUCCESSFUL, 422 tests, 0 failed, 6 skipped |

| Module | Tests | Skipped | In the last run |
|---|---|---|---|
| core-model | 23 | 0 | up to date |
| core-privacy | 9 | 1 | up to date |
| core-nettest | 71 | 3 | up to date |
| core-recorder | 124 | 0 | up to date |
| core-upload | 82 | 2 | up to date |
| app | 113 | 0 | ran |

Breaks put into the code, then the tests of `*UnsavedRetry*`, `*NotSavedTest` and `*UploadSettings*` (38;
for the last two rows only the 13 of `*UnsavedRetry*`). The first two ran alone. The rest ran in groups,
because the lock was busy, and each is matched to the tests that cover it. All were caught:

| Break | Caught by |
|---|---|
| The note's write result dropped | the test for finding 2, and no other |
| A run asked for only after a saved switch | the test for finding 3, and no other |
| Lock of `UploadSettings` removed | `aRetryThatIsStillWritingCannotUndoASwitchOnThatCameAfterIt` |
| Lock of `PrefsUploadSettingsStore` removed | `aWriteOfTheAppVersionCannotCarryAFailedSwitchOnToTheDisk` |
| A request during a try lost (channel without a buffer) | 5 of `UnsavedRetryTest` |
| A failed switch off does not start the loop | 2 of `UnsavedRetryAppTest` |
| A failed withdrawal does not start the loop | the withdrawal test of `UnsavedRetryAppTest` |
| No try on leaving the app and on coming back | the two tests for that |
| No run asked for after the loop saved | the reviewer's case |
| No second look after the wait | `itDoesNotWriteWhenTheRiderSettledItMeanwhile` |
| The loop on the main thread | 3 of `UnsavedRetryAppTest` |

Not run: release unit tests, `assembleRelease`, `LocalStackE2eTest` (skipped), CI on GitHub, a device.
That the wait stands still while the phone sleeps or the process is frozen is known from how the
clocks work, not tried.
