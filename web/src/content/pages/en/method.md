---
title: How we measure
description: How the apps record reception on a train, how rides are checked and how the map values are worked out.
---

# How we measure

Riders record their own train rides with the ReceptionMonitor app. Each ride is one test of what a phone on that train actually got. This page explains what the app measures, how the server checks a ride, and how the numbers on the map are calculated.

## During the ride

The rider starts a recording before the train leaves and stops it at the end. Every 5 seconds the app records:

- The position from GPS. On the phone it is moved onto the track centre line, and that point on the track is uploaded, not the raw GPS fix. The public files carry only the line and the kilometre along it, never coordinates.
- The network type (2G to 5G), whether the phone has service, and whether mobile data is connected. 5G includes non-standalone 5G (NSA), where the phone uses 5G alongside a 4G anchor, so "time on 5G" counts both.
- On Android, the signal strength and quality of the serving cell (RSRP, RSRQ, SINR and related values), its band, and the operator.
- On iPhone, the network type and connection state only. iOS does not let apps read signal strength or the operator, so the rider picks the operator by hand.

The app also runs active tests against our own test endpoint:

| Test | Light (default) | Detailed (opt in) |
|---|---|---|
| Latency probe | every 15 seconds | every 10 seconds |
| Download | 1 MB every 5 minutes, cut at 5 seconds | 4 MB every 4 minutes, cut at 8 seconds |
| Upload | 256 KB every 5 minutes, cut at 5 seconds | 1 MB every 4 minutes, cut at 8 seconds |
| Data cap | 18 MB an hour | 80 MB an hour |

The tests always go over the cellular network, even when the phone has joined the train Wi-Fi. They run on schedule in bad coverage too. A test that fails or is cut short counts as a result. Skipping tests when the signal is weak would make every network look better than it is. When our own endpoint fails, that result is marked and never counted against the network.

A dropout is counted on the server, the same way for both platforms. It is a stretch of the ride in which the phone reports no service. Service without data is not a dropout: it lowers the "Time with data" value instead.

Sometimes the phone cannot read the state of the network. We treat that time as unknown. It never counts as no service, and it is left out when we work out the shares of time.

## Privacy filter on the phone

Before anything is uploaded, the app keeps only the parts of the ride that lie on the rail corridor between stations and cuts the recording into station to station legs. Each leg becomes its own ride with a random ID. Everything away from the track stays on the phone. The [privacy policy](/en/privacy) lists every field.

## Checks on the server

The server checks every ride again. It rejects a ride outright when:

- a point lies more than 10 metres from the track,
- the format or the start hour is wrong, or the ride is in the future or older than 30 days,
- the ride does not start and end near stations,
- the uploaded positions and speeds show a long stretch between stations that is slower than a train,
- the uploaded positions and speeds show a long stay near a station on the way.

The app normally cuts the recording at a long slow stretch, before anything is uploaded. A train that crawls for a long time between stations can still be rejected, and that ride is then missing from the map.

A long stay near a station on the way normally splits the recording into two rides on the phone, and each can be published by itself. The server rejects a ride that still has such a stay in it, because it may show time spent off the train.

Two softer checks keep the ride on the server but leave it unpublished: speeds no train reaches (or a ride that hardly moves or stops for over 20 minutes), and a network that does not fit, meaning a country code other than 425, an unknown network group, or an operator that does not match the internet provider the upload came from. The 425 country code covers the Israeli and the Palestinian networks, which have their own groups on this site.

## From rides to the map

- The rail network is cut into segments along the track.
- Each ride counts once per segment: we take the median of its samples on that segment.
- The value shown for a segment is the median of those ride medians. We also keep the 10th and 90th percentile.
- A value appears only once at least 5 rides cover the segment. Below that, the segment is hatched and marked "not enough data".
- Colours use one blue scale in five steps, from weaker to better.

## Fake rides and verified apps

Anyone could try to upload made-up rides to lift or sink an operator. Several things limit that: the plausibility checks above, one vote per ride per segment, medians instead of means, and the minimum ride count. By default the public statistics count only rides from a verified copy of the app, checked through Google Play or Apple. Unverified rides are still published and marked as such, and you can include them with the "Rides counted" picker.

## Weekly releases

New rides are released once a week, in batches. All rides received in one week (Monday to Sunday) form a batch, and it goes out in the first weekly release after the following week has ended: 7 to 14 days after upload. Two rules can hold a ride back longer, and early on most rides will wait:

- A batch with fewer than 20 rides waits and joins the next release.
- A ride on a station pair with fewer than 5 rides in its batch waits until every batch of that month can be released. All the waiting rides of a month go out together, marked with the month and not the week.

A ride deleted before its batch is never published. Releasing in weekly batches makes it harder to tie a ride to a specific trip.

## Known limits

- In tunnels there is no GPS. The app keeps measuring and places those samples on the track from the train's speed, so positions inside tunnels are estimates.
- iPhone rides have no signal strength. Signal values on the map come from Android phones only.
- On a phone with two active SIMs, Android can attribute the cell to the wrong SIM. The app notes when a second SIM is active.
- Phones differ. A different model, a case or a seat by the window can change what a phone receives.
- Partner and HOT mobile share one radio network, so they appear as one group.
- Results depend on time of day and on how many people use the same cell. Early on, many segments will have only a few rides.
