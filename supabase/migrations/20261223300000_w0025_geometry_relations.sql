-- ReceptionMonitor W0025 S4: the geometry relations of the server re-check
-- (docs/plans/2026-12-23-server-recheck.md, section 3).
--
-- What the rules of the re-check ask of the track, derived once per geometry version:
-- - app.track_nodes: the line ends and the points of the junctions, the only places where a
--   path along the track can branch.
-- - app.track_node_dist: the shortest path between every two nodes, its length and the node
--   before the last one, so a path can be walked back.
-- - app.station_near: the stations from which an underground station lies within reach of F7
--   (rule E; privacy_ref ends.near_stations).
-- app.derive_geometry fills them. app.import_geometry calls it for a new version, and the
-- next migration for the versions that are here already: the reach of F7 is a value of
-- `filter_recheck` that it adds. A migration that changes f7_max_track_m or f7_max_open_m
-- there must derive every version again; the harness (run_privacy_fixtures.py near) compares
-- the relation with the reference model.
--
-- app.track_step keeps its signature and its answers but reads the node table. New are
-- app.track_path, the stretches of the same path, and app.track_candidates, every line that a
-- point may lie on. No check changes here.

create table app.track_nodes (
  geom_version text not null references app.geom_versions on delete cascade,
  node_id smallint not null,
  line_id text not null,
  m double precision not null,
  primary key (geom_version, node_id),
  unique (geom_version, line_id, m),
  foreign key (geom_version, line_id) references app.lines on delete cascade
);
comment on table app.track_nodes is
  'Line ends and junction points of a geometry version, m = chainage in metres. Derived by app.derive_geometry.';

create table app.track_node_dist (
  geom_version text not null,
  from_node smallint not null,
  to_node smallint not null,
  length_m double precision not null check (length_m >= 0),
  -- The node before to_node on the shortest path; null for the node itself.
  prev_node smallint,
  -- For app.track_step, which has to find its rows with one look: each node's line and chainage, and
  -- the chainages of the nodes beside it on the line (infinite at a line end).
  from_line text not null,
  from_after double precision not null,
  from_m double precision not null,
  from_before double precision not null,
  to_line text not null,
  to_after double precision not null,
  to_m double precision not null,
  to_before double precision not null,
  primary key (geom_version, from_node, to_node),
  foreign key (geom_version, from_node) references app.track_nodes on delete cascade,
  foreign key (geom_version, to_node) references app.track_nodes on delete cascade,
  check ((prev_node is null) = (from_node = to_node))
);
comment on table app.track_node_dist is
  'Shortest track path between every two nodes of a geometry version. Derived by app.derive_geometry.';
create index track_node_dist_lines on app.track_node_dist (geom_version, from_line, to_line);

create table app.station_near (
  geom_version text not null,
  station_id text not null,
  target_id text not null,
  primary key (geom_version, target_id, station_id),
  foreign key (geom_version, station_id) references app.stations on delete cascade,
  foreign key (geom_version, target_id) references app.stations on delete cascade,
  check (station_id <> target_id)
);
comment on table app.station_near is
  'Stations with a zone end from which the underground station target_id is within the reach of F7. Derived by app.derive_geometry.';

-- ---- track graph -----------------------------------------------------------------------
-- Shortest path length along the track graph from (line a, m a) to (line b, m b), or null
-- when there is none (privacy_ref geo.Bundle.step). On one line it is the chainage
-- difference. Else the path leaves line a at a node next to a and enters line b at a node
-- next to b, so the best of the at most four pairs is the shortest path. A node is next to a
-- position when no other node lies between them: the position is beyond the node before it and
-- short of the node after it.
-- One generic plan: left to itself the planner makes a new plan at every call for some pairs of
-- lines, which costs six times the query.
create or replace function app.track_step(p_geom_version text, p_line_a text, p_m_a double precision,
  p_line_b text, p_m_b double precision) returns double precision
language plpgsql stable set search_path = '' set plan_cache_mode = force_generic_plan
as $$
begin
  if p_line_a = p_line_b then
    return abs(p_m_b - p_m_a);
  end if;
  return (
    select min(abs(p_m_a - d.from_m) + d.length_m + abs(p_m_b - d.to_m))
    from app.track_node_dist d
    where d.geom_version = p_geom_version and d.from_line = p_line_a and d.to_line = p_line_b
      and p_m_a > d.from_after and p_m_a < d.from_before
      and p_m_b > d.to_after and p_m_b < d.to_before);
end;
$$;

-- The stretches of that path in travel order: line, chainage from and to, and the metres
-- outside the tunnels. Only stretches with a length: a junction is a step without one, and
-- a path from a position to itself gives no row (rule A3 looks at F's own position beside
-- the path). No path gives no row either, so a caller asks app.track_step first.
create function app.track_path(p_geom_version text, p_line_a text, p_m_a double precision,
  p_line_b text, p_m_b double precision)
returns table (ord int, line_id text, m_from double precision, m_to double precision, open_m double precision)
language plpgsql stable set search_path = ''
as $$
declare
  s_line text[] := array[p_line_b];
  s_from double precision[] := array[p_m_b];
  s_to double precision[] := array[p_m_b];
  v_start smallint;
  v_node smallint;
  n_line text;
  n_m double precision;
begin
  if p_line_a = p_line_b then
    s_from := array[p_m_a];
  else
    select a.node_id, b.node_id into v_start, v_node
    from ((select n.node_id, n.m from app.track_nodes n
           where n.geom_version = p_geom_version and n.line_id = p_line_a and n.m <= p_m_a order by n.m desc limit 1)
          union
          (select n.node_id, n.m from app.track_nodes n
           where n.geom_version = p_geom_version and n.line_id = p_line_a and n.m >= p_m_a order by n.m limit 1)) a
    cross join ((select n.node_id, n.m from app.track_nodes n
           where n.geom_version = p_geom_version and n.line_id = p_line_b and n.m <= p_m_b order by n.m desc limit 1)
          union
          (select n.node_id, n.m from app.track_nodes n
           where n.geom_version = p_geom_version and n.line_id = p_line_b and n.m >= p_m_b order by n.m limit 1)) b
    join app.track_node_dist d
      on d.geom_version = p_geom_version and d.from_node = a.node_id and d.to_node = b.node_id
    order by abs(p_m_a - a.m) + d.length_m + abs(p_m_b - b.m), a.node_id, b.node_id
    limit 1;
    if v_node is null then
      return;
    end if;
    -- From b back to a: element 1 of the arrays is the stretch nearest to a so far.
    while v_node is not null loop
      select n.line_id, n.m into strict n_line, n_m
      from app.track_nodes n where n.geom_version = p_geom_version and n.node_id = v_node;
      if n_line = s_line[1] then
        s_from[1] := n_m;
      else
        s_line := n_line || s_line;
        s_from := n_m || s_from;
        s_to := n_m || s_to;
      end if;
      select d.prev_node into strict v_node
      from app.track_node_dist d
      where d.geom_version = p_geom_version and d.from_node = v_start and d.to_node = v_node;
    end loop;
    s_from[1] := p_m_a;  -- the start node lies on line a
  end if;
  return query
    select (row_number() over (order by s.o))::int, s.l, s.f, s.t,
           abs(s.t - s.f) - coalesce((
             select sum(greatest(0, least(greatest(s.f, s.t), u.km_end * 1000)
                                    - greatest(least(s.f, s.t), u.km_start * 1000)))
             from app.tunnels u where u.geom_version = p_geom_version and u.line_id = s.l), 0)
    from unnest(s_line, s_from, s_to) with ordinality s(l, f, t, o)
    where s.f <> s.t
    order by s.o;
end;
$$;

-- ---- lines of a point ------------------------------------------------------------------
-- Every line within line_tol_m of the point's nearest distance, nearest first: chainage and
-- distance. C1 has passed, so the nearest line lies within c1_max_track_distance_m; a point
-- farther away than both limits together gives no row. app.track_nearest gives one line only.
create function app.track_candidates(p_geom_version text, p_lat double precision, p_lon double precision)
returns table (line_id text, m double precision, d double precision)
language plpgsql stable set search_path = ''
as $$
declare
  g extensions.geometry := app.point_2039(p_lat, p_lon);
  v_near double precision;
  v_tol double precision;
begin
  select (c.value->>'c1_max_track_distance_m')::double precision, (c.value->>'line_tol_m')::double precision
  into v_near, v_tol from app.config c where c.key = 'server_checks';
  return query
    select x.line_id, extensions.st_interpolatepoint(x.geom, g), x.d
    from (select t.line_id, t.geom, extensions.st_distance(t.geom, g) as d,
                 min(extensions.st_distance(t.geom, g)) over () as least_d
          from app.track t
          where t.geom_version = p_geom_version and extensions.st_dwithin(t.geom, g, v_near + v_tol)) x
    where x.d <= x.least_d + v_tol
    order by x.d, x.line_id;
end;
$$;

-- ---- derive ----------------------------------------------------------------------------
-- Fills the three relations for one version, in place of what they held.
create function app.derive_geometry(p_version text) returns void
language plpgsql set search_path = ''
as $$
declare
  fr jsonb := (select c.value from app.config c where c.key = 'filter_recheck');
  v_max_track double precision := (fr->>'f7_max_track_m')::double precision;
  v_max_open double precision := (fr->>'f7_max_open_m')::double precision;
  cnt int;
  e_from int[];
  e_to int[];
  e_len double precision[];
  dist double precision[];
  prev int[];
  done boolean[];
  cur int;
begin
  if not exists (select 1 from app.geom_versions g where g.geom_version = p_version) then
    raise exception 'derive_geometry: unknown geometry %', p_version;
  end if;
  if v_max_track is null or v_max_open is null then
    raise exception 'derive_geometry: filter_recheck has no F7 reach';
  end if;
  delete from app.station_near x where x.geom_version = p_version;
  delete from app.track_nodes x where x.geom_version = p_version;  -- and their distances

  insert into app.track_nodes (geom_version, node_id, line_id, m)
  select p_version, row_number() over (order by x.line_id, x.m), x.line_id, x.m
  from (
    select t.line_id, extensions.st_m(extensions.st_startpoint(t.geom)) as m from app.track t
      where t.geom_version = p_version
    union select t.line_id, extensions.st_m(extensions.st_endpoint(t.geom)) from app.track t
      where t.geom_version = p_version
    union select j.line_id, round((j.km * 1000)::numeric, 3)::double precision from app.junctions j
      where j.geom_version = p_version
    union select j.other_line_id, round((j.other_km * 1000)::numeric, 3)::double precision from app.junctions j
      where j.geom_version = p_version
  ) x;
  get diagnostics cnt = row_count;

  -- Edges, both ways: neighbours on a line, and the two points of a junction with length 0.
  with n as (
    select x.*, lead(x.node_id) over w as next_id, lead(x.m) over w as next_m
    from app.track_nodes x where x.geom_version = p_version
    window w as (partition by x.line_id order by x.m)
  ), e as (
    select n.node_id as a, n.next_id as b, n.next_m - n.m as len from n where n.next_id is not null
    union all
    select a.node_id, b.node_id, 0
    from app.junctions j
    join n a on a.line_id = j.line_id and a.m = round((j.km * 1000)::numeric, 3)::double precision
    join n b on b.line_id = j.other_line_id and b.m = round((j.other_km * 1000)::numeric, 3)::double precision
    where j.geom_version = p_version
  )
  select array_agg(x.a order by x.a, x.b), array_agg(x.b order by x.a, x.b), array_agg(x.len order by x.a, x.b)
  into e_from, e_to, e_len
  from (select a, b, len from e union all select b, a, len from e) x;

  -- One search (Dijkstra) from every node.
  for s in 1..cnt loop
    dist := array_fill(null::double precision, array[cnt]);
    prev := array_fill(null::int, array[cnt]);
    done := array_fill(false, array[cnt]);
    dist[s] := 0;
    loop
      cur := null;
      for i in 1..cnt loop
        if not done[i] and dist[i] is not null and (cur is null or dist[i] < dist[cur]) then
          cur := i;
        end if;
      end loop;
      exit when cur is null;
      done[cur] := true;
      for i in 1..coalesce(cardinality(e_from), 0) loop
        if e_from[i] = cur and (dist[e_to[i]] is null or dist[cur] + e_len[i] < dist[e_to[i]]) then
          dist[e_to[i]] := dist[cur] + e_len[i];
          prev[e_to[i]] := cur;
        end if;
      end loop;
    end loop;
    insert into app.track_node_dist
    select p_version, s, x.o, x.d, x.p, a.line_id, a.after_m, a.m, a.before_m, b.line_id, b.after_m, b.m, b.before_m
    from unnest(dist, prev) with ordinality x(d, p, o)
    join (select n.*, coalesce(lag(n.m) over w, '-infinity') as after_m, coalesce(lead(n.m) over w, 'infinity') as before_m
          from app.track_nodes n where n.geom_version = p_version
          window w as (partition by n.line_id order by n.m)) b on b.node_id = x.o
    join (select n.*, coalesce(lag(n.m) over w, '-infinity') as after_m, coalesce(lead(n.m) over w, 'infinity') as before_m
          from app.track_nodes n where n.geom_version = p_version
          window w as (partition by n.line_id order by n.m)) a on a.node_id = s
    where x.d is not null;
  end loop;

  -- Stations near an underground one: from an end of a zone of the station the shortest path
  -- to the underground station's point is within the reach of F7. The rows hold the ids of
  -- the geometry; a reader that merges stations (f6_same_place) merges both columns.
  insert into app.station_near (geom_version, station_id, target_id)
  select distinct p_version, z.station_id, u.station_id
  from app.stations u
  join app.station_lines ul on ul.geom_version = p_version and ul.station_id = u.station_id
  join app.station_lines z on z.geom_version = p_version and z.station_id <> u.station_id
  cross join lateral (values (z.zone_km_start * 1000), (z.zone_km_end * 1000)) e(m)
  cross join lateral (select app.track_step(p_version, z.line_id, e.m, ul.line_id, ul.km * 1000) as len) r
  where u.geom_version = p_version and u.underground and r.len <= v_max_track
    and (select coalesce(sum(p.open_m), 0)
         from app.track_path(p_version, z.line_id, e.m, ul.line_id, ul.km * 1000) p) <= v_max_open;
end;
$$;

-- ---- import ----------------------------------------------------------------------------
-- As in 20261221000300, and at the end the relations of the new version.
create or replace function app.import_geometry(
  p_manifest jsonb,
  p_lines jsonb,
  p_segments jsonb,
  p_stations jsonb,
  p_junctions jsonb,
  p_routes jsonb,
  p_underground jsonb
) returns void
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_version text := p_manifest->>'geom_version';
  v_count bigint;
  v_bad bigint;
begin
  if v_version is null then
    raise exception 'manifest has no geom_version';
  end if;

  insert into app.geom_versions (geom_version, source_url, replication_timestamp, license,
    attribution, counts, params, file_sha256, notes)
  values (
    v_version,
    p_manifest->'source'->>'url',
    (p_manifest->'source'->>'replication_timestamp')::timestamptz,
    p_manifest->>'license',
    p_manifest->>'attribution',
    p_manifest->'counts',
    p_manifest->'params',
    p_manifest->'sha256',
    coalesce(array(select jsonb_array_elements_text(p_manifest->'notes')), '{}')
  );

  -- Lines and their full resolution centerlines.
  insert into app.lines (geom_version, line_id, name_en, name_he, length_km)
  select v_version, f->'properties'->>'line_id', f->'properties'->>'name_en',
         f->'properties'->>'name_he', (f->'properties'->>'length_km')::double precision
  from jsonb_array_elements(p_lines->'features') f;

  insert into app.track (geom_version, line_id, geom, geom_4326, bridges_km)
  select v_version, f->'properties'->>'line_id',
    (select extensions.st_setsrid(extensions.st_makeline(array_agg(
              extensions.st_makepointm(
                extensions.st_x(extensions.st_transform(extensions.st_setsrid(extensions.st_makepoint(
                  (c.pt->>0)::double precision, (c.pt->>1)::double precision), 4326), 2039)),
                extensions.st_y(extensions.st_transform(extensions.st_setsrid(extensions.st_makepoint(
                  (c.pt->>0)::double precision, (c.pt->>1)::double precision), 4326), 2039)),
                (f->'properties'->'chainage_m'->>(c.ord::int - 1))::double precision)
              order by c.ord)), 2039)
       from jsonb_array_elements(f->'geometry'->'coordinates') with ordinality c(pt, ord)),
    extensions.st_setsrid(extensions.st_geomfromgeojson(f->'geometry'), 4326),
    coalesce(f->'properties'->'bridges_km', '[]'::jsonb)
  from jsonb_array_elements(p_lines->'features') f;

  insert into app.tunnels (geom_version, tunnel_id, line_id, km_start, km_end, length_m, portals)
  select v_version, t->>'id', f->'properties'->>'line_id', (t->>'km_start')::double precision,
         (t->>'km_end')::double precision, (t->>'length_m')::double precision, t->'portals'
  from jsonb_array_elements(p_lines->'features') f,
       jsonb_array_elements(f->'properties'->'tunnels') t;

  insert into app.segments (geom_version, segment_id, line_id, km_start, km_end, length_m,
    tunnel_share, geom_4326)
  select v_version, f->'properties'->>'segment_id', f->'properties'->>'line_id',
         (f->'properties'->>'km_start')::double precision,
         (f->'properties'->>'km_end')::double precision,
         (f->'properties'->>'length_m')::double precision,
         (f->'properties'->>'tunnel_share')::double precision,
         extensions.st_setsrid(extensions.st_geomfromgeojson(f->'geometry'), 4326)
  from jsonb_array_elements(p_segments->'features') f;

  insert into app.stations (geom_version, station_id, name_he, name_en, name_ar, osm,
    underground, geom_4326)
  select v_version, f->'properties'->>'station_id', f->'properties'->>'name_he',
         f->'properties'->>'name_en', f->'properties'->>'name_ar', f->'properties'->>'osm',
         (f->'properties'->>'underground')::boolean,
         extensions.st_setsrid(extensions.st_geomfromgeojson(f->'geometry'), 4326)
  from jsonb_array_elements(p_stations->'features') f;

  insert into app.station_lines (geom_version, station_id, line_id, km, offset_m,
    platform_km_start, platform_km_end, platform_source, zone_km_start, zone_km_end,
    zone_clipped, osm_tunnel_at_station)
  select v_version, f->'properties'->>'station_id', l->>'line_id',
         (l->>'km')::double precision, (l->>'offset_m')::double precision,
         (l->'platform_km'->>0)::double precision, (l->'platform_km'->>1)::double precision,
         l->>'platform_source',
         (l->'zone_km'->>0)::double precision, (l->'zone_km'->>1)::double precision,
         (l->>'zone_clipped')::boolean, (l->>'osm_tunnel_at_station')::boolean
  from jsonb_array_elements(p_stations->'features') f,
       jsonb_array_elements(f->'properties'->'lines') l;

  insert into app.junctions (geom_version, line_id, km, other_line_id, other_km, gap_m)
  select v_version, j->>'line_id', (j->>'km')::double precision, j->>'other_line_id',
         (j->>'other_km')::double precision, (j->>'gap_m')::double precision
  from jsonb_array_elements(p_junctions) j;

  insert into app.routes (geom_version, route_id, name_en, name_he, stops, length_km,
    nodes_off_lines)
  select v_version, r->>'id', r->>'name_en', r->>'name_he',
         array(select jsonb_array_elements_text(r->'stops')),
         (r->>'length_km')::double precision, (r->>'nodes_off_lines')::integer
  from jsonb_array_elements(p_routes) r;

  insert into app.route_parts (geom_version, route_id, part_idx, line_id, km_from, km_to)
  select v_version, r->>'id', (p.ord - 1)::smallint, p.part->>'line_id',
         (p.part->>'km_from')::double precision, (p.part->>'km_to')::double precision
  from jsonb_array_elements(p_routes) r,
       jsonb_array_elements(r->'parts') with ordinality p(part, ord);

  insert into app.underground_reach (geom_version, station_id, line_id, direction,
    first_portal_m, reach_m, open_m_within_reach, available_m)
  select v_version, u->>'station_id', u->>'line_id', d->>'direction',
         (d->>'first_portal_m')::double precision, (d->>'reach_m')::double precision,
         (d->>'open_m_within_reach')::double precision, (d->>'available_m')::double precision
  from jsonb_array_elements(p_underground) u,
       jsonb_array_elements(u->'directions') d;

  -- Counts must equal the manifest.
  select count(*) into v_count from app.lines where geom_version = v_version;
  if v_count <> (p_manifest->'counts'->>'lines')::bigint then
    raise exception 'line count % differs from manifest', v_count;
  end if;
  select count(*) into v_count from app.segments where geom_version = v_version;
  if v_count <> (p_manifest->'counts'->>'segments')::bigint then
    raise exception 'segment count % differs from manifest', v_count;
  end if;
  select count(*) into v_count from app.stations where geom_version = v_version;
  if v_count <> (p_manifest->'counts'->>'stations')::bigint then
    raise exception 'station count % differs from manifest', v_count;
  end if;
  select count(*) into v_count from app.tunnels where geom_version = v_version;
  if v_count <> (p_manifest->'counts'->>'tunnels')::bigint then
    raise exception 'tunnel count % differs from manifest', v_count;
  end if;
  select count(*) into v_count from app.routes where geom_version = v_version;
  if v_count <> (p_manifest->'counts'->>'routes')::bigint then
    raise exception 'route count % differs from manifest', v_count;
  end if;

  -- The chainage of each line must match its EPSG:2039 length here and the stated
  -- length_km: W02 measured in the same grid, so they agree to well under a metre.
  select count(*) into v_bad
  from app.track t join app.lines l using (geom_version, line_id)
  where t.geom_version = v_version
    and (abs(extensions.st_m(extensions.st_endpoint(t.geom)) - extensions.st_length(t.geom)) > 1.0
      or abs(extensions.st_m(extensions.st_endpoint(t.geom)) - l.length_km * 1000) > 1.0
      or extensions.st_m(extensions.st_startpoint(t.geom)) is distinct from 0);
  if v_bad > 0 then
    raise exception '% lines have chainage that does not match their length', v_bad;
  end if;

  -- Station positions lie on their lines.
  select count(*) into v_bad
  from app.station_lines s join app.lines l using (geom_version, line_id)
  where s.geom_version = v_version and (s.km < 0 or s.km > l.length_km + 0.001);
  if v_bad > 0 then
    raise exception '% station positions lie outside their line', v_bad;
  end if;

  -- The relations of the server re-check (W0025).
  perform app.derive_geometry(v_version);
end;
$$;

-- ---- closed ----------------------------------------------------------------------------
do $$
declare
  r record;
begin
  for r in select t from unnest(array['app.track_nodes', 'app.track_node_dist', 'app.station_near']) t loop
    execute format('alter table %s enable row level security', r.t);
    execute format('revoke all on %s from public, anon, authenticated, service_role, exporter', r.t);
  end loop;
  for r in select p.oid::regprocedure as fn from pg_proc p where p.pronamespace = 'app'::regnamespace loop
    execute format('revoke all on function %s from public, anon, authenticated, service_role, exporter', r.fn);
  end loop;
end
$$;
