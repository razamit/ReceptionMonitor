# W05 review: database, roles, RLS

Reviewer: Fable 5.2, high effort, full review. Scope:
`git diff dc68c78^1 dc68c78 -- supabase`, plan sections 2, 4, 5, `docs/reports/W05.md`.
Read only. Local stack, Postgres 17.12, suite 90 of 90 before and after.

Verdict: `app` and `api` are closed today; no role reached a private value in any
attack below. One blocker: the lockdown and its suite stop at `app` and `api`, and
the one schema the Data API exposes (`public`) still hands new objects to anon.

## Findings

1. **Blocker. The exposed schema `public` is outside the lockdown and the suite.**
   `supabase/migrations/20261221000100_schemas_roles.sql:26-31`,
   `supabase/tests/01_lockdown_catalog.test.sql` (every check filters on `app`, `api`).
   Supabase's default privileges for role postgres in `public` grant everything to
   anon, authenticated and service_role (`pg_default_acl`: `anon=arwdDxtm`, `anon=X`).
   Failure case, run on the stack: postgres creates `public.w05_leak` (a view of
   `app.samples`) and a SECURITY DEFINER `public.w05_rides()`, with no grant
   statement. The anon key then read `lat`, `lon`, `cell_id` and a `secret_hash` over
   `/rest/v1`, and the suite still passed 90 of 90 (M07, M08). A new schema with a
   definer function granted to anon also passed (M19). W06 is on this path:
   service_role has no USAGE on `app`, so its RPCs need a callable home, and in
   `public` anon gets EXECUTE by default and could call `ingest_chunk` past the
   function's limits. Fix: in a migration, `alter default privileges for role postgres
   in schema public revoke all on tables, functions, sequences from anon,
   authenticated, service_role`; in the suite, scan every schema not owned by
   Supabase: no postgres-owned relation or function is usable by anon or
   authenticated, `public` holds nothing of ours, and every function service_role may
   execute is on a named allowlist.

2. **Should-fix. The public-column test is a name denylist.**
   `supabase/tests/03_exporter_and_public_views.test.sql:10-19`. M06 replaced
   `api.routes_public` with one more column, `extra`, holding ride IDs, lat, lon and
   cell IDs. The suite passed, and exporter output is what gets published. Fix before
   W24: pin the exact column list of every `api` view, and check through `pg_depend`
   that no `api` view depends on a server-only column (`samples.lat`, `lon`,
   `cell_id`, `ride_segments.cell_ids`, `ride_events.from_value`, `to_value`,
   `rides.secret_hash` and the rest) or on a control table.

3. **Should-fix. W06 cannot follow its brief without breaking test 01 #1.**
   `01_lockdown_catalog.test.sql:15-18, 123-129`. EXECUTE on an `app` function is
   useless without USAGE on `app` (M18). Decide now: a third schema (such as `rpc`)
   with only the three RPCs, SECURITY DEFINER, `search_path = ''`, EXECUTE for
   service_role only, covered by the suite of finding 1.

4. **Should-fix. A finished ride keeps its attestation token.**
   `20261221000400_ride_tables.sql:69, 77`. A `published` ride accepted an 8,000
   character token. A Play Integrity verdict carries the request time, so an exact
   time stays beside the ride ID for good, against T10. Fix:
   `check (status = 'open' or attestation_token is null)`.

5. **Should-fix. Exact upload time beside a ride ID for 24 hours.**
   `ride_tables.sql:33, 197` (`open_until`, `ride_stubs.expires_at`, microsecond
   precision). Plan T10 keeps the receive date only. Fix: store the expiry rounded up
   to the hour, with a check like the one on `started_hour`.

6. **Should-fix. The suite does not run in CI and only passes on an empty database.**
   `.github/workflows/ci.yml` has no Supabase job. `02_outsider_access.test.sql:10-18,
   141` inserts a fixed ride ID and asserts one ride: with one ride in the table the
   file ran 0 of 30. `01:145` fails once the owner enables exporter login (M15). So
   the planned run on the hosted project works only before the first ride. Fix: a CI
   job, a random fixture ID with relative counts, a local-only login check.

7. **Should-fix. Smaller suite gaps, each a mutation that passed.**
   `01:64, 97, 112`: MAINTAIN (new in Postgres 17) is missing from the privilege
   lists (M03). `01:149-154`: membership in exporter is not checked (M04).
   `01:176-180`: any pinned `search_path` passes, also `public, pg_temp` (M12);
   require `''`. Nothing checks that `supabase_realtime` holds no `app` table (M14)
   or tests `field_stats.ride_count % 5` (M17).

8. **Should-fix. Plan rules the schema does not hold.**
   `ride_tables.sql:100-101`: lat `32.794123456789` was stored; the plan says 5
   decimals. Add `check (lat = round(lat::numeric, 5))`, same for lon.
   `20261221000500_stats_and_control_tables.sql:31`: `field_stats` took a model with
   5 rides; the floor is 20. `ride_tables.sql:186-187`: `from_value` took 100,000
   characters. A tombstoned ID and a live ride can coexist; W06 must refuse it.

9. **Note. Filtered views need `security_barrier` (ticket for W24).** exporter can
   create `pg_temp` functions. On a test view with `where line_id <> 'a1'`, a cheap
   function in the WHERE clause received the hidden row; with `security_barrier` it
   did not. Matters for quarantined rides and values under a threshold.

10. **Note. `schemas_roles.sql:27-31` do nothing.** Per-schema default privileges can
    only add; `pg_default_acl` has no `app` row. Line 26 covers only what postgres
    creates.

11. **Note. Extra tables.** `geom_versions`, `station_lines`, `junctions`,
    `network_groups` and `ride_stubs` are justified (foreign keys, C3, C4, section 5).
    `underground_reach` serves F7, a phone rule; no server check reads it, but it is
    harmless public geometry. `limiter_keys` puts the HMAC key beside
    `rate_limits.key_hash`: whoever reads both, or a dump, recovers the IPv4
    addresses by trying all of them. Prefer the function environment (W07).

12. **Note. The local stack is open to the network.** `POST /pg/query` on port 54321
    answered as postgres with no key at all, and ports 54321 to 54323 listen on
    0.0.0.0. That is the CLI's behaviour, not W05's. Never load real rides locally.

13. **Note. Metadata.** Every SQL role sees row counts of `app` tables in `pg_class`
    and `pg_stat_all_tables`. `pg_stats` showed nothing, also after a mistaken SELECT
    grant. service_role can read `vault.secrets`, so the limiter key must not go there.

Not checked: the hosted project (exposed schemas, pg_graphql, the `/pg` route,
backups), since none exists yet.

## Fault injection

Fixture: one ride, 200 samples, a limiter key, a rate row, a stub, a tombstone. psql
with SET ROLE; REST with the anon key, a signed `authenticated` token, the service key.

| # | Attempt | anon | authenticated | service_role | exporter |
|---|---|---|---|---|---|
| A1-A3 | select samples, rides, limiter_keys, rate_limits, ride_stubs, deletions | denied | denied | denied | denied |
| A4 | select `api.lines_public` | denied | denied | denied | 16 rows |
| A5 | `pg_stats`, `pg_statistic` for `app` | 0 rows, denied | same | same | same |
| A6 | COPY samples and rides out | denied | denied | denied | denied |
| A7 | call `app.import_geometry` | denied | denied | denied | denied |
| A8 | update config, insert key, delete tombstones, truncate samples | denied | denied | denied | denied |
| A9, A18 | membership or SET ROLE to a stronger role | none | none | none | none |
| A10 | create view, table or definer function over `app` | denied | denied | denied | denied |
| A12, A13 | LOCK, VACUUM, EXPLAIN, foreign key probe | denied | denied | denied | denied |
| A14 | `pg_read_file`, other sessions' queries | denied, 0 | same | same | same |
| A16 | `pg_temp.st_asgeojson` and `search_path` to hijack a view | denied | denied | denied | view unchanged |
| L1 | after a mistaken USAGE on `app` | table denied | table denied | table denied | table denied |
| L2 | plus a mistaken SELECT on samples | 0 rows | 0 rows | 200 rows (BYPASSRLS) | 0 rows |
| R1-R7 | REST: public, `Accept-Profile` app and api, rpc, qualified name, insert, delete | 404 or 406 | 404 or 406 | 404 or 406 | |
| R8, R9 | OpenAPI root, GraphQL | no paths, not enabled | same | same | |
| R12, R13 | token with role exporter or postgres | 403 or 406 | | | |
| R10 | `/pg/query` (local pg-meta) | rows, see finding 12 | rows | rows | |

Mutations, suite run after each, all reverted, then `supabase db reset`:

| Mutation | Suite |
|---|---|
| M01 USAGE on app and SELECT on samples to anon | caught: 01 #1, #8, #9; 02 #4, #22 |
| M02 RLS off on limiter_keys | caught: 01 #5 |
| M03 MAINTAIN on rides to anon | **missed** |
| M04 exporter granted to authenticator | **missed** |
| M05 pg_read_all_data to anon | caught: 12 tests |
| M06 api view with aliased lat, lon, cell_id | **missed** |
| M07 view of samples in public | **missed**, anon read it over REST |
| M08 definer function in public | **missed**, anon read secret hashes over REST |
| M09 default SELECT on new app tables to anon | caught: 02 #30 |
| M10 default EXECUTE to PUBLIC | caught: 02 #29 |
| M11 policy `using (true)` on samples | caught: 01 #6; 02 #28 |
| M12 definer function, `search_path = public, pg_temp` | **missed** |
| M13 REFERENCES on rides to authenticated | caught: 01 #8, #9 |
| M14 samples added to `supabase_realtime` | **missed** |
| M15 exporter LOGIN | caught: 01 #19 |
| M16 materialized view in api | caught: 01 #15; 03 #2 |
| M17 drop the count check on field_stats | **missed** |
| M18 USAGE on app and EXECUTE to service_role | caught: 01 #1, #16; 02 #13 |
| M19 new schema, definer dump granted to anon | **missed** |
| M20 drop the lat bound | caught: 04 #23 |

11 caught, 9 missed.

## Re-check

Fix diff only: `git diff 90b10b4^1 90b10b4 -- supabase .github docs/DECISIONS.md`
(decision 22). Run on the local stack, started with the CI job's command; suite
131 of 131 before and after, stack stopped.

| Finding | State | Evidence |
|---|---|---|
| 1 blocker, `public` outside the lockdown | fixed | A view and a definer function made in `public` with no grant: the anon key got 401 `permission denied` on both. M07, M08, M19 now fail the suite (05 #1, #3, #4, #9, #11) |
| 2 name denylist | fixed | M06 fails 03 #3, #4, #6. A helper view in `app` between the api view and `samples` fails 03 #6. One gap left, below |
| 3 home for W06's RPCs | fixed | Schema `rpc`, decision 22. A probe RPC over REST: anon 401, authenticated 403, service key 200 running as postgres; a table through profile `rpc` 404, profile `app` 406. A SECURITY INVOKER function in `rpc` fails 05 #11, #14; USAGE on `rpc` for anon fails 05 #8 |
| 4 attestation token | fixed | `rides_attestation_token_open_only`; the right old check (`rides_check1`) was dropped. Removing the new one fails 04 #29 |
| 5 exact upload time | fixed | `open_until` and `expires_at` on the hour; removing the stub check fails 04 #32 to #34 |
| 6 CI and empty database | fixed, CI run not seen | The job exists; its start command works here and leaves no `/pg` route (500 with no key). Fixture IDs are random and counts relative. The run on GitHub itself was not observed |
| 7 smaller suite gaps | fixed | M03, M04, M12, M14, M17 all fail the suite now |
| 8 plan rules in the schema | fixed | 5 decimals, value length, the 20 ride floor. The tombstone rule went to ticket 0016 for W06, as proposed |

All 9 mutations missed in the first round are caught. 8 new mutations against the
fix: 7 caught, 1 missed.

New blocker from the fix: none. The `rpc` pattern held under every attack tried.

One new should-fix, for ticket 0015 (W24), not a blocker today:

14. **Whole-row references pass the lineage check.**
    `supabase/tests/03_exporter_and_public_views.test.sql` (the `view_reads` view).
    `pg_depend` records a whole-row reference as the table only, with no column.
    Mutation N01 replaced `counts` in `api.geom_versions_public` with `to_jsonb(g)`,
    same name and type: the view then published `params` and `file_sha256` and the
    suite passed. Harmless on geometry. Once W24 puts `app.rides` or `app.samples` on
    the allowed-tables list, the same edit would publish `secret_hash`, `lat` and
    `lon`. Fix in W24: seed sentinel values (a unique lat, cell ID, secret hash) and
    assert that no `api` view's full row text contains them, and refuse a view whose
    definition has a whole-row reference to an `app` table.
