-- ReceptionMonitor W06: the ingest RPCs ingest_chunk, finish_ride and delete_ride
-- (plan section 5 "Ride states on the server", tools/ingest_ref/ingest_ref/server.py,
-- decision 22 for the grant pattern).
--
-- Every RPC answers {"http": code, "body": {...}} with a body of
-- schema/v1/response.schema.json. A key "files" tells the ingest function which Storage
-- objects to write or remove (SQL cannot reach Storage): {"write": ["archive"]} after a
-- first successful finish, {"remove": ["archive", "staged"]} after a delete. Bodies and
-- raised messages never hold a payload value or the ride ID.
--
-- Concurrency (threat T8): every call on a ride first takes a transaction advisory lock
-- on its ride_id, also when no row exists yet, so chunk 0, finish and delete of one ride
-- run one at a time and a tombstone check cannot race a new chunk 0 (ticket 0016).

create function app.ride_lock(p_ride_id text) returns void
language sql set search_path = ''
as $$ select pg_catalog.pg_advisory_xact_lock(6061, pg_catalog.hashtext(p_ride_id)) $$;

-- Envelope of a chunk: ride_id, ride_secret and seq readable. Otherwise 422 schema and
-- nothing changes (no stub: the ride ID cannot be trusted).
create function app.chunk_envelope_ok(p_body jsonb) returns boolean
language sql immutable set search_path = ''
as $$
  select jsonb_typeof(p_body) = 'object'
     and jsonb_typeof(p_body->'ride_id') = 'string'
     and (p_body->>'ride_id') ~ '^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
     and jsonb_typeof(p_body->'ride_secret') = 'string'
     and (p_body->>'ride_secret') ~ '^[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]$'
     and jsonb_typeof(p_body->'seq') = 'number'
     and (p_body->'seq')::text ~ '^[0-7]$'
$$;

-- 426 when a header version field has the right type but is not accepted (decision 5).
create function app.version_refused(p_header jsonb) returns boolean
language sql stable set search_path = ''
as $$
  select jsonb_typeof(p_header) = 'object' and (
    (jsonb_typeof(p_header->'schema_version') = 'number' and (p_header->'schema_version')::text ~ '^-?[0-9]+$'
       and not (select c.value @> (p_header->'schema_version') from app.config c where c.key = 'accepted_schema_versions'))
    or (jsonb_typeof(p_header->'filter_version') = 'number' and (p_header->'filter_version')::text ~ '^-?[0-9]+$'
       and not (select c.value @> (p_header->'filter_version') from app.config c where c.key = 'accepted_filter_versions'))
    or (jsonb_typeof(p_header->'geom_version') = 'string'
       and not (select c.value @> jsonb_build_array(p_header->'geom_version') from app.config c where c.key = 'accepted_geom_versions')))
$$;

-- A hard check failed: the ride goes with its chunks and rows, a stub keeps the ride ID
-- and the check for rejected_stub_hours, and the rejected counter rises.
create function app.reject_ride(p_ride_id uuid, p_check text, p_class text, p_now bigint) returns jsonb
language plpgsql set search_path = ''
as $$
declare
  hours int := (select (c.value->>'rejected_stub_hours')::int from app.config c where c.key = 'housekeeping');
begin
  delete from app.rides r where r.ride_id = p_ride_id;
  insert into app.ride_stubs (ride_id, kind, check_name, expires_at)
  values (p_ride_id, 'rejected', p_check, pg_catalog.to_timestamp(app.ceil_hour(p_now + hours * 3600)));
  perform app.add_counter(p_now, 'rejected', p_class);
  return app.resp('invalid', jsonb_build_object('check', p_check));
end;
$$;

-- The stored header of a ride, with the fields the chunk checks read.
create function app.stored_header(p_ride_id uuid) returns jsonb
language sql stable set search_path = ''
as $$
  select jsonb_build_object('platform', r.platform, 'sample_count', r.sample_count,
                            'duration_s', r.duration_s, 'geom_version', r.geom_version)
  from app.rides r where r.ride_id = p_ride_id
$$;

-- Open a ride from its chunk 0 header.
create function app.open_ride(p_ride_id uuid, p_secret text, p_header jsonb, p_trust smallint,
  p_now bigint) returns void
language plpgsql set search_path = ''
as $$
declare
  hours int := (select (c.value->>'open_ride_hours')::int from app.config c where c.key = 'housekeeping');
  r app.rides;
begin
  r := jsonb_populate_record(null::app.rides, p_header - 'attestation' - 'started_hour');
  r.ride_id := p_ride_id;
  r.secret_hash := pg_catalog.sha256(convert_to(p_secret, 'UTF8'));
  r.status := 'open';
  r.trust := p_trust;
  r.open_until := pg_catalog.to_timestamp(app.ceil_hour(p_now + hours * 3600));
  r.received_date := app.israel_date(p_now);
  r.started_hour := pg_catalog.to_timestamp(app.parse_started_hour(p_header->>'started_hour'));
  r.attestation_kind := p_header->'attestation'->>'kind';
  r.attestation_token := p_header->'attestation'->>'token';
  r.network_group := coalesce((select o.network_group from app.operators o
                               where o.mccmnc = p_header->>'operator_mccmnc'), 'other');
  r.publish_batch := null; r.content_hash := null; r.staged_on := null; r.published_on := null;
  r.chunk_count := null; r.line_ids := null; r.from_station := null; r.to_station := null;
  r.finish_answer := null; r.quarantine_reasons := null; r.period := null; r.period_rule := null;
  insert into app.rides select r.*;
end;
$$;

-- Store one chunk: its hash and its samples.
create function app.store_chunk(p_ride_id uuid, p_body jsonb) returns void
language sql set search_path = ''
as $$
  insert into app.ride_chunks (ride_id, seq, sha256, sample_count)
  values (p_ride_id, (p_body->>'seq')::smallint, app.chunk_hash(p_body),
          jsonb_array_length(p_body->'samples'));
  insert into app.samples
  select (jsonb_populate_record(null::app.samples,
            e.v - 'lat' - 'lon' || jsonb_build_object(
              'ride_id', p_ride_id, 'seq', (p_body->>'seq')::int, 'pos', e.o - 1,
              'lat', round((e.v->>'lat')::numeric, 5), 'lon', round((e.v->>'lon')::numeric, 5),
              'idx', null, 'line_id', null, 'track_km', null, 'segment_id', null))).*
  from jsonb_array_elements(p_body->'samples') with ordinality e(v, o)
$$;

create function rpc.ingest_chunk(body jsonb, p_addr_key bytea, p_attested boolean, p_gzip_bytes integer)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  now_e bigint;
  rid uuid;
  v_seq int;
  ride app.rides;
  stored_hash bytea;
  header jsonb;
  stored int;
  cls text;
  chk text;
  refused jsonb;
  gz bigint := greatest(coalesce(p_gzip_bytes, 0), 0);
begin
  if not app.chunk_envelope_ok(body) then
    return app.resp('invalid', '{"check": "schema"}');
  end if;
  if p_addr_key is null or octet_length(p_addr_key) <> 32 then
    raise exception 'ingest_chunk: p_addr_key must be 32 bytes';
  end if;
  rid := (body->>'ride_id')::uuid;
  v_seq := (body->>'seq')::int;
  perform app.ride_lock(rid::text);
  now_e := app.clock_now();

  if exists (select 1 from app.deletions d where d.ride_id = rid) then
    return app.resp('gone');
  end if;
  select s.check_name into chk from app.ride_stubs s where s.ride_id = rid;
  if found then
    return app.resp('invalid', jsonb_build_object('check', chk));
  end if;

  select * into ride from app.rides r where r.ride_id = rid for update;
  if found then
    if not app.secret_matches(ride.secret_hash, body->>'ride_secret') then
      return app.resp('wrong_secret');
    end if;
    select c.sha256 into stored_hash from app.ride_chunks c where c.ride_id = rid and c.seq = v_seq;
    if found then
      if stored_hash = app.chunk_hash(body) then
        return app.resp('duplicate');
      end if;
      return app.resp('conflict', jsonb_build_object('conflict',
        case when ride.status <> 'open' then 'ride_finished' else 'seq_content' end));
    end if;
    if ride.status <> 'open' then
      return app.resp('conflict', '{"conflict": "ride_finished"}');
    end if;
    header := app.stored_header(rid);
    select coalesce(sum(c.sample_count), 0) into stored from app.ride_chunks c where c.ride_id = rid;
    cls := case when ride.trust = 2 then 'attested' else 'unattested' end;
  else
    if v_seq <> 0 then
      return app.resp('unknown_ride');
    end if;
    header := body->'ride';
    if app.version_refused(header) then
      return app.resp('upgrade_required');
    end if;
    stored := 0;
    cls := case when coalesce(p_attested, false) and jsonb_typeof(header) = 'object'
                     and header ? 'attestation' then 'attested' else 'unattested' end;
  end if;

  chk := app.chunk_check(body, header, stored, now_e);
  if chk is not null then
    return app.reject_ride(rid, chk, cls, now_e);
  end if;

  begin
    if ride.ride_id is null then
      refused := app.admit(p_addr_key, cls, (header->>'sample_count')::int, gz, now_e);
      if refused is not null then
        return refused;
      end if;
      perform app.open_ride(rid, body->>'ride_secret', header,
                            (case when cls = 'attested' then 2 else 1 end)::smallint, now_e);
    end if;
    perform app.store_chunk(rid, body);
  exception when check_violation or not_null_violation or numeric_value_out_of_range
                  or invalid_text_representation or foreign_key_violation
                  or string_data_right_truncation or datetime_field_overflow then
    -- A value the contract allows but a table bound refuses. The block's writes are
    -- undone; the error text, which would quote the row, is dropped.
    return app.reject_ride(rid, 'schema', cls, now_e);
  end;
  perform app.add_counter(now_e, 'archive_bytes', cls, gz);
  return app.resp('stored');
end;
$$;
revoke all on function rpc.ingest_chunk(jsonb, bytea, boolean, integer) from public, anon, authenticated;
grant execute on function rpc.ingest_chunk(jsonb, bytea, boolean, integer) to service_role;

-- Monday after the week that follows the received week (model release_not_before).
create function app.release_not_before(p_received date) returns date
language sql immutable set search_path = ''
as $$ select (p_received - (extract(isodow from p_received)::int - 1) + 14) $$;

create function rpc.finish_ride(body jsonb) returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  now_e bigint;
  rid uuid;
  ride app.rides;
  chk text;
  n int;
  stored int;
  cls text;
  fin record;
  reasons text[] := '{}';
  ch bytea;
  counts record;
  cap jsonb := (select c.value from app.config c where c.key = 'summary_cap');
  answer jsonb;
begin
  if not app.contract_valid('finish', body) then
    return app.resp('invalid', '{"check": "schema"}');
  end if;
  rid := (body->>'ride_id')::uuid;
  perform app.ride_lock(rid::text);
  now_e := app.clock_now();
  if exists (select 1 from app.deletions d where d.ride_id = rid) then
    return app.resp('gone');
  end if;
  select s.check_name into chk from app.ride_stubs s where s.ride_id = rid;
  if found then
    return app.resp('invalid', jsonb_build_object('check', chk));
  end if;
  select * into ride from app.rides r where r.ride_id = rid for update;
  if not found then
    return app.resp('unknown_ride');
  end if;
  if not app.secret_matches(ride.secret_hash, body->>'ride_secret') then
    return app.resp('wrong_secret');
  end if;
  if ride.finish_answer is not null then
    return ride.finish_answer;
  end if;
  n := (body->>'chunk_count')::int;
  if exists (select 1 from generate_series(0, n - 1) g(s)
             where not exists (select 1 from app.ride_chunks c where c.ride_id = rid and c.seq = g.s)) then
    return app.resp('conflict', '{"conflict": "missing_chunk"}');
  end if;
  select coalesce(sum(c.sample_count), 0) into stored from app.ride_chunks c where c.ride_id = rid;
  if exists (select 1 from app.ride_chunks c where c.ride_id = rid and c.seq >= n)
     or (body->>'sample_count')::int <> stored or stored <> ride.sample_count then
    return app.resp('conflict', '{"conflict": "count_mismatch"}');
  end if;
  cls := case when ride.trust = 2 then 'attested' else 'unattested' end;

  select * into fin from app.finish_check(rid);
  if fin.check_name is not null then
    return app.reject_ride(rid, fin.check_name, cls, now_e);
  end if;

  update app.samples s set idx = o.rn - 1
  from (select x.seq, x.pos, row_number() over (order by x.seq, x.pos) as rn
        from app.samples x where x.ride_id = rid) o
  where s.ride_id = rid and s.seq = o.seq and s.pos = o.pos;

  -- Replay (model decision 2): a ride with the same content hash makes this one a
  -- quarantined copy that keeps no hash. A concurrent finish of a copy hits the unique
  -- index; that is a replay too.
  ch := app.content_hash(rid);
  if exists (select 1 from app.rides r where r.content_hash = ch and r.ride_id <> rid) then
    reasons := reasons || 'replay'::text;
  else
    begin
      update app.rides r set content_hash = ch where r.ride_id = rid;
    exception when unique_violation then
      reasons := reasons || 'replay'::text;
    end;
  end if;
  reasons := reasons || app.soft_checks(rid);
  select * into counts from app.process_ride(rid);
  if counts.segment_rows > (cap->>'ride_segments')::int or counts.event_rows > (cap->>'ride_events')::int then
    reasons := reasons || 'summary_cap'::text;
  end if;

  if cardinality(reasons) > 0 then
    delete from app.ride_segments x where x.ride_id = rid;
    delete from app.ride_events x where x.ride_id = rid;
    perform app.add_counter(now_e, 'quarantined', cls);
    answer := app.resp('quarantined');
  else
    answer := app.resp('accepted', jsonb_build_object('release_not_before',
                                                      app.release_not_before(ride.received_date)::text));
  end if;
  -- Ticket 0016: the attestation token goes in the same statement that ends the ride.
  update app.rides r
  set status = case when cardinality(reasons) > 0 then 'quarantined' else 'processed' end,
      open_until = null, attestation_token = null, chunk_count = n,
      from_station = fin.from_station, to_station = fin.to_station,
      quarantine_reasons = reasons, finish_answer = answer
  where r.ride_id = rid;
  return answer || '{"files": {"write": ["archive"]}}';
end;
$$;
revoke all on function rpc.finish_ride(jsonb) from public, anon, authenticated;
grant execute on function rpc.finish_ride(jsonb) to service_role;

create function rpc.delete_ride(body jsonb) returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  rid uuid;
  ride app.rides;
begin
  if not app.contract_valid('delete', body) then
    return app.resp('invalid', '{"check": "schema"}');
  end if;
  rid := (body->>'ride_id')::uuid;
  perform app.ride_lock(rid::text);
  select * into ride from app.rides r where r.ride_id = rid for update;
  if not found then
    return app.resp('deleted');
  end if;
  if not app.secret_matches(ride.secret_hash, body->>'ride_secret') then
    return app.resp('wrong_secret');
  end if;
  delete from app.rides r where r.ride_id = rid;
  insert into app.deletions (ride_id, deleted_date, was_published, publish_batch,
                             archive_removed, staged_removed, public_file_removed)
  values (rid, app.israel_date(app.clock_now()), ride.status = 'published', ride.publish_batch,
          ride.status = 'open', ride.staged_on is null, ride.status <> 'published');
  if ride.status = 'open' then
    return app.resp('deleted');
  end if;
  return app.resp('deleted') || '{"files": {"remove": ["archive", "staged"]}}';
end;
$$;
revoke all on function rpc.delete_ride(jsonb) from public, anon, authenticated;
grant execute on function rpc.delete_ride(jsonb) to service_role;

-- Every helper in app stays closed (test 01, items 16 and 17).
do $$
declare
  r record;
begin
  for r in select p.oid::regprocedure as fn from pg_proc p where p.pronamespace = 'app'::regnamespace loop
    execute format('revoke all on function %s from public, anon, authenticated, service_role, exporter', r.fn);
  end loop;
end
$$;
