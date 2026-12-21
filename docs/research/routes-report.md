# ReceptionMonitor: build routes research

Date: 2026-12-21. Research only, no code. Every platform or policy claim has its source next to it.
"Not verified" marks things I could not confirm from an official page.

Short link names used below:

- AREF = https://developer.android.com/reference/android/telephony
- FGS = https://developer.android.com/develop/background-work/services/fgs/service-types
- PLAY-SENS = https://support.google.com/googleplay/android-developer/answer/9888170
- PLAY-PREVIEW = https://support.google.com/googleplay/android-developer/answer/16585319
- PLAY-MINSCOPE = https://support.google.com/googleplay/android-developer/answer/17033915
- PLAY-FGS = https://support.google.com/googleplay/android-developer/answer/13392821
- ADOC = https://developer.apple.com/documentation
- ASR = https://developer.apple.com/app-store/review/guidelines/

## 1. Android data access

| Data | API | Permission (Android 13 to 16) |
|---|---|---|
| Operator MCC/MNC, name, SIM operator, roaming | `TelephonyManager.getNetworkOperator`, `getNetworkOperatorName`, `getSimOperator`, `isNetworkRoaming` | None listed (AREF/TelephonyManager) |
| Radio type (LTE, NR and older) | `getDataNetworkType` | `READ_PHONE_STATE` or `READ_BASIC_PHONE_STATE` (AREF/TelephonyManager) |
| 5G NSA, LTE CA, "5G+" icon state | `TelephonyCallback.DisplayInfoListener` gives `TelephonyDisplayInfo` override types `LTE_CA`, `LTE_ADVANCED_PRO`, `NR_NSA`, `NR_NSA_MMWAVE`, `NR_ADVANCED` | None when compiled on the Android 12 SDK or newer (AREF/PhoneStateListener, `LISTEN_DISPLAY_INFO_CHANGED` note; AREF/TelephonyDisplayInfo) |
| LTE RSRP, RSRQ, RSSI, RSSNR, CQI, timing advance | `CellSignalStrengthLte` | Through `getSignalStrength()`: none listed. Through `getAllCellInfo()`: `ACCESS_FINE_LOCATION` |
| NR SS-RSRP, SS-RSRQ, SS-SINR, CSI values, CQI report, timing advance | `CellSignalStrengthNr` | Same as above |
| Cell ID (CI/NCI), PCI, TAC, EARFCN/NRARFCN, bands, bandwidth, neighbours | `CellIdentityLte`, `CellIdentityNr` from `getAllCellInfo()` or `requestCellInfoUpdate()` | `ACCESS_FINE_LOCATION` (AREF/TelephonyManager) |
| Cell info as a listener | `TelephonyCallback.CellInfoListener` | `READ_PHONE_STATE` and `ACCESS_FINE_LOCATION` (AREF/TelephonyCallback.CellInfoListener) |
| Service state with cell identity | `ServiceStateListener`, `getServiceState` | Cell identity only with fine location; `getServiceState` also needs `READ_PHONE_STATE` |
| Carrier aggregation detail (component carriers) | `PhysicalChannelConfigListener` | `READ_PRECISE_PHONE_STATE` or carrier privileges (AREF/TelephonyCallback.PhysicalChannelConfigListener). A store app cannot rely on it. The only hints left are the `LTE_CA` override and `ServiceState.getCellBandwidths()` |
| SIM slot, dual SIM list | `SubscriptionManager.getActiveSubscriptionInfoList` | `READ_PHONE_STATE` (AREF/SubscriptionManager) |

Update rate: for apps targeting Android 10 or higher `getAllCellInfo()` returns cached data. `requestCellInfoUpdate()` asks for a refresh, but "in all cases, updates will be rate-limited and are not guaranteed", and the app should check `CellInfo.getTimeStamp()` (AREF/TelephonyManager). The docs give no interval. Not verified: the real refresh rate with the screen off, which must be measured on real phones. Listeners (signal strength, display info, service state) push on change.

Result: fine location alone covers almost everything. `READ_PHONE_STATE` adds only the SIM slot and the cell info listener, and its prompt reads as a phone call permission. Version 1 can leave it out or make it optional.

## 2. Android background and Play policy

- A foreground service counts as foreground location. The app "retains access when it's placed in the background, such as when the user presses the Home button or turns their device's display off", with service type `location`. `ACCESS_BACKGROUND_LOCATION` is only needed outside that case (https://developer.android.com/develop/sensors-and-location/location/permissions).
- The `location` type needs `FOREGROUND_SERVICE_LOCATION` plus coarse or fine location, and cannot be started while the app is in the background. Its written definition: "Long-running use cases that require location access, such as navigation and location sharing" (FGS). A user who taps "Start ride" on a visible screen and records a route fits that text.
- Play policy: location through a foreground service is allowed when it "has been initiated as a continuation of an in-app user-initiated action" and "is terminated immediately after the intended use case" is complete (PLAY-SENS). The ride must end on Stop, on arrival, or on a time limit.
- Play Console declaration for apps targeting Android 14+: per service type, a description, the impact if the task is interrupted, and a video of the user starting the feature. Preset cases for `location` are user-initiated location sharing, navigation and geofencing. The list is not exhaustive and a case can be typed in (PLAY-FGS).
- New rule, effective 2027-01-27 for apps targeting Android 17 (API 37): every app requesting `ACCESS_FINE_LOCATION` files a Play Console declaration explaining why coarse location or the location button is not enough. The declaration categories include "Network diagnostics" and "Live tracking" (PLAY-MINSCOPE, PLAY-PREVIEW). Our technical reason is solid: the cell info APIs themselves require fine location.
- `READ_PHONE_STATE` is not named among the restricted permissions that need a declaration (PLAY-SENS).
- User Data policy: an in-app disclosure and affirmative consent before collection, a privacy policy link, and no selling of the data (https://support.google.com/googleplay/android-developer/answer/10144311).
- `dataSync` services are limited to 6 hours per 24 hours for apps targeting Android 15 (https://developer.android.com/about/versions/15/behavior-changes-15). We do not need that type. I found no new limit on `location` services in the Android 16 page (https://developer.android.com/about/versions/16/behavior-changes-16).

## 3. iOS data access

What public APIs give:

- Radio generation per SIM: `CTTelephonyNetworkInfo.serviceCurrentRadioAccessTechnology`, with constants up to LTE, `CTRadioAccessTechnologyNRNSA` and `CTRadioAccessTechnologyNR` (iOS 14.1+) (ADOC/coretelephony/cttelephonynetworkinfo).
- Whether the active path is cellular and "expensive": `NWPath` (ADOC/network/nwpath).
- GPS position, speed and accuracy through Core Location.
- Anything the app measures itself: latency, throughput, failed requests.

What iOS can never give a store app:

- **Signal strength.** No RSRP, RSRQ, SINR or bars. CoreTelephony has no such API (ADOC/coretelephony), and private APIs fail guideline 2.5.1, "Apps may only use public APIs" (ASR).
- **Cell ID, PCI, TAC, band, EARFCN, carrier aggregation, neighbours.** Same reason.
- **The operator.** `CTCarrier` is "Deprecated with no replacement" since iOS 16 (ADOC/coretelephony/ctcarrier) and "returns static values for apps that are built with the iOS 16.4 SDK or later" (https://developer.apple.com/documentation/ios-ipados-release-notes/ios-ipados-16_4-release-notes). The user has to pick the operator in the app. A server-side guess from the upload IP's network owner is possible. Not verified: how well that separates Israeli operators and their virtual operators.

So iOS rides contain position, 4G or 5G, and active test results. They can never explain a bad result with radio values.

## 4. iOS background and App Review

- With the "Location updates" background mode and a `CLBackgroundActivitySession` (iOS 17+), "a when-in-use authorized app" keeps receiving location updates in the background. The session must start while the app is in the foreground (ADOC/corelocation/handling-location-updates-in-the-background, ADOC/corelocation/clbackgroundactivitysession-3mzv3). While updates flow the app is not suspended, so it can run small URLSession tests for the whole ride. Always authorization is not needed.
- Apple lists tracking "the precise path taken during a hike or fitness workout" as a fitting use of background updates (same page). Recording a ride path is the same shape.
- 2.5.4: background services only "for their intended purposes: VoIP, audio playback, location, task completion". We use location for location. Risk: a reviewer who sees the network tests as the real purpose. The answer is that every test result is tagged with the position.
- 5.1.1: privacy policy link, consent "even if such data is considered to be anonymous", and an easy way to withdraw. 5.1.2(i): permission before sharing personal data. 5.1.5: explain the purpose of location in the app. 2.4.2: no rapid battery drain (ASR).
- I found no guideline on speed tests or network tests. Limit: my read of ASR stopped after 5.2.5, so the last sections were not checked.
- Privacy manifest: required-reason APIs (file timestamps, UserDefaults, boot time, disk space) must be declared, and App Store Connect rejects uploads without it (ADOC/bundleresources/describing-use-of-required-reason-api). The privacy label must list precise location as collected.

## 5. Measuring network quality

- **Own endpoint.** Full control of size and timing, no third-party terms. Needs hosting with cheap egress near Israel.
- **Cloudflare speed endpoints.** The MIT library defaults to speed.cloudflare.com, sends results to Cloudflare, needs a browser timing API, and a full default run is about 1.2 GB (https://github.com/cloudflare/speedtest). Nothing grants third-party apps use of those endpoints. Cloudflare's website terms forbid automated use and use of materials without authorization (https://www.cloudflare.com/website-terms/). Not verified: whether those terms cover speed.cloudflare.com. Treat as closed.
- **M-Lab NDT7.** No API key. Limits: 40 tests per client per day, and automated clients "no more than 4 tests per day". Results including the public IP are published under CC0, with informed consent and a matching privacy policy required (https://www.measurementlab.net/develop/, https://www.measurementlab.net/aup/). A test runs up to 10 seconds per direction with no byte cap (https://github.com/m-lab/ndt-server/blob/main/spec/ndt7-protocol.md), which is about 60 MB per direction at 50 Mbit/s. Clients are community supported: Android last pushed 2024-06, iOS 2025-09, both Apache-2.0 (GitHub API). It cannot be the per-minute sampler. It can be an opt-in "full test" once per ride.

Sampling plan, about 35 MB per 2 hour ride:

| What | How | Every | Data per ride |
|---|---|---|---|
| Passive radio and GPS sample | platform APIs | 5 s | 0 |
| Latency and loss | small HTTPS request on a kept-alive connection, 3 s timeout, a timeout counts as loss | 15 s | about 1 MB |
| DNS time | resolve a fresh random hostname | 2 min | negligible |
| Download | 1 MB object, stop after 5 s | 5 min | up to 24 MB |
| Upload | 256 KB post, stop after 5 s | 5 min | up to 6 MB |
| Full test (opt in) | NDT7 once per ride | once | 50 to 150 MB |

True packet loss needs UDP or ICMP, which free web hosts do not offer. The HTTPS failure rate stands in for it.

## 6. Framework

- The UI is small. The hard parts are native on both platforms whatever the framework: the Android foreground service with telephony, and the iOS background session.
- Android libraries: NetMonster Core normalizes cell info across vendors (Apache-2.0, active 2026-11, https://github.com/mroczis/netmonster-core).
- Flutter: `flutter_cell_info` 0.0.7 (2026-06, wraps NetMonster), `carrier_info` 4.0.0 (2026-11), `flutter_foreground_task` 11.0.3 (pub.dev API). Thin packages, so we would still write our own platform code.
- React Native: `react-native-telephony` last released 2018, `react-native-signal-strength` 2016. `expo-cellular` is current but only exposes carrier data (npm registry). A custom native module is needed.
- Apps to learn from: Network Survey (Apache-2.0, active 2026-12, on Google Play, which shows Play accepts this kind of app; https://github.com/christianrowlands/android-network-survey), Tower Collector (MPL-2.0, https://github.com/zamojski/TowerCollector), RTR open-rmbt Android (Apache-2.0, https://github.com/rtr-nettest/open-rmbt-android).

## 7. Backend and hosting

Volume: 1,000 rides a month, up to 1,440 samples each, so about 1.4 million samples a month. Test payload egress is about 30 GB a month.

- **Firebase.** Firestore free: 1 GiB stored, 20,000 writes a day, 1 MiB per document (https://firebase.google.com/docs/firestore/quotas). One document per sample breaks the write quota, so a ride must be stored as a few chunk documents. Functions and Cloud Storage need the paid Blaze plan. Hosting gives 360 MB of transfer a day. App Check is free (https://firebase.google.com/pricing). No spatial queries.
- **Supabase.** Free: 500 MB database, 1 GB files, 5 GB egress, 500,000 function calls, project paused after a week without activity. Pro is 25 USD a month (https://supabase.com/pricing). PostGIS is an extension enabled in the dashboard (https://supabase.com/docs/guides/database/extensions/postgis). Not verified: that it is on the free plan.
- **Neon.** Free: 1 GB per project, 100 compute hours, 5 GB egress, PostGIS included. Paid is usage based at 0.35 USD per GB-month (https://neon.com/pricing).
- **Netlify.** Free: 300 credits. A production deploy costs 15, a GB of bandwidth 20, and 10,000 requests 2 (https://www.netlify.com/pricing/). Good for the static site, bad for 30 GB of test payload.
- **Cloudflare R2.** 10 GB free and no egress fee (https://developers.cloudflare.com/r2/pricing/). Fits the test payload and the open data dumps.

Sizing: raw rows in Postgres are about 300 MB a month and fill a free database in two to three months. Raw rides stored as compressed files are about 100 KB each, 100 MB a month. So: raw rides as files, only per-segment aggregates and a ride index in the database.

Abuse protection for anonymous uploads: app attestation (Play Integrity, App Attest; App Check wraps both), a one-time upload token per ride, rate limits per IP, plausibility checks (points on the corridor, train-like speed, steady cadence, Israeli MCC 425), and medians per segment so one bad ride cannot move a result.

Open data: a nightly job writes Parquet and CSV of anonymized samples plus GeoJSON of per-segment aggregates to public storage, with a dated archive.

## 8. Rail geometry

- **MoT GTFS.** I downloaded the feed dated 2026-12-20 (https://gtfs.mot.gov.il/gtfsfiles/israel-public-transportation.zip). It has 1,297 Israel Railways routes and 1,893 rail trips, and none has a `shape_id`. It gives stations and timetables, not track geometry. Its terms of use could not be read: the gov.il page returned empty content (https://www.gov.il/he/pages/gtfs_general_transit_feed_specifications).
- **OSM.** The only practical track geometry. Under the Collective Database guideline, our own measurements that only reference OSM features are not subject to share-alike. The guideline's own example is GPS traffic data stored alongside OSM roads (https://osmfoundation.org/wiki/Licence/Community_Guidelines/Collective_Database_Guideline_Guideline). Any track geometry we publish stays ODbL with attribution (https://osmfoundation.org/wiki/Licence/Licence_and_Legal_FAQ).
- **Israel Railways open data.** I found no official track layer. Not verified.
- **GPS in trains.** The Jerusalem line has a tunnel close to 12 km long (https://en.wikipedia.org/wiki/Tel_Aviv%E2%80%93Jerusalem_railway), with no satellite fix inside. Plan: keep sampling the radio, mark `loc_source` as interpolated, and place those samples along the track by time between the fixes on either side. Not verified: fix quality inside Israeli rolling stock.

## 9. Privacy and open data

- Amendment 13 has been in force since August 2025. Personal information is any data about a person who can be identified with reasonable effort, online identifiers included, and "location and traffic data" is in the highly sensitive category. Notices must name the controller and its contact details (https://www.pearlcohen.com/the-knesset-enacts-a-comprehensive-amendment-to-the-privacy-protection-law/). The exact date, 14 August 2025, comes from a search summary of Baker McKenzie and was not opened.
- A timed ride trace with a device model can point to a regular commuter. Treat it as personal data until anonymized. This is not legal advice. A lawyer should check the database duties before launch.
- Anonymize on the phone: a random ID per ride, no device ID, no account. Drop every point farther than about 150 m from the track, using geometry bundled in the app, so home and office never leave the phone. Upload track position instead of raw coordinates where possible.
- Anonymize on the server: do not store the IP (derive the network owner, then drop it). Publish the date and a one hour bucket instead of exact times. Publish the device model only when enough rides share it, else the maker.
- License: CC BY 4.0 for the dataset. CC0 is M-Lab's choice and maximizes reuse. ODbL would force share-alike on users. Code: Apache-2.0, which matches NetMonster and Network Survey.

## 10. klita-rail.vercel.app

- It shows a map of the rail network coloured by signal strength per operator, for 4G or 5G, and a trip checker that estimates minutes of good reception between two stations.
- Sources named in its "about the data" dialog: measurements "© Ookla" through the Ministry of Communications map (https://israelmoc.cellmaps.com/?page=Map), timetable from the MoT GTFS, tracks from OSM (read from https://klita-rail.vercel.app/app.js).
- Method, from the same text: the colour is the signal strength measured in the area of the track, in five levels, where "full" is above -75 dBm. Minutes are estimated from segment length and timetable. Partner and HOT mobile share one measurement layer. Tunnels are marked as having no data.
- So it is a model, not a ride test. Its signal values come from crowd measurements near the track, mostly not taken inside a moving train. It ignores loss through the carriage body, handovers at speed, cell load and actual data speed, and has nothing for tunnels. Good signal on that map with bad service on the train is not a contradiction. Our data can be compared per segment on RSRP (Android) and adds latency, throughput, failures and tunnels.

## Routes

All routes share the same policy position. Play: the Location permissions policy (foreground access through a `location` foreground service) and the foreground service declaration. Apple: guidelines 2.5.4, 5.1.1 and 5.1.5. The app fits the written definitions as long as recording starts from a visible screen, shows a persistent notification or indicator, and ends with the ride.

### Route A: two native apps, foreground-only location, Postgres backend (recommended)

- How: Kotlin app with a `location` foreground service, fine location only, NetMonster Core for radio values. Swift app with When In Use location and a background activity session. Our own test endpoint. Supabase (Postgres, PostGIS, an ingest function, file storage), a static site on Netlify, test payload and data dumps on R2.
- Can never do: radio values or automatic operator detection on iOS. Automatic ride detection on either platform. Carrier aggregation detail on Android.
- Policy risk: low to medium. Play asks for a foreground service video now and a fine location declaration from 2027-01-27, where "Network diagnostics" is a listed category. Apple risk is a reviewer questioning background mode.
- Reach: Android 10+ and iOS 17+.
- User grants: precise location while using the app, notifications on Android, and consent to publish the anonymized ride.
- Effort: about 4 to 6 weeks. Not verified, my estimate.
- Thrown away if rejected: little. The fallback is recording with the screen on, which keeps all of the code except the background part.

### Route B: same apps, Firebase backend

- How: Firestore chunk documents, App Check, Functions on the Blaze plan, Firebase Hosting.
- Can never do: spatial queries in the database. Segment statistics need a separate job.
- Policy risk and reach: the same as A. Effort: less at the start (App Check is built in), more later for aggregation and exports.
- Thrown away if we move off it: the storage layer and the security rules.

### Route C: one Flutter or React Native app with native modules

- How: shared UI over our own Kotlin and Swift modules for the service, telephony and background session.
- Can never do: anything more than A. The limits come from the platforms.
- Policy risk: the same as A, plus dependence on thin or abandoned plugins. Effort: not lower than A, because the shared part is the small part.
- Thrown away if a plugin fails: the bridge layer.

### Route D: automatic ride detection with background location (not recommended)

- How: `ACCESS_BACKGROUND_LOCATION` on Android and Always authorization on iOS, with geofences at stations.
- Policy risk: high. Play allows background location only for features "relevant to the core functionality" and says it "may reject apps that request or access background location without compelling justification" (PLAY-PREVIEW). A start button does the same job, so the justification is weak.
- Thrown away if rejected: the whole detection layer and the review time.

## Ranking and recommendation

1. Route A. Lowest rejection risk, and the backend can answer per-segment questions directly.
2. Route B. Same rejection risk, weaker fit for spatial data and exports.
3. Route C. Same rejection risk, more moving parts for no saved work.
4. Route D. High rejection risk for a convenience feature.

Recommendation: Route A, Android first. Android carries the radio data that can explain a bad ride. iOS follows as an "experience only" recorder with a manual operator picker. Check on real phones before building much: the cell info refresh rate with the screen off, and GPS behaviour on the Haifa to Jerusalem line.

## Data schema

Ride (one per recording):

| Field | Notes |
|---|---|
| `ride_id` | random UUID made on the phone, never reused |
| `schema_version`, `app_version`, `platform`, `os_version` | |
| `device_maker`, `device_model` | model published only above a ride count threshold |
| `operator_mccmnc`, `operator_name`, `operator_source` | source: `api` (Android), `user` (iOS), `ip_guess` |
| `sim_mccmnc`, `roaming` | Android only |
| `started_hour`, `duration_s` | start rounded to the hour |
| `line_id`, `from_station`, `to_station`, `direction` | set by the server after snapping |
| `sample_count`, `test_bytes_down`, `test_bytes_up` | |
| `consent_version`, `full_test_opt_in` | |

Sample (one every 5 seconds):

| Field | Notes |
|---|---|
| `ride_id`, `t_offset_s` | seconds from ride start, no absolute time |
| `lat`, `lon`, `accuracy_m`, `speed_mps`, `bearing` | dropped on the phone when off the corridor |
| `loc_source` | `gps`, `network`, `interpolated` |
| `segment_id`, `track_km` | set by the server |
| `rat` | 2G, 3G, LTE, NR |
| `display_override` | `NONE`, `LTE_CA`, `LTE_ADVANCED_PRO`, `NR_NSA`, `NR_ADVANCED` (Android) |
| `rsrp`, `rsrq`, `rssi`, `sinr`, `cqi`, `timing_advance` | Android |
| `nr_ss_rsrp`, `nr_ss_rsrq`, `nr_ss_sinr` | Android, when an NR cell is reported |
| `cell_id`, `pci`, `tac`, `arfcn`, `band`, `bandwidth_khz` | Android. Cell ID is kept on the server and left out of the public dump until reviewed |
| `neighbour_count`, `cell_info_age_ms` | Android, shows how fresh the radio values are |
| `data_state`, `in_service` | connected, suspended, no service |
| `latency_ms`, `probe_ok` | filled when a probe ran in this interval |
| `dns_ms` | when measured |
| `down_kbps`, `up_kbps`, `test_bytes` | when a throughput test ran |
| `battery_pct`, `screen_on` | to judge sample quality |

## Pages I could not reach

- The MoT GTFS terms of use on gov.il (empty content returned).
- The last part of the App Review Guidelines, after 5.2.5.
- An official statement of the `requestCellInfoUpdate` rate limit. The reference only says updates are rate-limited.
