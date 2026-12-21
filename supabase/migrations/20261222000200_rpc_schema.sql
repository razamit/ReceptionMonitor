-- ReceptionMonitor W05 fix round: schema rpc, the only callable home of the server RPCs
-- (docs/reviews/W05-review.md findings 1 and 3, plan sections 2 and 5).
--
-- Decision (docs/DECISIONS.md, W05 fix round): W06's RPCs (ingest_chunk, finish_ride,
-- delete_ride, and later the purge RPC of plan section 5) live in schema rpc and
-- nowhere else.
--
--   * rpc is listed in the Data API's exposed schemas (config.jsonc api.schemas, and the
--     hosted project's "Exposed schemas" setting), so the ingest function calls
--     `supabase.schema('rpc').rpc('ingest_chunk', ...)` with the service key.
--   * USAGE on rpc goes to service_role only. anon and authenticated get nothing, so the
--     anon key cannot call an RPC even though the schema is exposed.
--   * rpc holds functions only: no table, view or sequence (the suite checks it).
--   * Every function in rpc is SECURITY DEFINER, owned by postgres, with
--     `set search_path = ''`, and is granted EXECUTE to service_role by name. It reads
--     and writes app with the owner's rights, so service_role keeps no USAGE on app and
--     no table privilege anywhere.
--   * Every function service_role may execute is on the allowlist in
--     supabase/tests/05_exposed_schemas.test.sql. A grant without an allowlist entry
--     fails the suite.
--
-- Grant pattern for W06, one block per RPC:
--
--   create function rpc.ingest_chunk(body jsonb) returns jsonb
--     language plpgsql security definer set search_path = ''
--   as $$ ... fully qualified names only (app.rides, extensions.st_...) ... $$;
--   revoke all on function rpc.ingest_chunk(jsonb) from public, anon, authenticated;
--   grant execute on function rpc.ingest_chunk(jsonb) to service_role;
--
-- and add 'rpc.ingest_chunk(jsonb)' to the allowlist in 05_exposed_schemas.test.sql.
-- New functions by postgres get no EXECUTE for PUBLIC already (global default in
-- 20261221000100_schemas_roles.sql); the revoke line keeps each block self-evident.
-- PostgREST also answers GET for STABLE and IMMUTABLE functions, so the RPCs that write
-- stay VOLATILE (the default).

create schema if not exists rpc;
comment on schema rpc is 'ReceptionMonitor server RPCs. SECURITY DEFINER functions only; EXECUTE for service_role only.';

revoke all on schema rpc from public, anon, authenticated, service_role;
grant usage on schema rpc to service_role;
