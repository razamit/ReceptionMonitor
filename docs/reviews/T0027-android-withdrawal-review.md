# T0027 Android: review of the withdrawal and the upload switch on a full disk

Reviewer: Fable 5.2, fresh. Range `ee28a5f..4efc98d` on branch `w0027-android`. No product
code was changed. Test scripts are in `docs/reviews/T0027-android-withdrawal-tests/`.

Status: part 1 done (first reviewer). Re-check of the fix round `cc6675c..ccb01ff` done (second
reviewer, also Fable 5.2, fresh): see "Re-check of the fix round" below. Part 2 (5a7e462,
264de6a) is not written and there is no overall verdict yet.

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

# Part 2: Android 10 and the small items

Not started. Next: read 5a7e462 and 264de6a against `docs/reports/T0027.md` and finding 1 of
`git show main:docs/reviews/T0027-apps-review.md`, then the overall verdict.
