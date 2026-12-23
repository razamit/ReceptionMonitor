# 0030: what is left of the W24 review notes

Status: open. Filed in the W24 fix round (docs/reports/W24.md). None of it blocks the merge.
Items 1 to 4 belong before `EXPORT_ENABLED`; numbers in brackets are the notes of
docs/reviews/W24-review.md.

## Before EXPORT_ENABLED

1. **Withdrawing every filter version stops the release.** With `publish_filter_versions =
   []`, `app.weekly_release` raises "publication config missing", the weekly run fails, and
   the public files stay up. That is the opposite of what an owner who withdraws
   everything wants. Decide: treat an empty list as "nothing is allowed" (release nothing,
   take the ride files down) and keep the error for a missing key only.
2. **Purge without a second try.** Once R2 exists, the nightly job deletes a file and then
   purges the cache. When the purge fails, the next run finds no file and does not purge
   again, so the cache can serve a deleted ride. Keep the purge as an open task in the
   database, or purge the IDs of recent tombstones every night.
3. **GitHub switches scheduled workflows off** after 60 days without activity in a public
   repository (9). Then deleted rides stay public and nobody is told. It is one more
   reason for the missed run alert of plan section 12, which is not built. The alert must
   not run on the same scheduler.
4. **Row values in the database log** (12). A constraint error inside `stage_ride` or
   `weekly_release` makes Postgres log the failing row: ride ID, start of the secret hash,
   receive date, device. The plan allows no ride ID in logs. Check the log settings of the
   hosted project, or catch the error in the function and raise one without the row.

## Smaller

5. **Actions by tag in the other workflows.** `ci.yml` and `privacy-nightly.yml` still use
   `actions/checkout@v4` and similar. They hold no secret, so this is hygiene. `nightly.yml`
   and `release.yml` are pinned; nothing proposes updates for the pins yet (Dependabot
   can). `supabase/setup-cli@v1` is a branch, not a tag, so it moves with every push
   there: pin that one first.
6. **A tombstone without a file** (8). A ride deleted after a weekly run died, before that
   run wrote its file, is named in `tombstones.json` though it was never public. A random
   ID, so harmless; the public description says "released rides only".
7. **The time of the nightly job follows the number of rides** staged that night (10). The
   log prints no count, but the public step time gives a rough one.
8. **Three columns of `app.deletions` are never updated** (11): `archive_removed`,
   `staged_removed` and `public_file_removed` are set once by `delete_ride`. The jobs look
   at the stores instead. Update them in the jobs, or drop them.
9. **Signal has two definitions** (17). `segment_stats` takes the median of `rsrp`, and only
   without one the median of `nr_ss_rsrp`. `route_stats` takes the median of the first of
   the two that a sample has. They differ on rides that mix LTE and standalone 5G.
