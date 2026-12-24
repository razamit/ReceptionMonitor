# Privacy filter specification, filter_version 1

Status: written for W04 (plan section 4); W04 fix round 2026-12-22 (review
`docs/reviews/W04-review.md`) changed F2, F6 and F7, and the second fix round (the
review's re-check) changed F5, F6, F7 and NI-4, and the third (decision 24, ticket 0024)
changed progress P, F5 and F6, and the fix round after its review changed F5 rule 2, and
the fourth (ticket 0036) changed F7 step 6, and the re-check of the third changed F5 rule 1, and
the review of the Android port changed F6 step 2; see the change lists at the end. The Android filter (W11), the iOS filter (W19)
and the Python reference model (`tools/privacy_ref/`) implement this text. Where the
three disagree, this text decides; where this text is unclear, the reference model's
output on the fixture set in `schema/fixtures/privacy/` decides until the text is fixed.

All thresholds come from `schema/params.json`, object `filter`. Names in `code` below are
keys of that object. Values quoted in brackets are those of `params_version` 1.

The filter is a pure function:

```
filter(recording, bundle, params) -> result
```

It has no clock, no randomness and no I/O. Ride IDs and secrets are made by the caller
after the filter returns.

## 1. Inputs

### Recording

| Field | Meaning |
|---|---|
| `filter_version` | the filter version the app was built for |
| `geom_version` | the geometry bundle version the app holds |
| `wall_ms_at_t0` | Unix epoch milliseconds (UTC) of the monotonic time 0 |
| `ticks` | the tick list, one entry per 5 s tick (`tick_s` [5]) |

A tick has `t_ms`, a whole number of milliseconds on a monotonic clock that keeps counting
while the phone sleeps, and optionally `fix`. Ticks are numbered from 0 in list order; the
number is the tick index used everywhere below.

A fix has `lat`, `lon` (WGS84 degrees), `acc_m` (horizontal accuracy, metres), `fix_t_ms`
(the fix time on the same monotonic clock), `speed_mps` (optional; iOS gives -1 when
unknown) and `mock` (true when the OS marks it as a mock or simulated location).
The time of a fix, `t(fix)` below, is in every rule but F1 the `t_ms` of its tick, never its
`fix_t_ms`, which can be up to 5 s older.

### Geometry bundle

`schema/geometry/<geom_version>/phone_bundle.json`. The phones, the model and the
fixtures use this one file; the full resolution files are for the server.

- `lines[]`: `id`, `length_m`, `v` (vertices `[lon, lat, m]`, where `m` is chainage in
  metres along the line, increasing) and `tunnels_m` (ranges `[from_m, to_m]`).
- `stations[]`: `id`, `underground`, `on[]` with `line`, `m`, `zone_m` `[from_m, to_m]`.
- `junctions[]`: `a`, `a_m`, `b`, `b_m`: point `a_m` on line `a` joins point `b_m` on
  line `b`.

Line order in the file is the bundle order used for every tie below.

## 2. Distance formula

One formula for phones, model and fixtures. For a point P and a polyline segment from A
to B (degrees):

```
a  = 6378137.0                      e2 = 0.00669437999014
phi0 = radians((lat_A + lat_B) / 2)
w  = 1 - e2 * sin(phi0)^2
ky = a * (1 - e2) / w^1.5 * pi / 180       metres per degree of latitude
kx = a / sqrt(w) * cos(phi0) * pi / 180    metres per degree of longitude
(x, y)   = ((lon_P - lon_A) * kx, (lat_P - lat_A) * ky)
(bx, by) = ((lon_B - lon_A) * kx, (lat_B - lat_A) * ky)
t = clamp((x*bx + y*by) / (bx^2 + by^2), 0, 1)      t = 0 when bx = by = 0
d = sqrt((x - t*bx)^2 + (y - t*by)^2)
m = m_A + t * (m_B - m_A)
```

This is a flat plane tangent at each segment's middle latitude, with the WGS84 radii of
curvature there. `tools/privacy_ref/tests/test_geo_pyproj.py` checks it against pyproj's
geodesic over every segment of the bundle. A single flat projection for all of Israel is
off by several percent and is not allowed. Measured on geometry 2026-12-20.1: segment lengths agree
within 0.001 m, and distances of points up to about 900 m from a segment within 0.1 m
(about 2 cm at the 100 m corridor edge).

- **Distance to a line**: the smallest `d` over its segments; on a tie the lower segment
  index wins. The result is the line's `(d, m)`.
- **Nearest track**: the smallest line distance over all lines; on a tie the earlier line
  in bundle order wins.
- **Position to coordinates**: a position is `(line, m)`. Its point is found on the
  segment with `m_k <= m <= m_(k+1)` (the lowest such k) by linear interpolation of
  `lat` and `lon` with `t = (m - m_k) / (m_(k+1) - m_k)`. A junction's `m` can lie past the
  last vertex of its line (up to 0.4 m at four junctions of the bundle, whose `m` is a whole
  metre) and a step walks the line up to that `m`; the point of such a position is the line's
  end. Only the point is clamped, the position keeps its `m`: it is in a station zone only when
  `zone_m` holds that `m`.

### Track graph

Nodes are positions. On each line, consecutive nodes in `m` order are joined by an edge
of length equal to their `m` difference. Each junction joins `(a, a_m)` and `(b, b_m)`
by an edge of length 0. Line ends are nodes. To find a path between two positions, add
them as nodes and take the shortest path (Dijkstra).

**Two paths of equal length**: take the one that goes over a junction first, counted in
metres from the start of the path. This is not a rare chance: two pairs of lines of the real
bundle are joined at two places, the same distance apart on both lines (east 42398 and 42466
with petah-tikva 0 and 68; ayalon 54218 and 54222 with negev-west 0 and 4), so every step
from before the first place on one line to past the second on the other has two shortest
paths. P does not depend on the choice, but the points in between do: the two lines are up
to 21.5 m apart there. The model adds up the edges from node to node from the start, which
gives both paths the same double; it settles the nearer node first and replaces a path only
by a shorter one. An implementation that adds up in another way must not let the rounding
decide: count lengths within 0.001 m of each other as equal.

- **Step** between two positions: on the same line, the straight stretch along that line
  (length `|m2 - m1|`, never through the graph); on different lines, the shortest graph
  path. A step is a list of stretches `(line, from_m, to_m)` in travel order (stretches
  of zero length are left out) and a length, their sum. The length of a path is added up in
  doubles from node to node, from its start. When no path exists, the step does not exist.

## 3. Rules

### F1 Usable fix

A fix is usable when all of these hold, otherwise the tick has no fix:

- `acc_m <= f1_max_accuracy_m` [50];
- `0 <= t_ms - fix_t_ms <= f1_max_fix_age_s * 1000` [5000];
- `mock` is false (`f1_reject_mock`);
- `fix_t_ms` is greater than the `fix_t_ms` of the last earlier tick whose fix was
  usable (this drops duplicate and out-of-order fixes).

A `speed_mps` that is absent or below 0 is missing. It counts as 0 for F4 and F5 (plan F1:
not moving). F7 never counts it as 0: it uses the speeds of moving fixes only, which are
all present, and derives a missing speed from P where it needs one (F7 step 1). A
missing speed is not sent.

### F2 Corridor

For a usable fix with nearest track at distance `d` and position `(line, m)`:

1. If `d > f2_corridor_m + acc_m` [100], the fix is **off**, wherever its nearest track
   point is, tunnels included. A fix that far from every centerline cannot be the train.
2. Else if `m` lies inside a tunnel range of that line and more than `f2_tunnel_portal_m`
   [150] from each portal of the range, the tick has **no fix**: a train in a tunnel has
   none, so this one comes from the ground above it. A portal is a range end more than
   1 m from both ends of the line: a range that runs to a line end (the Jerusalem Navon
   and Modiin Center termini) has no portal there.
3. Else if `d <= f2_corridor_m`, the fix is **on**.
4. Else the tick has **no fix**.

Before the fix round, rule 2 came first, so a walk through the city above a tunnel
(Jerusalem Navon, Tunnel 3) was "no fix" however far from the track, never ended a run
and fed F7's stretch. Now such a walk is off, and two off fixes end the run (F3). A walk
right above the tunnel, within 100 m plus accuracy of it, is still "no fix".

Every tick is therefore exactly one of on, off or no fix. The position of an off fix is
never used again; only its class is.

### F8a Position of an on fix

An on fix is placed on a line: the nearest track, unless the previous on fix of the same
run lies on another line L whose distance is less than `f8_line_switch_m` [15] greater
than the nearest track's distance; then on L. Its position is that line's `(line, m)`.
The first on fix of a run has no previous line. F3 to F7 use these positions.

### F3 Runs

Walk the ticks in order. A run is a list of on fixes. An on fix starts a new run when
there is no current run, or when, since the last on fix of the current run:

- two or more off fixes occurred (`f3_off_fixes_to_end_run` [2]), with no on fix
  between them, or
- more than `f3_max_on_gap_s` [1200] s passed (`t_ms` difference > 1,200,000), or
- no step exists from the last on fix to this one.

The core range of a run is from its first to its last on fix, ticks included.

### Progress P

Inside a run every on fix gets a progress value P, the distance travelled along the track,
counted negative when the rider goes back, and an orientation `o`: +1 when rising `m`
counts as forward at that fix, -1 when it counts as back. The first on fix has P = 0 and
`o` = +1 (which way is called forward does not matter to any rule). For each next on fix,
start with P and `o` of the previous on fix and walk the lines of the step in order,
counting also a line on which the step has no length (a fix exactly at a junction):

- a line walked from `from_m` to `to_m` adds `o * (to_m - from_m)` to P;
- going over a junction to the next line multiplies `o` by the junction's sign, or by the
  opposite when the step is a turn-off without a track (below).

The P and `o` reached at the end belong to the fix. Nothing else is remembered, so the
direction of a line never depends on what the recording holds before.

**Junction sign.** Lines meet along each other at a junction, as tracks do, so either both
chainages rise the same way there (+1) or they rise opposite ways (-1). For junction
`(a, a_m, b, b_m)` take on each line the vector from its point at `m - 50` to its point at
`m + 50` (each clamped to the line; m = `a_m` on a, `b_m` on b), in metres with `kx` and `ky`
of section 2 at the latitude of the point `a_m` on a: `x = (lon2 - lon1) * kx`,
`y = (lat2 - lat1) * ky`. The sign is +1 when `xa * xb + ya * yb >= 0`, else -1. It depends
only on the bundle, so a platform can compute it once per junction when it loads the bundle.
The same sign holds for travel from b to a. When the bundle lists a junction twice, once each
way round, the later entry counts (in every geometry so far both give the same sign).

Why the geometry: on one side of a junction the two lines run side by side, some for 1.5 km,
and a fix there can be placed on either. The step from one line to the other then goes to
the junction and back out beside itself. With the sign, the way in and the way out cancel
and P changes by what the train really moved. Taking the direction of a line from the first
stretch on it, as before the third round's last fix, made such a step a turn-around (ticket
0028).

**Turn-off without a track.** Some junctions have a second curve that the bundle lacks: the
train leaves line K before the junction and joins line L some way along the side on which
both lines leave the junction together, and the step goes to the junction and back. The
junction's sign would make that a turn-around. For a step that walks K from `k0` to the junction at `kj`
and then L from the junction at `lj` to `l1`, the opposite of the junction's sign s is used
when all of these hold (on a step over more than two lines `k0` and `l1` are not both places
of fixes, see below):

- `sign(k0 - kj) * sign(l1 - lj) = s`: both ends lie on the side where the lines run
  together (a sign of 0 never holds);
- the lines are apart at both ends: the point of `(K, k0)` is more than `f2_corridor_m` [100]
  m from line L, and the point of `(L, l1)` more than that from line K;
- a train can have made it: the straight distance between the two points (section 2, with
  `kx` and `ky` at their mean latitude) is at most `f7_max_fit_speed_mps` [50] times the
  seconds between the two fixes.

A step over three or more lines crosses several junctions, and each is tested by itself with
the two lines that meet there: `k0` is where the step enters line K (the first fix's position
only on the first line, else the junction it came over), `l1` is where the step leaves line L
(the second fix's position only on the last line, else the next junction), and the time is
that of the whole step. All of these are positions on the lines, never the raw coordinates
of the fixes.

Without a fix near the junction a real turn-around there looks the same and is not seen.
F5 step 3 still asks that the whole step, there and back, advances at 8 m/s or more, so a
stay of at most about 15 minutes can be hidden this way; the ride then goes from the first
station to the last in one, with interpolated samples only in that part. With fixes on both
platforms the same can happen where a station's platforms on the two lines are each more than
100 m from the other line (HaMifratz only, by the 2026-12 geometry); the stay in that
station is then limited by F5 rule 2 as anywhere. A
vehicle that drives between the two lines where they are more than 100 m apart, but within
the corridor of both, can also look like a turn-off; it is then split as a turn-around,
which publishes less, not more.

### F4 Moving groups

Walk the run's on fixes in order with a current candidate group:

- a fix with speed below `f4_min_speed_mps` [8] closes the candidate and joins nothing;
- when the candidate is empty, the fix starts it;
- when an off fix lies between the candidate's last fix and this one, or the time
  between them is more than `f4_max_fix_gap_s` [15] s, the candidate closes and the fix
  starts a new one;
- when the P change from the candidate's last fix to this one is not zero and has the
  opposite sign to the candidate's direction, the candidate closes and a new candidate
  starts with its last fix and this fix (the turning fix is in both);
- otherwise the fix joins the candidate.

The candidate's direction is the sign of its first non-zero P change (0 before one). A
closed candidate is a moving group when it holds at least `f4_min_fixes` [3] fixes and
`|P(last) - P(first)| >= f4_min_advance_m` [60]. Its fixes are moving fixes.

### F5 Legs

Take each pair of consecutive moving groups G, H of a run. At most one split per pair:

1. **Reversal**: if their directions differ, the split tick is the on fix from G's first
   to H's last fix with the largest `P * direction(G)`; the earliest wins a tie, but the
   split tick is never before G's last fix. When
   that fix is one of H's and not one of G's, the split tick is the tick before it: the
   turn had no fix (an underground terminus such as Navon) and the fix belongs to the way
   back.

   P never falls inside a group, so an earlier fix of G can only tie with its last one: past
   the end of a line, where every fix is placed at the line's end, or when the phone delivers
   one position twice. Split at the earlier one, G's last fix would start the way back, and step
   3 could join it to H over a stay of any length in a station zone. The tie is settled first,
   for the earliest fix, and only then is the split moved up to G's last fix. A tied fix after
   G's last one, a fix of H or any on fix at the same P, does not move the split: do not let the
   latest fix win a tie.
2. **Station stop**: otherwise, look at the on fixes from G's last to H's first (both
   included). For a station S (F6 zones), let `s1` be the first and `s2` the last of them
   that is placed in S. If `t(s2) - t(s1) > f5_station_stop_split_s` [180] s for some
   station, the split tick is the tick from `s1` to `s2` (both included) whose `t_ms` is
   nearest to the mean of `t(s1)` and `t(s2)`; the earliest wins a tie. When more than one
   station qualifies, the one whose `s1` is earliest wins. Where G's last and H's first lie,
   and what lies between `s1` and `s2` (fixes placed elsewhere, off fixes, ticks without a
   fix), does not matter.

   The comparison is strict and in whole milliseconds: 180,000 ms does not split, 180,001
   does. Compare `2 * t_ms` with `t(s1) + t(s2)` for the nearest tick, so nothing is
   rounded. Until the review of the third round the rule asked that every on fix from G's
   last to H's first lie in one station. A train that comes in or leaves without a speed in
   its fixes, or without a fix, has its moving fix outside the zone, and then a stay in the
   zone had no limit at all (measured: 3,600 s of a home and of a platform published).

The split tick is the last tick of the earlier split range; the next one starts at the
tick after it. The first split range starts at the run's first on fix and the last ends
at its last on fix.

3. **Train stretches**: a split range is cut into legs that hold only what is plausibly
   the train. Walk its moving fixes in tick order. Two consecutive moving fixes that
   are not in one moving group stay in the same leg only when every step between
   consecutive on fixes from the first to the second (both included) is a **train
   step**:
   - it advances at the train's speed: `|P(y) - P(x)|` divided by the seconds between
     the two fixes is at least `f4_min_speed_mps` [8] (a tunnel, a tick gap, a fix
     with a missing speed between two groups), or
   - it is the train standing at a station: both fixes are placed in the same station
     (F6 zones) and they are at most `f4_max_fix_gap_s` [15] s apart.

   They also stay in the same leg when the stretch between them is a **track stop** (next
   paragraph). Otherwise the split range is cut there: the on fixes and ticks between the two
   moving fixes belong to no leg. A leg runs from its first moving fix to its last
   moving fix (its range); the ticks of the split range before its first leg and after
   its last leg belong to no leg either. F7 can widen the range at an outer end (F7
   step 1). A split range without moving fixes is one leg over the whole split range
   (it is dropped, `no_progress`).

   **Track stop** (decision 24): the train stops or crawls on open track, at a signal for
   example, and goes on. Let a and b be the two moving fixes. All of these hold:
   - time: `t(b) - t(a)`, plus the same time of every earlier track stop of this leg
     since the leg's last on fix placed in a station zone, is at most
     `f5_track_stop_max_s` [480] s. Only track stops add to this sum: two moving fixes that
     stay together because every step is a train step add nothing, also when they meet all
     conditions here (a fix without a speed on open track does). The sum starts again at 0
     at every on fix placed in a station zone, whether it is a moving fix or not, lies
     between a and b or inside a moving group (a train that passes a station), and after
     every cut;
   - direction: the moving group that ends at a and the one that starts at b have the
     same direction;
   - in sight: consecutive on fixes from a to b are at most `f4_max_fix_gap_s` [15] s
     apart, each step, also a fast one;
   - on the track: every usable fix (F1) from a to b, both included, is an on fix placed
     on a's line, with F2 distance `d <= min(f5_track_stop_d_m + acc_m,
     f5_track_stop_max_d_m)` [20, 40]. `d` is the distance to the nearest track, also when
     F8a keeps the fix on a's line and another line is nearer. One usable fix that is off, or F2 classes "no
     fix", ends it. Rejected fixes do not count;
   - no station: the stretch of that line from the smallest to the largest `m` of the on
     fixes from a to b touches no zone of any station (a shared end counts as touching).

   Why this is safe for a train rider: a rider can leave a train only at a station. At a
   the rider is on the train outside every zone, and up to b no more than 15 s pass
   without a fix, none of them near a station. A rider who got off has a zone between
   the last train fix and the first walk fix, or a step of more than 15 s.

   Why these values: 480 s covers a signal stop and a wait for a crossing train on single
   track and stays under the server's cap (section 5, C7). 20 m is the offset of the
   outer tracks from the bundle's centerline plus the bundle's own error; the accuracy is
   added because a phone at rest in a train drifts by about that much; 40 m is the
   ceiling because a fix with a stated accuracy of 50 m says nothing about 70 m.

   So a slow tail (the walk on after the train, a fix after minutes in a bag, a taxi
   without a fix that ends beside the track), a stay outside a station zone between two
   trains (a break of journey) and a stop at a station without a fix for more than 15 s
   are not published. A slow stretch that is no track stop, such as a crawl that starts
   outside a station zone and ends inside it, cuts the leg.

   What is still published, on purpose: (1) A vehicle at 8 m/s or more beside the track
   from one station zone to another (plan section 4), and now also a stop it makes on the
   way when all conditions above hold: a stay or a walk within `20 + acc_m` m (at most 40)
   of the track, at most 480 s between two station sightings. This includes a train rider
   who goes on from a station by car or bus along the track and stops on the way: the
   filter cannot tell the vehicle from the next train. (2) A stay without a fix, when the next fix is so far
   on that the whole step still averages 8 m/s: the samples of that time are interpolated
   along the track, so they show no real place, only a train that was slower than the real
   one (W04 re-check 2, N3). (3) A stay of up to 180 s between two fast stretches inside
   the zone of a station on the way: it looks like the train standing there. Several such
   stands in one zone, or in neighbouring zones, each count alone: a car that stands four
   times 165 s in the zone of Binyamina, 260 m apart, with three fast fixes between the
   stands, gives one ride with 660 s of stands in it.

A leg is dropped whole (`no_progress`) unless `|P(last moving fix) - P(first moving
fix)| >= f5_min_progress_m` [2000] over its moving fixes, and dropped (`no_peak`) unless
the largest speed among its moving fixes is at least `f5_min_peak_speed_mps` [15].

### F7 Underground station

Checked for each kept leg at its end (arrival), then at its start (departure), legs in
time order. Shown for the arrival; the departure is the mirror image.

1. **Outermost fix, still on the train**: F7 is checked at the arrival only for the last
   leg of its split range (F5 step 3) and at the departure only for the first. G is the
   leg's last moving fix. The chain is G followed by every on fix of the split range
   after G; F is its last fix (F = G, or F comes after G). F7 applies only when every
   on fix of the chain after G, F included, comes at most `f4_max_fix_gap_s` [15] s
   after the chain fix before it, with no off fix between the two, and moves at
   `f4_min_speed_mps` [8] or more: its `speed_mps`, or when that is missing,
   `|P(k) - P(chain fix before it)|` divided by the seconds between the two. A rider
   who got off and stood on the platform or walked away has slow fixes there, so F7
   does not apply and F6 ends the ride at that station; a fix after a long gap (a taxi
   without a fix) is not the train either, whatever its derived speed. When F7
   applies, the leg's range ends at F (departure: starts at F). The group of G is the moving group that holds G and in which G is not the first fix (for
   a departure: not the last; this picks the group before a reversal's turning fix).
   F's position is `(L, m)`; its heading on L is `o(F) * d`, where `o(F)` is F's
   orientation (Progress P) and d is that group's direction.
2. **Reach**: for every underground station, the shortest graph path from F that leaves
   F along L in its heading (for a departure: against it, with G the leg's first
   moving fix) to the station's `(line, m)`. It qualifies when the path is at most
   `f7_max_track_m` [20000] m long, its open length (length minus the tunnel ranges it
   covers) is at most `f7_max_open_m` [3000] m, and neither F's position nor any
   stretch of the path lies in a zone (ends included) of another station. A train stops
   at the stations on its way, so a path through one could hide a rider who got off
   there (Paatei Modiin, whose zone is within reach of Modiin Center). The nearest
   qualifying station is used (bundle order on a tie). None: F7 does not apply.
   Add the tunnel lengths in one plain sum from left to right: the stretches in travel order,
   and on each its line's tunnel ranges in bundle order.
   **Station before the target**: a station other than the target is *near* it when
   the shortest graph path from an end of one of its zones to the target is at most
   `f7_max_track_m` long with at most `f7_max_open_m` open. F7 does not apply when an
   on fix of the leg (its range) or of the chain is placed in a zone of a station near
   the target. A train stops there, and from there to the tunnel a bus or a car on a
   road beside the track looks like the train at 8 m/s or more (re-check R3). On the
   real network only Paatei Modiin is near an underground station (Modiin Center), so a
   ride towards Modiin Center ends at Paatei Modiin and one from it starts there.
3. **Stretch**: the ticks right after F that have no usable fix (no fix at all, or one
   F1 rejects), up to the first tick with a fix F1 accepts, whatever its F2 class, or
   the end of the recording. For a departure, the ticks right before F, back to the
   previous tick with a usable fix, the recording start, or the last tick taken by the
   previous leg's arrival extension. A usable fix above a tunnel or in the band beside
   the track is the phone above ground, not in the train, so it ends the stretch (a
   bus above the tunnel; re-check R3). Before the second fix round only on and off
   fixes ended it. Let
   `T` = `t_ms` of the stretch's outermost tick minus `t_ms` of F, in seconds (0 when the
   stretch is empty). The stretch ends where the recording ends or where the rider is
   seen again, so the train was at the station by then.
4. **Speed**: v = mean `speed_mps` of the leg's last `f7_mean_speed_fixes` [12] moving
   fixes (for a departure its first 12; all of them when fewer). Moving fixes all have a
   speed of at least 8 m/s, so no missing speed enters the mean; before the fix round a
   missing speed counted as 0 and stretched the profile past the arrival. Add the speeds in tick
   order, from left to right, in a plain sum: no corrected sum such as Python's `sum`. With
   `a = f7_brake_mps2` [0.5] and `dist` the path length, the profile lasts
   `D = dist / v + v / (2a)`: `dist` at v, plus `v / (2a)` more for the stop at the end.
5. **Decide**:
   - If `D <= f7_max_extension_s` [1200] and `T >= D`: apply with v and D.
   - Else, if `T < D` (the recording ends or the rider reappears before the profile
     ends: Stop pressed early, or v measured low before the tunnel): fit the profile to
     the stretch. When `T^2 >= 2 * dist / a`, the fitted speed is
     `v' = a * (T - sqrt(T^2 - 2 * dist / a))`, the slower of the two speeds whose
     profile lasts exactly T. Apply with v' and `D = T` when `0 < v' <= f7_max_fit_speed_mps`
     [50] and `T <= f7_max_extension_s`. Otherwise F7 does not apply. Step 6 then uses v'
     wherever it says v, for the cruise and for the start of the braking. The slower of the
     two speeds never needs more than `dist` to brake (`v'^2 / (2a) <= dist`); at
     `T^2 = 2 * dist / a` the train brakes all the way.
   - Else F7 does not apply.
6. **Profile**: cruise at v, then brake at a to a stop at the station. A stretch tick with
   `tau <= D` is an extension tick, where `tau` is the time between the tick and F in
   seconds, always positive: `t - t(F)` for an arrival, `t(F) - t` for a departure. It lies
   at `s(tau)` metres from F along the path of step 2:

   ```
   left = D - tau                                   seconds to the end of the profile
   if left > v / a:   s = v * tau                             cruise
   else:              s = max(0, dist - (a/2) * left^2)       brake
   ```

   - The two parts meet: at `left = v / a` both give `dist - v^2 / (2a)`. `v / a` is the
     braking time, and D already holds it. Choose the part by the time left, as written. Do
     not take the lesser of the two formulas: the second is never above the first, so that
     is the second one everywhere (ticket 0036).
   - **Departure**: the same function of `tau`. `s` still counts from F towards the station,
     and `tau` grows towards earlier ticks. In time the train starts at the station `D`
     seconds before F, speeds up at a, then goes at v up to F. Do not measure `s` from the
     station and do not count `tau` from the start of the stretch.
   - **Run shorter than the braking distance**, `dist < v^2 / (2a)`: possible only with v from
     step 4, never with v'. Then `D < v / a`, so there is no cruise part. The formula of the
     brake part is negative while `left > sqrt(2 * dist / a)`: the train stands at F (s = 0)
     for those seconds, less than `v / (2a)` of them, and then brakes from `sqrt(2 * a * dist)`,
     which is below v. D is not shortened and the braking is not made stronger.
   - **Stop pressed early** (departure: Start pressed late, or the rider seen before) is the
     fit of step 5: `D = T`, so the outermost stretch tick has `left = 0` and lies at the
     station. A stretch of one tick (a gap in the ticks, then Stop) gives one extension tick,
     at the station. F6 cuts it, so no extrapolated sample is published, and unless F lies at
     most 300 m from the zone the ride ends at the station before (F6 step 2). The leg still
     reports `f7_end` (departure: `f7_start`) with `fit`.
   - In the cruise part s is below `dist` by itself; the only clamp needed is the 0 above. An
     `s` past the end of the path is the station: in doubles `v * tau` can pass `dist` by
     rounding when F lies within a millimetre of the station's `m`.

   So along a run the train never goes back, no step is faster than v, and it slows down
   only in the brake part. Stretch ticks after D are not part of the leg. When no stretch
   tick has `tau <= D`, F7 does not apply.

When F7 applies, the station counts as touched (F6), after every tick of the leg at the end
and before every tick at the start, even if no extension tick lands in its zone, provided the
outermost extension tick is at most `f6_max_overshoot_m` [300] from that zone (F6 step 2). Otherwise F6 runs as if F7 had not set the station.

The legs list reports `f7_end` or `f7_start` whenever F7 applied, also when F6 then did
not use its station.

Re-check note 2 (Stop pressed early) is handled by the fit in step 5. The old rule
dropped F7 whenever the recording ended first, and F6 then clipped at the station before
(Ben Gurion Airport for a Jerusalem ride). Now a rider who presses Stop on arrival keeps
the approach as long as the implied speed is at most 50 m/s (180 km/h; Israel Railways
runs at most 160 km/h). A Stop pressed while the train is still deep in the tunnel needs
an implausible speed and still falls back to F6.

### F8 Position of every leg tick

- An on fix tick: its F8a position.
- A tick between two on fixes of the leg (off fix, no fix, or any other tick): placed
  along the step from the on fix before it to the on fix after it, at the fraction
  `(t - t_before) / (t_after - t_before)` of the step's length.
- An F7 extension tick: its profile position.
- Any other tick of the leg is dropped.

### F6 Station to station

A station zone is the line range `zone_m` of each of the station's `on` entries: the
platform range plus `f6_zone_margin_m` [300] at each end (geometry pipeline, plan section
6). **Clipped zones**: when two stations' zones would overlap on a line, the geometry
pipeline ends both at the midpoint between their platform ranges, so they meet at one
point and each is shorter than platform plus 300 m. In geometry 2026-12-20.1 this applied
to Haifa HaMifratz Central (coast line) and HaMifratz Central on the Emek line, which
met at coast km 26.060; in 2026-12-20.2 and 2026-12-20.3 no zone is clipped. The filter
needs no special case: it uses `zone_m` as given.
**Zones at a line end**: from geometry 2026-12-20.3, a zone that runs to the end of a line
ends at exactly the line's `length_m`. Up to 2026-12-20.2 it was rounded to a whole metre and
could stop up to 0.5 m short of the end, so a fix clamped to the line's end lay outside the
zone. Compare with `zone_m` as given, ends included, and do not round `m` or `length_m`.
**Carried zones**: from geometry 2026-12-20.2, a zone that reaches a line end is carried
over the junction onto the adjoining line as an extra `on` entry marked `"carried": true`
in the phone bundle (`carried_from` in the server files).
It is a zone of the same station like any other.
**Same place**: `f6_same_place` lists groups of station ids that are one place [HaMifratz
Central, which every geometry up to 2026-12-20.3 holds under one id per line]. Before anything else
the filter merges each group into one station: its id is the first id of the group that
the bundle has, its place in bundle order is that of the group's earliest station, and its
`on` entries are those of all members in bundle order; it is underground when a member is.
Ids the bundle lacks are skipped, so the list does nothing once the geometry gives the
place one id. Every rule here, and `from_station` and `to_station`, use the merged station.

A positioned tick is in station S when its position lies in one of S's zones, ends
included. A position in two zones (only at a clipped meeting point) belongs to the
station whose `m` is nearer, the earlier station in bundle order on a tie.

A tick **touches** a station when it is a `gps` tick (an on fix) or an F7 extension
tick placed in that station. An interpolated tick never touches a station: it says
where the train would be if the rider were on it, not where the rider was (re-check R1
and R2, where interpolated ticks reached Kiryat Motzkin, Holon Junction and Kfar Chabad).

Over the positioned ticks of a leg, in tick order:

1. **Start**: S1 is the station of the first tick that touches a station. `a` is the last tick in
   S1. The first kept tick is the first positioned tick after `a`. If the track distance
   from it to S1's nearest zone is more than `f6_max_overshoot_m` [300] (a tick gap left
   it far past the zone), S1 becomes the station of the first touching tick after `a`,
   and this step repeats. `a` itself is any positioned tick (interpolated included), so
   nothing inside S1's zone is kept.
2. **End**: likewise from the other side, among ticks after `a`: Sn is the station of the
   last touching tick, `b` the first positioned tick in Sn, and the last kept tick is the last
   positioned tick before `b`; more than 300 m short of Sn's zone moves Sn inward.
   When F7 applied at the end, none of its extension ticks lies in its station and the last of
   them is at most `f6_max_overshoot_m` [300] short of the station's zone, F7's station is the
   last touch of the leg: Sn is that station, whichever stations other ticks touch, and `b` is
   the first positioned tick after `a` that lies in it, or the tick after the last extension
   tick when none does. The 300 m test above then runs on the tick before `b` as for any Sn,
   and can move Sn inward. When the last extension tick is farther (a tick gap before the
   profile ends), F7 does not set Sn and this step runs as written above, over all positioned
   ticks. Same for the start: S1 is F7's station, `a` is the last positioned tick of the leg
   that lies in it, or the tick before the first extension tick when none does. So every kept
   ride meets the server's C3 (invariant 3), and no sample lies in a zone of the ride's own
   end stations (invariant 9).
3. The leg is dropped (`one_station`) when no S1 or Sn is found, S1 = Sn, or no tick lies
   between `a` and `b`. Otherwise it keeps the positioned ticks strictly between them.

Track distance to a zone is the shortest step length from the position to the nearer
end of any of the station's zones (0 inside a zone).

### F9 Output

Each kept leg becomes one ride. For each kept tick, in order, a sample:

- `tick` (index), `t_offset_s = floor((t_ms - t_ms of the first kept tick) / 1000)`.
  `tick` stays on the phone (it is for the fixtures and the summary screen): it counts
  ticks from Start, so it would show how long before the ride Start was pressed;
- `lat`, `lon` of its position, rounded to `f9_coord_decimals` [5];
- `loc_source`: `gps` for an on fix tick, `interpolated` for other F8 ticks between two
  fixes, `extrapolated` for F7 ticks;
- `gps` samples only: `accuracy_m` (`acc_m`) and `speed_mps` when it was 0 or more.

Ride fields: `started_hour` is the start of the hour, in Israel time (Asia/Jerusalem),
that contains `wall_ms_at_t0 + t_ms` of the first kept tick, written
`YYYY-MM-DDTHH:00:00+02:00` or `+03:00`; `duration_s` is the last `t_offset_s`;
`sample_count`; `from_station` and `to_station` (S1 and Sn); `lateral_p50_m` and
`lateral_p90_m`: the nearest-rank 50th and 90th percentile (the value at sorted position
`ceil(p/100 * n)`, counting from 1) of the F2 distance `d` of the kept `gps` samples,
rounded to `f9_lateral_decimals` [1]; absent when no sample is `gps`. The caller gives
each ride a new `ride_id` and `ride_secret`. No other clock value leaves the filter.

### F10 Minimum

A kept leg is not uploaded when it has fewer than `f10_min_ticks` [60] samples
(`too_short`), when the step length between its first and last sample position is less
than `f10_min_length_m` [5000] (`too_short`), or when it has more than `f10_max_ticks`
[3600] samples (`too_long`, the upload limit). A leg that is both, too many samples over too
little track, is `too_long`.

### F11 Fail closed

The result is `error` with no rides when: the bundle is missing or unreadable;
`geom_version` differs from the bundle's; `filter_version` differs from the params';
a tick lacks a whole `t_ms`, or `t_ms` does not rise strictly; a fix has a missing or
non-finite field; the recording spans more than `max_recording_s` (params `recording`)
[18000] s; or any step of the computation fails. Nothing is uploaded from an `error`.

## 4. Result

```
{ "status": "ok" | "error",
  "error": "<code>",                 only with error
  "legs": [ { "first_tick", "last_tick", "outcome", "f7_end"?, "f7_start"? } ],
  "rides": [ { "from_station", "to_station", "started_hour", "duration_s",
               "sample_count", "lateral_p50_m"?, "lateral_p90_m"?, "samples": [...] } ] }
```

`legs` lists every leg of every run in time order with its range (F5 step 3, widened
to F by F7) and outcome:
`kept`, `no_progress`, `no_peak`, `one_station`, `too_short` or `too_long`. `f7_end` and
`f7_start`, when F7 applied there, give the station and `profile` or `fit`.
`rides` holds the `kept` legs in the same order.

The rider's summary screen is built from `legs` and `rides`.

## 5. How the platforms are checked

- **Fixtures**: `schema/fixtures/privacy/`, one JSON file per case (format in its
  README). A platform passes a case when `status`, every leg's `first_tick`,
  `last_tick` and `outcome`, every ride's station pair, `started_hour`, `duration_s` and
  the `tick`, `t_offset_s` and `loc_source` of every sample are equal, `lat` and `lon`
  are within 0.00001 degrees and the lateral values within 0.1 m.
- **Generated cases**: the reference model generates them (`tools/privacy_ref`); the
  platforms run only their own filter and compare. No port of the model lives in
  platform test code.
- **Exact cases** (`e-*-at`): cases that sit exactly on a threshold, on the equator
  bundles `synthetic.eq1` to `eq4`. There every segment's middle latitude is 0, so
  `sin` and `cos` in the distance formula are exactly 0 and 1, and the fixes that
  matter sit exactly on a vertex (whole chainage, 20 m apart) moved only in latitude:
  `d` and `m` are then exact in IEEE doubles. Evaluate the section 2 formulas in the
  order written (left to right, `w^1.5` as a power, no fused multiply-add) or these
  cases can fail by one bit. They fix every equality: `acc_m = 50` and `d = 100` are
  usable and on, `d = 100 + acc_m` is not off, 150 m from a portal is not inside a
  tunnel, a P change of exactly 60 m or 2,000 m is enough, a zone end belongs to the
  zone, exactly 300 m is not too far, F7's 20,000 m, 3,000 m, `D = 1200`, `T = D`,
  `tau = D`, `v' = 50`, `T^2 = 2 dist / a` and `T = 1200` all apply, and exactly
  5,000 m is long enough.
- **Real geometry cases** (`e-real-*`): hand-made rides on the phone bundle for the
  cases behind review finding 1 and the F2 change: a rider who gets off at Paatei
  Modiin and walks on, waits, or loses the fix, with and without iOS speeds, the
  mirror, and walks above the Jerusalem and Tel Aviv tunnels.
- **F7 runs** (`e-f7run-*`): 16 to 17 km without a fix to and from Jerusalem Navon at 16, 19,
  25 and 40 m/s, the fit both ways, and runs shorter than the braking distance.
- **F7 over a junction** (`e-f7-profile_over_junction_*`): the way to and from an underground
  station on another line, on the bundle `synthetic.4`; on the real one no F7 path crosses a
  junction. The profile goes on over it, from either side.
- **Zone ends** (`e-zone-end-*`): two rides past Rosh HaAyin North that come out in two parts
  when a zone end or `m` is rounded to a whole metre, or on geometry 2026-12-20.2.
- **Turn with a tie** (`e-turntie-*`): a car that turns past a line's end, or whose last fast fix
  comes twice, and then stands at a home in another station's zone (F5 rule 1), with controls. In
  `nahariya-way-back-starts-past-the-end` and `nahariya-second-visit-past-the-end` H has tied fixes
  as well: a filter in which the latest fix wins a tie fails them.
- **A fix that is 3 s old beside a gap** (`e-*_fix_3s_old-*`): the gaps of F4, F7 step 1 and F5
  rule 2 by the `t_ms` of the ticks, not by `fix_t_ms`.
- **F7's station with fixes in it** (`e-stationclip-*`): the phone missed the ticks before the stop, so no
  extension tick lies in the airport's zone, but fixes of the leg do. A filter that cuts beside the
  extension tick publishes them, one of them a stand of 160 s on the platform.
- **Sums and the junction sign** (`e-f7-*_added_in_*`, `e-f5-junction_sign_*`): rides that a corrected sum, a
  sum from the other end or the latitude of the wrong line changes, on the equator and on `synthetic.5`,
  where two lines meet at a right angle.
- **Past a line's end** (`e-line-end-*`): a tick without a fix that F8 places 0.05 m past the
  coast line's end, before the junction.

### Invariants (property tests on each platform)

1. Every sample's tick is a tick of the recording, ticks rise within a ride, and no tick
   is in two rides.
2. Every sample point is within 1 m of the bundle centerline.
3. Every ride's first sample is at most 300 m past a station zone and its last at most
   300 m short of another station's zone (the server's C3).
4. No sample comes from a tick outside its leg's range or F7 extension: `gps` and
   `interpolated` samples lie in the leg's range, and an `extrapolated` sample
   only in a leg that reports `f7_start` or `f7_end`. (A departure extension of a leg
   after a reversal split lies inside that leg's range, before its first on fix.)
5. A recording with no moving group gives no ride.
6. Determinism: the same recording gives the same result, byte for byte.
7. No ride has a slow stretch longer than `c7_max_slow_stretch_s` [600] s, when a slow
   stretch is measured as in C7 (below) but also ends at every `gps` sample whose
   `speed_mps` is at least `f4_min_speed_mps` [8]. The next one can start at that sample.
   The addition is needed because the filter goes by the speed field of the fixes and C7 by
   their positions. Do not test plain C7 on random traces: a correct filter can fail it.

8. On an F7 run, the `extrapolated` samples and the `gps` sample F beside them, no step
   between neighbours is faster than `f7_max_fit_speed_mps` [50], or than the largest
   `speed_mps` of the recording when that is more: track distance over the difference of
   the ticks' `t_ms`, with 0.05 m to spare for the rounding of `m`. And the track distance
   from F never shrinks from one sample outward to the next. The model also checks the exact
   shape of F7 step 6 against its own v, D and dist (`f7_profile` in `properties.py`).

9. No sample of a ride lies in a zone of its own `from_station` or `to_station` (F6). When the
   position comes from rounded values, leave the rounding to spare at the zone ends (0.01 m for the
   `m` of the fixtures). The server relies on this: a sample `position_tol_m` [3] m inside a zone rules its
   station out as an end of the ride.

### Server check C7: the longest slow stretch

`server_checks.c7_max_slow_stretch_s` [600] is the server's own cap on the track stop, built
as `app.slow_stretch_s` (ticket 0025). It needs only the uploaded samples. Take the samples of the ride in order,
placed on the track as for C1 and C3. A step between two consecutive samples is slow when
the track distance between them is less than `f4_min_speed_mps` [8] times the difference
of their `t_offset_s`, and both samples lie outside every station zone. A slow stretch is
a run of consecutive slow steps; its length is the last `t_offset_s` minus the first. Where
the server keeps more than one line for a sample (every line within `line_tol_m` [4] of its
nearest distance), the step is slow, and the sample outside the zones, only when that holds
for all of them. Between two `gps` samples a pair of positions on two different lines counts only when the later
sample does not keep the line of the earlier one, since F8a keeps a fix on its line there. A ride with a slow stretch of more than `c7_max_slow_stretch_s` fails. A phone whose speed
field agrees with its positions never sends one: the filter's own limit is 480 s, and the
120 s above it cover slow steps just before a and after b, whole second offsets and rounded
positions. When the speed field reads 8 m/s or more while the positions advance slower than
that for more than 600 s, the filter keeps the ride and the server refuses it. Nothing is
published then, but an honest ride is lost (ticket 0032). The reference is
`slow_stretch_s` in `tools/privacy_ref/privacy_ref/properties.py`, which knows the one line of
each sample; invariant 7 is the same function with `fast_fix_ends`. The server's version, with
all kept lines, is `slow_stretch_s` in `tools/ingest_ref/ingest_ref/recheck_legs.py`.

The plan also listed "filtering twice changes nothing". That cannot hold: F6 drops every
tick inside the end stations, so a recording rebuilt from a ride's samples touches only
the stations in between, and a second pass clips again. Invariant 6 replaces it.

### Non-interference (replaces the plan's version)

The plan's test said: replace everything outside the kept legs with other non-train
movement and the upload stays byte-identical. Re-check note 3 is right that this cannot
pass. Dropped ticks decide the result: the last tick in the first zone and the first
tick in the last zone set where the ride is cut; a stop over 180 s in one station or a later reversal
splits a leg; a vehicle that reaches another zone moves the end; the no-fix ticks after
the last fix feed F7; and F5 counts progress over moving fixes that F6 later clips. This
is by design: the cut must happen at a station, and finding the station needs the ticks
at the station.

What can be proven, with `ride_id` and secret fixed by the test:

- **NI-1, outside the protected window.** The protected window is the union, over every
  run that yields a kept ride, of its core range plus the no-fix ticks right before and
  after it (the F7 stretches). Outside the window, move every fix that F1 accepts to an
  off position (more than 100 m plus its accuracy from every track, accuracy still at
  most 50 m), and change rejected fixes freely, keeping every tick's `t_ms`, `fix_t_ms`,
  `mock` and F1 verdict. The rides (the upload) do not change; the local `legs` list
  can lose dropped legs that lay outside the window. Off fixes never start a run, never
  join one and are never placed; the window's edges are bounded by usable fixes or the
  recording's ends and stay so; F1's duplicate check sees the same `fix_t_ms` values.
- **NI-2, sideways positions.** Moving any off fix to any other off position (same
  `t_ms`, `fix_t_ms` and `mock`, accuracy at most 50 m) does not change the whole result. Only
  the class of an off fix is used.
- **NI-3, rejected fixes.** Replacing a fix F1 rejects with any other content F1 rejects
  (or with no fix), or moving a fix F1 accepts but F2 classes "no fix" (ambiguous band
  or tunnel) to another such position with the same `fix_t_ms`, does not change the
  whole result.

- **NI-4, the leg is enough.** For each kept ride, the span starts from its leg's
  range (F5 step 3: first to last train fix, widened to F by F7) and is widened three
  ways. (1) When the leg's split range starts at an F5 split, the span starts at the
  first fix of the last F4 group that ends before the split range; when it ends at a
  split, the span ends at the last fix of the first group that ends after it. Where a
  split falls depends on the groups on both sides (a reversal split can end a leg on a
  fix of the next group). (2) The span then starts at the latest on fix of the run, at
  or before that start, that F8a places where the nearest track rule alone (no
  previous line) places it: F8a's line memory runs from there. (3) It covers the whole
  F7 stretch at either end when F7 applied there. The recording cut to that span (same
  `t_ms`, `wall_ms_at_t0` and fixes) gives that ride, with every `tick` lowered by the
  span's first index, as one of its rides (the cut can also hold a ride of a
  neighbouring group). So nothing outside these train fixes changes a ride, except
  through F7's stretch and the F1 duplicate check (timing). The model checks it on every
  generated case with a ride, every re-check case and every grid trace
  (`privacy_ref.properties.ni4`). Until the second fix round the span ran from the start
  station visit to the end station visit. That property was right: it failed on p00119
  (ticket 0023) because the ride really depended on a home fix after the end station.
  With train stretches the ride no longer does, but it does depend on the train fixes
  of its own leg before the start station visit (a stop at the start station only
  joins the train when the moving fixes before it are seen). The leg range alone was
  too tight on fresh seeds: seed 9120000 (line memory near Tel Aviv HaHagana), 77735000
  (an outlier at a reversal split), 52463000 (the split's other group). The leg holds
  only train fixes and train steps; the ground truth below checks that no sample comes
  from off the train.

The replacements must keep `fix_t_ms` and the F1 verdict because F1's duplicate check
compares each fix with the last accepted one; that is timing, not position.

### Ground truth (generator only)

The generator labels every tick (train, tunnel, platform, walk, home, indoors,
vehicle). On every generated case no kept sample may come from a walk, home or indoors
tick, an extrapolated sample only from a train, tunnel or platform tick, and both
stations of a ride must have a zone on the drawn journey. A ride that keeps vehicle
samples is the known limitation of plan section 4 (a car in the corridor to another
station, with the walk to the car): walk ticks and the station check are allowed there.
The labels are not in the fixture files; the platforms check the expected outputs.

So a home, a workplace or a walk that stays more than 100 m plus accuracy from the
track, or sits above a tunnel, cannot change what is uploaded except by ending a run.
What a dropped stretch inside the corridor can change is stated above and in plan
section 4, "What this means in practice".

## Changes in the W04 fix round (2026-12-22)

From the full review (`docs/reviews/W04-review.md`) and the Android filter author.
`filter_version` stays 1: no filter has shipped.

1. F7 step 1: F7 applies only while every on fix after the leg's last moving fix moves
   at 8 m/s or more (missing speed: derived from P). Blocker 1: a rider who got off at
   Paatei Modiin and walked on, or stood on the platform, was extended to Modiin
   Center.
2. F7 step 2: the path and F must not lie in another station's zone.
3. F7 step 4: v averages the leg's moving fixes only, so a missing speed never counts
   as 0 (should-fix 2).
4. F2 rule 1: a fix more than 100 m plus accuracy from every centerline is off even
   when its nearest track point is deep in a tunnel (Android author's case near Navon).
5. F6 step 2: when F7 sets the end or start station, the 300 m rule still applies to
   the outermost extension tick (should-fix 5).
6. Section 5: exact cases, real geometry cases, invariant 4 wording, NI-4 and the
   generator's ground truth.

## Changes in the second W04 fix round (2026-12-22)

From the re-check of `docs/reviews/W04-review.md` (R1 to R4). `filter_version` stays 1.

1. F5 step 3, train stretches: a leg runs from a moving fix to a moving fix and is cut
   wherever a step between two moving groups is not a train step. Replaces "a leg
   keeps all ticks of its range, slow ones included" (plan F5). R1: walks, runs and
   bikes on along the track, a fix beside the track after minutes without one, a taxi
   without a fix, a break of journey, a noisy home between two zones.
2. F6: only `gps` and extrapolated ticks touch a station. R1 and R2 (p00119 ended at
   Kfar Chabad).
3. F7 step 1: only at the outer ends of a split range, and the chain after G must be
   at most 15 s per step with no off fix between. When F7 applies the leg's range ends
   at F.
4. F7 step 2: no F7 when the leg stopped at or passed a station near the target. R3: a
   bus or car after Paatei Modiin was extended to Modiin Center.
5. F7 step 3: any usable fix ends the stretch. R3: the bus above the tunnel.
6. Section 5: NI-4's span is the leg's range, widened over an F5 split to the group
   on its other side, back to F8a's line memory start and to the F7 stretches; the
   cut's rides must hold the ride. The re-check traces and grids are edge cases
   (`e-recheck-*`, `e-grid-*`).

## Changes in the third W04 fix round (2026-12-22)

From decision 24 and ticket 0024 (`docs/reviews/W04-review.md`, "Re-check 2", N1 to N4).
`filter_version` stays 1.

1. F5 step 3, track stop: a slow or stopped stretch on open track no longer cuts the leg
   when the rider stays in sight, on the track and away from every station, and the train
   goes on within 480 s. Before, 5 s below 8 m/s outside a station lost most long rides.
2. F5 rule 1: a reversal whose turn had no fix splits before the first fix of the way back.
   Airport to Navon and back lost both rides when that fix joined the way out.
3. F5 rule 2: a stop inside one station zone splits the leg after 180 s, not 600 (N2: a
   home inside the zone of a station on the way was published for up to 10 min). Both
   sides stay rides of their own. The rule was widened after the review, see below.
4. Progress P: the orientation belongs to a fix and is carried over a junction by the way
   the two lines run there. Before, a line kept the direction of the first stretch on it
   (N4, seeds 14488000 and 64808000; ticket 0028, seeds 9217000, 77787000 and 65001000).
5. F6, same place: `f6_same_place` (N4, seeds 21720000 and 31676000).
6. Section 5: invariant 7 and the server check C7.
7. The second round said a stay without a fix is never published. That was wrong (N3); F5
   step 3 now says what is.

## Changes after the review of the third W04 fix round (2026-12-23)

From `docs/reviews/W04-round3-review.md`. `filter_version` stays 1.

1. F5 rule 2, station stop: the time counts from the first to the last on fix placed in one
   station, wherever the moving fixes before and after the stop lie (findings 1 and 2).

From `docs/reviews/W04-round3-mutants.md`: text only, the model did all of this before.

2. Track graph: the rule for two paths of equal length (M2). The text said fixtures avoid
   ties; on the real bundle they cannot.
3. F5 step 3, track stop: what adds to the 480 s and where the sum starts again (M3); `d` is
   the distance to the nearest track (M4).
4. Turn-off without a track: which positions count on a step over three lines (M5).
5. Invariant 7 no longer asks for plain C7, and the C7 section says when an honest ride can
   fail it (M1). A platform that tests invariant 7 with plain C7 must change that test.

## Changes in the fourth W04 fix round (2026-12-23)

From ticket 0036. `filter_version` stays 1.

1. F7 step 6, the profile: cruise while more than `v / a` seconds are left, brake after. The
   old formula, `min(v * tau, dist - (a/2) * (D - tau)^2)`, was the brake part everywhere: the
   train stood at F, for minutes on a long run, and then went at up to 130 m/s. Which ticks
   are extension ticks, the station, `profile` or `fit` and D are unchanged. An extension tick
   of the cruise part now lies nearer the station than before. So a slow train enters the
   station zone a few ticks earlier, which F6 cuts there, and after a gap in the ticks the
   last extension tick can be within the 300 m of F6 step 2 where it was not before.
2. Section 5: invariant 8, the cases `e-f7run-*` and `e-zone-end-*`.

## Changes after the re-check of the third W04 fix round (2026-12-23)

From `docs/reviews/W04-round3-recheck.md`. `filter_version` stays 1.

1. F5 rule 1: the split tick is never before G's last fix (finding 1). Before, a turn-around
   whose last two fast fixes lay at one place could publish a stay of any length.
2. Section 1: the time of a fix is the `t_ms` of its tick (finding 6). Text only, the model did
   this before.
3. Position to coordinates: a position past the end of its line (finding 7). Text only.
4. Section 5: the cases `e-turntie-*` and `e-line-end-*`.

## Changes after the review of the F7 profile and tie fixes (2026-12-24)

From `docs/reviews/W04-f7-tie-review.md`. Text and cases only, no rule changed. `filter_version`
stays 1.

1. F5 rule 1: the tie is settled for the earliest fix before the split moves to G's last fix, so
   the latest fix does not win a tie (finding 1).
2. F7 step 6: what a stretch of one tick gives (finding 4), and an `s` past the path's end
   (finding 5).
3. Section 5: two more `e-turntie-*`, the pairs `e-*_fix_3s_old-*` for F4 and F7, and
   `e-f7-profile_over_junction_*`.

## Changes after the review of the Android port (2026-12-24)

From `docs/reviews/W11-leg-port-review.md` (S1) and `docs/reports/W11-leg-port.md`. `filter_version` stays 1.

1. F6 step 2 with F7: F7 only names the station; the leg's own ticks in it set the cut, and the 300 m
   test can move the station inward. Before, the text could be read so that the leg's own ticks inside
   the zone of its end station were published, and the model did so (finding S1-1).
2. Section 2: how the length of a path is added up. Text only, the model did this before.
3. F7 steps 2 and 4: plain sums from left to right. The model used a corrected one, which differs in
   the last bit.
4. Junction sign: the latitude is that of `a_m` on line a for both ways of travel, as the text said and
   the model did not; and which entry counts for a junction listed twice.
5. F10: a leg that is too long and too short is `too_long`. Text only.
6. Section 5: invariant 9, the cases `e-stationclip-*`, `e-f7-*_added_in_*`, `e-f5-junction_sign_*` and
   `e-f10-too_long_and_too_short-over`.

## Changes with the server re-check (2026-12-24)

From ticket 0025 and `docs/plans/2026-12-23-server-recheck.md`, section 1 G. `filter_version` stays 1.

1. Section 5, server check C7: what the server does with a sample that keeps more than one line, and
   where the check is built. Text only: the filter, the invariants and the limit of 600 s are unchanged.
2. Section 5 (ticket 0050): invariant 9 says what the server builds on it, and C7 which pairs of kept lines count between
   two `gps` samples. Text only again.
