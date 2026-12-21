# Plan check: ReceptionMonitor v1 plan (W03)

Date: 2026-12-21. Reviewer: fresh helper (Fable 5.2, high), not the plan's author.
Read: `docs/DECISIONS.md`, the plan in full, the cited parts of the routes report. Checked
online: the Jerusalem line's tunnels and bridges (Wikipedia) and the Supabase free plan
limits (supabase.com/pricing). Road positions beside the track are from general
knowledge; confirm them on the W02 preview.

**Blocker**: the plan must change before the affected package is briefed. **Should-fix**:
change the plan, or file a ticket if the fix is large. **Note**: for the record.

Count: 6 blockers, 12 should-fix, 6 notes.

## Blockers

### 1. Blocker. The kept window ends where vehicle motion ends, not at a station
- Section: 4, F2 to F6, F8, C3, "What this means in practice".
- Failure: a run ends only on two definite "off" fixes. A rider leaves the train, then a
  car, taxi or bus drives inside the corridor at 8 m/s for 10 s. The window now runs to
  where that vehicle left the corridor, and F8 interpolates the walk and the wait as
  train positions. The published ride ends between stations, near a home, at the same km
  every day. The same happens before boarding. Roads inside 100 m are normal: the Ayalon
  and Highway 531 share the track's median, Highways 2 and 4 run beside the coast line
  south of Haifa, and station access roads follow the platforms.
- Change: add a leg rule. Split runs where the direction along the track reverses. Clip
  each leg in time to the span from leaving the first station zone it touches to entering
  the last (zone: platform plus about 300 m along the track; an underground terminus
  counts through F7). Drop legs touching fewer than two stations. Cost: a late Start or
  early Stop loses up to one stretch between stations. C3 adds "first and last sample
  inside a station zone".

### 2. Blocker. Nightly publication gives away the ride's date
- Section: 4 "Time and identity", "Deletion by ride ID"; 8 (ride page).
- Failure: a ride enters the dump on the second night after upload, and upload follows
  the ride by seconds. A diff of two daily dumps, or `Last-Modified` on the per-ride R2
  file, gives the day. With the hour and the stop pattern matched to the timetable, that
  is the exact train. The week coarsening protects nothing.
- Change: release weekly. All rides of ISO week N go out together, no earlier than the
  end of week N+1, shuffled, with every per-ride file written in the same run. The
  delete-before-publish window grows to a week.

### 3. Blocker. One commuter's rides are linkable through the public header
- Section: 2 (ride header, "Public" column), 4 "Time and identity".
- Failure: the plan says "rides cannot be linked". They can. Station pair, hour, day
  type, maker or model, OS, `operator_mccmnc`, `sim_mccmnc`, `roaming`, `app_version`,
  `budget_profile` and `asn` repeat for the same person daily and are close to unique at
  1,000 rides a month. A small virtual operator SIM or a foreign SIM is enough alone.
  Someone who knows a colleague's phone and operator can list the days that person rode.
  The device threshold counts rides, not people: one commuter with a rare phone meets it
  alone. `asn` can name an employer when a VPN is on.
- Change: per-ride public records carry only route, station pair, period, a day part in
  about four buckets, `network_group`, platform and trust. Maker, model, OS, SIM
  operator, roaming, app version and budget appear in aggregate tables only, never beside
  a ride ID. Map `asn` to an allowlist of Israeli mobile networks or "other" before
  storing. Use a month as the period for low-traffic station pairs. The phone sends OS
  major only. Replace the "cannot be linked" sentence with the remaining risk. Owner
  option (amends decision 5): a random install token, rotated monthly and kept on the
  server only, so thresholds and votes count riders.

### 4. Blocker. One day of abuse fills the free tier
- Section: 5 controls table, T3.
- Failure: 500 rides a day at 8 chunks of 200 KB is 800 MB a day against 1 GB of Storage.
  500 rides of 3,000 samples is 1.5 million `samples` rows, about 450 MB by the plan's
  own sizing, against a 500 MB database. Fake rides pass C1 to C3 because the geometry is
  public. IPv6 rotation inside one /64 defeats the per-address limit. The global cap is
  also an off switch: an attacker fills it after midnight and honest uploads get 503 all
  day.
- Change: global byte and row budgets per day, plus a circuit breaker on real database
  and Storage use (about 70 percent). Size the ride cap from observed volume (about 150 a
  day at first). Key IPv6 by /64. Count a ride at chunk 0. Delete unfinished rides after
  24 hours; the client restarts from `seq` 0. The phone keeps rides past 14 days when the
  only failures were 503 or 429.

### 5. Blocker. No reference model test for ingest and publication state logic
- Section: 5 (T8), 2 (client states, statuses), W06, W07, W24.
- Failure: section 5 has only "tests run the calls concurrently". Untested paths: chunk
  after finish, finish with missing chunks, delete during upload, re-upload of a deleted
  `ride_id`, a hard reject on chunk 5 after four stored chunks, delete between exports.
- Change: specify a model of about 100 lines (a dictionary of rides with status, chunk
  hashes, tombstones). A seeded generator makes random sequences of chunk, finish,
  delete, duplicate, conflicting content, wrong secret, bad version, over-limit and
  housekeeping calls. Responses and final table state must equal the model. Concurrent
  random interleavings must equal some serial order. Extend the model through hold,
  export and tombstone for W24, and reuse it for the client queue.

### 6. Blocker. The consent text promises more than the system does
- Section: 4 "Consent screen outline", 9.
- Failure: item 3 says the exact time never leaves the phone, yet the same section admits
  the timetable narrows it to minutes, and the server sees the upload moment. The checkbox
  says "anonymised" while RR 9 says to treat the data as personal. Item 2 omits SIM
  operator, roaming, cell identifiers, battery and screen state, OS and app version, and
  that Supabase and Cloudflare process the IP address. Missing Amendment 13 notice
  points: giving the data is voluntary, the rights to see and correct, who receives it,
  storage abroad. No age statement.
- Change: rewrite items 2 and 3 from the schema. Say "no name, account or device ID", not
  "anonymised". Add the notice points and "18 or older". Add `schema/disclosure.json`
  mapping every field to a consent line, a Play data safety type and an Apple label type;
  CI fails on an unmapped field. Lawyer check before the Play closed test: 12 outside
  testers for 14 days is real collection.

## Should-fix

### 7. Should-fix. Ground above a tunnel counts as corridor
- Section: 4 F2, F8.
- Failure: Tunnel 4 (2.9 km) and Navon station lie under streets. A fix up there is "on",
  so a bus above gives moving fixes, and F8 spreads the platform wait along the tunnel.
- Change: a usable fix projecting onto tunnel track more than about 150 m from a portal
  is "off". A train in a tunnel has no fix.

### 8. Should-fix. F7 does not fit the real Jerusalem approach
- Section: 4 F7.
- Failure: after Tunnel 3 (11.6 km) come Bridge 9 (255 m), Tunnel 3a (850 m), Bridge 10
  (975 m) and Tunnel 4 (2.9 km). At 160 km/h the bridges pass in 6 s and 22 s, often with
  no fix. The track from the window edge to the terminus is then not all tunnel, F7 does
  not apply, and the last 16.6 km of every Jerusalem ride is dropped: the owner's own
  test case. When F7 applies, extrapolation at cruise speed ends while the train brakes.
- Change: F7 applies when the remaining track is at most 20 km and at least 85 percent
  tunnel. Derive the time cap from distance plus a braking allowance. List underground
  stations by hand in `lines.yaml`.

### 9. Should-fix. Run and progress rules are underspecified
- Section: 4 F3 to F8, C4.
- Failure: Haifa to Jerusalem crosses several infrastructure lines, and a km difference
  on one line breaks at each change. A transfer wait over 20 minutes quarantines the ride
  under C4. Two train runs in one recording have no defined output. "Consecutive" is
  undefined across ticks without a fix. iOS gives unknown speed as -1. Mock fixes pass.
- Change: the spec sums advance across lines, splits legs at a long dwell, gives each leg
  its own `ride_id` and secret, defines "consecutive" over fixes with a maximum gap, and
  treats missing speed as not moving and a mock fix as no fix.

### 10. Should-fix. The filter's reference test is a good base, not yet sufficient
- Section: 4 "Tests the reviewer will ask for".
- Changes:
  - The per-platform "brute force port inside the test code" comes from the filter's
    author and shares its errors. CI should generate the nightly 10,000 cases with the
    Python model; the platforms only compare.
  - Excluding points within 0.5 m of a threshold leaves boundaries untested. Add exact
    hand-written cases on a synthetic straight track for every threshold in F1 to F10.
    The generator keeps a margin on all of them, not only distance.
  - The spec fixes the distance formula and uses the phone bundle as the one geometry. A
    simple flat projection is off by several percent across Israel. A separate test
    compares the formula with pyproj.
  - The generator asserts coverage: each rule F1 to F11 hit on both outcomes by at least
    10 traces.
  - Cases to generate: Start and Stop in mid-ride; car or bus before and after the train
    inside the corridor at 0 to 100 m; return trip; transfers with and without leaving
    the corridor; a route over several lines; two lines closer than 15 m; fixes above a
    tunnel; underground terminus with and without a bridge fix; 1, 2 and 3 outliers in a
    row with good stated accuracy; stale, duplicate and out-of-order fixes; tick gaps;
    missing speed; no fix at all; a crawl into a station; 3,600 ticks.
  - Add a non-interference property: replacing everything outside the kept legs with
    other non-train movement leaves the upload byte-identical, header included.

### 11. Should-fix. "Rides that fit no station pattern" is not a defined check
- Section: 4 (practice list, C1 to C5).
- Failure: a car on the Ayalon for 5 km passes F5, F10 and C4. Car signal is stronger
  than inside a carriage, so such rides lift results.
- Change: the phone sends two ride-level scalars, the median and 90th percentile sideways
  distance of "on" fixes. Add C6: stops lie in station zones and pass times fit a
  scheduled train. Failing rides stay out of statistics.

### 12. Should-fix. Operator results can be poisoned before attestation ships
- Section: 5 T1, T2, attestation, W28.
- Failure: at about 33 honest rides a day, one address allowed 30 sets any segment's
  median. The site ranks named companies under the controller's name. T2 is wrong:
  `track_km` maps back to coordinates through the public geometry, so dump rides replay
  under another operator label.
- Change: public operator comparisons use `trust = 2` rides from launch; W28 moves before
  W29's release. The attestation token signs the ride content hash. Unattested limit:
  about 6 rides per address a day. Correct T2.

### 13. Should-fix. Logs and timestamps contradict "date only" and "never logged"
- Section: 4 "Time and identity", 5 T10.
- Failure: an RPC that raises on reject writes its message to the Postgres log. The
  per-ride Storage archive has `created_at` to the microsecond beside the ride ID. Gateway
  logs keep address and time for 1 day (Free). The address header may be
  client-controlled (not verified).
- Change: RPCs return status codes and put no values in messages; a test greps both logs
  after rejected fixtures. A batch job writes archives under random keys. W07 S1 proves a
  client `X-Forwarded-For` cannot change the limiter key. Daily HMAC keys are deleted
  after 48 hours.

### 14. Should-fix. Direct RPC access and the invocation quota
- Section: 2 (RLS paragraph), 5, T9.
- Failure: Postgres grants EXECUTE on new functions to PUBLIC. If `app` is ever exposed
  in the Data API, the anon key calls `ingest_chunk` with no limits. Two addresses at 400
  requests an hour use up the free 500,000 invocations in a month.
- Change: revoke EXECUTE from PUBLIC; pgTAP proves anon and authenticated read, write and
  execute nothing. About 60 requests an hour per address (a ride needs 9).

### 15. Should-fix. Deletion does not reach files, and IDs can be reused
- Section: 4 "Deletion by ride ID", 5 T7.
- Failure: `delete_ride` is SQL and cannot remove the Storage archive or the R2 ride
  file, which stays public and cached until the next export. A deleted `ride_id` can be
  registered again with a new secret.
- Change: the function writes the tombstone, deletes both files and purges the cache;
  housekeeping retries leftovers. Tombstoned IDs are refused forever. Public tombstones
  list published rides only. A tombstone also points at the ride in old copies: owner
  decision.

### 16. Should-fix. Raw ticks and secrets leave the phone through backups
- Section: 2 "Raw unfiltered ticks stay on the phone", W09, W18.
- Failure: Android Auto Backup and iCloud backup copy app files by default, raw GPS from
  the front door included.
- Change: exclude the ride store and queue from backup and device transfer. State "no
  third-party SDKs".

### 17. Should-fix. No way to pull a bad filter version
- Section: 5 "Versions", W24.
- Failure: a filter bug found after release has already published rides.
- Change: public views require `filter_version` in an allowlist, so one config change
  removes a version from the next export.

### 18. Should-fix. The six deviations
- Upload after the ride: sound. It does not hide the receive time (13).
- Snapped points, no public coordinates: sound for licensing; no privacy gain.
- 100 m buffer: sound, but not the control that matters (1, 7).
- Trim to first and last moving fix: not sufficient (1).
- Static files on R2: sound. Needs a custom domain and cache purge (15).
- DNS and M-Lab out: sound.

## Notes

19. Section 5: 5 hours at 5 s is 3,600 ticks, above the 3,000 sample cap.
20. Section 3: without `READ_PHONE_STATE` a dual SIM phone can attribute the cell to the
    wrong SIM. Send a `multi_sim` flag.
21. Section 2: `started_hour` should use Israel time, not the phone's zone. iOS needs a
    clock that keeps running in sleep.
22. Section 7: a curl loop burns the Worker's 100,000 free requests and stops all probes
    for the day. Add a rate rule or the 5 USD plan.
23. Section 1: GitHub disables scheduled workflows after 60 days without repo activity.
    Alert on a missed export.
24. C5: MCC 425 also covers the Palestinian operators. The deletion form must not use
    Netlify Forms. "Under 5 rides" is a quality threshold, not a privacy control.
