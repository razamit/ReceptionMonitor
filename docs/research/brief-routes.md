# Brief: research the build routes for "ReceptionMonitor"

## Goal

The owner rode the Haifa to Jerusalem train on the Cellcom network and had terrible
reception, while klita-rail.vercel.app claims Cellcom is the best operator on that line.
We want an open source mobile app (Android and iPhone) that records cellular reception
during a train ride, tagged with GPS position, and uploads it to a server. A public
website then shows the crowd data per rail segment, per operator, per network type.
All data is open data. Hosting on free or cheap services (Netlify, Firebase or similar).

No code is written yet. Your job is research only: lay out the routes and the facts
needed to pick one. Check current official docs and store policy pages for every
platform rule. Never rely on memory for a policy; cite the URL for each claim.

## Questions to answer

1. **Android data access.** Which APIs give: operator (MCC/MNC, name), radio type
   (2G/3G/LTE/5G NSA/5G SA, including TelephonyDisplayInfo override types), RSRP, RSRQ,
   RSSNR/SINR, CQI, timing advance, cell ID, PCI, TAC, EARFCN/NRARFCN, band, carrier
   aggregation, roaming, SIM slot. For each, the permission it needs on Android 13 to 16
   and how often it updates (listener vs polling, throttling of requestCellInfoUpdate).
2. **Android background and Play policy.** A ride lasts up to about 2 hours with the
   screen off. Can a foreground service of type `location` started by the user from a
   visible activity keep collecting GPS plus cell info with only ACCESS_FINE_LOCATION
   (no ACCESS_BACKGROUND_LOCATION)? What does Play's Location Permissions policy and the
   Foreground Service type declaration (Play Console) require, and does this app fit the
   written definition of the FGS type you recommend? Any issue with READ_PHONE_STATE
   under "Permissions and APIs that access sensitive information"? Limits on dataSync
   or other FGS types in Android 15/16.
3. **iOS data access.** What CoreTelephony and other public APIs give today
   (serviceCurrentRadioAccessTechnology values incl. NR/NRNSA, carrier info status since
   iOS 16, anything for signal strength). State plainly what iOS can never give.
4. **iOS background and App Review.** Can the app keep recording location and run
   small network tests (latency, throughput via URLSession) for 2 hours in the
   background using the location background mode with When In Use authorization?
   Which App Review guidelines apply (2.5.4, 5.1.1, 5.1.2, anything on speed tests),
   privacy manifest and required-reason API needs.
5. **Measuring network quality.** Options for latency, download and upload throughput,
   DNS time, packet loss, with a data budget per ride (a 2 hour ride should not burn
   more than about 50 to 100 MB unless the user opts in). Compare: our own endpoint,
   Cloudflare speed endpoints (check their terms for third-party apps), M-Lab NDT7
   (client libraries for Android/iOS, its open data rules). Recommend a sampling plan.
6. **Framework.** Native Kotlin plus Swift vs Flutter vs React Native/Expo (with native
   modules). Check existing maintained packages for cell info on each, and existing
   open source apps we could fork or learn from (for example Network Survey, Tower
   Collector, M-Lab apps). License of each.
7. **Backend and hosting.** Firebase (Firestore, Functions, Hosting, App Check) vs
   Netlify (static site plus Functions plus a database such as Supabase or Neon Postgres
   with PostGIS) vs Supabase alone. Free tier limits and cost at about 1,000 rides a
   month with one sample every 5 seconds. Abuse protection for anonymous uploads.
   How to publish the open data (periodic CSV/GeoJSON/Parquet dumps).
8. **Rail geometry.** Where to get the Israel Railways line geometry and stations to
   snap GPS points to the track and cut it into segments: Israel MoT GTFS (does it have
   shapes for rail, license), OSM (ODbL and what that means for our open data), Israel
   Railways open data. Also note how GPS behaves inside trains and tunnels (the
   Jerusalem line has long tunnels).
9. **Privacy and open data.** How to anonymize traces before publishing (no device ID,
   per-ride random ID, drop points away from the rail corridor so home locations never
   leave the phone, coarse timestamps). Israeli Privacy Protection Law (Amendment 13,
   in force 2025) and whether location plus device model counts as personal data.
   Suggested license for the dataset (CC BY 4.0, ODbL, CC0).
10. **klita-rail.vercel.app.** What it shows, its claimed method and data sources, so our
    results can be compared with it.

## Deliverable

Write `docs/research/routes-report.md` in this folder, at most about 2,500 words:

- A short facts section per question above, each claim with its source URL.
- 2 to 4 distinct routes (they should differ by platform capability, framework or
  backend, not code style). For each: how it works, what it can never do, policy and
  review risk naming the exact policy category and whether the app fits its written
  definition, platform reach, what the user must grant, effort, work thrown away if
  rejected.
- Routes ranked by rejection risk first, then effort. One recommendation.
- A proposed data schema for one sample and one ride.

Follow these writing rules: no em dashes, plain sentences, no filler.

## Stop conditions

- Research only. Do not write app code, create accounts or sign up for any service.
- Stop and report if a key policy page cannot be reached; say which.

## Stopping points

- S1: questions 1 to 4 answered in the report (platform facts and policy).
- S2: questions 5 to 10 answered.
- S3: routes, ranking, recommendation and schema written. Done.

Reply to the conductor with the verdict in a few lines; the detail stays in the report.
