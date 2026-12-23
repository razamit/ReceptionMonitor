# 0037: iOS does not store why a radio was not read; two differences between the apps are not written down

Status: open. Owner: the iOS recorder, before the first device test in a tunnel.
Source: docs/reviews/T0027-apps-review.md, notes 3 and 4.

## Symptom
1. "iOS names no data service" and "no technology while the cellular path is satisfied" are stored
   as the same tick: no reading and no raw string (`RadioMapping.swift`, `snapshot`).
2. The apps differ in two situations, and neither report says so:
   - The SIM is missing or switched off in the middle of a ride: Android sends a dropout, iOS
     leaves the group out.
   - The platform reports no service while data is up: Android sends a dropout, iOS leaves the
     group out.

## Evidence
The review walked the case table of docs/reports/T0027.md through the code of both apps.

## Why it matters
docs/reports/T0027-ios.md asks for a device check: do an identifier, no technology and a satisfied
path ever occur together? A recording cannot answer that as long as both cases look the same.
The differences matter to anyone who compares dropouts between Android and iPhone.

## Scope to decide
- Keep a reason in the tick that stays on the phone, like `rawTechnology`, and show it in the raw
  export. It must not reach an upload.
- Write the two differences into the method page or the data README, or bring the apps together
  after the device test.
