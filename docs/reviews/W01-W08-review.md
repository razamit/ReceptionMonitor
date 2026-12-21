# Review: W01 contract and W08 Worker

Standard review of `25fb9eb..406f75e` (schema, .github, README) and `406f75e..9b91895`
(worker), against plan sections 2, 7 and 10 and DECISIONS.md. Reviewer: Fable 5.2.

Checks run, on a copy in /tmp because the repo has no `node_modules`:
`schema`: `npm ci && npm test`, 124 of 124 pass. `worker`: `npm ci && npm test`, 37 of
37 pass. `npm run test:dev`, `typecheck` and the CI workflow on GitHub were not run.
The probes below were run with Ajv against the real schemas.

Counts: 1 blocker, 7 should-fix, 5 notes.

## Blocker

1. **Worker network groups do not exist in the contract.**
   `worker/src/asn-groups.ts:13-21` returns `partner`, `hot_mobile` and `xfone`.
   `schema/operators.json` has `partner_hot`, `cellcom`, `pelephone`, `jawwal`,
   `ooredoo_ps`, `other`. The file's own comment (line 5) says the names must match.
   Failure: every probe from a Partner, HOT Mobile or We4G phone records an `asn_group`
   that check C5 ("known `network_group`, operator consistent with `asn_group`", plan
   section 4) cannot match, so those rides are quarantined and never published. The
   sample schema accepts the wrong names (finding 2), so nothing fails before W06.
   W08's report lists this as open item 2; it is still open after the merge.
   Fix: map 12400, 9116 and 21450 to `partner_hot`; map 47956 to `cellcom` or drop it
   to `other` until a field ride confirms it. Add a test that reads
   `schema/operators.json` and asserts every Worker group is a key of `network_groups`.

## Should-fix

2. **`asn_group` accepts any lowercase token, including a raw ASN.**
   `schema/v1/common.schema.json:21-25`, used at `schema/v1/sample.schema.json:213`.
   Probed: `"as12400"`, `"a12400"` and `"zzz_not_a_group"` are all accepted. The plan
   says the raw ASN is never stored, and the field is public. The invalid fixture
   `asn-group-raw-asn` (`schema/scripts/make-fixtures.mjs:114`) fails only because
   `AS` is upper case, so it proves nothing.
   Fix: make `asn_group` an enum of the `operators.json` group keys, with a
   data-files test that keeps the enum and the file equal. Change the fixture to
   `as12400`.

3. **An iPhone ride can carry Android-only sample fields.**
   `schema/v1/chunk.schema.json:21-23`. Probed: chunk 0 with the iOS header and the
   full Android sample (`rsrp`, `pci`, `cell_id`) is accepted. Signal statistics are
   "Android only" (plan section 2); a forged or buggy iOS client would feed them.
   W01's report defers this to W06, but no ticket or brief records it.
   Fix: in the chunk schema, when `seq` is 0 and `ride.platform` is `ios`, forbid the
   Android-only sample fields (the list is already in `disclosure.json`, `platforms`).
   File a W06 ticket for chunks with `seq` above 0, for the 5-decimal check on
   `lat`/`lon` (12 decimals are accepted today) and add an invalid chunk fixture.

4. **Free text header fields accept anything printable.**
   `schema/v1/common.schema.json:26-31`, used by `device_maker`, `device_model`
   (`ride.schema.json:34-35`) and `operator_name` (line 40). Probed: a model string
   with a right-to-left override, a zero-width space, an email and a phone number is
   accepted. These values reach the public `field_stats` tables once a threshold is
   met, and one sender can meet a threshold with forged rides. C1 controls (U+0080 to
   U+009F) and U+2028 also pass.
   Fix: restrict to a plain set such as `^[A-Za-z0-9][A-Za-z0-9 ._,()+/-]{0,63}$`
   for maker and model. For `operator_name`, either the same set or drop the field,
   since `operator_mccmnc` already gives the brand through `operators.json`.

5. **The disclosure check does not guard closed objects.**
   `schema/scripts/check-disclosure.mjs:35-42` walks `properties`, `items`, `allOf`,
   `anyOf`, `oneOf`, `if`, `then`, `else` only. Failure: someone removes
   `additionalProperties: false` from a sent schema, or adds `patternProperties`,
   `dependentSchemas` or `unevaluatedProperties`; any field then passes validation
   with no disclosure entry and CI stays green (unless a fixture happens to cover it).
   Fix: fail when an object schema in a sent schema lacks
   `additionalProperties: false`, and when one of those keywords appears. Add a test.

6. **`disclosure.json` contradicts itself and the plan on two rows.**
   `schema/disclosure.json:100` (`ride_id`): destination `server`, defined as "never
   published", but `public` is `yes` (plan: public). Line 338 (`consent_version`):
   `server` and `no`, while the plan says aggregate tables only. W31 checks consent
   text against this file.
   Fix: `ride_id` to `public`; `consent_version` to `aggregate_only`, or record the
   deviation. Add a check that destination `server*` or `transport_only` never pairs
   with `public: yes`.

7. **The Worker has no CI job.** `.github/workflows/ci.yml` runs only `schema`.
   `check:nolog` and `typecheck` are not part of `npm test` either
   (`worker/package.json:9-12`), so a `console.log` of a request would merge unseen,
   against "No logging" in plan section 7.
   Fix: add a `worker` job: `npm ci`, `npm run check:nolog`, `npm run typecheck`,
   `npm test`.

8. **The rate limiting rule leaves the 404 path open.** `worker/README.md` step 5
   limits `/ping` and `/up` only. Every other path that is not a static file still
   runs the Worker (`worker/src/index.ts:15-16`) and counts against the 100,000 free
   requests. A scanner or a loop on `/x` stops every probe for the day, which is the
   case the plan's rule exists for.
   Fix: write the rule for the whole host except `/down-1m.bin` and `/down-4m.bin`.

## Notes

9. `X-Colo` can be `unknown` (`worker/src/ping.ts:11`), which the sample schema's
   `colo` pattern rejects. W13 and W20 must omit `colo` in that case; say so in the
   Worker README. The plan names `cf-ray`; the header is a documented deviation.

10. The ASN map holds fixed-line ASNs (1680 Netvision, 9116 Golden Lines,
    `asn-groups.ts:14,16`). If cellular binding fails and a probe leaves through
    home or station Wi-Fi on those ISPs, `asn_group` looks consistent with the
    operator and hides the failure. Confirm the mobile egress ASNs in W14 and remove
    fixed-line ones that mobile traffic does not use.

11. Loose pairs in `schema/v1/sample.schema.json:273`: `down_bytes`, `down_ms`,
    `up_bytes`, `up_ms` are accepted alone; `colo` and `asn_group` are accepted
    without `probe_ok`; `rat: NONE` with signal values is accepted (report, item 8,
    chosen on purpose). Harmless to privacy; W06 statistics must not assume the pairs.

12. `sample_count` has minimum 1 (`ride.schema.json:57`, `finish.schema.json:12`)
    while F10 keeps only rides of 60 ticks or more (`params.json:31`). Either raise
    the minimum with a params test, or leave it to the server and say so.
    `duration_s: 0` with `sample_count: 3600` is accepted; that is a W06 check.
    `started_hour` accepts `+03:00` in winter and 31 February; C2 covers it.

13. Test gaps beyond the above: no Worker test for the thrown-error path (empty 500),
    and `upload.ts:13` accepts `Content-Length` forms such as `1e3` or an empty
    string through `Number()`. Neither is reachable in a harmful way on Cloudflare.
    The fullest chunk measured here: 500 full Android samples are about 378 KB of
    JSON and 26 KB gzipped, inside the 600 KB and 100 KB caps.

## What holds

Unknown fields, `dns_ms`, null values, server-set header fields, iOS with
`sim_mccmnc`, `roaming` or `multi_sim`, the wrong attestation kind per platform, and
responses that echo a ride ID are all rejected. Fixtures match the generator. The
Worker returns no raw ASN, echoes nothing, caps uploads at 1 MiB with and without
`Content-Length`, and answers only on a custom domain once the owner adds the route.

## Re-check (fix diff `2372442^1..2372442`)

Run on an archive of 2372442 in /tmp: `schema` `npm test` 142 of 142 pass and
`check:disclosure` clean; `worker` `npm test` 42 of 42 pass, `typecheck` and
`check:nolog` clean. The GitHub workflow itself was not run.

| Finding | State |
|---|---|
| 1 Worker groups | fixed. Partner and HOT map to `partner_hot`, 47956 falls to `other`, a test reads `operators.json` |
| 2 `asn_group` | fixed. Enum tied to `operators.json` by a test; `as12400` and `hot_mobile` fixtures fail on `enum` |
| 3 iOS with Android fields | fixed for chunk 0, ban list tied to `disclosure.json` by a test. Later chunks and 5 decimals are in ticket 0001 |
| 4 Free text | fixed. Bidi, zero-width, C1, email and phone-like values are refused; Hebrew and Arabic operator names pass |
| 5 Closed objects | fixed. Open keywords and a missing `additionalProperties: false` fail, with tests |
| 6 Disclosure rows | fixed, plus a check for never-published destinations with `public: yes` |
| 7 Worker CI | fixed. Job runs `check:nolog`, `typecheck` and the tests |
| 8 Rate limit rule | fixed in the README (whole host except the two files). Still unverified on the free plan |

New blockers: none.

One follow-up, should-fix, for W09 and W18: the stricter text patterns make a
ride with an unusual name a final 422. Probed: model `AT&T Phone` and operator
name `Pelephone | Rami` are refused, as is any model in a non-Latin script. The
schema description says the apps replace other characters before sending, but
no ticket or brief carries that duty. Add it to the W09 and W18 briefs with a
shared test list, or the first such phone loses every ride.
