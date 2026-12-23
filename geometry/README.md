# Rail geometry pipeline

Builds the rail geometry that the apps, the ingest and the site share, from
OpenStreetMap. Plan: `docs/plans/2026-12-21-v1-plan.md`, section 6.

## Run

```
cd geometry
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python build.py            # downloads the extract on first run
.venv/bin/python build.py --refresh  # fetch a newer extract
.venv/bin/python -m pytest -q tests
```

The first run downloads the Geofabrik extract for Israel and Palestine (about 123 MB)
into `data/raw/` and checks its MD5. The extract is pinned to a dated file
(`EXTRACT_DATE` and `EXTRACT_SHA256` in `rmgeo/paths.py`); a file with another SHA-256
is refused. The manifest records the extract, `lines.yaml` and `routes.yaml` hashes and
the code commit. `data/` and `.venv/` are not in git. The build
takes about 30 s and writes `schema/geometry/<version>/`, where the version is the
extract date plus `.N` (for example `2026-12-20.3`). A published version is never
overwritten: when the output differs from the files already in that folder, the build
stops and asks for the next `.N` (`build.py --version 2026-12-20.4`). A new extract date
gives a new version; rides are then snapped again from the archive (plan section 6).

`schema/geometry/LATEST` names the version in use: the model, the fixture generators, the
Android build and the site all read it. **`build.py` always rewrites `LATEST`** with the
version it built. When you build a version that is not to be used yet, put the old value
back before you commit. Moving `LATEST` is an adoption: `docs/reports/W02.md`, "Adoption
steps for a geometry version", lists what goes with it.

## Inputs written by hand

- `lines.yaml`: stations (OSM ids, underground flags) and the infrastructure lines as
  station sequences in priority order. Track already owned by an earlier line is cut
  from a later one, so shared corridors count once. Also published structure lengths
  that the tests check.
- `routes.yaml`: rider-facing routes, written out as ordered parts of lines.

## Outputs per version

| File | For | Content |
|---|---|---|
| `lines.geojson` | server (`track`, `lines`) | full resolution centrelines, chainage per vertex, tunnels with portals, bridges |
| `segments.geojson` | server (`segments`) | 1 km pieces, `segment_id = <line_id>-<km>`, `tunnel_share` |
| `stations.geojson` | server (`stations`), site | names in Hebrew, English, Arabic, OSM id, underground flag, km, platform range and zone per line |
| `junctions.json` | server, filter (F4) | where a line end meets another line, with both km values |
| `routes.json` | server (`routes`, `route_parts`), site | routes as line parts |
| `underground.json` | privacy spec (F7) | reach from each underground station |
| `phone_bundle.json(.gz)` | both apps | lines simplified to 3 m with exact chainage per vertex, tunnel ranges, stations with zones, junctions |
| `manifest.json`, `SHA256SUMS` | all | source, counts, parameters, checksums |
| `ATTRIBUTION.md` | all | ODbL notice |
| `preview.html` | owner | static map; open it in a browser (Leaflet and OSM tiles load from the web) |

Coordinates are WGS84 longitude, latitude. Chainage is measured in metres in EPSG:2039
along each line from its first stop.

**Rounding.** Station chainage, platform ranges and zones are in whole metres; a line's
length and its vertices are in 0.1 m. From 2026-12-20.3 a station value at the end of a line is
the line's length to 0.1 m, and none lies past it (`chainage_km` in `rmgeo/writers.py`). A
fix past the end is placed at the line's length, so a zone rounded to a whole metre could
miss it. `junctions.json` still gives a line's end in whole metres.

**The underground flag** (`underground: true` in `lines.yaml`, by hand) says that phones have no
fix at the platform, so the privacy filter may carry a ride's end from the last fix to that
station (F7 in `schema/privacy/SPEC.md`). It is not a description of the building. Set it only
where that is safe: at a station in the middle of a line it can publish the fixes of a car
beside the track. Flagged: Ben Gurion Airport, Jerusalem Navon and Modiin Center. Raanana
South lies in a tunnel and is not flagged, on purpose (`docs/reports/W02.md`, finding 8).
`tests/test_underground_flags.py` fails when a station lies in a tunnel without a decision.

## License

The pipeline code is Apache-2.0. Everything under `schema/geometry/` is derived from
OpenStreetMap and is ODbL 1.0: credit "© OpenStreetMap contributors".
