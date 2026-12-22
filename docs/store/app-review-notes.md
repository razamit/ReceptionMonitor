# App Review notes (App Store Connect)

Draft for W29 S1 (plan section 9, decision 2, App Store list). Paste into App Review Information, Notes. No sign-in is needed, so no demo account is given. Plain text, English (reviewers read English); a Hebrew line is added for the Israel storefront.

## Notes text

ReceptionMonitor records mobile reception during a train ride in Israel and publishes the results as open data. It uses location in the background for one purpose, shown below.

Why the app uses the location background mode
1. Recording starts only when the user taps "Start ride" on a visible screen, after a consent screen and the When In Use location permission. The app never starts recording by itself and never asks for Always permission.
2. A ride lasts up to 5 hours. The phone is usually locked in a pocket during a ride. While recording, the app takes a position and a short network test every 5 seconds, so each test result is tagged with a position on the rail line. If the app were suspended, the recording would stop and the ride would have gaps. This is why the app declares the location background mode and holds a background activity session while recording.
3. The system blue indicator shows while the app records in the background. The app also shows a recording state on screen.
4. Recording ends when the user taps Stop, 15 minutes after the last on-track position, after 30 minutes if no on-track position appears, after 5 hours, or at 10 percent battery. The app then stops location updates.
5. The location is used only for the stated purpose: placing reception measurements on the rail line. It is not used for advertising or analytics about the person. Points far from the track and points inside stations are deleted on the phone before upload. The raw GPS trace never leaves the phone.

What to expect when reviewing
- The data is useful only on the rail line in Israel. If you test elsewhere, the app keeps a ride on the phone, and the privacy filter removes every point away from the rail line, so nothing is uploaded. This is intended. [Owner: decide whether to add a demo mode or a short video; see the checklist.]
- iOS does not let apps read signal strength or the operator, so the iPhone app records network type, speed, latency and dropouts. The user picks the operator from a list.
- The app is for users 18 or older and needs consent before recording. A ride can be deleted in the app at any time.
- Privacy label and manifest: precise location, coarse location, performance data and other diagnostic data, not linked to the user, no tracking.
- Open source: the full source is public, so the behaviour above can be checked in the code.

Contact for review questions: RZ AI Labs, the contact email in the console (TO CONFIRM).

## Purpose strings (already in the app, for the reviewer's cross-check)

`NSLocationWhenInUseUsageDescription` in English and Hebrew, `ios/App/ReceptionMonitor/Resources/{en,he}.lproj/InfoPlist.strings`. `UIBackgroundModes`: `location`.
