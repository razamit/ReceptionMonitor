# Progress

## 2026-12-24: second field APK, the leg rule in the Android app 🟡 PARTIAL

Scope: the owner asked for a version for the train ride, Claude helpers only. Nothing pushed or deployed.

- **Field APK**: dist/ReceptionMonitor-field-2026-12-24-4debeb5.apk (debug, not in git), guide
  docs/field/2026-12-24-android-field-test.md. No server address in it, so it uploads nothing.
- Merged to local main: the leg rule, F7 profile and geometry 2026-12-20.3 (decisions 30 and 34), the Android
  filter port (docs/reviews/W11-leg-port-review.md, verdict merge), ticket 0027 on Android
  (docs/reviews/T0027-android-withdrawal-review.md, verdict merge), ticket 0041 on Android, a 5 hour ride
  that a late last tick could lose, and the F6 station clip fix in SPEC.md and the model.
- Found on the way: the privacy model could publish samples inside a ride's own end station zone when the
  underground rule named that station. The Android port was right, iOS had the fault and is fixed on its branch.
- Proof: 440 Android tests, 0 failed; 850 of 850 stored cases; 641 airport cases equal to the model; model
  1,486 tests; 5,974 generated recordings, 0 failures; upload, resend and delete end to end against a local
  stack (207 and 67 samples accepted).
- After the APK, merged too: the iOS filter port with the station clip fix and ticket 0041
  (docs/reviews/W19-leg-port-review.md, verdict merge, 281 Swift tests), stored case 851 (ticket 0046).
- The CI checks run on that main by hand: Android 549 tests with the release builds, schema, ingest model,
  migrations check, pgTAP 483, all green.
- Not on main yet: the server re-check (w0025-server-recheck). S1 to S5 are done, the SQL of the ends equals
  the model on 27,194 rides. S6 to S8 and its full review are left.
- Not run: any phone, Xcode. New tickets 0042 to 0048.

## 2026-12-22: overnight build on the Linux server 🟡 PARTIAL

Scope: owner asked to build everything here and test what can be tested, Claude helpers
only, commit locally, no push or deploy. Each package was rerun by the conductor before
merge; reviews in docs/reviews/, tickets in docs/tickets/.

- Done and merged: W01 contract, W02 geometry (2026-12-20.2), W04 privacy spec and model,
  W05 database (pgTAP 131), W08 test endpoint Worker, W09/W10/W13 Android recorder,
  radio and active tests, W11 Android privacy filter, W17a Android field-test build,
  W18/W19/W20 iOS core, privacy filter and active tests (Swift on Linux only), W25/W26/
  W27 website (fixture data), W29a store drafts, W30 ingest reference model, W31 consent
  and privacy texts.
- Field APK: dist/ReceptionMonitor-field-2026-12-22-<commit>.apk (debug, not in git);
  guide docs/field/2026-12-22-android-field-test.md.
- In progress at time of writing: W06 ingest RPCs (S2-S3), second privacy filter fix
  (leg rule leak found by the W04 re-check).
- Not started: W07, W12, W21, W24, W28, Paper designs W15/W16, Mac/Xcode build, device runs.

## 2026-12-21: project start, routes research, decisions 🟡 PARTIAL

- Routes researched (Fable 5.2 helper): `docs/research/routes-report.md`.
- Owner picked: native Kotlin + Swift both now, Supabase + Netlify, no spike, blue accent,
  public repo under Apache-2.0, builds on the Mac. Decisions 1 to 10.
- Next: implementation plan in `docs/plans/`, then continue on the Mac.
