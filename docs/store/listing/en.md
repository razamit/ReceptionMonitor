# Store listing text, English

Draft for W29 S1. Character counts are checked by `docs/store/listing/check-limits.py`. Limits used are in `docs/store/README.md`. App name is the working name; the final name needs the W00 check.

## Google Play (en-US)

**App name** (30 max)
ReceptionMonitor

**Short description** (80 max)
Measure mobile reception on Israeli train rides and share it as open data.

**Full description** (4000 max)
ReceptionMonitor measures how good your mobile reception is during a train ride in Israel. The results are published as open data, so everyone can see reception along the rail line, by operator and by network type.

How it works
- You tap Start ride. The app records until you tap Stop, you arrive, or the time limit is reached. A notification shows while it records.
- Every 5 seconds it notes your position along the rail line, the network type (for example 4G or 5G), the connection state, and the result of a short latency or speed test.
- On Android it also records signal strength and quality, and the serving cell, band and channel. That is what lets the map show where reception really drops.
- When the ride ends, the data is uploaded. Points away from the rail line, and points inside the stations where you board and leave, are removed on your phone first. The raw GPS trace never leaves the phone.

What we do not collect
Your name, phone number, email, account, device ID, advertising ID or contacts. There is no sign-in. We do not store your IP address, although our hosting providers see it while the upload happens.

Your data is public
Rides are published under CC BY 4.0 in weekly releases, at the earliest a week after upload. Each ride shows the route, stations, week or month, part of the day, network group and platform. A ride carries no name, but the rides of a regular commuter look alike, so we treat the data as personal data and ask for your consent first.

Your choices
- Recording starts only after you agree in the app. You must be 18 or older.
- You can delete any ride in the app, or on the site with the ride ID and deletion code. A ride deleted in its first week is never published.
- You can withdraw consent in settings at any time. Recording then stops.

What it costs you
The tests use mobile data, and recording uses battery. The app shows the data budget before you start, stops speed tests under 20 percent battery and saves the ride at 10 percent.

Good to know
- Available in Israel first.
- On the iPhone version, iOS does not let apps read signal strength or the operator, so the iPhone app records network type, latency, speed and dropouts, and you pick your operator.
- Open source under Apache-2.0. The code and the data are on the project site. Operator: RZ AI Labs.

## Google Play, what's new (500 max)
First release. Record a train ride, see your reception, delete any ride you recorded.

## App Store (en-US)

**Name** (30 max)
ReceptionMonitor

**Subtitle** (30 max)
Train reception, open data

**Promotional text** (170 max)
Record the mobile reception on your train ride in Israel. Results are published as open data, with no account and no name.

**Description** (4000 max)
ReceptionMonitor measures how good your mobile reception is during a train ride in Israel. The results are published as open data, so everyone can see reception along the rail line, by operator and by network type.

How it works
- You tap Start ride. The app records until you tap Stop, you arrive, or the time limit is reached. A notification shows while it records.
- Every 5 seconds it notes your position along the rail line, the network type (for example 4G or 5G), the connection state, and the result of a short latency or speed test.
- The iPhone app records network type, speed, latency and dropouts. iOS does not let apps read signal strength or the operator, so you pick your operator.
- When the ride ends, the data is uploaded. Points away from the rail line, and points inside the stations where you board and leave, are removed on your phone first. The raw GPS trace never leaves the phone.

What we do not collect
Your name, phone number, email, account, device ID, advertising ID or contacts. There is no sign-in. We do not store your IP address, although our hosting providers see it while the upload happens.

Your data is public
Rides are published under CC BY 4.0 in weekly releases, at the earliest a week after upload. Each ride shows the route, stations, week or month, part of the day, network group and platform. A ride carries no name, but the rides of a regular commuter look alike, so we treat the data as personal data and ask for your consent first.

Your choices
- Recording starts only after you agree in the app. You must be 18 or older.
- You can delete any ride in the app, or on the site with the ride ID and deletion code. A ride deleted in its first week is never published.
- You can withdraw consent in settings at any time. Recording then stops.

What it costs you
The tests use mobile data, and recording uses battery. The app shows the data budget before you start, stops speed tests under 20 percent battery and saves the ride at 10 percent.

Good to know
- Available in Israel first.
- Open source under Apache-2.0. The code and the data are on the project site. Operator: RZ AI Labs.

**Keywords** (100 max, comma separated)
train,rail,reception,signal,cellular,5G,4G,latency,speed test,coverage,Israel,network,open data

**What's New** (4000 max)
First release.

**Support URL**: the site page with the contact address (TO CONFIRM, hostname not final).
**Marketing URL**: the site root (TO CONFIRM).
**Privacy policy URL**: the site privacy page, English and Hebrew (TO CONFIRM).
