---
title: Open data
description: Download the released rides and statistics, with their schema and license.
---

# Open data

Everything on this site comes from public files you can download. The site itself reads the same files.

## License

- Measurements and statistics: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). You may use them for any purpose, including commercial use, as long as you credit "ReceptionMonitor riders".
- Rail geometry (lines, stations, segments): from [OpenStreetMap](https://www.openstreetmap.org/copyright), © OpenStreetMap contributors, under the [ODbL](https://opendatacommons.org/licenses/odbl/). Share-alike applies to the geometry, not to the measurements.
- Code of the apps, the server and this site: [Apache-2.0](https://github.com/razamit/ReceptionMonitor).

## Release rhythm

Data is released once a week. A release adds the rides of one batch and recalculates all statistics. `index.json` names the current batch and the paths of every other file.

## Format

The files are JSON. Large tables are columnar: a `columns` array with the column names, then one array per row in that order. The full format and its JSON Schemas are in the repository under [`schema/public/`](https://github.com/razamit/ReceptionMonitor/tree/main/schema/public).

- A ride record carries no phone maker, model, OS version, app version or SIM field. Time beside a ride is only the week (or month) and the part of the day.
- Samples hold the position along the track (line, kilometre and segment), never coordinates. Join them with the geometry files to draw them.
- `tombstones.json` lists the IDs of deleted rides. If you keep an older copy, drop those rides from it.

Bulk downloads in Parquet and CSV are planned and will be listed here when they exist.
