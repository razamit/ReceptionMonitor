# T0027 Android: review of the withdrawal and the upload switch on a full disk

Reviewer: Fable 5.2, fresh. Range `ee28a5f..4efc98d` on branch `w0027-android`.
Status: IN PROGRESS. Part 1 read in full, tests written, first run started. Part 2 not read yet.

## Progress note (replaced by the findings at S1)

Done:
- Read every changed product file of part 1 and the queue, cycle and worker code under it.
- Wrote three test scripts in `docs/reviews/T0027-android-withdrawal-tests/` (copied into
  `android/app/src/test/kotlin/com/rzailabs/receptionmonitor/upload/` to run, not committed there).

Left for S1: run them, run the mutants (list in the handoff), write the findings.
Left for S2: read 5a7e462 and 264de6a against `docs/reports/T0027.md` and finding 1 of
`git show main:docs/reviews/T0027-apps-review.md`, overall verdict.

Findings so far, from reading (not yet confirmed by a run):
1. should-fix: the retry of an unsaved switch off (and of an unsaved note) runs only in a
   WorkManager job that needs a network and backs off. A disk that was full for one tap and
   free again leaves the choice unsaved until that job runs. A process end before it brings
   uploads back, with rides recorded while the switch showed off.
2. note: no test fails only the upload settings file. A `setWithdrawn` that drops its result
   would pass the suite.
3. note: the two locks (`UploadSettings`, the store) have no test.
4. note: a failed switch on while a switch off is unsaved shows the dialog for off only.
5. note: the dialog shown from the switch during an unsaved withdrawal does not say why the
   switch did not move.
