-- ReceptionMonitor W07: fix of a W06 defect found through HTTP.
--
-- app.chunk_envelope_ok returned NULL, not false, for a body without ride_id, ride_secret
-- or seq (jsonb_typeof of a missing key is NULL, and NULL AND false is false but NULL
-- AND true is NULL). `if not NULL` does not branch, so rpc.ingest_chunk went on with a
-- NULL ride ID and raised a not-null violation in reject_ride: an error in the Postgres
-- log and a 503 from the function instead of 422 schema. The body is the same; only the
-- result is forced to a boolean.

create or replace function app.chunk_envelope_ok(p_body jsonb) returns boolean
language sql immutable set search_path = ''
as $$
  select coalesce(
       jsonb_typeof(p_body) = 'object'
   and jsonb_typeof(p_body->'ride_id') = 'string'
   and (p_body->>'ride_id') ~ '^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
   and jsonb_typeof(p_body->'ride_secret') = 'string'
   and (p_body->>'ride_secret') ~ '^[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]$'
   and jsonb_typeof(p_body->'seq') = 'number'
   and (p_body->'seq')::text ~ '^[0-7]$', false)
$$;
revoke all on function app.chunk_envelope_ok(jsonb) from public, anon, authenticated, service_role, exporter;
