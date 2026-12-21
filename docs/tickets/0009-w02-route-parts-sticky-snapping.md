# 0006: W02 route parts come from sticky snapping, not from the track path

Status: open. From docs/reviews/W02-review.md finding 4 (should-fix, too large for the
fix round).

## Symptom
`geometry/rmgeo/routes.py` builds route parts by snapping each path node to the
nearest line, preferring the previous line. The same track gives different parts on
different routes, route ends miss the station km, and short parts can vanish.

## Evidence
Geometry 2026-12-20.2:
- haifa-jerusalem has `ayalon ..5.76, a1 0.0..`, while the three routes through Lod
  have `ayalon ..6.229, a1 0.463..` for the same track.
- Route ends miss the station km by up to 436 m: Dimona 34.472 against 34.908, Beer
  Sheva Center 86.486 against 86.728, Hof HaCarmel 38.972 against 38.821.
- ashkelon-beer-sheva starts at negev-west 0.0; its Ashkelon part (ayalon) is dropped
  by `MIN_PART_M`.
- hod-hasharon-ashkelon lost south km 0 to 0.755 between lod and rehovot. The fix
  round added `bridge_parts`, which puts the stretch of a third line back when two
  consecutive parts share no junction. That is a stopgap; it does not fix the km
  values.
- `tests/test_s2_lines.py:194` accepts route lengths of 135 to 150 km.

## Why it matters
Route part km ranges feed the server `route_parts` table and the site's route view.
Wrong ends add or drop up to 0.4 km of a ride from a route; parts that differ by
route for the same track split the statistics of one stretch.

## Scope to decide
Map each path node to the line that owns its edge (line node paths from
`build_lines`), set the first and last km to the station km, cut parts at junction
km, then drop `bridge_parts`. Add tests: route ends equal station km within 5 m, and
one track stretch gives the same line and km on every route. Needs a new geometry
version.
