# 0024: the leg rule cuts honest train rides at signal stops (top priority)

Status: decision 24 (option c) is in the spec and the model (third W04 fix round, docs/reports/W04.md).
Open until the third review, the ports (W11, W19) and the server cap C7 (W06) are done.
N3 is noted in SPEC.md F5, not fixed. The geometry part of the twin id is ticket 0026.

## Symptom
After the second W04 fix round, any 5 s below 8 m/s outside a station zone cuts the
ride. Measured by the re-check (docs/reviews/W04-review.md "Re-check 2", N1):
Airport to Navon and back, and Netanya to Hadera West, give no ride after a 60 s signal
stop or 6 m/s for 300 m; Hof HaCarmel to Hadera West at 36 m/s gives none after a 20 s
stop; Hof HaCarmel to Navon (the trigger ride for this project) ends at the airport
(621 of 867 samples). The model before the round kept all of them whole.

## Also from the same re-check (smaller, concrete)
- Seed 21720000: `hamifratz-central` and `hamifratz-central-emek` are one place with two
  ids, so F6 ends the ride at the twin and publishes 7 walk samples inside the arrival
  zone. Fix: one station id in the geometry (W02) and the bundle.
- Seed 14488000: `_advance` signs a line at first use from the last piece of a step, so a
  fix snapped 301 m past the coast and karmiel junction makes a false reversal split.
- N2: a stay under 10 min inside a mid-ride station zone is published.
- N3: a no-fix stay is published as interpolated samples when the step averages 8 m/s.

## Why it matters
Without a fix, the app would silently lose most long rides, including Haifa to Jerusalem.

## Scope to decide
Options: (a) allow a slow or stopped stretch on the track when real fixes stay within
the corridor and close to the track centerline, and the ride resumes train speed on the
same line within N minutes (keeps rides, small leak risk for a walk along the track);
(b) keep the strict rule (privacy first, lose rides); (c) (a) plus a server-side check
that drops any slow stretch longer than M minutes. Recommendation: (c), then a third
review round with adversarial traces, then port to both apps and the server (W06).
