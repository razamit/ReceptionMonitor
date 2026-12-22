# Progress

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
