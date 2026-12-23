# 0033: a stand of two minutes at Raanana South cuts the ride

Status: open, for after v1's filter ports or with real recordings. Owner: W04 (privacy filter);
the owner decides, because it is a filter rule. Found by the third W04 review
(`docs/reviews/W04-round3-review.md`, finding 8), measured again by the geometry run
(`docs/reports/W02.md`, "Geometry 2026-12-20.3").

## Symptom
Raanana South lies in a tunnel of 1,825 m on the Sharon line. A train that stands there for 120 s
or longer comes out of the filter as a shortened ride: the part on one side of the tunnel is lost.

## Evidence
The phone has no fix between the two portals, so the step over the tunnel is one step. F5 step 3
divides its length by its whole time, the stand included, and asks for 8 m/s. With a stand of
about two minutes the step is slower than that, and it is no track stop either, since it covers
the tunnel's length.

- Tunnel part of `h1_honest_rides.py`: whole up to a stand of 90 s. From 120 s on every ride is
  shortened: 20 of 20 in the review with 45 to 49 % of the samples published (some of that is
  finding 7, the zone at Rosh HaAyin North), and 5 of 5 per stand with 52.2 % in the geometry run.
  A stand of 60 s with one more stop of 30 s in the tunnel is cut as well.
- **The underground flag is no repair.** F7 works at the outer ends of a split range, not at a cut
  in the middle, so the numbers are the same with the flag. It also publishes more of a real
  drive: in `docs/reports/W02-tests/flag_trial.py`, 64 of 160 traces of a taxi from Herzliya along
  the track that pass Raanana West without a fix then publish the taxi's real fixes, 6,592 in
  all and up to 127 in one trace. Without the flag none of the 160 publishes anything. So Raanana
  South stays without the flag; that is settled.
- Only Raanana South is concerned today. All 70 stations were checked in the extract: the others
  in a tunnel at the platform are Jerusalem Navon and Modiin Center, both at a line's end and both
  flagged. Ben Gurion Airport is flagged too.

## Why it matters
Rides are lost, nothing leaks. Every ride through Raanana South with a stand of 120 s or more loses
one side. How long trains stand there is not known: there is no recording in the repo.

## Scope to decide
- **Proposal**: in F5 step 3, a step over a tunnel that holds a station zone may subtract one
  station stop, 180 s at most (`f5_station_stop_split_s`), from its time before the 8 m/s test.
  Only when the moving fixes on both sides go the same way and no fix lies between them. What
  it adds to a ride is interpolated points in the tunnel and the real fixes on the far side.
- **What must be tried first**: a privacy grid of its own. Above all a car on road 531, which runs
  beside this line, with and without a stop of up to 180 s and longer, entering and leaving at
  both portals and at Raanana West, Hod HaSharon and Kfar Sava; a train to Raanana South and a
  car, taxi or walk on from there; and phones whose fixes are missing for longer than the tunnel.
- The subtraction makes a slower vehicle pass: the step without a fix is about 2.1 km, for which
  the 8 m/s test allows about 260 s today and would allow about 440 s, an average of 4.8 m/s. The grid has to say who else that lets in.
- Or leave it as it is, until a recording shows how long trains stand there.
- It changes SPEC.md, the model, the fixtures and both ports, so it needs a plan check and a full
  review. The values 480 s, 40 m and 180 s do not change.
