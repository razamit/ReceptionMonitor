-- ReceptionMonitor W06: clock, contract and track geometry helpers for the server checks
-- (plan section 4 "Server re-check", tools/ingest_ref/ingest_ref/checks.py).
--
-- Distances are PostGIS distances in EPSG:2039 against app.track, the full resolution
-- centerline of the ride's geom_version. The phones and the reference model use the
-- phone bundle (simplified at 3 m) and the SPEC formula; the server thresholds (10 m,
-- 300 m, 5 km, 60 m/s) are far from those differences, and the random tests compare
-- the two on every case. Chainage (M) and the junction graph are W02's, the same as the
-- bundle's. Every function here is called by the RPCs only; none is granted to anyone.

-- ---- clock --------------------------------------------------------------------------
-- Unix seconds. The tests set app.test_clock; production has no row there.
create function app.clock_now() returns bigint
language sql stable set search_path = ''
as $$
  select coalesce((select c.now_epoch from app.test_clock c),
                  floor(extract(epoch from pg_catalog.clock_timestamp()))::bigint)
$$;

create function app.israel_date(p_epoch bigint) returns date
language sql immutable set search_path = ''
as $$ select (pg_catalog.to_timestamp(p_epoch) at time zone 'Asia/Jerusalem')::date $$;

-- Epoch of the Israel midnight that starts the given Israel date.
create function app.israel_midnight(p_day date) returns bigint
language sql immutable set search_path = ''
as $$ select extract(epoch from (p_day::timestamp at time zone 'Asia/Jerusalem'))::bigint $$;

-- The first whole UTC hour at or after t (stored expiry times are on the hour).
create function app.ceil_hour(p_epoch bigint) returns bigint
language sql immutable set search_path = ''
as $$ select -(floor(-p_epoch / 3600.0)::bigint) * 3600 $$;

-- started_hour text (already matching the schema pattern) to epoch, or null when the
-- date is impossible or the offset is not Israel's at that moment (C2).
create function app.parse_started_hour(p_text text) returns bigint
language plpgsql immutable set search_path = ''
as $$
declare
  m text[] := pg_catalog.regexp_match(p_text,
    '^([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})\+([0-9]{2}):00$');
  d date;
  local_ts timestamp;
  v_epoch bigint;
  v_offset_h int;
begin
  if m is null then
    return null;
  end if;
  begin
    d := pg_catalog.make_date(m[1]::int, m[2]::int, m[3]::int);
  exception when others then
    return null;
  end;
  local_ts := d + pg_catalog.make_interval(hours => m[4]::int, mins => m[5]::int, secs => m[6]::int);
  v_offset_h := m[7]::int;
  v_epoch := extract(epoch from local_ts)::bigint - v_offset_h * 3600;
  -- Israel's offset at that instant must equal the stated one.
  if extract(epoch from (pg_catalog.to_timestamp(v_epoch) at time zone 'Asia/Jerusalem'))::bigint
     - v_epoch <> v_offset_h * 3600 then
    return null;
  end if;
  return v_epoch;
end;
$$;

-- ---- contract -----------------------------------------------------------------------
create function app.contract_valid(p_body text, p_doc jsonb) returns boolean
language sql stable set search_path = ''
as $$
  select coalesce((select extensions.jsonb_matches_schema(s.doc::json, p_doc)
                   from app.contract_schemas s
                   where s.body = p_body
                   order by s.schema_version desc limit 1), false)
$$;

-- Sample fields an iOS ride must not carry: the list in the chunk schema (ticket 0001).
create function app.android_only_fields() returns text[]
language sql stable set search_path = ''
as $$
  select coalesce(array_agg(a->'required'->>0), '{}')
  from app.contract_schemas s,
       jsonb_array_elements(s.doc->'allOf'->0->'then'->'properties'->'samples'->'items'->'not'->'anyOf') a
  where s.body = 'chunk'
    and s.schema_version = (select max(schema_version) from app.contract_schemas)
$$;

-- A JSON number with at most 5 decimals (model checks.five_decimals).
create function app.five_decimals(p_value jsonb) returns boolean
language sql immutable set search_path = ''
as $$
  select abs((p_value::text)::numeric * 100000 - round((p_value::text)::numeric * 100000)) < 0.000001
$$;

-- ---- track --------------------------------------------------------------------------
create function app.point_2039(p_lat double precision, p_lon double precision)
returns extensions.geometry
language sql immutable set search_path = ''
as $$
  select extensions.st_transform(extensions.st_setsrid(extensions.st_makepoint(p_lon, p_lat), 4326), 2039)
$$;

-- Nearest track of a geometry version: line, chainage in metres and distance.
create function app.track_nearest(p_geom_version text, p_lat double precision, p_lon double precision,
  out line_id text, out m double precision, out d double precision)
language sql stable set search_path = ''
as $$
  select t.line_id,
         extensions.st_interpolatepoint(t.geom, p.g),
         extensions.st_distance(t.geom, p.g)
  from app.track t, (select app.point_2039(p_lat, p_lon) as g) p
  where t.geom_version = p_geom_version
  order by t.geom operator(extensions.<->) p.g, extensions.st_distance(t.geom, p.g), t.line_id
  limit 1
$$;

-- Point of a chainage on a line.
create function app.track_point(p_geom_version text, p_line_id text, p_m double precision)
returns extensions.geometry
language sql stable set search_path = ''
as $$
  select extensions.st_force2d(extensions.st_geometryn(extensions.st_locatealong(t.geom,
           greatest(extensions.st_m(extensions.st_startpoint(t.geom)),
                    least(extensions.st_m(extensions.st_endpoint(t.geom)), p_m))), 1))
  from app.track t
  where t.geom_version = p_geom_version and t.line_id = p_line_id
$$;

-- Shortest path length along the track graph from (line a, m a) to (line b, m b), or
-- null when there is none (privacy_ref geo.Bundle.step). On one line it is the chainage
-- difference. Nodes are line ends and junctions; junction edges have length 0.
create function app.track_step(p_geom_version text, p_line_a text, p_m_a double precision,
  p_line_b text, p_m_b double precision) returns double precision
language plpgsql stable set search_path = ''
as $$
declare
  n_line text[];
  n_m double precision[];
  dist double precision[];
  done boolean[];
  cnt int;
  cur int;
  best double precision;
  i int;
  w double precision;
  target int;
begin
  if p_line_a = p_line_b then
    return abs(p_m_b - p_m_a);
  end if;
  -- Nodes: line ends, both ends of every junction, start and target.
  select array_agg(x.line_id order by x.line_id, x.m), array_agg(x.m order by x.line_id, x.m)
  into n_line, n_m
  from (
    select t.line_id, extensions.st_m(extensions.st_startpoint(t.geom)) as m from app.track t
      where t.geom_version = p_geom_version
    union select t.line_id, extensions.st_m(extensions.st_endpoint(t.geom)) from app.track t
      where t.geom_version = p_geom_version
    union select j.line_id, round((j.km * 1000)::numeric, 3)::double precision from app.junctions j
      where j.geom_version = p_geom_version
    union select j.other_line_id, round((j.other_km * 1000)::numeric, 3)::double precision from app.junctions j
      where j.geom_version = p_geom_version
    union select p_line_a, p_m_a
    union select p_line_b, p_m_b
  ) x;
  cnt := coalesce(array_length(n_line, 1), 0);
  dist := array_fill(null::double precision, array[cnt]);
  done := array_fill(false, array[cnt]);
  for i in 1..cnt loop
    if n_line[i] = p_line_a and n_m[i] = p_m_a then
      dist[i] := 0;
    end if;
    if n_line[i] = p_line_b and n_m[i] = p_m_b then
      target := i;
    end if;
  end loop;
  loop
    cur := null;
    best := null;
    for i in 1..cnt loop
      if not done[i] and dist[i] is not null and (best is null or dist[i] < best) then
        cur := i;
        best := dist[i];
      end if;
    end loop;
    exit when cur is null;
    if cur = target then
      return best;
    end if;
    done[cur] := true;
    for i in 1..cnt loop
      if done[i] then
        continue;
      end if;
      w := null;
      -- Along the same line, to the next node either way (nodes are sorted by m).
      if n_line[i] = n_line[cur] and (i = cur - 1 or i = cur + 1) then
        w := abs(n_m[i] - n_m[cur]);
      end if;
      -- A junction joins the two positions with length 0.
      if w is null and exists (
          select 1 from app.junctions j
          where j.geom_version = p_geom_version
            and ((j.line_id = n_line[cur] and round((j.km * 1000)::numeric, 3)::double precision = n_m[cur]
                  and j.other_line_id = n_line[i] and round((j.other_km * 1000)::numeric, 3)::double precision = n_m[i])
              or (j.other_line_id = n_line[cur] and round((j.other_km * 1000)::numeric, 3)::double precision = n_m[cur]
                  and j.line_id = n_line[i] and round((j.km * 1000)::numeric, 3)::double precision = n_m[i]))) then
        w := 0;
      end if;
      if w is not null and (dist[i] is null or best + w < dist[i]) then
        dist[i] := best + w;
      end if;
    end loop;
  end loop;
  return null;
end;
$$;

-- Track distance from a position to the nearer end of a station's zones, 0 inside a
-- zone on the same line (privacy_ref legs.zone_distance).
create function app.zone_distance(p_geom_version text, p_line_id text, p_m double precision,
  p_station_id text) returns double precision
language sql stable set search_path = ''
as $$
  select case
    when bool_or(sl.line_id = p_line_id and p_m between sl.zone_km_start * 1000 and sl.zone_km_end * 1000)
      then 0::double precision
    else min(least(app.track_step(p_geom_version, p_line_id, p_m, sl.line_id, sl.zone_km_start * 1000),
                   app.track_step(p_geom_version, p_line_id, p_m, sl.line_id, sl.zone_km_end * 1000)))
    end
  from app.station_lines sl
  where sl.geom_version = p_geom_version and sl.station_id = p_station_id
$$;

-- Stations whose zone lies within p_limit_m of a point by track (checks.near_stations).
-- A zone end further than the limit by straight line cannot be nearer by track, so only
-- stations with a zone end or a zone around the point are measured.
create function app.near_stations(p_geom_version text, p_lat double precision, p_lon double precision,
  p_limit_m double precision)
returns table (station_id text, d double precision)
language sql stable set search_path = ''
as $$
  with pos as (
    select n.line_id, n.m, app.point_2039(p_lat, p_lon) as g
    from app.track_nearest(p_geom_version, p_lat, p_lon) n
  ), cand as (
    select distinct sl.station_id
    from app.station_lines sl, pos
    where sl.geom_version = p_geom_version
      and ((sl.line_id = pos.line_id and pos.m between sl.zone_km_start * 1000 and sl.zone_km_end * 1000)
        or extensions.st_dwithin(app.track_point(p_geom_version, sl.line_id, sl.zone_km_start * 1000), pos.g, p_limit_m + 5)
        or extensions.st_dwithin(app.track_point(p_geom_version, sl.line_id, sl.zone_km_end * 1000), pos.g, p_limit_m + 5))
  )
  select c.station_id, z.d
  from cand c, pos,
       lateral (select app.zone_distance(p_geom_version, pos.line_id, pos.m, c.station_id) as d) z
  where z.d is not null and z.d <= p_limit_m
$$;
