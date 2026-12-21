# W02 review: rail geometry pipeline

Reviewer: Fable 5.2, standard review, read only. Scope: `git diff 2372442 HEAD -- geometry schema/geometry`.

## What I ran

- Tests in a copy under `/tmp/w02review` with a fresh venv (Python 3.14, pinned requirements): 37 passed.
- Full rebuild from today's Geofabrik "latest" (still replication 2026-12-20T21:21:20Z, MD5 `5259b0ed62e0e2b385a4e3713d9a0042`): `SHA256SUMS`, `manifest.json` and `preview.html` are byte identical to the committed ones. `sha256sum -c` on the committed folder passes.

## What checks out

- Chainage: geodesic length (pyproj Geod) agrees with planar chainage within 3 m on every line. Haifa Hof HaCarmel to Tel Aviv HaHagana is 87.6 km (coast 38.821 to 120.612, plus ayalon 0 to 5.796). The straight line is 83.8 km, so the brief's 90 to 95 km is too high. Haifa Center to Savidor is 91.7 km, HaHagana to Navon 53.9 km.
- All 15 stations of the Haifa to Jerusalem route are present and in order.
- Jerusalem approach: Tunnel 1 3,563 m, Tunnel 2 1,206 m, Tunnel 3 11,565 m (km 38.012 to 49.577), Tunnel 3a 818 m, Bridge 10 974 m, Tunnel 4 from km 51.885 to the line end. Portals carry coordinates.
- Zones: 406 m to 1,072 m wide, no overlaps.
- ODbL notice present at both levels, in the bundle and the preview.

## Findings

1. **Blocker. No junction between a1 and ayalon at HaHagana.** `geometry/rmgeo/features.py:14` (`JUNCTION_MAX_M = 30`) and `:93`. The a1 line starts on a platform track 34.1 m from the ayalon centreline, so `junctions()` writes nothing for a1 km 0. In `junctions.json`, a1 connects only to lod and modiin. Failure case: every Haifa or Tel Aviv to Jerusalem ride changes from ayalon km 5.8 to a1 km 0 with no junction, so path distance (F4) across the change cannot be computed from the published files. Fix: derive junctions from the track graph (shared or adjacent nodes of the two node paths), or from station records that sit on two lines. Test: every consecutive pair of parts in `routes.json` has a junction.

2. **Should-fix. Station zones stop at the line end.** `geometry/rmgeo/stations.py:45-48` drops a station from a line when it projects to the end more than 40 m away, and `:89-90` clamps the zone to the line. Failure cases: Tel Aviv University platforms reach 28 m onto ayalon, yet ayalon km 0 to 0.328 is in no zone, nor are the last 66 m of petah-tikva; Ashkelon leaves negev-west km 0 to 0.311 uncovered. F6 then keeps ticks up to the platform edge. Fix: carry the zone across the junction onto the adjoining line.

3. **Should-fix. HaMifratz Emek station is placed on the coast line.** `stations.py:41-43` puts a station on every line within 150 m. The Emek station (92.7 m off) gets a default 300 m range on coast that overlaps the real platform of HaMifratz Central (25.730 to 26.091), so the clip midpoint 26.060 (`:94`) falls inside that platform. Fix: place a station only on lines that list it as a stop, or within about 40 m.

4. **Should-fix. Route parts are built by sticky snapping, not from the path.** `geometry/rmgeo/routes.py:25,37`. Failure cases: the same track gives `ayalon ..5.76, a1 0.0..` on haifa-jerusalem but `ayalon ..6.229, a1 0.463..` on the three routes through Lod; route ends miss the station km by up to 436 m (Dimona 34.472 against 34.908, Beer Sheva Center 86.486 against 86.728, Hof HaCarmel 38.972 against 38.821); ashkelon-beer-sheva starts at negev-west 0.0 with its Ashkelon part dropped by `MIN_PART_M`. Fix: map path nodes to the line that owns them, and set the first and last km to the station km. Tighten the 135 to 150 km bound at `tests/test_s2_lines.py:194`.

5. **Should-fix. Parallel lines inside GPS error.** `geometry/rmgeo/line_router.py:17` (`OWNED_DISTANCE_M = 20`) and `:207-211`. Sharon runs 1.2 km within 25 m of coast. The a1 line runs its first 400 m within 34 m of ayalon and crosses it. Dropped free runs (lod 705 m, sharon 518 m) leave real track up to 32 m from any line. A first fix there gets whichever line is nearer. Fix: write these ambiguous km ranges to the manifest for W04, or raise the owned distance to about 35 m and re-check the line ends.

6. **Should-fix. Inputs are not pinned and a version can be overwritten.** `geometry/rmgeo/paths.py:12` takes "latest"; the manifest (`writers.py:209-227`) records no hash of the extract, of `lines.yaml`, of `routes.yaml`, or the code commit. `pipeline.py:97-101` always names `<date>.1` and `writers.py:198` overwrites silently, so an edit to `lines.yaml` changes a published version in place. After Geofabrik rolls over, `2026-12-20.1` cannot be rebuilt and the tests run on other data. Fix: store the PBF SHA-256 and input hashes in the manifest, accept a dated Geofabrik URL, refuse to overwrite an existing version whose sums differ.

7. **Should-fix. Test gaps.** No test for: junction coverage (finding 1); zones across line ends (2); route ends at station km (4); committed `schema/geometry/<LATEST>` against its `SHA256SUMS`; exact distances between known stations (`test_s2_lines.py:134` allows 1.5 km). The stop order test (`:62`) skips stops that are not on the line.

8. Note. Stations in the extract but not in `lines.yaml` are never reported. Today: Malha and Biblical Zoo (disused), three historic objects and unnamed node 1848311111. Add a warning. The GTFS cross-check is still open.

9. Note. `karmiel-21` is 2.6 m long (`features.py:62-79`). Fold short tails into the previous segment.

10. Note. 57 of 70 stations have no `name:ar` in OSM.

11. Note. Ben Gurion Airport is flagged underground with no OSM tunnel, so its reach is 3 km and the F2 tunnel rule never applies there.

12. Note. `pipeline.py:112` sets `preview_bytes` after the manifest is written, so it is never saved. `manifest.json` and `preview.html` are not in `SHA256SUMS`.

13. Note. The three GeoJSON files carry no license or attribution field; a copy taken alone loses the ODbL credit. The preview loads Leaflet from unpkg without an integrity hash.

14. Note. `docs/reports/W02.md` still says "S2 and S3 in progress" and has no S2 section.
