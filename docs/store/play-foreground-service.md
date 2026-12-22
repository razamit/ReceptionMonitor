# Play foreground service declaration (type location)

Draft for W29 S1 (plan section 9, decision 2). Pasted into Play Console, App content, Foreground service permissions. Source of the rules: `docs/research/routes-report.md` (the `location` type needs `FOREGROUND_SERVICE_LOCATION`; Play allows location through a foreground service when it "has been initiated as a continuation of an in-app user-initiated action" and "is terminated immediately after the intended use case").

## Declaration text

**Foreground service type:** Location

**Task description** (what the service does, and why it must run in the foreground)
The app measures mobile reception during a train ride. The rider opens the app, agrees to the disclosure and taps Start ride. The app then starts a foreground service that, every 5 seconds, reads the phone's GPS position and the radio state, and runs a short latency or speed test, so each reception measurement has a position on the rail line. The service shows a persistent notification with a Stop action for as long as it runs. The phone is usually in a pocket or bag with the screen off during a ride, so the work must continue when the app is not visible. Without a foreground service Android would stop location updates and the tests, and the ride would have gaps.

**User impact if the service is interrupted or deferred**
The recording stops and the ride has a gap from that point. The rider sees the notification disappear. TO CONFIRM against the app: whether it tells the rider that the ride was cut. What was recorded until then is kept and can still be uploaded, or deleted. There is no safety function and no data is lost beyond the missing part of the ride. A deferred start would record a ride that begins late, so the first part of the line would be missing from the measurement.

**How the service starts and ends (matches the policy for user-initiated location)**
- Start: only from the visible app, after the rider taps Start ride. It cannot start from the background, a boot receiver or a schedule.
- End: the rider taps Stop (in the app or in the notification); or 15 minutes pass without a fix on the track after a fix was seen; or 30 minutes pass from Start without any fix; or 5 hours pass; or the battery falls under 10 percent. The service then stops itself and removes the notification. (Plan section 3, "A recording ends on".)

**Permissions the service uses:** `FOREGROUND_SERVICE_LOCATION`, `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`, `POST_NOTIFICATIONS`. No `ACCESS_BACKGROUND_LOCATION` (decision 2). TO CONFIRM against the final manifest in W29 S3.

## Shot list for the required video

Target: one continuous screen recording, 60 to 90 seconds, English interface, a real Android phone running the release build. Play asks the video to show the feature from the user's point of view, the notification, and that it can be stopped. Record on a phone with a clean install so the consent screen shows.

| # | Shot | What must be visible | Seconds |
|---|---|---|---|
| 1 | Fresh install, open the app | Consent screen with the full disclosure, the unticked box, the Continue button | 8 |
| 2 | Tick the box, Continue | Location permission dialog (While using the app, precise), then notification permission | 10 |
| 3 | Home screen | Start ride button, the data budget line, the operator shown | 5 |
| 4 | Tap Start ride | The recording screen with a timer and position state; then press Home so the app is in the background | 8 |
| 5 | Pull down the notification shade | The persistent notification with the app name, text that it is recording, and the Stop action | 8 |
| 6 | The notification shade, then the Active apps list (Android 13 and later) | The foreground service running, to show it is visible to the user (the Active apps list shows apps with a running foreground service) | 8 |
| 7 | Return to the app | Live values updating every 5 seconds | 8 |
| 8 | Tap Stop in the notification | The notification disappears, the app shows the ride summary and the upload | 8 |
| 9 | Start again, wait with the screen off, check the notification, then Stop in the app | Same behaviour with the screen off, and the notification gone after Stop | 15 |

Notes for the recording: use a mock location app or a short real walk only if the build allows it, and say so in the console field for the video (the footage need not be on a train). Do not show other apps' personal data in the notification shade. Host the video as an unlisted YouTube link or a file the console accepts; the owner uploads it.
