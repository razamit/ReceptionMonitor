# T0027 Android: review of the withdrawal and the upload switch on a full disk

Three reviewers, each Fable 5.2 and fresh: part 1, the re-check of the fix round, part 2 with
this verdict. Range `ee28a5f..ccb01ff` on branch `w0027-android`: the withdrawal and the upload
switch on a full disk (6ab9887, 8809d7a), Android 10 (5a7e462), the small items (264de6a) and
the fix round (57027dd). No product code was changed by the review. Test scripts are in
`docs/reviews/T0027-android-withdrawal-tests/`.

# Overall verdict: merge

No blocker. The one should-fix (finding 1) is fixed and checked again. What is open are
notes, and none of them has to hold the merge back.

- **The promise holds.** In every order of taps, runs, process ends and disk faults that
  the reviewers could build, nothing leaves the phone after a withdrawal or a switch off
  while the process lives, and no dialog says something false. What is left is a process
  that Android freezes before the disk is free again (finding 9); the dialog warns of it.
- **Android 10 is right.** A loss of voice alone is no dropout while mobile data is
  connected, a real loss still goes out, and nothing changes from Android 11 on.
- **One thing to settle before dropout numbers are used, not in this branch:** finding 12.
  A phone registered for calls over data can stay "in service" for Android after the mobile
  network is gone. Those ticks are recorded as not read. Older than this ticket, on every
  Android version, and in no report so far.

| Finding | Severity | State |
|---|---|---|
| 1, the retry waits for a network | should-fix | Fixed in 57027dd, closed in the re-check |
| 2, 3, 4, tests that were missing | note | Closed by the tests of the fix round |
| 5 to 8, dialogs, a held-back delete call, the gate outside the lock, a clock set back | note | Open, in ticket 0039. Finding 8 is due before uploads reach real riders |
| 9, a process that Android freezes | note | Open. For the owner: accept in words, maybe one sentence in `upload_off_not_saved` |
| 10, the "off" of a failed note waits for the queue database | note | Open. One line in `UploadSettings.markWithdrawn` |
| 11, a process that starts without the screen does not start the loop | note | Open. One `retry.ask()` when the coordinator is made |
| 12, registered for calls over data, "in service" after the network is gone | note, not from this change | Open. Needs a ticket and two device checks |
| 13, Android 10 without voice: "no service" whenever data is not connected | note | Accepted in the rule table. Nothing to change |
| 14, two sentences of `264de6a` are a little short | note | Open. Half a sentence each |

For the conductor to decide: 9, 10, 11 and 14 (small, can follow the merge), and a ticket
for 12.

## What was checked

- Part 1: the withdrawal and the switch on a full disk. Every order of its steps up to
  depth 6 on the real files and classes (202778 nodes, nothing found), 10 breaks, the texts
  in both languages. Lists: "What I ran" and "Checked and found right" in part 1.
- The fix round: the retry inside the process, by reading, by the exploration at depth 5
  with a retry step (32661 nodes, nothing found), by a race test on the real loop (300
  rounds) and by breaks. Lists in "Re-check of the fix round".
- Part 2: the Android 10 mapping against the rule table and against the source of Android
  10 (and of 11 to 14 for the service state), the three test classes once (35 tests, 0
  failed), 6 breaks on a copy (6 caught), the two small items by reading. Lists in part 2.

## What was not checked

- No device, by any of the three reviewers. That covers a real full disk, WorkManager's
  real constraints, a frozen process, an Android 10 phone, a tunnel, a phone maker's build.
- The full suite on the head. The reviewers ran `:app` classes (parts 1 and re-check) and
  three classes of `:core-recorder` (part 2). The author's last full run is in S4 of
  `docs/reports/T0027-android.md`, on 57027dd.
- Release unit tests, `assembleRelease`, `LocalStackE2eTest` and CI on GitHub.
- A queue database that fails (finding 10 is by reading), and the screen after the
  activity is made again in the same process.
- Five of the nine breaks of the re-check, and the race test under any break.
- How long a phone stays registered for VoLTE after it lost the network, and Android 15
  and 16 for finding 12.
- The per-part lists are under "Not checked", "Not checked in the re-check" and "Not checked
  in part 2".

# Part 1: a withdrawal or a switch that does not reach the disk

Verdict for part 1: merge after fixes. No blocker. The promise holds as written: in every
order I could build, nothing leaves the phone while the process lives, and no dialog says
something false. Finding 1 is about what happens after the disk is free again.

## Findings

### 1. should-fix: the retry waits for a network, also after the disk is free again

What a failed switch off leaves undone is saved only by a WorkManager job
(`UploadCoordinator.setEnabled` calls `schedule()`, nothing else). The same holds for the
"uploads off" part of a withdrawal whose note failed, after the one launched try. That job
needs a connected network (`UploadScheduler.request`), backs off from 30 seconds up to 5 hours
while it keeps failing (WorkManager default, the request sets none), and a run asked for
later is appended behind the one that is backing off. On a full disk WorkManager may not
store the job at all, as the author's report says.

The case: the disk is full for one tap. The rider switches uploads off, reads the dialog,
frees space as it asks. The train has no reception, so the job does not run. The process
ends. The next process has uploads on with the old switch time and sends the ride recorded
while the switch showed off. `ReviewWithdrawalFaultsTest.aSwitchOffIsForgottenAlthoughTheDiskWasFreeAgainLongBeforeTheProcessEnded`
shows it on the real container (it passes: it asserts what happens now).

This does not break the promise, which ends with the process, and the dialog did warn. It
does go past the accepted limit, which is a disk that is completely full when the process
ends. Here the disk is free and only the retry is late. The sentence "The app will try to
save it again" rests on that job too. Riders of this app are on trains with bad reception.

Smallest fix: a retry in the process that needs no network. After a failed
`setEnabled(false)` or a failed withdrawal, a loop in the container scope:
`while (settings.switchOffUnsaved || settings.withdrawalPending) { delay(30 s); runCatching { finishSwitchingOff() } }`,
and one more try from `MainActivity.onStop`. Keep the WorkManager job as it is.

### 2. note: no test fails only the upload settings file

Every test of the change fails the whole folder or only the consent file. With
`setWithdrawn()` dropping the result of its write, all 43 tests of the change pass (mutant
m01), and the withdrawal goes on to remove the consent with no note on the disk.
Smallest fix: take `whenOnlyTheNoteCannotBeWrittenTheConsentFileIsLeftAlone` into the suite.

### 3. note: nothing tests that a failed switch asks for a background run

With `schedule()` called only after a saved switch, all tests of the change pass (mutant
m02). The retry of finding 1 then never starts. Smallest fix: take
`aSwitchOffThatIsNotSavedAsksForABackgroundRun` into the suite.

### 4. note: the two locks have no test

Without `@Synchronized` on `UploadSettings.setEnabled` and `saveSwitchOff`, a retry that is
inside its write can undo a switch on that came after it: the switch shows on and the store
holds off (mutant m03, all tests of the change pass). `ReviewSettingsLockTest` catches it and
can go into the suite. The lock of `PrefsUploadSettingsStore` (mutant m09) is caught by no
test, mine included, as the author's report says. I read it as needed and right: without it
the worker's version write can land between the failed "on" and its removal.

### 5. note: two dialogs are true but do not say what the tap did

- A switch on that fails while a switch off is unsaved shows `upload_off_not_saved`. The rider
  tapped on and reads about off. The text is true and the switch stays off.
- A tap on the switch during an unsaved withdrawal shows `withdraw_not_saved`. It does not say
  that this is why the switch did not move, or that the only ways on are a saved withdrawal
  and agreeing again, or a restart of the app.

For the owner's look review. No fix needed for truth.

### 6. note: one run that keeps failing can hold back a later delete call

While a switch off is unsaved and the disk stays full, every run ends in `Result.retry()`.
The owed deletes still go out in each run, but a delete the rider asks for during the
backoff is appended behind that job and waits for it, up to the backoff time. By reading
WorkManager's rules, not run. The fix of finding 1 shortens this state.

### 7. note, not from this change: the gate is asked outside the queue lock

`UploadQueue.upload` asks `mayUpload()` and then picks and sends. A tap between the two lets
one more request start, a chunk or the finish call. A withdrawal then cancels it and owes a
delete. A switch off lets it end, as the rule "a run stops after the request in flight"
says. When the queue database cannot be written, `delete` throws before it cancels, so the
request in flight ends too. Not changed by this range, and the window is a few instructions.

### 8. note, not from this change: a clock set back can send a ride recorded while off

`eligible` compares the wall time of the recording start with the wall time of the switch
on. A wall clock that was set back between the two makes a ride from the off time eligible.
By reading, not run. Worth a ticket, not part of this merge.

## The two things the author asked to weigh

- **`accept()` holds for the process when its write fails, a failed switch on does not.**
  This does not break the promise. Agreeing starts no upload: after a withdrawal the switch
  is off and going on needs the disk. The next process asks again, which is the safe side.
  The value left in memory can only be carried to the disk by a later withdrawal, which
  removes it. The exploration below has this step under every state of the disk.
- **The retry needs a network.** It does not break the promise inside the process. It is
  finding 1.

## What I ran

All in `android/`, under `flock /tmp/rm-heavy.lock`, `--no-daemon --max-workers=2`, module
`:app` only. The three test files were copied into the app's test folder for the runs and
removed again.

| Run | Result |
|---|---|
| The change's 8 classes for part 1 plus my 3, clean code | 48 tests, 0 failed (43 of the change, 5 mine) |
| `ReviewExploreTest`, depth 6, clean code | 202778 nodes, 174155 full sequences, 80010 runs that sent, not cut by time, 401 s, nothing found |
| 10 mutants, the same 48 tests each (exploration at depth 4) | see below |

`ReviewExploreTest` walks every order of: switch off, switch on, withdraw, the launched job
of the withdrawal, agree, a background run, a process end, an unrelated write of the settings
file, and the disk going full, free, or stuck for one of the two files. It uses the real
preference files, `ConsentManager`, `UploadSettings`, `UploadCoordinator`, cycle and queue.
After each step it checks what the rider was told: a chunk or finish starts only when the
rider's last word is consent and switch on; a tap without a dialog is on the disk; the dialog
for "on" shows only when the disk says off; while on, the switch time is not from before the
last off; a process end brings uploads or consent back only after a dialog warned of it.

| Mutant | Caught by the change's tests | Caught by mine |
|---|---|---|
| m01 the note's write result dropped | 0 | 2 |
| m02 no run asked after a failed switch | 0 | 1 |
| m03 lock of `UploadSettings` removed | 0 | 1 |
| m04 switch not held during an unsaved withdrawal | 1 | 0 (my walk copies that guard) |
| m05 `withdrawalUnsaved` set after the note | 7 | 2 |
| m06 always the dialog for "on" | 2 | 0 (no screen in my tests) |
| m07 retry flag cleared before the write | 6 | 3 |
| m08 failed removal of the note not reported | 2 | 1 |
| m09 lock of the preferences store removed | 0 | 0 |
| m10 consent screen before the consent write | 2 | 1 |

The change's tests caught 6 of 10. With mine 9 of 10. These 10 are other breaks than the 13
in the author's report, which I did not repeat.

## Checked and found right

- The gate closes in memory before any write, by three things that do not depend on each
  other: the switch, the note, `withdrawalUnsaved`. A run in progress stops before its next
  chunk and before the finish call.
- When the note fails the consent file is not touched. That is right: consent gone with the
  switch still on and no note would send the old rides once the rider agrees again.
- A failed "on" is taken out of memory inside the store's lock, so a later write of the file
  cannot switch uploads on. A failed "off" stays in memory, so a later write saves it.
- The retry cannot overwrite a newer choice: `saveSwitchOff` and `setEnabled` share a lock and
  a saved "on" clears the flag.
- A switch on after an unsaved off takes a new switch time. Rides recorded while off are not
  sent in the same process.
- The second tap guard, two quick taps on the switch and on the confirm button: no wrong
  dialog and no wrong state.
- The flags live in the container, so they hold for the process and not for a screen.
  The dialogs live in view models and survive rotation. Read, not run.
- The Hebrew and English texts say the same, and each is true in every state it is shown in.
  `withdraw_not_saved` warns of uploads starting again also when only the consent file
  failed and "off" is saved. That is more warning than needed, on the safe side.
- A damaged preferences file reads as empty: no consent, uploads off. Read, not run.

## Not checked

- A real full disk. The tests fail the folder, or put a folder where one file should be. A
  write that fails after the old file became the backup was not produced. I reasoned about it
  from how `SharedPreferencesImpl` works, from memory and not from its source.
- A queue or recorder database that cannot be written. Nothing injects that.
- WorkManager's backoff and its append rule: read, not run.
- The real `AppContainer.withdrawConsent` and the `MainActivity` guard inside the exploration:
  both are copied there. The container is real in `ReviewWithdrawalFaultsTest`.
- The screen after the activity is destroyed and made again in the same process.
- A device.

# Re-check of the fix round (`cc6675c..ccb01ff`)

Second reviewer, fresh. The fix is 57027dd: `upload/UnsavedRetry.kt`, its use in
`UploadCoordinator`, two calls in `MainActivity`, and tests. The author's account is S4 in
`docs/reports/T0027-android.md`.

Verdict of the re-check: the fix can be merged. No blocker and no should-fix. Finding 1 is
closed as far as a retry inside the process can close it; what is left is finding 9. The fix
brings no new fault that I could build. Findings 9 to 11 are notes.

| Finding of part 1 | Now |
|---|---|
| 1, the retry waits for a network | Closed. The app saves again by itself after 5, 10, 20, 40 seconds and then every minute, and at once when the rider leaves the app or comes back. A rest is finding 9 |
| 2, no test fails only the settings file | Closed. `whenOnlyTheNoteCannotBeWrittenTheConsentFileIsLeftAlone` is in the suite and catches break m01 |
| 3, no test that a failed switch asks for a run | Closed. `aSwitchOffThatIsNotSavedAsksForABackgroundRun` catches m02 |
| 4, the two locks have no test | Closed. `UploadSettingsLockTest` catches m03 and m09, the one that nothing caught before |
| 5 to 8 | Not fixed, moved to `docs/tickets/0039-android-upload-switch-notes.md` as they were written. Nothing in the code changed for them. Finding 8 (a clock set back) is the one that touches the promise and is marked there as due before uploads reach real riders |

## What I looked at in the retry

- **When it runs.** Only while a switch off or a note of a withdrawal is unsaved
  (`switchOffUnsaved || withdrawalPending`). Asked for after every tap on the switch, after
  the launched job of a withdrawal, and in `onStart` and `onStop`. A request with nothing
  unsaved does nothing. The first try comes 5 seconds after the request, or at once when a
  second request comes during a wait.
- **Thread.** The loop lives in the container scope, `Dispatchers.Default`. The request
  itself (`ask`) only reads two values in memory and is safe on the main thread.
- **What stops it.** Nothing unsaved any more: saved, or the rider switched on and that is
  saved. On a disk that stays full it goes on once a minute for the life of the process,
  with no wake lock. A failure of any kind keeps it going; only an `Error` ends it.
- **Two at once.** There is one loop and one reader of its channel. Three callers can be
  inside the same step together: the loop, the background run and the launched job of a
  withdrawal. The lock of `UploadSettings` and `withdrawLock` put them in a row and the
  second one finds nothing to do. Dropping the rides twice is harmless, as before.
- **A race with switching on again.** `saveSwitchOff` and `setEnabled` share the lock, and
  a saved "on" clears the flag inside it. So a try that comes second writes nothing, and a
  try that comes first is followed by the "on". The retry never writes "on": its only
  writes are "off" and the removal of the note, and both take the whole file from memory,
  where a failed "on" was already taken out under the store's lock.
- **A race with a second withdrawal, with agreeing again and switching on.** The removal of
  the note can land after a second `markWithdrawn` and clear the newer note. The rides were
  then dropped a moment earlier by the same try, the gate was closed all the time between
  (the note was set, and nobody else can clear it while this try holds `withdrawLock`), so
  nothing could be queued in between. A recording that starts in those milliseconds is not
  marked as prepared, and is held back by the switch time like every recording from before
  a switch on. After agreeing again and a saved "on", a try that finishes an older
  withdrawal marks the recordings that are on the phone at that moment and opens the gate.
  A ride that started in the minute before that is then never sent. That is the safe side,
  and the background run did the same before the fix.
- **Process death between the steps.** A try is: write "off" (one file, atomic through the
  backup file), drop the rides (database), remove the note (one file), ask for a run. After
  each prefix the disk holds a state that the next process handles: "off" saved and note
  still set means the gate stays closed and the next run drops again. A failed note with
  the rides already dropped and the process ended before the last write is the accepted
  limit, with the old rides already out of the queue. By reading, not run.

## Findings

### 9. note: what is left of finding 1 is a process that Android freezes

The author states it in S4, "What still can go wrong". The sequence: the switch off fails on
a full disk. The rider leaves the app (the try at that moment still finds the disk full),
frees space in another app and does not come back. No recording runs, so Android freezes
the cached process after a few seconds and the loop stands still. Android ends the process.
There is no network before that, so the WorkManager job did not run either. The next
process has uploads on. The same holds when the process ends within the first 5 seconds
after the disk is free: `ReviewWithdrawalFaultsTest.aSwitchOffIsStillForgottenWhenTheProcessEndsBeforeTheFirstTry`
shows that one (it passes: it asserts what happens now).

This is outside the accepted limit as worded (the disk is free), but nothing inside the
process can close it, and the dialog did warn that uploads may start again if the app
closes first. While a recording runs the process is awake and the loop does its work.
Smallest fix: none in code that I would ask for. For the owner: accept it in words next to
the accepted limit, and consider one more sentence in `upload_off_not_saved`, that the
rider should open the app again after freeing space. Opening it saves at once.

### 10. note, not from the fix round: the "off" of a failed note waits for the queue database

`finishSwitchingOff` writes "off" by itself only after a failed switch off
(`saveSwitchOff` returns unless `switchOffUnsaved`), and `markWithdrawn` does not set that
flag. After a withdrawal whose note failed, the only write that carries "off" to the disk
is `clearWithdrawal()`, and it comes after `manager.withdraw` worked. Sequence: the note
fails on a full disk, space is freed, and the queue database keeps failing for another
reason (a damaged file). Every try then ends before the write, "uploads on" stays on the
disk for the life of the process, and the loop goes on once a minute. On a disk that is
only full both recover together, so this needs a second fault. By reading, not run:
nothing injects a database failure.

Smallest fix: in `UploadSettings.markWithdrawn`, set `switchOffUnsaved = true` when
`store.setWithdrawn()` throws. The next try then writes the file first, and that write
takes "off" and the note from memory, with no database in the way. Not tried.

### 11. note: a process that starts without the screen does not start the loop

Only a tap, the launched job of a withdrawal, `onStart` and `onStop` ask the loop. A next
process that finds a note of a withdrawal on the disk, with the rides not yet dropped, and
that was started by the recorder service or by WorkManager, waits for the background run
and so for a network, as before the fix. The gate is closed while the note is set, so
nothing is sent. Smallest fix: one `retry.ask()` when the coordinator is made.

## What I ran in the re-check

All in `android/`, under `flock /tmp/rm-heavy.lock`, `--no-daemon --max-workers=2`, module
`:app` only. The review's test files were copied into the app's test folder for the runs
and removed again. Two of them changed: `ReviewExploreTest` did not compile on the new
code (the coordinator takes a scope now) and got the step RETRY, one try of the loop,
allowed whenever something is unsaved. `ReviewWithdrawalFaultsTest` ends the app's scope
after each test and its third test has a new name. New: `ReviewRetryRaceTest` and
`mutants_recheck.py`.

| Run | Result |
|---|---|
| `*.Review*` on the fixed code, exploration at depth 5 with the step RETRY | Exploration: 32661 nodes, 28254 full sequences, 10808 runs that sent, 4079 retries of which 2352 saved, not cut by time, 76 s, nothing found. `ReviewSettingsLockTest` (1) and `ReviewWithdrawalFaultsTest` (3) passed |
| `ReviewRetryRaceTest`, 300 rounds, seed 144653236517820 | Passed in 17 s: 217 failed taps, 126 rounds that ended with something unsaved, 23 runs that sent, nothing found |
| `mutants_recheck.py clean`: 11 test classes of the change plus the review's | 66 tests, the 60 of the change passed. The one failure was the first version of `ReviewRetryRaceTest`, see below |
| Breaks, the same 66 tests each (exploration at depth 4) | see below |

After a retry that ends well the exploration checks that nothing is unsaved, that the disk
says what the switch shows, that the note is gone and that the screen did not change. From
then on a process end must not bring the switch back.

`ReviewRetryRaceTest` runs the real container with the real loop. One thread asks the loop
all the time, so it tries at once and again and again. One thread makes the disk full and
free at random. The main thread taps off, on, withdraw and agree. After each round the
disk is freed and the loop has to save. Then the screen, the copy in memory and the disk
must say what the rider said last, a switch that is on must have the time of the last tap
on it, and a background run may send only with consent and switch on.

Its first version changed the disk also in the middle of a write. That left the backup
file next to a write that had reported success, so the next process would read the old
file. A full disk does not do that (the platform ignores a failed delete of the backup,
and deleting needs no space). The failures of that version were its own and are not a
finding. Now the disk changes only between two writes. All runs under breaks were made
with the first version, so the race test's results there do not count, and whether it
catches a break is not shown.

| Break | Caught by the change's tests |
|---|---|
| m01 the note's write result dropped | 1: `WithdrawalNotSavedTest.whenOnlyTheNoteCannotBeWrittenTheConsentFileIsLeftAlone` |
| m02 no run asked after a failed switch | 1, in `SwitchNotSavedTest` |
| m03 lock of `UploadSettings` removed | 1, in `UploadSettingsLockTest` |
| m09 lock of the preferences store removed | 1: `UploadSettingsLockTest.aWriteOfTheAppVersionCannotCarryAFailedSwitchOnToTheDisk` |
| m11 the retry writes "off" without asking the flag | I stopped this run after 10 minutes: one test class had not ended, and I do not know which. Until then 6 tests of the change had failed (`SwitchNotSavedTest` 3, `WithdrawalTest` 2, `RecheckWithdrawalTest` 1), and the exploration |
| m12 the retry does not look at the note, m13 the first failure ends the loop, m14 the retry drops no rides, m17 a saved "on" leaves the old "off" waiting | Not run: the shared lock was busy and my time ran out. They are in `mutants_recheck.py` |

The product code was restored with `git checkout` after each break and after the stopped run.

## Not checked in the re-check

- The frozen process and the sleeping phone: that the waits stand still is known from how
  the clocks work, not tried. No device.
- The loop itself inside the exploration: there it is one step on the walking thread. Its
  waits are covered by the author's `UnsavedRetryTest` (virtual time), its thread and its
  races by `ReviewRetryRaceTest` (real time, chance).
- A process end between the steps of a try, and a database that fails: by reading.
- A real full disk, WorkManager's real constraints and backoff: as in part 1.
- Five of my nine breaks (m11 partly, m12, m13, m14, m17), and the race test under any break.
- The author's 11 breaks of S4 were not repeated. Mine are other ones, except the four of
  part 1 that had to be caught now.
- `:app` only. The full suite of the author (422 tests on 57027dd) was not run again.

# Part 2: Android 10 and the small items (`5a7e462`, `264de6a`)

Third reviewer, Fable 5.2, fresh. I read the two commits against the rules in
`docs/reports/T0027.md` and the Android 10 table in `docs/reports/T0027-android.md` (S3 A),
and against the Android source, before the notes the second reviewer left in the handoff.
Those notes hold. What I add to them is finding 12.

Verdict for part 2: merge. No blocker and no should-fix. The change does what finding 1 of
`docs/reviews/T0027-apps-review.md` asked for and nothing else. Findings 12 to 14 are notes;
12 is not from this change and needs a ticket of its own.

## The question

Is there a radio state on Android 10 to 16 where a real loss of service is now recorded as
"not read" or as in service, or a phone with working data as "no service"?

- **From this change: no state where a real loss is hidden.** On Android 10 the new term
  needs data `connected` with a mobile network type, and Android 10 takes both away when
  the mobile network is lost (source below).
- **From this change, the other way round: one state, known and accepted.** An Android 10
  phone whose voice is never registered is "no service" whenever its data is not connected.
  The table says so. Finding 13 says what it costs.
- **Not from this change: one state, on every version, that no report names.** While the
  phone is registered for calls over data (VoLTE, Wi-Fi calling), Android can go on saying
  "in service" after the mobile network is gone. The reading is then in service for a
  moment and "not read" after that, never a dropout. Finding 12.

## What the change does

- `PlatformTelephonyMapper.service`: `voiceOnly` is true below Android 11 and false from
  there on. Nothing else in the mapper changed.
- `RadioReadingBuilder.build`: one new term. A snapshot that says out of service and is
  voice only counts as in service when the data listener says `CONNECTED` and its network
  type maps to 2G, 3G, LTE or NR. The type of the reading is then that of the data
  connection, so "in service without a type" cannot come from this path.
- Android 11 to 16: no reading changes. `voiceOnly` is false there, so the new term is
  false and the line gives what it gave before. By reading, and by break p5.
- No other code reads `ServiceSnapshot.inService` or `voiceOnly`. The status screen and the
  export read the finished reading.

## Android 10, state by state

| What the phone has | What Android 10 tells the app | Reading | Right |
|---|---|---|---|
| Voice registered | In service | As before the change | Yes |
| No voice, mobile data up (data-only SIM, or a phone with no voice on what is left of the network) | Out of service, data `connected` on LTE | The group, in service, LTE | Yes. This was a dropout for the whole ride before |
| The same, with Wi-Fi as the default network | The same. The recording keeps mobile data up next to Wi-Fi for its tests (`CellularNetworkBinding`) | In service, `transport: wifi` | Yes |
| The mobile network is lost | Out of service, data `disconnected`, no type | `NONE`, `false` | Yes |
| The mobile network is lost, Wi-Fi calling data is up | Out of service (unless calls are registered over Wi-Fi, see finding 12). Data can stay `connected`, and its type is then IWLAN | `NONE`, `false` | Yes. This is why the type has to be a mobile one. Break p3 |
| Limited to emergency calls, a cell is listed | Out of service, data not connected | `NONE`, `false` | Yes. A cell alone does not count. Break p4 |
| No voice, mobile network there, data not connected: mobile data off, connecting, a reconnect, roaming data off | Out of service, data in another state | `NONE`, `false` | No, for a phone without voice. Accepted in the table. Finding 13 |
| No voice, the data listener has not answered yet, or was refused | Out of service, no data state | `NONE`, `false` | The same case. Finding 13 |
| A tablet without calls | Android 10 copies the data registration into the voice state on such devices | In service when data is registered | Yes, with or without the new term |

What Android 10 does comes from its source, tag `android-10.0.0_r47`, read for this review:

- `ServiceState.getState()` returns the voice registration. The same line is in the tags of
  Android 11, 13 and 14 that I read.
- `GsmCdmaPhone.getDataConnectionState`: when the data registration is not in service the
  answer is `DISCONNECTED`, whatever the data call itself says ("open TCP sockets may still
  work but no data will flow").
- `DcTracker.onDataConnectionDetached` calls `Phone.notifyDataConnection()`, so listeners
  hear of it when the registration goes, not only when the data call ends.
- `TelephonyRegistry.notifyDataConnectionForSubscriber` calls the listener only for the
  default data connection. A connection for calls or for messages does not count as data.
- `ServiceStateTracker.combinePsRegistrationStates` and `ServiceState.getDataNetworkType`:
  with Wi-Fi calling data in use the data registration counts as in service without a mobile
  network, and the network type is then IWLAN. The mapper gives IWLAN no type.
- `ServiceStateTracker.useDataRegStateForDataOnlyDevices`: the tablet row.

So the second reviewer's note from memory (connected implies a data registration) is right
for the open source code. A phone maker's build can differ. The author's open item stays:
on an Android 10 phone, check that data stops being `connected` soon after a real loss.

One order of events is left, by reading: the service callback and the data callback arrive
one after the other on the listener thread. A tick that falls between them at the start of a
loss reads "voice lost, data still connected" and is one sample in service too many. The
two callbacks are milliseconds apart and the tick is a second. I would not change anything.

## Findings

### 12. note, not from this change: registered for calls over data, Android says "in service" after the mobile network is gone

`recorder/radio/PlatformTelephonyMapper.kt`, `service`: `state.state == STATE_IN_SERVICE`, on
every version. Older than this ticket. No report, ticket or review names it; the author's
list for the device has "a VoWiFi call" only as a case of a missing type.

What the app gets from `getState()` is not the modem's voice registration alone.
`GsmCdmaPhone.getServiceState()` puts the registration for calls over data (IMS) on top:

| Android | When the modem's voice is out and IMS is registered | Read at tag |
|---|---|---|
| 10, 11, 12 | Voice counts as in service, whatever the radio says | `android-10.0.0_r47`, `android-11.0.0_r48`, `android-12.0.0_r34` |
| 13, 14 | Voice takes the data registration state. Over Wi-Fi calling that is in service without a mobile network | `android-13.0.0_r1`, `android-14.0.0_r1` |
| 15, 16 | Not read | |

The comment in the Android 13 code gives the reason for its change: the IMS service
"reports IN_SERVICE for its voice registration state even if the device has lost the
physical link to the tower".

So after a real loss of the mobile network:

- Android 10 to 12, a phone registered for VoLTE: the service state stays in service for as
  long as the IMS registration is reported. How long that is depends on the phone and the
  network. I have no number and no device.
- Every version, a phone registered for Wi-Fi calling (train Wi-Fi): in service for as long
  as the Wi-Fi holds.

The mapper then says in service, from Android 11 as well, since it takes voice or data. The
builder finds no type: data is not connected or is IWLAN, there is no data registration, and
a serving cell counts only while its cell set is under 30 seconds old. The reading is in
service with the last cell for a moment and then null. On the server that is an unknown
stretch: no dropout, and a dropout that had started ends there. Before this ticket the same
ticks went out as `NONE` with `in_service: true`, also no dropout, so the ticket did not make
it worse. It is the answer to the question of this part all the same: a real loss recorded
as "not read".

Nothing to change in this branch. Smallest step: a ticket, and two lines for the device list
in `T0027-android.md`: a tunnel with a VoLTE phone on Android 10 to 12, and a tunnel on
train Wi-Fi with Wi-Fi calling on. If it shows, a possible fix from Android 11 is to take
service from the mobile registrations in `networkRegistrationInfoList` (transport WWAN) and
not from `getState()`. Not tried. Android 10 has no such list for apps; there the case could
only be left unknown, as it is now. Settle it before dropout numbers are used, like ticket
0013.

### 13. note: on Android 10 a phone without voice is "no service" whenever its data is not connected

`recorder/radio/RadioReadingBuilder.kt:61-62`. The rows "data not connected or not known" of
the table in `T0027.md`, asserted in `aVoiceOnlyLossIsServiceOnlyWithConnectedMobileData`.

For such a phone each of these is a dropout that did not happen: a data connection that is
set up again (a change of network type can do that), mobile data switched off for the ride
(the whole ride, and its tests all say `no_network`), roaming with roaming data off, and a
tick between the first service callback and the first data callback after the listeners are
registered. Each one counts in dropouts per 100 km.

I agree with the choice. The other way, leaving the group out when data is not connected,
would turn every real loss on an ordinary Android 10 phone into an unknown stretch, and
ordinary phones are the many. The phones it hits are few: a data-only SIM, or a phone with
no voice registration at all, on Android 10. A phone with VoLTE is not among them, since its
IMS registration counts as voice (finding 12). Nothing to change. Worth one sentence in the
method notes when Android 10 rides are published, and a look at the first Android 10 rides
from a data-only SIM if one ever comes in.

### 14. note: two sentences of `264de6a` are a little short

- `ExportZipWriter.kt`, README: "In recordings made before ticket 0027, false may also mean
  that the service state was missing." For a recording from Android 10 made before 5a7e462
  false may also mean that only voice was lost. The raw tick stores the finished reading,
  not the voice-only mark, so the file cannot tell. Smallest fix: half a sentence more.
- `docs/tickets/0013-w10-tick-time-budget.md`: "an unknown stretch ends a dropout" holds when
  service follows the stretch. When the phone is still out of service after it, the rules
  keep one dropout and leave the unknown seconds out. The conclusion of the paragraph (the
  dropout shrinks or disappears) is right as it stands.

## What I ran in part 2

In `android/`, under `flock /tmp/rm-heavy.lock`, `--no-daemon --max-workers=2`.

| Run | Result |
|---|---|
| `:core-recorder:testDebugUnitTest --tests '*.PlatformServiceStateTest' --tests '*.RadioReadingBuilderTest' --tests '*.SampleSchemaTest'`, once, on 5760018 | BUILD SUCCESSFUL. 35 tests (4, 26 and 5), 0 failed, 0 skipped |
| The same three classes on a copy of HEAD under `/tmp` (`git archive`), one break at a time | 6 of 6 caught, see below. The copy without a break: 35 tests, 0 failed |

| Break | Caught by |
|---|---|
| p1, Android 11 marked voice only (`<=` for `<`) | `PlatformServiceStateTest.fromAndroid11TheDataRegistrationIsPartOfTheAnswer` on SDK 30 |
| p2, Android 10 not marked voice only | Both Android 10 tests of `PlatformServiceStateTest` |
| p3, connected data of any type counts (IWLAN, unknown) | `PlatformServiceStateTest` on SDK 29, `RadioReadingBuilderTest.aVoiceOnlyLossIsServiceOnlyWithConnectedMobileData`, `SampleSchemaTest.randomReadingsAlwaysPassTheSchema` |
| p4, a serving cell counts too | The builder test and the random test |
| p5, the new term on every version | 5 tests: `PlatformServiceStateTest` on SDK 30 and 36, `aReadingExistsOnlyWhenServiceAndTypeAreKnown`, the builder test, the random test |
| p6, suspended data counts too | The builder test and the random test |

The breaks ran from a script kept outside the repo and were not added to
`docs/reviews/T0027-android-withdrawal-tests/`; each is one changed line, named above. The
worktree was not touched by them.

## Checked and found right in part 2

- The rule table in `T0027.md` (the two Android 10 rows) and the table in S3 A say what the
  code does, row by row. The comment at the head of `RadioReadingBuilder` does too.
- In service through the new term the reading is a full one: type from the connected data,
  the step from LTE to NR as before, cell and signal values as for any reading in service.
- Out of service through a voice-only loss the reading carries no cell and no signal value,
  as any reading out of service.
- "A loss reported by the platform always goes out" still holds in the random test, with
  the new term in its expectation. The test's expectation repeats the rule of the code, so
  by itself it would follow a wrong rule; the platform test on SDK 29 pins the rule from
  the other side (data-only LTE, a full loss, IWLAN).
- The mapper knows every network type Android 10 can give for data (1 to 20). Only unknown
  and IWLAN have no type.
- The data listener needs no permission on Android 10 for its state or its type, and the app
  holds none for the phone state. By reading `TelephonyRegistry` of Android 10.
- `264de6a`: the README line is in the debug build only and has a test. The paragraph in
  ticket 0013 is the consequence finding 5 of the apps review asked for. Finding 14 has the
  two small things.

## Not checked in part 2

- No device and no phone maker's build. Everything about Android itself is from the open
  source code of the tags named above. Android 15 and 16 were not read; for the change they
  do not matter, since nothing changes from Android 11 on.
- How long a phone stays registered for VoLTE after it lost the network (finding 12).
- The path from the Android 10 listener (`PhoneStateListener`) to the mapper is run by no
  test; the tests call the mapper. By reading.
- That real Android 10 phones fill the service state the way Robolectric's SDK 29 does.
- `DebugExportTest` (the README line), `:app`, and the full suite were not run in part 2.
  The author ran them in S3.
- That CI downloads the two extra platform files for Robolectric (SDK 29 and 30).
