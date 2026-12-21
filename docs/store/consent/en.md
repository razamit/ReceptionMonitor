---
consent_version: 1
lang: en
---
<!-- Consent screen text, English. The app shows everything below the front matter, without comments. Limit: 400 words. -->
<!-- REVIEW: own reading of Israeli privacy law (Amendment 13), no lawyer yet (decision 15). Revisit before the public store release (W29 S3). -->
<!-- TO CONFIRM: contact address privacy@rzailabs.com -->

# Before you start

RZ AI Labs measures mobile reception on train rides and publishes the results as open data. Nothing is recorded until you agree. You must be 18 or older.

## What we record

Every 5 seconds:
- Position along the rail line, GPS accuracy, speed.
- Seconds since the ride started (not clock time).
- Network type and connection state.
- Android only: signal strength, quality, serving cell identifiers, band, channel.
- Latency and speed test results, with network and Cloudflare site.
- Battery level, charging, screen state.

Once per ride:
- Phone maker, model, OS major version, app version.
- Network operator. Android also: SIM operator, roaming, second SIM. iPhone: the operator you pick.
- Start hour, length, measurement budget.
- A random ride ID and deletion code (the server keeps a scrambled copy).
- Version numbers: data format, rail map, filter, this text.
- How far GPS fixes lay beside the track, to tell cars from trains.
- If available, a Google Play or Apple app check.

Uploads carry part numbers and counts. We collect no name, phone, email, account, device or advertising ID, or contacts.

## What stays on your phone

The raw GPS trace, everything away from the rail line, the minute and second. Data is kept only on the rail corridor between station zones. A short transfer, or travel continuing along the track, can keep points near a station.

## What we cannot hide

The server sees when uploads arrive. Stops can be matched to the timetable. Supabase and Cloudflare see your IP address and keep short logs; we do not store it. A commuter's rides look alike, so someone who knows the commute may recognise them. We treat it as personal data.

## Who gets it

Everyone: CC BY 4.0 open data, released weekly, a week or more after upload. A ride shows route, stations, week, part of day, network group, platform. Phone, OS, app and SIM operator appear only in summary tables. Stored outside Israel: Supabase (Frankfurt), Cloudflare, GitHub.

## Your rights

Delete any ride in the app, or on the site with ride ID and code. A ride deleted in its first week is never published; later, copies already downloaded stay beyond our reach. To see or correct data, write to privacy@rzailabs.com with ride ID and code. Withdraw consent in settings.

Cost: mobile data, battery.

- [ ] I am 18 or older and I agree that my rides are recorded and published as described.

[Continue]  [Privacy policy]
