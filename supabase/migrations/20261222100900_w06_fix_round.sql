-- ReceptionMonitor W06 fix round (docs/reviews/W06-review.md, findings 1, 2, 5, 6, 7).
--
-- 1. Fail closed on NULL: chunk_envelope_ok and secret_matches return false, never NULL,
--    so `if not ...` always branches (a chunk without ride_secret could delete an open
--    ride). The F7 derived speed check refuses when no track path joins F and the gps
--    sample before it, and the C3 pair treats a NULL F7 verdict as a failure.
-- 2. C3 follows F6: F6 keeps no tick inside the start or end station's zone, so a
--    station whose zone holds a sample of the ride (more than c1_max_track_distance_m
--    inside) cannot be the ride's start or end station. A ride that starts on a platform,
--    or starts before the zone and passes through it, has no pair left and fails C3.
-- 5. Missing config fails closed: app.require_config() raises a fixed message, naming
--    the key, when a value the RPCs read is missing or has the wrong type. ingest_chunk
--    and finish_ride call it first; delete_ride reads no config and stays available.
-- 6. Chunk 0 must back its declared sample_count: a ride is charged its header
--    sample_count at chunk 0, so a one sample chunk 0 declaring 3,600 reserved 3,600
--    rows. Now sample_count may be at most max_chunks times the samples of chunk 0, or
--    max_samples_per_chunk, whichever is larger (else 422 limits). A phone that fills
--    chunk 0 first or splits evenly always meets it. Closing the unattested row share
--    with tiny chunks now needs 80 rides, more than the unattested ride share.
-- 7. Integers written with a zero fraction (146.0, valid JSON Schema integers) are read
--    as integers: the body is normalised before any cast, so no cast raises and no value
--    reaches the Postgres log. The chunk hash stays over the body as sent.

-- ---- 1. fail closed ---------------------------------------------------------------------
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

create or replace function app.secret_matches(p_hash bytea, p_secret text) returns boolean
language sql immutable set search_path = ''
as $$
  select coalesce(octet_length(p_hash) = 32 and p_secret is not null and
         (select bit_or(get_byte(p_hash, i) # get_byte(h, i)) = 0
          from (select pg_catalog.sha256(convert_to(p_secret, 'UTF8')) as h) x,
               generate_series(0, 31) i), false)
$$;

-- ---- 5. config -----------------------------------------------------------------------------
-- Every config value the ingest RPCs read, with its JSON type. Raises when one is
-- missing or of another type; the message names the key only.
create function app.require_config() returns void
language plpgsql stable set search_path = ''
as $$
declare
  bad text;
begin
  select r.k || coalesce('.' || r.f, '') into bad
  from (values
    ('accepted_schema_versions', null, 'array'), ('accepted_filter_versions', null, 'array'),
    ('accepted_geom_versions', null, 'array'),
    ('server_checks', 'c1_max_track_distance_m', 'number'), ('server_checks', 'c2_max_age_days', 'number'),
    ('server_checks', 'c3_max_overshoot_m', 'number'), ('server_checks', 'c4_max_speed_mps', 'number'),
    ('server_checks', 'c4_max_stop_s', 'number'), ('server_checks', 'c4_min_progress_m', 'number'),
    ('server_checks', 'c5_mcc', 'string'),
    ('per_ride', 'max_chunks', 'number'), ('per_ride', 'max_samples_per_chunk', 'number'),
    ('per_address', 'rides_per_day_attested', 'number'), ('per_address', 'rides_per_day_pressure', 'number'),
    ('per_address', 'rides_per_day_unattested', 'number'),
    ('daily_budget', 'rides', 'number'), ('daily_budget', 'sample_rows', 'number'),
    ('daily_budget', 'archive_bytes', 'number'), ('daily_budget', 'unattested_share', 'number'),
    ('daily_budget', 'pressure_at', 'number'),
    ('summary_cap', 'ride_segments', 'number'), ('summary_cap', 'ride_events', 'number'),
    ('breaker', 'db_attested_only_bytes', 'number'), ('breaker', 'db_closed_bytes', 'number'),
    ('breaker', 'storage_attested_only_bytes', 'number'), ('breaker', 'storage_closed_bytes', 'number'),
    ('housekeeping', 'open_ride_hours', 'number'), ('housekeeping', 'rejected_stub_hours', 'number'),
    ('filter_recheck', 'f4_min_speed_mps', 'number'), ('filter_recheck', 'f7_max_extension_s', 'number')
  ) r(k, f, t)
  left join app.config c on c.key = r.k
  where jsonb_typeof(case when r.f is null then c.value else c.value->r.f end) is distinct from r.t
  order by r.k, r.f
  limit 1;
  if bad is not null then
    raise exception 'app.config: % is missing or has the wrong type', bad;
  end if;
end;
$$;

-- ---- 7. integers with a zero fraction ----------------------------------------------------
-- Rewrites every number with an all-zero fraction (146.0, -3.00) as an integer. Other
-- values are unchanged, so a float field that holds 32.0 reads the same as before.
create function app.int_norm(p jsonb) returns jsonb
language plpgsql immutable set search_path = ''
as $$
begin
  case jsonb_typeof(p)
    when 'object' then
      return coalesce((select jsonb_object_agg(e.k, app.int_norm(e.v)) from jsonb_each(p) e(k, v)), '{}'::jsonb);
    when 'array' then
      return coalesce((select jsonb_agg(app.int_norm(a.v) order by a.o)
                       from jsonb_array_elements(p) with ordinality a(v, o)), '[]'::jsonb);
    when 'number' then
      if p::text ~ '^-?[0-9]+\.0+$' then
        return to_jsonb(trunc(p::text::numeric));
      end if;
      return p;
    else
      return p;
  end case;
end;
$$;

-- The body as the checks read it: normalised only when some number has a zero fraction.
create function app.body_norm(p_body jsonb) returns jsonb
language sql immutable set search_path = ''
as $$
  select case when p_body::text ~ '[0-9]\.0+([^0-9]|$)' then app.int_norm(p_body) else p_body end
$$;

-- ---- 2. C3 against the end zones -----------------------------------------------------------
-- True when any point lies more than p_tol_m inside a zone of p_station_id. Only points
-- within the zone's length (plus 50 m) of its start by straight line are measured.
create function app.in_station_zone(p_geom_version text, p_points jsonb, p_station_id text,
  p_tol_m double precision) returns boolean
language sql stable set search_path = ''
as $$
  with z as materialized (
    select sl.line_id, sl.zone_km_start * 1000 as lo, sl.zone_km_end * 1000 as hi,
           app.track_point(p_geom_version, sl.line_id, sl.zone_km_start * 1000) as a
    from app.station_lines sl
    where sl.geom_version = p_geom_version and sl.station_id = p_station_id
  ), p as materialized (
    select distinct (e.v->>'lat')::double precision as lat, (e.v->>'lon')::double precision as lon
    from jsonb_array_elements(p_points) e(v), z
    where extensions.st_dwithin(app.point_2039((e.v->>'lat')::double precision,
                                               (e.v->>'lon')::double precision), z.a, z.hi - z.lo + 50)
  )
  select exists (
    select 1
    from p, lateral app.track_nearest(p_geom_version, p.lat, p.lon) n, z
    where n.line_id = z.line_id and n.m >= z.lo + p_tol_m and n.m <= z.hi - p_tol_m)
$$;

-- F7 checks 2 to 4 at one end (unchanged but for the derived speed: no track path from
-- F to the gps sample before it now fails the check).
create or replace function app.filter_recheck_f7(p_geom_version text, p_samples jsonb, p_end boolean,
  p_station_id text) returns boolean
language plpgsql stable set search_path = ''
as $$
declare
  sc jsonb := (select c.value from app.config c where c.key = 'server_checks');
  fr jsonb := (select c.value from app.config c where c.key = 'filter_recheck');
  tol double precision := (sc->>'c1_max_track_distance_m')::double precision;
  vmin double precision := (fr->>'f4_min_speed_mps')::double precision;
  n int := jsonb_array_length(p_samples);
  inward int := case when p_end then -1 else 1 end;
  outer_i int := case when p_end then n - 1 else 0 end;
  fi int := outer_i;
  j int;
  f jsonb;
  p jsonb;
  a record;
  b record;
  step double precision;
  dt int;
  run jsonb;
begin
  while fi >= 0 and fi < n and p_samples->fi->>'loc_source' = 'extrapolated' loop
    fi := fi + inward;
  end loop;
  if fi = outer_i then
    return true;
  end if;
  if fi < 0 or fi >= n or p_samples->fi->>'loc_source' is distinct from 'gps' then
    return false;
  end if;
  f := p_samples->fi;
  if f ? 'speed_mps' then
    if not coalesce((f->>'speed_mps')::double precision >= vmin, false) then
      return false;
    end if;
  else
    j := fi + inward;
    while j >= 0 and j < n and p_samples->j->>'loc_source' is distinct from 'gps' loop
      j := j + inward;
    end loop;
    if j >= 0 and j < n then
      p := p_samples->j;
      dt := abs((f->>'t_offset_s')::int - (p->>'t_offset_s')::int);
      select * into a from app.track_nearest(p_geom_version, (f->>'lat')::double precision,
                                             (f->>'lon')::double precision);
      select * into b from app.track_nearest(p_geom_version, (p->>'lat')::double precision,
                                             (p->>'lon')::double precision);
      step := app.track_step(p_geom_version, a.line_id, a.m, b.line_id, b.m);
      if dt > 1 and (step is null or (step + tol) / (dt - 1) < vmin) then
        return false;
      end if;
    end if;
  end if;
  if abs((p_samples->outer_i->>'t_offset_s')::int - (f->>'t_offset_s')::int)
     > (fr->>'f7_max_extension_s')::int + 1 then
    return false;
  end if;
  select jsonb_agg(x.v order by x.o) into run
  from jsonb_array_elements(p_samples) with ordinality x(v, o)
  where (p_end and x.o - 1 >= fi) or (not p_end and x.o - 1 <= fi);
  return not app.in_other_zone(p_geom_version, run, p_station_id, tol);
end;
$$;

-- C3 over a whole ride with the F6 end zones and the F7 checks: the station pair with the
-- least summed distance, from the first sample's stations to the last sample's, leaving
-- out stations whose zone holds a sample; nulls when there is none or an F7 check fails.
create or replace function app.filter_recheck_ends(p_geom_version text, p_samples jsonb,
  out from_station text, out to_station text)
language plpgsql stable set search_path = ''
as $$
declare
  sc jsonb := (select c.value from app.config c where c.key = 'server_checks');
  lim double precision := (sc->>'c3_max_overshoot_m')::double precision;
  tol double precision := (sc->>'c1_max_track_distance_m')::double precision;
  n int := jsonb_array_length(p_samples);
  lead_n int := 0;
  trail_n int := 0;
  ext_n int;
begin
  select a.station_id, b.station_id into from_station, to_station
  from (select x.station_id, x.d
        from app.near_stations(p_geom_version, (p_samples->0->>'lat')::double precision,
                               (p_samples->0->>'lon')::double precision, lim) x
        where not app.in_station_zone(p_geom_version, p_samples, x.station_id, tol)) a,
       (select x.station_id, x.d
        from app.near_stations(p_geom_version, (p_samples->-1->>'lat')::double precision,
                               (p_samples->-1->>'lon')::double precision, lim) x
        where not app.in_station_zone(p_geom_version, p_samples, x.station_id, tol)) b
  where a.station_id <> b.station_id
  order by a.d + b.d, a.station_id, b.station_id
  limit 1;
  if from_station is null then
    return;
  end if;
  -- F7 check 1: extrapolated samples only in the leading and trailing runs.
  while lead_n < n and p_samples->lead_n->>'loc_source' = 'extrapolated' loop
    lead_n := lead_n + 1;
  end loop;
  while trail_n < n - lead_n and p_samples->(n - 1 - trail_n)->>'loc_source' = 'extrapolated' loop
    trail_n := trail_n + 1;
  end loop;
  select count(*) into ext_n from jsonb_array_elements(p_samples) e(v)
  where e.v->>'loc_source' = 'extrapolated';
  if ext_n <> lead_n + trail_n
     or not coalesce(app.filter_recheck_f7(p_geom_version, p_samples, true, to_station), false)
     or not coalesce(app.filter_recheck_f7(p_geom_version, p_samples, false, from_station), false) then
    from_station := null;
    to_station := null;
  end if;
end;
$$;

-- ---- 6. chunk 0 backs its declared count (and the rest of chunk_check unchanged) ----------
create or replace function app.chunk_check(p_body jsonb, p_header jsonb, p_stored int, p_now bigint)
returns text
language plpgsql stable set search_path = ''
as $$
declare
  sc jsonb := (select c.value from app.config c where c.key = 'server_checks');
  pr jsonb := (select c.value from app.config c where c.key = 'per_ride');
  samples jsonb := p_body->'samples';
  seq int;
  v_start bigint;
  bad boolean;
begin
  if not coalesce(app.contract_valid('chunk', p_body), false) then
    return 'schema';
  end if;
  seq := (p_body->>'seq')::int;
  -- Ticket 0001: Android-only fields in any chunk of an iOS ride; positions beyond 5
  -- decimals.
  if p_header->>'platform' = 'ios' and exists (
      select 1 from jsonb_array_elements(samples) e(v)
      where e.v ?| app.android_only_fields()) then
    return 'schema';
  end if;
  if exists (select 1 from jsonb_array_elements(samples) e(v)
             where not coalesce(app.five_decimals(e.v->'lat') and app.five_decimals(e.v->'lon'), false)) then
    return 'schema';
  end if;
  if p_stored + jsonb_array_length(samples) > (p_header->>'sample_count')::int then
    return 'limits';
  end if;
  if seq = 0 and (p_header->>'sample_count')::int
       > greatest((pr->>'max_samples_per_chunk')::int, (pr->>'max_chunks')::int * jsonb_array_length(samples)) then
    return 'limits';
  end if;
  if seq = 0 then
    v_start := app.parse_started_hour(p_header->>'started_hour');
    if v_start is null or v_start > p_now
       or p_now - v_start > (sc->>'c2_max_age_days')::bigint * 86400 then
      return 'C2';
    end if;
    if (samples->0->>'t_offset_s')::int <> 0 then
      return 'C2';
    end if;
  end if;
  select bool_or(e.t <= e.prev) into bad
  from (select (x.v->>'t_offset_s')::int as t,
               lag((x.v->>'t_offset_s')::int) over (order by x.o) as prev
        from jsonb_array_elements(samples) with ordinality x(v, o)) e;
  if coalesce(bad, false)
     or (samples->-1->>'t_offset_s')::int > (p_header->>'duration_s')::int then
    return 'C2';
  end if;
  return app.filter_recheck_points(p_header->>'geom_version', samples, seq = 0);
end;
$$;

-- Store one chunk with the hash of the body as sent (p_hash) and the normalised samples.
drop function app.store_chunk(uuid, jsonb);
create function app.store_chunk(p_ride_id uuid, p_body jsonb, p_hash bytea) returns void
language sql set search_path = ''
as $$
  insert into app.ride_chunks (ride_id, seq, sha256, sample_count)
  values (p_ride_id, (p_body->>'seq')::smallint, p_hash, jsonb_array_length(p_body->'samples'));
  insert into app.samples
  select (jsonb_populate_record(null::app.samples,
            e.v - 'lat' - 'lon' || jsonb_build_object(
              'ride_id', p_ride_id, 'seq', (p_body->>'seq')::int, 'pos', e.o - 1,
              'lat', round((e.v->>'lat')::numeric, 5), 'lon', round((e.v->>'lon')::numeric, 5),
              'idx', null, 'line_id', null, 'track_km', null, 'segment_id', null))).*
  from jsonb_array_elements(p_body->'samples') with ordinality e(v, o)
$$;

-- ---- the RPCs ------------------------------------------------------------------------------
create or replace function rpc.ingest_chunk(body jsonb, p_addr_key bytea, p_attested boolean, p_gzip_bytes integer)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  now_e bigint;
  rid uuid;
  v_seq int;
  ride app.rides;
  stored_hash bytea;
  h bytea;
  sent jsonb;
  header jsonb;
  stored int;
  cls text;
  chk text;
  refused jsonb;
  gz bigint := greatest(coalesce(p_gzip_bytes, 0), 0);
begin
  perform app.require_config();
  sent := body;
  body := app.body_norm(body);
  if not app.chunk_envelope_ok(body) then
    return app.resp('invalid', '{"check": "schema"}');
  end if;
  if p_addr_key is null or octet_length(p_addr_key) <> 32 then
    raise exception 'ingest_chunk: p_addr_key must be 32 bytes';
  end if;
  h := app.chunk_hash(sent);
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
      if stored_hash = h then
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
    if coalesce(app.version_refused(header), false) then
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
    perform app.store_chunk(rid, body, h);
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

create or replace function rpc.finish_ride(body jsonb) returns jsonb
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
  perform app.require_config();
  if not coalesce(app.contract_valid('finish', body), false) then
    return app.resp('invalid', '{"check": "schema"}');
  end if;
  body := app.body_norm(body);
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
     or (body->>'sample_count')::int is distinct from stored or stored is distinct from ride.sample_count then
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
