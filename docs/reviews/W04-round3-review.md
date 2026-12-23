# W04 third round review (decision 24, ticket 0028, 180 s station stop)

Reviewer: Fable 5.2, high effort, fresh. Scope: `git diff 2d49a0d..1089d3f` on branch
fix3-w04-track-stops, without the generated fixtures. The code under review was not changed.

Status: **S1 (privacy) done. S2a (honest rides): H1, H2 and H3 done (H2: the price of fixing finding 1
and the recommended rule; H3: the price of fixing finding 6, verdict ticket; both at the end of section S2a). Mutants and spec against model against port list: a
second reviewer, not in this file yet.** No final verdict yet. Interim verdict after S1: do not merge before finding 1
is fixed.

My scripts are in `docs/reviews/W04-round3-tests/` (`rt.py` is a trace kit written for this
review; it does not use `tools/privacy_ref/gen`). Run each from the repo root with
`tools/privacy_ref/.venv/bin/python docs/reviews/W04-round3-tests/<script> [part]`.

## What I ran (S1)

| Check | Command | Result |
|---|---|---|
| The model's test suite | in `tools/privacy_ref`: `flock /tmp/rm-heavy.lock .venv/bin/python -m pytest -q tests` | 1086 passed (109 s) |
| G1, zones on lines that run side by side | `geo_zone_gaps.py` | 1 place, harmless (below) |
| G2, the junction table from the raw bundle | `geo_junction_arms.py` | 23 of 23 signs equal to the model's, both orders |
| A1, track stop leak | `a1_track_stop_leak.py` (grid, slow, chain, sparse, rider) | residual (a) as the report says, wording too mild (finding 3) |
| A2, stay inside a station zone | `a2_station_stay.py` (break, leave, home, sweep, random) | finding 1 |
| A4, change of line at a junction | `a4_junction_change.py` (dark, fixes, walk, straight) | residual (b) as the report says without a fix; finding 2 with fixes |

Not run in S1: `make_fixtures --check`, the fresh seed bases, a grid for "exit at a station,
walk out of the zone and come back" (only the break of journey in A2 covers an exit and
return so far).

## Findings

### 1. Blocker, privacy. A stay inside a station zone has no time limit when the last fast fix before it or the first fast fix after it lies outside the zone

The report says a stay inside the zone of a station on the way is published for at most
180 s ("Two older leaks", and SPEC.md F5 step 3 "(3)"). That holds only when F5 rule 2
fires, and rule 2 asks that every on fix from G's last to H's first, both included, is in
the station. G's last and H's first are fast fixes (speed field of 8 m/s or more). When one
of them lies outside the zone, rule 2 does not apply, and F5 step 3 then accepts any number
of fixes inside one station zone as "the train standing at a station" (15 s apart, same
station, no limit). The mechanism is older than this round (the limit was 600 s), but this
round's fix for N2 rests on it.

It needs nothing unusual. Enough is one of:
- the phone has no fix for the first 40 s after the next train starts (the train is past the
  zone before the first fix; `sweep`: 0 s published at 35 s, the whole stay at 40 s and more);
- the fixes have no speed while the train leaves or arrives (iOS -1, an Android fix without
  speed), from 50 m before the zone edge;
- by itself with random single fix loss: 1 of 300 traces at 15 % loss.

Measured (`a2_station_stay.py break leave home`):
- Train Hof HaCarmel to Binyamina, a stay on the platform with fixes, the next train to
  Netanya. Clean: two rides, 0 platform samples for 240 to 3,600 s. With no speed on the
  approach, or no fix or no speed while leaving: **one ride Hof HaCarmel to Netanya with the
  whole stay in it, 600 s (120 samples) and 3,600 s (720 samples)**.
- N2's case, a home 60 m from the track inside the Kiryat Haim zone, by car from the
  HaMifratz zone and on to Akko: plain, 240 s and more are cut. With no fix or no speed while
  the car leaves: **240, 1,800 and 3,600 s at the home are published** (48, 360, 720 gps
  samples at the home's place on the track).

The only limits left are the 3,600 sample cap and that the person goes on at train speed in
the same direction. Fix idea (not done here): bound the standing itself, such as a split when
the on fixes placed in one station span more than 180 s between two fast fixes, wherever
those two lie. It changes SPEC.md, the model and expected outputs, so it should land before
the ports.

### 2. Should-fix, privacy. At HaMifratz a walk between the two platforms is published for up to 525 s, not 180 s

Report, "Turn-arounds": with fixes on the platforms a missed change happens at HaMifratz
only, in 4 of 50 positions, with platform samples "for at most 180 s (F5 rule 2)".
`a4_junction_change.py walk`: the rider comes from Yokneam, walks in a straight line with a
fix every 5 s from where the train stopped to where the next is boarded, waits 60 s, and
goes on to Akko.
- Walking at 1.4 m/s: 1 of 25 positions is one ride Yokneam to Akko with **105 samples
  (525 s) of the walk and the wait** (from emek m 306 to coast m 25515, a walk of 452 s, all
  fixes within 100 m of a line).
- Running at 3.5 m/s: 2 of 25, 54 and 51 samples (270 and 255 s).
- Jumping between the platforms (`fixes`, as the report's positions): 0 of 75 here, at all
  three stations. HaHagana and Tel Aviv University: 0 of 100 with a walk.

So the leak at HaMifratz is rarer than the report's 4 of 50 for a real walk, but when it
happens it holds far more than 180 s: rule 2 did not fire (I did not trace which fix broke
it; it is the weakness of finding 1 together with the turn-off rule). Recheck after
finding 1 is fixed.

### 3. Note. Residual (a) is measured correctly; its wording is too mild

`a1_track_stop_leak.py`: my numbers agree with the report's.
- Length: a stop of up to 470 s is published whole (94 samples), 475 s and more is cut. Two
  or three stops in one stretch add up (460 s published, 480 s cut).
- Distance: 24 m at accuracy 4, 28 m at accuracy 8, 35 m at 15, 40 m at 20 to 50. Nothing at
  41 m or more.
- A fix every 15 s is enough (30 real fixes carry 88 samples); every 20 s is cut.
- After a real train ride to Binyamina and a car from the station: 300 s at 10 m, 455 s at
  27 m and 465 s at 10 m published; 480 s and 30 m (accuracy 8) cut.

What the wording misses:
- It is not only "a stop or a slow walk". Anything under 8 m/s (29 km/h) counts: a bike, a
  scooter, a car in a jam. At 7.9 m/s the slow part covers **3.7 km of track in 470 s**, all
  published. The owner should hear "any movement slower than 29 km/h for up to 8 minutes".
- The limit is per stretch between two stations. A car from Hof HaCarmel to Netanya with a
  450 s stop in each of the five stretches is **one ride with 2,250 s of stops** (450
  samples) and passes the server's C7 (longest slow stretch 455 s). The report says this
  ("not per ride"); the owner's summary should carry the number.

### 4. Note. Geometry checks pass

- G1: a fix placed on a second line beside a station would not see the station, since the
  track stop's zone test and F6 look at zones of the fix's own line. Every station zone that
  has another line within 100 m has a zone on that line too. The one hit, Rosh HaAyin North
  on petah-tikva m 70 to 160 against the clamped end of east, is inside the station's own
  petah-tikva zone and harmless.
- G2: the junction sign, computed from the raw JSON without the model, equals the model's
  for all 23 entries, in both orders, and also with a 5 m and a 500 m window. The smallest
  |cosine| at 50 m is 0.948 (rehovot 0 / south 755). The lines stay within 100 m of each
  other for 60 to 2,000 m (sharon and coast); the report says "some for 1.5 km".

### 5. Note. A track stop beside a junction is cut when a fix is placed on the other line

A car 20 m beside the coast line whose stop ends at m 76420, just past the east line's
junction (m 76368): its next fixes are placed on east, the "one line" condition fails, the
leg is cut. Less is published, so no privacy issue. For S2: how often an honest train
stopped near a junction is cut by this.

## Residual (b) without a fix, my numbers

`a4_junction_change.py dark`: no fix on the platform and for D metres on both sides.
- HaHagana (Lod side to Bat Yam): one ride for 60 s with D of 700 m and more, 120 s from
  1 km, 180 s from 1.5 km, 300 s from 2 km. 600 s and more: never (the report has 600 s at
  4 km; my trains stop at Holon Junction inside the dark part, which costs time).
- HaMifratz (Yokneam to Akko): 60 s from 300 m, 180 s from 700 m, 300 s from 1.5 km, 600 s
  at 4 km.
- Tel Aviv University (Herzliya to Petah Tikva): 60 s from 1 km, 300 s from 3 km.
- In every one of these the ride holds train samples and 25 to 208 interpolated samples
  along the track, none from the platform. The report's description is right for this part.

## Still to do (S2)

- Honest rides: long holds between stations, single track waits, a hold at the entry signal
  that ends as a crawl into the zone, stops in tunnels, weak GPS during a stop (sideways
  scatter against the 40 m limit, losses over 15 s), slow zones near 8 m/s, changes of
  train, turn-backs, all routes of `routes.json` both ways with noise over every junction.
- The cost of 180 s (report: about 2 %) with dwell times of my own, and which rides are
  lost when a side of the split is under 5 km.
- My own mutants in a throwaway clone.
- SPEC.md against the model against the port list against `schema/params.json`, line by
  line. Read so far without a mismatch: F5 step 3 track stop, the sum and its reset, F5
  rule 1 split tick, the junction sign and the turn-off conditions, same place, C7.
- The exit and return grid, and `make_fixtures --check`.

## S2a, honest rides

Second reviewer (Fable 5.2, high effort), 2026-12-23. Scope: what the filter does to a rider
who stays on the train. The code under review was not changed. Scripts, all in
`docs/reviews/W04-round3-tests/`: `hr.py` (honest ride kit on top of `rt.py`),
`h1_honest_rides.py` and `h1_trips.py` (the H1 grid, 3,740 rides in 12 parts),
`h2_fix_price.py` and `h2_attack_a.py` (H2), `h3_way_in.py` (H3). Command, from the repo root, about 80 s on 4 processes:
`flock /tmp/rm-heavy.lock tools/privacy_ref/.venv/bin/python docs/reviews/W04-round3-tests/h1_honest_rides.py [-v] [part ...]`.

Words: **whole** is one ride from the first station to the last; **split** is two or more
rides that still start and end there; **shortened** is a ride that starts or ends at another
station; **lost** is no ride. "Published" is the share of the train's ticks outside the first
and last station zone that came out. Trains run at 36 m/s, brake at 0.5 m/s2, stand 60 s at
every station, one fix every 5 s in all 5 tick phases, unless a row says otherwise.

How common a loss is on real Israeli trains is **my judgement, not a measurement**: the repo
holds no real recording, and I did not look up timetables or speed limits.

### What I ran (H1)

| Part | Rides | Result in one line |
|---|---|---|
| base, clean rides on 6 lines | 30 | 28 whole, 2 split at Rosh HaAyin North (finding 7) |
| hold, a stop on open track | 165 | whole up to 420 s, cut from 450 to 470 s on; cut within 100 m of a zone (findings 6, 9) |
| entry, slow way into or out of a zone | 435 | every ride with less than 8 m/s outside the zone is cut (finding 6) |
| tunnel | 120 | Raanana South cut from 120 s, other tunnels hold for minutes (finding 8) |
| gps, scatter and fix loss in a 300 s stop | 890 | whole with good GPS, cut with 10 to 15 m error or one gap of 20 s (finding 9) |
| slow, a slow zone | 250 | whole up to 3 km below 8 m/s, cut from 4 km (finding 10) |
| nospeed, the honest twin of finding 1 | 60 | 50 whole, 10 split by rule 2 as meant (see H2) |
| junction, a stop beside a junction | 1,080 | whole with up to 5 m error (719 of 720), 73 of 360 lost with 10 m (finding 11) |
| turn, there and back | 50 | 40 of 40 right; a train that turns round with the rider aboard loses its short side |
| change of train | 100 | every change of 180 s or more gives the two rides; shorter ones are one ride (finding 12) |
| routes, all 10 both ways | 320 | clean and good GPS: 196 of 200 whole, the 4 others at Rosh HaAyin North; poor GPS: 81 of 120 whole |
| dwell, 180 against 600 s | 240 | a stand of 150 s or more splits the ride (finding 12) |

### 6. Should-fix, honest rides. A train that is slower than 8 m/s (29 km/h) outside a station zone on its way in or out loses the stretch beside that station; a ride of one stretch is lost whole

SPEC.md F5 step 3 says it in one sentence ("a crawl that starts outside a station zone and
ends inside it cuts the leg") and the report repeats it. Neither measured what it costs. The
rule is older than this round; this round's track stop was the place to deal with it and
leaves it out (its "no station" condition).

Measured (`entry`), Hof HaCarmel to Netanya, the slow part at Binyamina on the way:
- A limit of 3, 5 or 7.5 m/s from 50, 200, 400 or 800 m before the zone edge to the platform,
  with no hold or a hold of 60 or 300 s where the limit starts: **180 of 180 rides cut**. The
  20 km from Atlit to Binyamina are gone. 36 come out as two rides, 144 as Binyamina to
  Netanya alone (Hof HaCarmel to Atlit is then under the 60 tick minimum of F10). Published:
  36 to 47 %.
- The same on a ride of one stretch, Atlit to Binyamina: **180 of 180 lost**.
- A slow way out, 5 or 7.5 m/s until 0, 100 or 300 m past the zone: 28 of 30 split, the
  stretch after the station gone, 78 to 81 % published.
- A stop of 300 s and then normal speed (a signal just outside the zone): cut when the train
  stood 30 or 60 m before the zone (10 of 10) or 30 to 60 m past it (9 of 10), 2 of 10 at
  100 m, whole from 150 m. The first fast fix after the stop then lies inside the zone, or
  the last one before it.
- Controls: a limit of 8.5 or 10 m/s with speed noise 0.5, and normal stops braking at 0.15
  to 0.8 m/s2: 30 of 30 whole. A normal stop is below 8 m/s only inside the zone.

How common: I rate this the most common loss of the grid on real trains. The zone ends 300 m
past the platform end, so it takes less than 29 km/h more than about 350 to 450 m before the
middle of the platform: a train let into a terminus or over points to a side platform at low
speed, a train that follows another into the Tel Aviv stations at peak hours, a signal check
before the station. It also is the honest form of finding 1 (the last fast fix lies outside
the zone).

Not tested, an idea for the fix round or a ticket: let a track stop end at a station zone, so
the slow fixes outside the zone fall under the track stop conditions and the ones inside under
the station stop limit. It publishes more (a walk out of a station within 28 m of the track),
so it needs its own privacy grid before anyone adopts it.

### 7. Should-fix, honest rides, geometry. A clean train through Rosh HaAyin North toward Petah Tikva is split there in 2 of 5 tick phases

The zone of Rosh HaAyin North on the east line is `[41934.0, 42466.0]`, the line is 42466.3 m
long, and the platform point is at 42456, 10 m from the line's end. A fix just past the end
(the train is on the petah-tikva line by then) is still placed on east while east is less than
15 m farther (F8a), at the clamped end 42466.3. That is 0.3 m outside the zone, so the fix is
"in no station", the slow step is no train step, and the leg is cut (`F5-cut`). Trace: tick
238 of `base`, sharon, phase 0: true place petah-tikva m 75, placed `('east', 42466.3)`,
`station_at` gives None. Result: two rides that meet at Rosh HaAyin North, the zone's samples
gone (90 % published); a rider who gets off one stop later loses the ride's second part.
Every train of that line stops there. The zone also ends 0.1 to 0.5 m before the line's end at
Navon, Modiin Center, Bet Shemesh and Beit Shean; these are ends of the track and I saw no
effect. Fix: the geometry pipeline should end such a zone at the line's length, not at the
rounded-down metre (or the zone test clamps). I did not run the base commit, so I cannot say
this round changed it; nothing in the diff touches zone lookup.

### 8. Should-fix, honest rides. Raanana South lies inside the sharon tunnel without the underground flag: a train that stands there 120 s, or loses 30 s more in that tunnel, is cut

`tunnel`: the bundle has the tunnel at sharon m 7308 to 9135 and the station at m 8088, not
underground, so F7 does not apply and the only rule for the 2.1 km without a fix is "the step
averages 8 m/s". Trains at 28 m/s: standing 30, 60 or 90 s is fine (the 2 of 5 that split do
so at Rosh HaAyin North, finding 7); **standing 120 s or more: 20 of 20 shortened, 45 to 49 %
published**; a stand of 60 s plus one more stop of 30 s or more in the tunnel: 25 of 25
shortened. No fix from the portal itself and for 10 or 30 s after it changes nothing. The
other tunnels hold: karmiel (4.6 km) whole with a stop of up to 300 s inside and cut at 420 s;
a1 (11.6 km) whole up to 600 s, 2 of 5 lost at 900 s. Older than this round. Whether phones
really have no fix at Raanana South I do not know (I did not check how the station is built);
if they do, the tunnel range in the bundle is wrong there, and if they do not, a slightly late
train on that line loses half the ride.

### 9. Note. The track stop holds as the report says, inside three limits

- **Time.** One stop on open track is whole up to 420 s standing, 3 of 5 at 450 s, cut from
  470 s (the 480 s include braking and starting). Two stops between the same two stations add
  up: 2 x 200 s whole, 2 x 240 s cut. Stops in two different stretches do not add (300 s and
  300 s: whole). A cut costs the whole stretch between the two stations; in my ride that left
  33 to 47 % (single track emek: 40 to 47 %). Stops of over 7 minutes away from a station are
  rare on a normal day, and they were cut before this round too.
- **GPS scatter** during a 300 s stop (10 rides each, limit `min(20 + acc, 40)` m). Error up
  to 8 m: 238 of 240 whole. 10 m with a stated accuracy of 8 m: 8 of 10 (wandering error), 4
  of 10 (jumping error); with a stated accuracy of 25 m or more: whole. 15 m: 0 to 8 of 10.
  20 m: 0 to 3 of 10. 30 m: 0. One single fix 30 m or more from the track cuts the stop (stated
  accuracy 8 m). The same rides without a stop are all whole.
- **Fix loss** during the stop. One gap of 10 s: whole. A gap of 15 s or more without a fix,
  or with a stated accuracy over 50 m: cut, 40 of 40. Random loss per fix: 5 %: 19 of 20 whole
  (the same as without a stop); 10 %: 14 of 20 against 19 of 20 without a stop; 20 %: 6 of 20
  against 10 of 20; 30 % and more: none whole either way.

So the track stop pays for phones with good GPS. A phone with 15 m of error or a 15 s gap
inside a stopped carriage, which I rate common, gets the cut it got before this round. No ride
is worse off than before.

### 10. Note. A slow zone below 8 m/s is whole up to 3 km and cut from 4 km

`slow`: 7.0, 7.5 and 7.9 m/s over 1, 2 or 3 km: whole (up to 430 s). Over 4 or 6 km: cut, 35 to
39 % published. At exactly 8.0 m/s with speed noise 0.5 over 6 km: 1 of 5 whole. At 8.5 m/s:
whole. A works limit of 30 km/h is 8.3 m/s, right at the edge, so a long work site can cut
rides. Rare, and cut before this round too.

### 11. Note (follow-up of finding 5). A stop beside a junction is safe with good GPS

`junction`: a stop of 180 s within 300 m of six open-track junctions, both sides of the track,
both directions. Clean and 5 m of wandering error: 719 of 720 whole. 10 m of error (stated
accuracy 15 m): **73 of 360 lost** (these rides are one stretch, so a cut loses them), most at
the sharon (23 of 60), rehovot (18) and karmiel (15) junctions. Away from a junction the same
error loses none of 10. So beside a junction a fix placed on the other line costs about one
stop in five at 10 m of error. Less is published, never more.

### 12. Note. The price of 180 s: a train that stands 150 s or more at a station is split there

`dwell`, a long stand at Binyamina on Hof HaCarmel to Netanya, 180 against 600:
- 145 s: whole. 150 s: 2 of 5 split. 155 s and more: always split (with 600: from 570 s).
- A split drops every sample in that zone. Published against 100 % with 600: 89 % at 155 s,
  86 % at 240 s, 83.5 % at 300 s, 79 % at 420 s.
- When one side of the split is short, that side is lost too. 180 s at Savidor on Herzliya to
  HaHagana (3.7 km left): 43 % published, the ride ends at Savidor. 180 s at Savidor on
  University to Bat Yam: 75 %. 180 s at Atlit on Hof HaCarmel to Binyamina: 50 to 56 %, 4 of 5
  lose the first side to the 60 tick minimum.

So the report's "about 2 %" (5 of its 300 generated traces) is a statement about how often
its generator makes a long stand, not about the rule. Per ride with one stand of 150 s or more
the loss is 11 to 26 %, and 25 to 57 % when a side is short. It is 2 % overall only if about
one ride in six to thirteen has such a stand. I rate a stand of over 2.5 minutes regular but a minority:
timetable holds at Binyamina, Lod, Haifa and the Tel Aviv stations, crossings on single track
at a station. The lost samples are mostly a train standing at a platform.

A change of train (`change`, 100 trips at Binyamina, HaHagana, HaMifratz and Tel Aviv
University): from 180 s on the platform always the two rides, no train sample lost. 60 and
120 s: one ride with 12 and 24 platform samples in it; 150 s: 3 of 5. That is residual (3) of
SPEC.md, as documented. There and back (`turn`): 40 of 40 right, Navon without a fix for up to
900 s included. A train that turns round at Beer Sheva North with the rider aboard loses the
5.6 km from the Center every time (under 5 km outside the zones); I do not know that such a
train runs.

### Whole routes

`routes`: every route of `routes.json` there and back, the train stopping at every station or
only at the route's own stops, each stand 40 to 130 s. The route's parts are joined at the
bundle's junctions (as written they leave 441 m out at Lod, which my first run turned into a
false split) and its ends moved to the platform point.

| GPS | Stops | Whole | Split | Shortened | Lost | Published |
|---|---|---|---|---|---|---|
| clean | every station | 38 | 1 | 1 | 0 | 99.7 % |
| clean | route stops only | 38 | 0 | 2 | 0 | 99.5 % |
| good: 4 m wandering error, 3 % fix loss, accuracy 8 m | every station | 60 | 0 | 0 | 0 | 100 % |
| good | route stops only | 60 | 0 | 0 | 0 | 100 % |
| poor: 10 m wandering error, 15 % fix loss, speed noise 0.8, accuracy 20 m | every station | 33 | 21 | 6 | 0 | 96.8 % |
| poor | route stops only | 48 | 7 | 5 | 0 | 98.2 % |

- All 4 clean rides that are not whole are Hod HaSharon to Ashkelon at Rosh HaAyin North
  (finding 7): 1 split there, 3 start only there. Of the 16 rides of that route in that
  direction 6 are whole, the 6 with good GPS.
- Apart from Rosh HaAyin North, no junction of any route splits or shortens a clean or
  good-GPS ride, in either direction.
  The junction rule of ticket 0028 costs these rides nothing.
- Poor GPS: 39 of 120 not whole, but 97 to 98 % of the samples still come out. I did not trace
  them one by one. The likely cause, not proven here: three fixes lost in a row (more than
  15 s) during a stand at a station cut the ride (`gps`: a 60 s stand with 20 s without a fix is split
  10 of 10, 93 % published). That rule is older than this round.
- A train that passes a station without stopping costs nothing.

### H2, the price of fixing finding 1, and the rule I recommend

Ran: `h2_fix_price.py stays walk price` and `h2_attack_a.py` (my own attacks on rule A, 9 parts).
The rules are copies outside the model, swapped in for the run:
- **A**: F5 rule 2 widened. The on fixes from G's last to H's first that are placed in one
  station span more than 180 s, wherever G's last and H's first lie.
- **B**: the same limit as a condition of step 3, rule 2 left alone.
- **C180, C240**: the whole unbroken visit to the zone counts, fast fixes included.

**Finding 2 is finding 1.** In the one missed HaMifratz walk (105 platform samples) G's last
fast fix is at emek m 381 inside the station and H's first fast fix, tick 236, is at coast
m 25423, 7 m outside the zone (it starts at 25430). Every other on fix of the 560 s lies in the
station. Under A, B and C240 that walk gives two rides and 0 platform samples.

**Privacy (`stays`): every stay of `a2_station_stay.py` and every walk of `a4_junction_change.py`
under each rule, 1,044 traces.**

| Rule | Most seconds of one stay published | Traces over 185 s |
|---|---|---|
| the model | 3,600 | 47 (a2 break 4, leave 4, home 6, sweep 30, a4 walk 3) |
| A | 150 (a stay of 150 s, published on purpose) | 0 |
| B | 150 | 0 |
| C240 | 180 | 0 |

**Honest rides (`price`): the H1 grid, 3,740 rides, under each rule against the model.**
- The copy of the model's own rule: 0 rides differ, so the copies are faithful.
- **A and B: 20 rides differ, in 4 rows, all in `nospeed` with a stand of 240 s** (the honest
  twin of finding 1; today's rule would split them too if the fixes carried a speed). No speed
  on the way in: 5 whole become 1 split and 4 shortened, 44 % published (the stretch before the
  station is lost, as in finding 6). No fix or no speed on the way out: 5 split, 76 %.
  A and B give the same rides in all 3,740.
- C180: 400 rides differ in 61 rows. Every stand of about 100 s or more is split, and so are
  most whole routes. Too dear.
- C240 as written replaces rule 2 and is weaker than today in the plain case: a stand of 155
  to 170 s stays whole, and a change of train of 150 s is one ride in 5 of 5 (today 3 of 5).
  The same 20 `nospeed` rides as A. Not recommended.

**My attacks on rule A (`h2_attack_a.py`).** Seconds of the stay published in the worst of 5
tick phases. Trigger of finding 1 unless said: the next train's fixes carry no speed until
100 m past the zone.

| Case | The model | Rule A |
|---|---|---|
| 900 s, fixes jump between two places 60 m apart inside the zone | 900 | 0 |
| 900 s, fixes jump out of the zone and back at every fix (60 m before it, 30 m past it) | 900 | 0 |
| the same, out and back every 30 s | 0 | 0 |
| a car stands 900 s between the Kiryat Haim and Kiryat Motzkin zones (207 m apart, the nearest pair of the network), fixes jump between the two zones | 905 | 0 |
| the same, fixes jump between the gap and one zone | 900 (1 of 5) | 0 |
| 900 s at a place where every second fix is off the corridor (95 and 110 m, 60 and 140 m, 8 and 400 m) | 900, half of it real fixes | 0 |
| 900 s, no speed on the way in and on the way out (300 m and 100 m, or 5 km and 3 km), or no fix on both | 900 | 0 |
| 170 s, no speed on both sides | 170 | 0 |
| the rider walks 20 or 100 m out of the zone along the track, waits 0 or 120 s, walks back | 0 | 0 |
| a car stands 165 s in the Kiryat Haim zone and 165 s in the Kiryat Motzkin zone | 335 | 335 |
| the same with 900 s in one of the two or in both | 1,070 to 1,805 | at most 165 |
| a car stands 7 times 165 s in the Binyamina zone, 120 m apart (no fast stretch forms between) | 1,165 | 0 |
| a car stands 4 times 165 s in the Binyamina zone, 260 m apart, 3 fast fixes between the stands | 665 | **665** |
| a stay of 300 or 900 s with a fix only in its first and last 5 or 20 s (the rest no fix, or rejected fixes) | 0 | 0 |
| a stay of 300 s with fixes in its first 10 s only, the next train without a fix for 8 km (3 km, or a stay of 900 s: 0) | 300, of them 10 from real fixes | the same |

The last row is residual (2) of SPEC.md: the 290 s without a fix are drawn along 8 km of track and show no real place.

Where A starts to cut (`edge`, a stay of 100 to 200 s in 5 s steps): with fast fixes inside
the zone on both sides A is the model, whole up to 145 s, 3 of 5 at 150 s, cut from 155 s. With
the trigger, the model publishes every length; A publishes up to 125 s, 2 of 5 at 130 s and
nothing from 135 s, because the seconds the next train needs to leave the zone count too.

No overlapping zones exist: after `f6_same_place` no two stations' zones meet or overlap on any
line, the nearest are 207 m apart. No case publishes more of one stand than 180 s under A.

**What A does not close.** Each stand between two fast stretches is judged alone. A road
vehicle that stands several times inside one zone and makes a fast stretch between the stands
(3 fixes in a row at 29 km/h or more, 60 m) has every stand of up to 180 s published: 665 s in
the 877 m of the Binyamina zone, the same as today. No single place is held longer than 180 s,
and the stands are 260 m apart or more. Two neighbouring stations give 180 s each. A cap on the
whole visit (C) closes it and costs honest rides (above). I would write it into residual (3)
and leave it.

**The honest price of A's strictness (`dwell`).** A train Hof HaCarmel to Netanya that stands
at Binyamina; whole rides of 5 and the share published, by seconds standing.

| Fixes | Rule | 100 | 110 | 120 | 130 | 140 | 150 | 180 | 240 |
|---|---|---|---|---|---|---|---|---|---|
| all with speed | model and A | 5 | 5 | 5 | 5 | 5 | 3, 96 % | 0, 88 % | 0, 86 % |
| no speed from 300 m before the zone to the platform | model | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 |
| the same | A | 5 | 5 | 5 | 4, 89 % | 0, 46 % | 0, 46 % | 0, 45 % | 0, 44 % |
| no speed from the platform until 100 m past the zone | A | 5 | 5 | 5 | 2, 88 % | 0, 80 % | 0, 80 % | 0, 78 % | 0, 76 % |
| no speed on both sides | A | 5 | 3, 76 % | 0, 36 % | 0, 36 % | 0, 36 % | 0, 36 % | 0, 35 % | 0, 34 % |
| no fix from the platform until 100 m past the zone | A | 5 | 5 | 5 | 5 | 5 | 5 | 0, 78 % | 0, 76 % |

So for a phone whose fixes carry no speed around a station (iOS gives -1 at times; how often
I do not know) the limit on the stand falls from about 150 s to about 130 s, or 110 s when
both sides lack speed, and the ride loses more than a plain split does (a neighbouring stretch
goes too, the mechanism of finding 6). A span that counts only the slow steps would give these
rides the plain 150 s back, but it is blind to fixes that jump (the first two rows of the
attack table would publish 900 s again), so I do not recommend it.

**Recommendation: rule A.** Wording for SPEC.md F5, in place of rule 2:

> 2. **Station stop**: otherwise, look at the on fixes from G's last to H's first (both
>    included). For a station S (F6 zones), let `s1` be the first and `s2` the last of them
>    that is placed in S. If `t(s2) - t(s1) > f5_station_stop_split_s` [180] s for some
>    station, the split tick is the tick from `s1` to `s2` (both included) whose `t_ms` is
>    nearest to the mean of `t(s1)` and `t(s2)`; the earliest wins a tie. When more than one
>    station qualifies, the one whose `s1` is earliest wins. Where G's last and H's first lie,
>    and what lies between `s1` and `s2` (fixes placed elsewhere, off fixes, ticks without a
>    fix), does not matter.

- Strictness: a difference of exactly 180,000 ms does not split, 180,001 does. Integers only:
  compare `2 * t_ms` with `t(s1) + t(s2)`, as the model does now.
- Still at most one split per pair G, H.
- It fires whenever today's rule fires, with the same split tick: today's case is the one in
  which every on fix from G's last to H's first is in S, so `s1` is G's last and `s2` is H's
  first. Measured: 3,720 of 3,740 honest rides come out the same, and the 20 others are finding 1.
- Read from the code, not measured: when a split falls between G and H, the earlier leg ends
  at G's last and the later one starts at H's first whichever tick is chosen (the tick is never
  H's first, since `s1` wins the tie against `s2`). The tick only bounds F7's outward chain.
- A, not B: both give the same rides here, but A stays a split, so F7 still works at an
  underground station on either side, and step 3 keeps one meaning.
- Residual (3) of F5 then reads: a stay of up to 180 s between two fast stretches inside the
  zone of a station on the way; several such stands in one zone, or in neighbouring zones, each
  count alone.

Not done for H2: the model's own tests and `make_fixtures --check` under rule A (the rule lives
in my script, not in the model); the Swift and Kotlin ports; real recordings.

### H3, the price of fixing finding 6 (a slow way into a station zone)

Ran: `h3_way_in.py entry attack leave grid`. The rules are copies outside the model, each on
top of rule A (without A the last fast fix lies outside the zone and nothing limits the stand):
- **in**: between two moving fixes a and b of different groups, the on fixes from a to c, the
  first one placed in a station zone, may be slow when they meet the track stop conditions: in
  sight (15 s), every usable fix on a's line within `min(20 + acc, 40)` m, the time from a to c
  plus the track stops since the last station at most 480 s, no zone touched before c, the
  same direction on both sides. From c to b every step is a train step, and rule A limits the
  stand.
- **in+end**: the same, and a leg whose last moving fix lies outside every zone is drawn out to
  the first on fix in a zone after it under the same conditions (the last arrival of a ride).
- **out**: in+end plus the mirror image for the way out, also at the start of a leg.

**What comes back** (`entry`: the H1 parts `entry` and `hold`, 600 rides, 5 tick phases).

| Rides | Model and A | in | in+end | out |
|---|---|---|---|---|
| all 600: whole / split / shortened / lost | 129 / 78 / 213 / 180 | 258 / 52 / 110 / 180 | 431 / 96 / 66 / 7 | 469 / 66 / 58 / 7 |
| all 600: published | 43 % | 56 % | 89 % | 91 % |
| station on the way, 7.5 m/s to the platform (60) | 0 whole, 44 % | 60 whole | 60 whole | 60 whole |
| the same at 5 m/s (60) | 0 whole, 43 % | 58 whole | 58 whole | 58 whole |
| the same at 3 m/s (60) | 0 whole, 41 % | 0 whole, 41 % | 56 split, 86 % | the same |
| one stretch, Atlit to Binyamina (180) | 180 lost | 180 lost | 173 whole, 7 lost | the same |
| a stop of 300 s 30 to 100 m before the zone (15) | 4 whole | 15 whole | 15 whole | 15 whole |
| slow way out, 5 and 7.5 m/s (30) | 2 whole, 28 split | the same | the same | 30 whole |
| a stop of 300 s 30 to 100 m past a zone (15) | 5 whole | 5 whole | 5 whole | 15 whole |

So the way in between two fast stretches gives back the rides through a station at 5 m/s or
more and the stop just before a zone, about a quarter of the loss. At 3 m/s the 130 s inside
the zone plus the stand pass rule A's 180 s, so the ride is split either way. The rides that are
lost whole today come back only with the end rule.

**What is newly published** (`attack`, `leave`: seconds by ground truth label, the worst of 5
phases; "today" is the model). Invariants of SPEC.md section 5, C7 included: 0 failures in all
rows.

| Trip | Today | in | in+end |
|---|---|---|---|
| a car beside the track, slower than 29 km/h from 100 m to 3 km before a zone until 100 m into it | the part after the zone | the whole trip, the slow part with it (105 to 415 s); 500 s and more is cut | the same |
| dropped by a car 300 to 600 m before the zone, a walk along the track into it, picked up by a car inside | 0 | the walk and the wait, 255 to 570 s | the same |
| the same, then a train from the platform, walking | 0 | 0 (the 300 m to the platform pass rule A) | the car ride and the walk up to the zone, 70 to 425 s |
| the same, running or cycling (3.5 and 5 m/s) | 0 | the run and the wait, 190 to 580 s | the same |
| a car stops 300 or 440 s at a home 20 m before a zone, 25 m from the track, and drives on | 0 (60 and 150 m before the zone: 300 s today, 4 and 5 of 5) | 305 and 445 s | the same |
| a car comes home 20 m before a zone and stays; one fix drifts into the zone after 60, 300 or 460 s | 0 | 0 | **60, 300 and 460 s at the home** |
| a car comes home 150 m before a zone; after 200 s a walk into the zone | 0 | 0 | 200 s at the home and the walk |
| break of journey: train to Atlit, a taxi along the track, 300 s at a place 50 to 100 m before the Binyamina zone, run or cycle in, the next train | the two train rides | **one ride with the 300 s in it** | the same |
| the same walking, 200 s | the two train rides | the same | the taxi ride with the 200 s and the walk |
| with rule A: 400 s at 15 m before the zone, a walk in, 165 s inside it, on by car | 0 (630 s today when a fast stretch lies between the two stands) | 585 s | the same |

The way out (`leave`): a train rider leaves the Binyamina zone along the track on foot or by
bike and is picked up by a car that drives on beside the track. Today the walk is never
published. Under `out` in 5 of 5 phases: 70 to 215 s of the walk outside the zone and 20 to
200 s of waiting at the pick-up place, plus the car ride from there.

**Reading.**
- For a rider who stays on the train the way in publishes nothing new, by the track stop's own
  argument: nobody leaves a train before the station.
- Between two fast stretches (`in`) the news is of the kind residual (a) already has: slow or
  standing for up to 480 s within 40 m of the track. New is that it may end at a zone. That
  takes away a protection the last 50 m before a zone have today by accident, lets a walk to
  the station after a car ride out when a car goes on from inside the zone, and adds up with a
  stand inside the zone to 585 s at one zone edge. For the app's own users the one new case is
  the break of journey by taxi with a run into the station, which needs a fast road vehicle
  beside the track and a train caught within 180 s of entering the zone.
- The end rule (`in+end`) publishes a slow tail, which SPEC.md F5 says is never published: a
  home within 40 m of the track and within GPS error of a zone edge comes out for up to 460 s
  after every drive home when one fix lands in the zone. It needs a narrower condition (more
  than one fix inside the zone, steady progress toward it) and its own grid before anyone
  adopts it.
- The way out publishes where a train rider walks after getting off. Refuse.

**Verdict: ticket, not this fix round.** Refuse the way out. The way in is sound for train
riders and worth having, but the part that is safe enough now (`in`) returns a quarter of the
loss, depends on rule A, and is a new rule of the privacy filter that would go through SPEC.md,
the model, fixtures, mutants and both ports without a plan check; the part that returns the
most (`in+end`) leaks as measured. Finding 6 is older than this round, so nothing gets worse by
waiting. The ticket should carry the two tables above and ask for: the end rule narrowed and
attacked again, GPS scatter and fix loss on the way in, junction and underground stations, and
real recordings of slow arrivals.

The whole H1 grid under in+end against the model (`grid`, 3,740 rides): 357 rides better off,
20 worse off. The 20 are rule A's `nospeed` rides, and the end rule softens them (the 10
without speed on the way in are split with 86 % published, not shortened with 44 %). Only the
parts `entry`, `hold` and `nospeed` change; routes, junctions, tunnels, GPS and changes of train
come out the same.

Not checked for H3: any station other than Binyamina and any line other than coast; poor GPS
on the way in; stations at a junction or with a carried zone; F7 together with the end rule;
how often real trains crawl into a station (no recording in the repo).
