---
consent_version: 1
policy_version: 1
lang: en
---
<!-- Privacy policy, English. Published on the site at /en/privacy. Limit: 1,500 words. -->
<!-- REVIEW: this whole policy is our own reading of Israeli privacy law (Amendment 13), no lawyer (decision 15). Revisit before the public store release (W29 S3). -->
<!-- TO CONFIRM: privacy@rzailabs.com is a placeholder until the mailbox exists. -->

# ReceptionMonitor privacy policy

## Who is responsible

RZ AI Labs is the controller of the data described here. Contact: privacy@rzailabs.com. <!-- TO CONFIRM -->

## What ReceptionMonitor does

The apps measure mobile reception during train rides. We publish the results as open data under CC BY 4.0, so anyone can see how each operator performs along the track. The rail geometry comes from OpenStreetMap and stays under its own license (ODbL).

## Your choice

You have no legal duty to give this data. Without your consent the apps record nothing. You must be 18 or older. You agree on the consent screen before the first recording. If the consent text changes, the app asks again before it records.

## What the apps collect

Every 5 seconds while you record:
- Your position along the rail line, with GPS accuracy and speed. The position is placed on the track centre line on your phone. Your real coordinates are not sent.
- The seconds since the start of the kept part of the ride. This is not the clock time.
- Network type (2G to 5G) and connection state: service, mobile data connected or not, the phone's default network such as Wi-Fi on the train.
- On Android: signal strength and quality (RSRP, RSRQ, RSSI, SINR and related values).
- On Android: identifiers of the serving cell, its band and channel, and the number of neighbour cells. The cell ID itself stays on our server and is not published until we have reviewed whether that is safe.
- Results of latency and speed tests against our test endpoint on Cloudflare, with the network and the Cloudflare site that carried them.
- Battery level, charging and screen state. Tests stop when the battery is low.

Once per ride:
- Phone maker and model, OS major version, app version.
- The operator of the network. On Android also the SIM's operator, roaming and whether a second SIM is active. On iPhone, which cannot read these, the operator you pick.
- The hour the ride started (in Israel time), its length and the measurement budget (light or detailed).
- A random ride ID, and a random deletion code. Our server keeps only a SHA-256 hash of the code. The code lets you delete the ride later and proves that a request comes from the phone that made the ride.
- Version numbers of the data format, the rail map, the privacy filter and the consent text you agreed to.
- The distance, as a median and a high value in metres, by which your GPS fixes lay beside the track. It helps us tell a train from a car on a road next to the line. It stays on our server and is not published.
- When available, a check from Google Play or Apple that the upload comes from the real app. We keep only the result as a trust level.

With each upload, part numbers and counts so the server can put the ride together.

## What we do not collect

Name, phone number, email, account, device ID (IMEI, Android ID, IDFV), advertising ID, contacts, raw GPS trace, and the clock time of the ride beyond the starting hour. We do not store your IP address. The data has no name, account or device ID, but we do not call it anonymous (see "What stays linkable").

## What stays on your phone

- The raw GPS trace and the exact coordinates.
- Everything recorded away from the rail line.
- The minute and second of the ride. Only the starting hour is sent.
- Data is kept only on the rail corridor between station zones. The phone drops the part of a ride before it leaves the first station zone and after it enters the last. A short transfer (under 10 minutes), or travel that continues along the track after the train, can keep points near a station.

Before upload the app shows a summary: rides found, kept distance, stations, and what was dropped.

## What is published

Rides are released in weekly batches, one week or more after upload. A published ride shows: ride ID, route and station pair, week (or, for a rare station pair, the month it was uploaded), part of the day, network group, platform, trust level, schema and rail map versions, duration, sample count and test data used. Its samples show position on the track (line, kilometre and segment), speed, network, signal, cell and test values and battery state, as listed above.

Phone maker and model, OS version, app version, the SIM operator, roaming, second SIM, budget and filter version are not published, neither beside a ride nor in summary tables. One exception follows from how we repair mistakes: if we withdraw a faulty filter version, its rides leave the public files together, which shows that they used it.

## What stays linkable

We do not claim the data is anonymous. We treat it as personal data.

- Rides of one commuter repeat the same station pair, part of the day, network group and platform. On a pair with few riders, someone who knows your commute and operator can pick out rides that are probably yours and see in which weeks you rode.
- The samples differ by phone: which radio fields exist, the bands in use, the test sizes. Two rides from one phone can look alike, and the pattern can hint at the model.
- The stops of a ride can be matched to the public timetable. With the week and the part of the day that leaves a few trains, not one train on one day.
- Our server sees the moment an upload arrives. Our hosting providers see the IP address.

<!-- REVIEW: whether open publication of this data is lawful under Amendment 13 and what a regulator would call personal data. -->

## IP addresses and logs

We do not store IP addresses. To limit abuse we keep a keyed hash of the address (for IPv6, of its /64 prefix). The key changes daily and is deleted after 48 hours. Supabase and Cloudflare, which receive the uploads and run the tests, see your IP address. Supabase keeps gateway logs for about a day on our plan. Cloudflare's retention is not verified by us. Our own functions log no ride ID and no payload value. We keep the date an upload was received, not the time. <!-- REVIEW: provider log retention is unverified. -->

When you visit the website, two more services see your IP address and what your browser asks for: Netlify, which hosts the site, and OpenFreeMap, which serves the base map (style, map tiles and map fonts) on the map page. The site sets no cookies and runs no analytics. We do not receive their logs. <!-- REVIEW: Netlify and OpenFreeMap log retention is unverified. -->

## Where data is stored

Outside Israel.
- Supabase: the database, in Frankfurt. Uploaded sample rows are deleted once the nightly job has staged the ride, about two days later. Incomplete rides older than 24 hours are deleted.
- Cloudflare: the test endpoint and the public files, worldwide.
- GitHub: the publication job and the repository. The runner location is not verified.
- Netlify: hosting of the website. It sees the IP address of site visitors.
- OpenFreeMap: the base map on the website's map page. It sees the IP address of visitors who open the map.

<!-- REVIEW: cross-border transfer rules and any registration duty for a database of this kind. -->

## Your rights

- See: every ride is listed in the app. On the site you can open a released ride by its ride ID.
- Delete: delete each ride in the app. If you uninstalled the app, use the form on this page with the ride ID and the deletion code. The form sends your request straight to our ingest service, so the code reaches no other party. "My rides" in the app shows both values to copy.
- A ride deleted in its first week is never published.
- After release, deletion removes the ride from our server, from the public files and from every later release, and lists its ID as deleted. Copies that others already downloaded are beyond our reach. The deleted list lets users of old copies drop the ride.
- Correct or ask: write to privacy@rzailabs.com with the ride ID and code. We hold no name or account, so the ID and code are the only way to find your ride.
- Withdraw consent: in the settings of the app, at any time. Recording stops and unsent rides are dropped. Uploaded rides stay until you delete them, which needs no new consent.

## What it costs you

Mobile data for the tests, shown per budget before you start, and battery.

## Platform data collection and permissions

Android asks for precise location, because the cell information APIs require it, and runs a foreground service with a visible notification while you record. iPhone shows the blue location indicator. You start and stop every recording. The Play data safety form and the Apple privacy label are filled from the same list this policy is built from.

## Security

Uploads use HTTPS. The deletion code is stored as a hash. Raw location stays on the phone and is excluded from backups.

## Changes

We publish each version of this policy with a version number. A change to what is collected needs a new consent version, and the app asks again.

## Complaints

You may complain to the Privacy Protection Authority in Israel.
