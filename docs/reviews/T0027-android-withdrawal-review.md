# T0027 Android: review of the withdrawal and the upload switch on a full disk

Reviewer: Fable 5.2, fresh. Range `ee28a5f..4efc98d` on branch `w0027-android`. No product
code was changed. Test scripts are in `docs/reviews/T0027-android-withdrawal-tests/`.

Status: S1 done (part 1: commits 6ab9887 and 8809d7a). S2 not started: part 2 (5a7e462,
264de6a) is not read and there is no overall verdict yet.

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

# Part 2: Android 10 and the small items

Not started. Next: read 5a7e462 and 264de6a against `docs/reports/T0027.md` and finding 1 of
`git show main:docs/reviews/T0027-apps-review.md`, then the overall verdict.
