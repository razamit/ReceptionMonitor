---
title: Comparing with klita-rail
description: Why a signal map near the track and a test on the train can show different results.
---

# Comparing with klita-rail

[klita-rail](https://klita-rail.vercel.app/) shows a map of the Israeli rail network coloured by signal strength per operator, for 4G and 5G, and estimates how many minutes of good reception a trip between two stations will have. It is a useful tool and it answers a different question from ours. This page explains the difference. We copy none of its data.

## Two kinds of data

By its own description, klita-rail colours each part of the track by the signal strength measured in the area around it, in five levels, from crowd measurements (Ookla data through the Ministry of Communications map). Minutes of reception are estimated from segment length and the timetable. Tunnels are shown as having no data.

ReceptionMonitor records on phones inside moving trains: signal on Android, plus latency, download and upload tests, dropouts and the network type on both platforms.

## Why the two can disagree

- **The carriage.** Most measurements near the track are not taken inside a train. A train carriage weakens the signal, and how much depends on the train and the seat.
- **Speed.** At 160 km/h a phone changes cells often. Each handover can cost a moment of service, and a near-track map does not show this.
- **Load.** A full train puts hundreds of phones on the same cells at the same time.
- **Signal is not service.** A good signal can still come with slow data or failed requests. We measure the data connection directly.
- **Tunnels.** We keep measuring in tunnels, where a map based on location data has nothing.
- **Time.** Networks change. Measurements from different months can show different networks.

So good signal on one map and bad service on the train is not a contradiction. Where both sources cover a segment, Android signal values can be compared directly. Our data adds what happens to the connection itself.

## Disclaimer

We are not connected to klita-rail. If this page describes it inaccurately, please tell us on [GitHub](https://github.com/razamit/ReceptionMonitor/issues) and we will correct it.
