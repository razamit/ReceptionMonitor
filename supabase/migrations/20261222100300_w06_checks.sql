-- ReceptionMonitor W06: server checks C1 to C5 (plan section 4 "Server re-check",
-- tools/ingest_ref/ingest_ref/checks.py, model decisions 6 and 7, ticket 0001).
--
-- Each check function returns null when it passes, else the check name. They read only
-- their arguments and the geometry, and never raise with a payload value: Postgres logs
-- a raised message, and a rejected payload must not reach a log.

-- ---- privacy filter re-check (C1 and C3) ---------------------------------------------
-- The one place where the server re-applies the phone filter's rules. C1: every point
-- within c1_max_track_distance_m of the track of the stated geom_version. C3: a ride
-- starts within c3_max_overshoot_m of a station zone and ends within it of another
-- station's zone. The underground station rule (filter F7) is being revised; when it
-- changes, only these two functions change.
create function app.filter_recheck_points(p_geom_version text, p_samples jsonb, p_first_is_start boolean)
returns text
language plpgsql stable set search_path = ''
as $$
declare
  sc jsonb := (select c.value from app.config c where c.key = 'server_checks');
begin
  if exists (
    select 1
    from jsonb_array_elements(p_samples) e(v),
         lateral app.track_nearest(p_geom_version, (e.v->>'lat')::double precision,
                                   (e.v->>'lon')::double precision) n
    where n.d is null or n.d > (sc->>'c1_max_track_distance_m')::double precision) then
    return 'C1';
  end if;
  if p_first_is_start and not exists (
    select 1 from app.near_stations(p_geom_version, (p_samples->0->>'lat')::double precision,
                                    (p_samples->0->>'lon')::double precision,
                                    (sc->>'c3_max_overshoot_m')::double precision)) then
    return 'C3';
  end if;
  return null;
end;
$$;

-- C3 over a whole ride: the station pair with the least summed distance, from the
-- first sample's stations to the last sample's (checks.stations_pair). Null when none.
create function app.filter_recheck_ends(p_geom_version text, p_first jsonb, p_last jsonb,
  out from_station text, out to_station text)
language sql stable set search_path = ''
as $$
  with lim as (
    select (c.value->>'c3_max_overshoot_m')::double precision as m from app.config c where c.key = 'server_checks'
  ), a as (
    select n.* from lim, app.near_stations(p_geom_version, (p_first->>'lat')::double precision,
                                           (p_first->>'lon')::double precision, lim.m) n
  ), b as (
    select n.* from lim, app.near_stations(p_geom_version, (p_last->>'lat')::double precision,
                                           (p_last->>'lon')::double precision, lim.m) n
  )
  select a.station_id, b.station_id
  from a, b
  where a.station_id <> b.station_id
  order by a.d + b.d, a.station_id, b.station_id
  limit 1
$$;

-- ---- one chunk -----------------------------------------------------------------------
-- Hard checks of one new chunk, in the model's order: schema, limits, C2, C1, C3.
-- p_header is the stored header (or the chunk's own at seq 0).
create function app.chunk_check(p_body jsonb, p_header jsonb, p_stored int, p_now bigint)
returns text
language plpgsql stable set search_path = ''
as $$
declare
  sc jsonb := (select c.value from app.config c where c.key = 'server_checks');
  samples jsonb := p_body->'samples';
  seq int;
  v_start bigint;
  bad boolean;
begin
  if not app.contract_valid('chunk', p_body) then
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
             where not app.five_decimals(e.v->'lat') or not app.five_decimals(e.v->'lon')) then
    return 'schema';
  end if;
  if p_stored + jsonb_array_length(samples) > (p_header->>'sample_count')::int then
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

-- ---- whole ride, at finish --------------------------------------------------------------
-- The ride's samples in upload order (chunk seq, then position) as a jsonb array.
create function app.ride_samples_json(p_ride_id uuid) returns jsonb
language sql stable set search_path = ''
as $$
  select coalesce(jsonb_agg(jsonb_build_object('t_offset_s', s.t_offset_s, 'lat', s.lat, 'lon', s.lon,
                                               'asn_group', s.asn_group) order by s.seq, s.pos), '[]')
  from app.samples s where s.ride_id = p_ride_id
$$;

-- C2 across chunks (offsets rise, last equals duration_s) and C3 at both ends. Returns
-- the failing check, or null with the station pair.
create function app.finish_check(p_ride_id uuid, out check_name text, out from_station text,
  out to_station text)
language plpgsql stable set search_path = ''
as $$
declare
  r record;
  bad boolean;
  last_t int;
  first_s jsonb;
  last_s jsonb;
begin
  select x.geom_version, x.duration_s into r from app.rides x where x.ride_id = p_ride_id;
  select bool_or(e.t <= e.prev), max(e.t) filter (where e.rn = e.n) into bad, last_t
  from (select s.t_offset_s as t, lag(s.t_offset_s) over (order by s.seq, s.pos) as prev,
               row_number() over (order by s.seq, s.pos) as rn, count(*) over () as n
        from app.samples s where s.ride_id = p_ride_id) e;
  if coalesce(bad, true) or last_t is distinct from r.duration_s then
    check_name := 'C2';
    return;
  end if;
  select jsonb_build_object('lat', s.lat, 'lon', s.lon) into first_s
  from app.samples s where s.ride_id = p_ride_id order by s.seq, s.pos limit 1;
  select jsonb_build_object('lat', s.lat, 'lon', s.lon) into last_s
  from app.samples s where s.ride_id = p_ride_id order by s.seq desc, s.pos desc limit 1;
  select e.from_station, e.to_station into from_station, to_station
  from app.filter_recheck_ends(r.geom_version, first_s, last_s) e;
  if from_station is null then
    check_name := 'C3';
  end if;
end;
$$;

-- Soft checks C4 and C5 (model decision 7). Returns the names that fail.
create function app.soft_checks(p_ride_id uuid) returns text[]
language plpgsql stable set search_path = ''
as $$
declare
  sc jsonb := (select c.value from app.config c where c.key = 'server_checks');
  r record;
  fast boolean := false;
  stop boolean := false;
  run_start int;
  prev record;
  have_prev boolean := false;
  cur record;
  v double precision;
  p1 record;
  p2 record;
  step double precision;
  out_reasons text[] := '{}';
  grp text;
  named int;
  differ int;
begin
  select x.geom_version, x.operator_mccmnc into r from app.rides x where x.ride_id = p_ride_id;
  -- C4 speed by chord and stops: runs of steps under 0.5 m/s, measured from the run's
  -- first sample.
  for cur in
    select s.t_offset_s as t, app.point_2039(s.lat, s.lon) as g, s.lat, s.lon
    from app.samples s where s.ride_id = p_ride_id order by s.seq, s.pos
  loop
    if have_prev then
      v := extensions.st_distance(prev.g, cur.g) / (cur.t - prev.t);
      fast := fast or v > (sc->>'c4_max_speed_mps')::double precision;
      if v < 0.5 then
        run_start := coalesce(run_start, prev.t);
        stop := stop or cur.t - run_start > (sc->>'c4_max_stop_s')::int;
      else
        run_start := null;
      end if;
    else
      select * into p1 from app.track_nearest(r.geom_version, cur.lat, cur.lon);
    end if;
    prev := cur;
    have_prev := true;
  end loop;
  select * into p2 from app.track_nearest(r.geom_version, prev.lat, prev.lon);
  step := app.track_step(r.geom_version, p1.line_id, p1.m, p2.line_id, p2.m);
  if fast or stop or step is null or step < (sc->>'c4_min_progress_m')::double precision then
    out_reasons := out_reasons || 'C4'::text;
  end if;
  -- C5: MCC 425, a known operator, and probes carried by the ride's own network group.
  select o.network_group into grp from app.operators o where o.mccmnc = r.operator_mccmnc;
  if not starts_with(r.operator_mccmnc, sc->>'c5_mcc') or grp is null
     or not exists (select 1 from app.network_groups g where g.network_group = grp) then
    out_reasons := out_reasons || 'C5'::text;
  elsif grp <> 'other' then
    select count(*), count(*) filter (where s.asn_group <> grp) into named, differ
    from app.samples s
    where s.ride_id = p_ride_id and s.asn_group is not null and s.asn_group <> 'other';
    if differ * 2 > named then
      out_reasons := out_reasons || 'C5'::text;
    end if;
  end if;
  return out_reasons;
end;
$$;

-- ---- hashes ----------------------------------------------------------------------------
-- Idempotency hash of a chunk: the body without the secret, as canonical jsonb text.
create function app.chunk_hash(p_body jsonb) returns bytea
language sql immutable set search_path = ''
as $$ select pg_catalog.sha256(convert_to((p_body - 'ride_secret')::text, 'UTF8')) $$;

-- Replay hash over offsets and positions: lines "t,lat_e5,lon_e5\n" in order.
create function app.content_hash(p_ride_id uuid) returns bytea
language sql stable set search_path = ''
as $$
  select pg_catalog.sha256(convert_to(coalesce(string_agg(
           s.t_offset_s || ',' || round(s.lat::numeric * 100000) || ',' || round(s.lon::numeric * 100000) || E'\n',
           '' order by s.seq, s.pos), ''), 'UTF8'))
  from app.samples s where s.ride_id = p_ride_id
$$;

-- Constant time comparison of a stored secret hash with the hash of a presented secret.
create function app.secret_matches(p_hash bytea, p_secret text) returns boolean
language sql immutable set search_path = ''
as $$
  select octet_length(p_hash) = 32 and
         (select bit_or(get_byte(p_hash, i) # get_byte(h, i)) = 0
          from (select pg_catalog.sha256(convert_to(p_secret, 'UTF8')) as h) x,
               generate_series(0, 31) i)
$$;
