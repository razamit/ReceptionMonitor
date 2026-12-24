# 0039: a wall clock set back can send a ride recorded while uploads were off; three smaller notes on the upload switch

Status: open. Owner: the Android upload work for note 1, before uploads reach real riders. Notes 2
to 4 can wait. Source: docs/reviews/T0027-android-withdrawal-review.md, findings 5 to 8. None of
them comes from the change that was reviewed. By reading, not run.

## Symptom
1. **A ride from the off time can be sent (finding 8).** A recording may be sent when its start is
   not before the moment the switch went on. Both are wall clock times (`UploadCoordinator.eligible`,
   `UploadSettings.setEnabled`). If the clock goes back between the two, a recording made while
   uploads were off, or before the rider ever chose to share, looks newer than the switch:
   - The clock was ahead during the ride, by hand or from a bad network time, and was corrected
     before the switch went on. Every recording that started within that difference is sent.
   - The phone starts with a very old date, such as 1970 after a dead battery, and has no network to
     correct it. A switch on in that state is stored with that date. Then every recording still on
     the phone looks newer, up to the 7 days that raw ticks are kept. `RideStore` already guards the
     purge against this date (`MIN_PLAUSIBLE_WALL_MS`); the switch has no such guard.
   - A recording that is running while this happens counts by its start, so it is covered too.
2. **Two dialogs are true but do not say what the tap did (finding 5).** Switching on while a switch
   off is unsaved, on a disk that is still full, shows `upload_off_not_saved`: the rider tapped on
   and reads about off. A tap on the switch during an unsaved withdrawal shows `withdraw_not_saved`,
   which does not say that this is why the switch stayed, or how to get out of that state.
3. **A run that keeps failing can hold back a delete (finding 6).** While something is unsaved every
   background run ends in `Result.retry()`. A delete the rider asks for during that wait is appended
   behind the waiting job (`APPEND_OR_REPLACE`), so its call goes out only after the wait, which
   WorkManager doubles from 30 seconds up to 5 hours.
4. **The gate is asked outside the queue lock (finding 7).** `UploadQueue.upload` asks `mayUpload()`
   and then picks and sends. A tap in between lets one more request start, a chunk or the finish
   call. A withdrawal cancels it and owes a delete. A switch off lets it end, as with any request
   already in flight. When the queue database cannot be written, a withdrawal does not cancel it
   either, since `UploadQueue.delete` stores first.

## Evidence
- Note 1: `eligible` is `startedWallMs >= enabledSinceWallMs` with no other check of the order.
  `RecordingSummary.startedElapsedMs` does not help, since it starts again at every boot and the
  switch keeps no such time. iOS compares the same way (`enabledSince` in `UploadSettings.swift` and
  `UploadCycle.swift`).
- Note 2: `UploadsViewModel.setEnabled` and `ConsentViewModel.mayEnableUploads`.
- Note 3: `UploadWorker.doWork` and `UploadScheduler.now`. The backoff is WorkManager's default. Since
  T0027 S4 the app also saves inside the process, at most a minute after the disk is free while it
  runs, so this state is shorter. A job that is already waiting still waits for its time.
- Note 4: the window is a few instructions.

## Why it matters
Note 1 breaks the promise under the switch: rides recorded while it was off are never sent. It needs
no fault of the app, only a clock correction, and the rider cannot see it happen before the ride
shows in My rides. What goes out still passed the privacy filter. The clock changes this needs are
rare. The other notes break no promise.

## Scope to decide
- **Note 1, proposed:** when the switch goes on, count every recording on the phone as prepared, then
  save the switch. A recording is in the store from its start, so this covers a running one. Inside
  `UploadCoordinator.setEnabled`, before `settings.setEnabled(true)` and only when it is off:
  `manager.skip(rides.recordings().first().map { it.id })`, with a new `UploadManager.skip(ids)` that
  calls `store.markPrepared` for each under `prepareLock`. That is the first line of
  `UploadManager.withdraw`, without dropping the queue.
  - With a right clock nothing changes, since those recordings started before the switch anyway.
  - No change to what is stored or how: it uses the table `prepared_recordings` as a withdrawal does.
  - `setEnabled` becomes a suspend function, so the view model has to launch it, and two quick taps
    have to stay in order. If the marking fails, the switch stays off with the dialog there is now.
    So it is a few lines in the logic and some more in the view model and the tests, on code that
    was just reviewed. That is why it is here and not in T0027.
  - Keep the comparison of the times. It covers a phone that switched on before the update.
  - What stays: a clock that was ahead when the switch went on holds new rides back until the clock
    passes that time. That is the safe side, but the rider is not told.
  - A test: a recording that starts after "now", then the switch on, then a run sends nothing.
- Note 1 on iOS: the same fix, or a ticket of its own.
- Note 2: the texts, with the owner's look review of the other two.
- Note 3: a job of its own for deletes, or a shorter fixed backoff.
- Note 4: ask the gate again inside the lock, or accept it and write it down in the plan.

## Added 2026-12-24, from the re-check (findings 9 to 11 and 14 of the same review)
5. **A withdrawal whose note failed (finding 10).** "Off" reaches the disk only after the queue database
   took the drop. Smallest fix: `switchOffUnsaved = true` in `UploadSettings.markWithdrawn` when the write
   throws. By reading.
6. **A process started without the screen (finding 11)** does not start the loop that saves again.
   Smallest fix: one `retry.ask()` when the coordinator is made.
7. **What is left of an unsaved "off" (finding 9).** Android freezes and then ends the app before the
   disk is free and without a network: the next process has uploads on. Accepted, the dialog says so.
8. **Two short sentences (finding 14).** The export README should say that in a recording from Android 10
   made before 5a7e462 false may also mean that only voice was lost. Ticket 0013: an unknown stretch ends
   a dropout only when service follows it.
