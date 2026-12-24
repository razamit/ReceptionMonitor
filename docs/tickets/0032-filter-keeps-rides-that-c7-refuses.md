# 0032: the filter keeps a ride that the server's C7 refuses

Status: open, with the owner: the choice under "Scope to decide". Found by the third W04 review (`docs/reviews/W04-round3-mutants.md`, M1). In this
round only the wording of invariant 7 and its check changed, no behaviour.

**2026-12-24.** C7 is built on branch `w0025-server-recheck` (ticket 0025, `app.slow_stretch_s`), not merged. So the
refusal described here is real there: the other rules of the re-check let such a crawl pass, up to 600 s it is accepted,
and above that C7 alone refuses it (`tools/ingest_ref/tests/test_recheck_honest.py`, pgTAP 17). The re-check works with all five options
below: 1 to 4 change nothing on the server, 5 is a config value or a small change in one function.

## Symptom
A train crawls for more than 600 s on open track and the phone's speed field reads 8 m/s or more
while the positions advance slower than that. The filter keeps the ride whole, the upload is
refused by C7 (`c7_max_slow_stretch_s` 600), and the rider loses an honest ride.

## Evidence
The filter calls a fix slow by its speed field (F4), and its 480 s sum counts only the time
between two moving groups. C7 calls a step slow by the positions. `c7_crawl.py`, Atlit to
Binyamina, a crawl at 7.9 m/s by position:

| Speed field during the crawl | Crawl | Filter | Slow stretch as C7 measures it |
|---|---|---|---|
| 8.2 on every fix | 700 to 1,200 s | one ride, whole | 700 to 1,200 s |
| 8.2, 8.2, 8.2, 7.9 repeating | 700 to 960 s | one ride, whole | 700 to 960 s |
| 8.2, 8.2, 8.2, 7.9 repeating | 1,200 s | cut, no ride | none |
| 7.9 on every fix (a plain track stop) | 600 s and more | cut, no ride | none |

## Why it matters
- Not a leak: the server refuses the ride, so nothing more is published.
- An honest ride is lost, and the phone may count it as sent. A train held near 30 km/h over a
  works section for 10 minutes sits on this line, and the chainage of the simplified centerline
  runs a little short of the real track.
- How often it happens is not known. No generated case has shown it: before this round every
  one was checked against plain C7.

## Scope to decide
1. Leave it. The upload fails with C7 and the app says so. Needs a look at what both apps do
   with a refused ride.
2. The filter runs C7 on its own output and drops the ride before the upload. Simple; the ride is
   lost all the same, but the summary screen can say why. Changes F10, a leg outcome, fixtures
   and both ports.
3. The filter cuts the leg at such a stretch, as it does for a long track stop. Keeps the parts
   on both sides. A new privacy rule, so a plan check and a full review.
4. The filter counts a step as slow by position as well as by speed. The two agree by
   construction, but honest rides with a noisy position get cut. Needs the honest-ride grid again.
5. Raise C7's cap or let it use the uploaded speeds. Weakens the server's check: a hostile
   client can write any speed.

Real recordings should come first: how far do speed field and positions differ at 25 to 35 km/h.
