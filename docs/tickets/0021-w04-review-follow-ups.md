# 0021: W04 review follow-ups (privacy spec, model, fixtures)

Status: open. Leftovers of docs/reviews/W04-review.md after the fix round on branch
fix-w04-privacy (blocker 1, should-fix 2, 4, 5 and 7 are fixed there; see
docs/reports/W04.md, "Fix round").

## Items

1. Should-fix 3, rest (owner or plan call). F4 still counts a missing speed as "not
   moving" (plan F1). Measured on an Airport to Navon ride at 44 m/s, 20 seeds each:
   rides found with 40, 60, 80 and 90 percent of fixes without speed: 20, 18, 3 and 0
   of 20 (report, "Missing speeds"). Add "share of usable fixes without speed" to W23
   and to plan section 12, show it on the summary screen, and if it passes about 10
   percent on a real iPhone, derive the F4 speed from the P change between on fixes at
   most 15 s apart (new filter version; F7 already does this for its tail check).
2. Should-fix 6: the coverage count hides rules with almost no traces. Assert at least
   10 traces per tag, not per rule: today F3 no path, F5 stop split, `no_peak`,
   `too_long` and F7 fit are thin. F3 no path needs a synthetic bundle with an
   unconnected line; `too_long` needs recordings past 3,600 ticks of one leg.
3. Should-fix 8: `pytest` checks 20 of the 300 generated fixtures; mutants that only the
   full `make_fixtures --check` catches pass it. The CI job (plan W04 S3, not built)
   must run `--check`, and NI-4 should join `gen/platform_cases.py` so the platforms
   test it too (it moves tick indices, so the platform harness needs a rule for it).
4. Done in the second fix round (SPEC F5 step 3; it was the re-check's blocker R1). New, found in this round (plan section 4 class, not a blocker): a leg holds its slow
   tail. A rider who gets off at station X and walks on inside the corridor, or walks
   with no usable fix, to the zone of the next station Y within 20 minutes (Tel Aviv
   HaShalom to HaHagana is about a 17 minute walk between zones) is published from X to
   Y, the walk snapped to the track. No home is exposed (F6 still cuts at a station),
   but the stretch is a walk, not a train. Proposed rule: end a leg at its last moving
   fix and start it at its first (F6 then needs the station zone reached by a moving
   fix; the train is still at 8 m/s about 64 m before it stops). Measure the ride loss
   on the generator before choosing.
5. Note 9 items kept for later: two off-track outliers in a row, or a 15 s tick gap at
   a zone edge, lose one stretch (between the airport and Navon the whole ride);
   Paatei Modiin to Modiin Center (4.8 km) is always `too_short`; the generator's noise
   is 3 to 12 m sigma (plan: 5 to 30), the road beside the track comes only before the
   train, the bus above a tunnel only after it.
6. The F2 change (a far fix above a tunnel is off) assumes phones do not dead-reckon far
   off the track inside tunnels with a stated accuracy of 50 m or better. Two such fixes
   in a row end the run, and F7 then sees a short stretch. Check on the first Jerusalem
   rides (W14, W23): fixes inside Tunnel 3 and their accuracy.
   Since the second fix round a single usable fix inside a tunnel (any F2 class) also
   ends the F7 stretch, so even one dead-reckoned fix within 100 m of the line can cost
   the airport to Navon end of a Jerusalem ride.
7. Second fix round, data loss to check on real rides: a train that crawls into a
   station below 8 m/s, or stops at a signal outside a station, is cut there (11 of the
   34 generated cases that changed were crawls). If real rides lose much, consider a
   signal stop rule (slow fixes outside every zone, both neighbouring moving fixes
   outside every zone, within a few hundred metres) as a new filter version.
8. Second fix round, S2 grid (`gen/edge_grid_more.py`, grid `navon`): the train stretch
   rule makes item 1 worse. A stretch ends at its last moving fix, and fixes without
   speed break F4 groups, so on an iPhone the train fixes after the last group (between
   the Jerusalem tunnels) no longer reach F7. Airport to Navon, 20 seeds, two endings
   each: with 20 percent of fixes without speed 36 of 40 rides are kept (before the
   round 40), with 40 percent 10 of 40 (before 40). The derived F4 speed of item 1
   would fix both; it is a new filter version, so it is the conductor's choice. No
   privacy effect: nothing more is published.
9. Second fix round, S2 grid (`walk_on`): a bike at 8 or 9.5 m/s along the track from
   Kiryat Haim on past Kiryat Motzkin's zone is a train for F4 and F5, so the ride ends
   at Kiryat Motzkin with 5 samples of the bike between the two zones, on the track.
   Plan section 4 class (a vehicle at train speed beside the track); no place off the
   track is shown. Below 8 m/s (1.4 to 7.9 m/s, 336 traces) the ride ends at Kiryat
   Haim with no bike sample.
