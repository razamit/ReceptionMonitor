-- W0025 S4: the geometry relations of the server re-check (migration
-- 20261223300000_w0025_geometry_relations.sql; docs/plans/2026-12-23-server-recheck.md,
-- section 3): the track nodes and their distances, the stations near an underground one,
-- the path between two positions and every line that a point may lie on. The comparison
-- with the reference model is supabase/harness/run_privacy_fixtures.py near.
begin;
create extension if not exists pgtap with schema extensions;
select plan(40);

-- ---- nodes and distances ---------------------------------------------------------------
select set_eq($$ select geom_version, line_id, m from app.track_nodes $$, $$
  select geom_version, line_id, extensions.st_m(extensions.st_startpoint(geom)) from app.track
  union select geom_version, line_id, extensions.st_m(extensions.st_endpoint(geom)) from app.track
  union select geom_version, line_id, round((km * 1000)::numeric, 3)::double precision from app.junctions
  union select geom_version, other_line_id, round((other_km * 1000)::numeric, 3)::double precision from app.junctions
$$, 'the nodes are the line ends and the points of the junctions, for every version');
select set_eq($$ select geom_version, count(*) from app.track_node_dist group by 1 $$,
  $$ select g.geom_version, (select count(*) * count(*) from app.track_nodes n where n.geom_version = g.geom_version)
     from app.geom_versions g $$,
  'every version has a distance from every node to every node, so no line is out of reach');
select cmp_ok((select max(c) from (select count(*) c from app.track_nodes group by geom_version) x), '<=', 78::bigint,
  'at most 78 nodes per version');
select is_empty($$
  select * from app.track_node_dist a join app.track_node_dist b
    on b.geom_version = a.geom_version and b.from_node = a.to_node and b.to_node = a.from_node
  where abs(a.length_m - b.length_m) > 1e-6
     or (a.from_node = a.to_node) <> (a.prev_node is null) or (a.from_node = a.to_node and a.length_m <> 0)
$$, 'distances are the same both ways, and only a node itself has no node before it');

-- ---- track_step against the search it replaces -----------------------------------------
-- The body of app.track_step as migration 20261222100200 had it.
create function pg_temp.old_step(p_geom_version text, p_line_a text, p_m_a double precision,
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

-- 200 pairs over all versions; every fourth pair starts at a node, every fifth ends at one.
create temp table pairs as
with r as (
  select k, (array['2026-12-20.1', '2026-12-20.2', '2026-12-20.3'])[1 + k % 3] as v,
         array(select (('x' || substr(md5('w0025 ' || k || ' ' || i), 1, 8))::bit(32)::bigint) / 4294967296.0::double precision
               from generate_series(1, 4) i) as u
  from generate_series(1, 200) k
), pos as (
  select r.k, r.v, s.side, l.line_id,
         case when (s.side = 1 and r.k % 4 = 0) or (s.side = 2 and r.k % 5 = 0)
           then (select n.m from app.track_nodes n where n.geom_version = r.v and n.line_id = l.line_id
                 order by md5(r.k || ' ' || n.m) limit 1)
           else r.u[s.side + 2] * l.length_km * 1000 end as m
  from r cross join (values (1), (2)) s(side)
  cross join lateral (select x.line_id, x.length_km from app.lines x where x.geom_version = r.v
                      order by x.line_id offset floor(r.u[s.side] * 16)::int limit 1) l
)
select a.k, a.v, a.line_id as line_a, a.m as m_a, b.line_id as line_b, b.m as m_b
from pos a join pos b on b.k = a.k and b.side = 2 where a.side = 1;

select ok((select count(*) = 200 and count(*) filter (where line_a <> line_b) > 150 from pairs),
  'there are 200 pairs, most of them on two lines');
select is_empty($$
  select * from pairs p
  where abs(app.track_step(p.v, p.line_a, p.m_a, p.line_b, p.m_b)
            - pg_temp.old_step(p.v, p.line_a, p.m_a, p.line_b, p.m_b)) < 1e-6 is not true
$$, 'track_step equals the old search on every pair');
select is(app.track_step('2026-12-20.3', 'coast', 500, 'coast', 1200.5), 700.5::double precision,
  'on one line the step is the difference of the chainages');
select is(app.track_step('2026-12-20.3', 'coast', 500, 'no-such-line', 0), null,
  'a line that the version lacks gives null, which every caller refuses');
select ok(abs(app.track_step('2026-12-20.3', 'east', 42467, 'petah-tikva', 100) - 33) < 1e-6
          and abs(app.track_step('2026-12-20.3', 'petah-tikva', 100, 'east', 42467) - 33) < 1e-6,
  'a position up to 1 m past the last node of its line still has a way to the others');

-- ---- track_path ------------------------------------------------------------------------
create function pg_temp.path_text(v text, la text, ma double precision, lb text, mb double precision)
returns text language sql as $$
  select string_agg(p.line_id || ' ' || round(p.m_from::numeric, 1) || '-' || round(p.m_to::numeric, 1), ', ' order by p.ord)
  from app.track_path(v, la, ma, lb, mb) p $$;

select is(pg_temp.path_text('2026-12-20.3', 'coast', 119000, 'a1', 53899),
  'coast 119000.0-120612.0, ayalon 0.0-5786.0, a1 0.0-53899.0', 'the path from the coast line to Navon');
select is(pg_temp.path_text('2026-12-20.1', 'coast', 119000, 'a1', 53899),
  'coast 119000.0-120612.0, ayalon 0.0-32956.0, rehovot 20312.0-0.0, south 755.0-0.0, lod 9443.0-0.0, a1 6814.0-53899.0',
  'the same without the junction that 2026-12-20.1 missed: another version, another path');
select is(pg_temp.path_text('2026-12-20.3', 'a1', 53899, 'coast', 119000),
  'a1 53899.0-0.0, ayalon 5786.0-0.0, coast 120612.0-119000.0', 'the way back is the same path in reverse');
select is(pg_temp.path_text('2026-12-20.3', 'coast', 900, 'coast', 400), 'coast 900.0-400.0',
  'on one line the path is one stretch');
select is_empty($$ select * from app.track_path('2026-12-20.3', 'coast', 900, 'coast', 900) $$,
  'a path without length has no stretch');
select is_empty($$ select * from app.track_path('2026-12-20.3', 'coast', 120612, 'ayalon', 0) $$,
  'nor has the step over a junction');
select is_empty($$ select * from app.track_path('2026-12-20.3', 'coast', 500, 'no-such-line', 0) $$,
  'a line that the version lacks gives no stretch');
select is_empty($$
  select p.k, p.v from pairs p
  where abs(coalesce((select sum(abs(x.m_to - x.m_from)) from app.track_path(p.v, p.line_a, p.m_a, p.line_b, p.m_b) x), 0)
            - app.track_step(p.v, p.line_a, p.m_a, p.line_b, p.m_b)) < 1e-6 is not true
$$, 'the stretches of a path add up to track_step on every pair');
select is_empty($$
  with s as (
    select p.*, x.*, lead(x.ord) over w as next_ord, lead(x.line_id) over w as next_line, lead(x.m_from) over w as next_from,
           lag(x.ord) over w as last_ord
    from pairs p, lateral app.track_path(p.v, p.line_a, p.m_a, p.line_b, p.m_b) x
    window w as (partition by p.k order by x.ord)
  )
  select * from s
  where m_from = m_to
     or (last_ord is null and app.track_step(v, line_a, m_a, line_id, m_from) > 1e-6)
     or (next_ord is null and app.track_step(v, line_id, m_to, line_b, m_b) > 1e-6)
     or (next_ord is not null and (next_line = line_id or next_ord <> ord + 1
                                   or app.track_step(v, line_id, m_to, next_line, next_from) > 1e-6))
$$, 'every path starts at the first position, ends at the second, and joins its stretches at junctions');

-- Open metres: the stretch less the tunnel ranges. The server's ranges are in whole metres, the
-- phone's in 0.1 m; on this path, with 24 tunnel ends, the phone gets 40,394.7.
select ok((select abs(sum(p.open_m) - 40397) < 0.01 from app.track_path('2026-12-20.3', 'coast', 119000, 'a1', 53899) p),
  'the open length of the path to Navon leaves out the tunnels');
select ok((select abs(p.open_m - (1000 - 81 - 221)) < 0.01 from app.track_path('2026-12-20.3', 'a1', 24500, 'a1', 23500) p),
  'a stretch against the chainage over one tunnel that ends inside another leaves out both parts');

-- The zone of another station on the way (rule A3), shrunk by 3 m as the rule does.
create function pg_temp.zones(v text, la text, ma double precision, lb text, mb double precision, target text)
returns text[] language sql as $$
  select coalesce(array_agg(distinct sl.station_id order by sl.station_id), '{}')
  from app.track_path(v, la, ma, lb, mb) p
  join app.station_lines sl on sl.geom_version = v and sl.line_id = p.line_id and sl.station_id <> target
   and greatest(least(p.m_from, p.m_to), sl.zone_km_start * 1000 + 3) <= least(greatest(p.m_from, p.m_to), sl.zone_km_end * 1000 - 3)
$$;
select is(pg_temp.zones('2026-12-20.3', 'modiin', 100, 'a1', 53899, 'jerusalem-navon'), '{}'::text[],
  'a run from the Modiin branch to Navon meets no other zone');
select is(pg_temp.zones('2026-12-20.3', 'a1', 9000, 'a1', 53899, 'jerusalem-navon'), array['ben-gurion-airport'],
  'one from before the airport passes the airport');
select is(pg_temp.zones('2026-12-20.3', 'a1', 23000, 'modiin', 6913, 'modiin-center'), array['paatei-modiin'],
  'one over the junction to Modiin Center passes Paatei Modiin');

-- ---- station_near ----------------------------------------------------------------------
select set_eq($$ select geom_version, station_id, target_id from app.station_near $$,
  $$ select geom_version, 'paatei-modiin'::text as station_id, 'modiin-center'::text as target_id from app.geom_versions $$,
  'the only station near an underground one is Paatei Modiin, near Modiin Center, in every version');
select is((select count(*)::int from app.geom_versions), 3, 'three versions were looked at');

-- ---- derive_geometry -------------------------------------------------------------------
create temp table before_nodes as select * from app.track_nodes;
create temp table before_dist as select * from app.track_node_dist;
update app.track_node_dist set length_m = length_m + 7 where geom_version = '2026-12-20.3';
delete from app.station_near;
select app.derive_geometry('2026-12-20.3');
select set_eq('select * from app.track_nodes', 'select * from before_nodes', 'deriving a version again gives the same nodes');
select set_eq('select * from app.track_node_dist', 'select * from before_dist', 'and the same distances');
select set_eq('select geom_version, station_id from app.station_near', $$ values ('2026-12-20.3', 'paatei-modiin') $$,
  'only the version asked for is derived');
-- The zone of Paatei Modiin ends 4,398 m before Modiin Center, 2,468 m of them open.
create function pg_temp.near_with(field text, metres int) returns int language plpgsql as $$
begin
  update app.config set value = jsonb_set(value, array[field], to_jsonb(metres)) where key = 'filter_recheck';
  perform app.derive_geometry('2026-12-20.3');
  update app.config set value = jsonb_set(value, array[field], to_jsonb(case field when 'f7_max_open_m' then 3000 else 20000 end))
  where key = 'filter_recheck';
  return (select count(*) from app.station_near where geom_version = '2026-12-20.3');
end $$;
select results_eq($$ select pg_temp.near_with('f7_max_track_m', 4397), pg_temp.near_with('f7_max_track_m', 4399) $$, 'values (0, 1)',
  'f7_max_track_m decides what is near, from the nearer end of the zone');
select results_eq($$ select pg_temp.near_with('f7_max_open_m', 2467), pg_temp.near_with('f7_max_open_m', 2469) $$, 'values (0, 1)',
  'so does f7_max_open_m, over the open metres only');
select throws_ok($$ do $d$ begin
    update app.config set value = value - 'f7_max_open_m' where key = 'filter_recheck';
    perform app.derive_geometry('2026-12-20.3');
  end $d$ $$, 'P0001', 'derive_geometry: filter_recheck has no F7 reach',
  'a missing limit raises, it does not leave the relation empty');
select throws_ok($$ select app.derive_geometry('2026-12-20.9') $$, 'P0001',
  'derive_geometry: unknown geometry 2026-12-20.9', 'so does a version that is not imported');

-- A new version is derived by its import: line x (1 km, all tunnel) with an underground
-- station, line y (2 km) from its end, with a station whose zone ends 900 m from the junction.
create function pg_temp.pt(x double precision, y double precision) returns jsonb language sql as $$
  select jsonb_build_array(extensions.st_x(g), extensions.st_y(g))
  from (select extensions.st_transform(extensions.st_setsrid(extensions.st_makepoint(x, y), 2039), 4326) as g) p $$;
select lives_ok($t$ select app.import_geometry(
  '{"geom_version": "2030-01-01.1", "source": {"url": "x", "replication_timestamp": "2030-01-01T00:00:00Z"}, "license": "x",
    "attribution": "x", "params": {}, "sha256": {}, "notes": [],
    "counts": {"lines": 2, "segments": 0, "stations": 2, "tunnels": 1, "routes": 0}}',
  jsonb_build_object('features', jsonb_build_array(
    jsonb_build_object('properties', '{"line_id": "x", "name_en": "x", "name_he": "x", "length_km": 1, "chainage_m": [0, 1000],
        "tunnels": [{"id": "x-1", "km_start": 0, "km_end": 1, "length_m": 1000, "portals": []}]}'::jsonb,
      'geometry', jsonb_build_object('type', 'LineString', 'coordinates',
        jsonb_build_array(pg_temp.pt(180000, 660000), pg_temp.pt(181000, 660000)))),
    jsonb_build_object('properties', '{"line_id": "y", "name_en": "y", "name_he": "y", "length_km": 2, "chainage_m": [0, 2000],
        "tunnels": []}'::jsonb,
      'geometry', jsonb_build_object('type', 'LineString', 'coordinates',
        jsonb_build_array(pg_temp.pt(181000, 660000), pg_temp.pt(181000, 662000)))))),
  '{"features": []}',
  jsonb_build_object('features', jsonb_build_array(
    jsonb_build_object('properties', '{"station_id": "under", "name_he": "x", "name_en": "x", "underground": true, "lines": [{"line_id": "x",
        "km": 0.5, "offset_m": 0, "platform_km": [0.4, 0.6], "platform_source": "x", "zone_km": [0.3, 0.7], "zone_clipped": false,
        "osm_tunnel_at_station": true}]}'::jsonb,
      'geometry', jsonb_build_object('type', 'Point', 'coordinates', pg_temp.pt(180500, 660000))),
    jsonb_build_object('properties', '{"station_id": "open", "name_he": "x", "name_en": "x", "underground": false, "lines": [{"line_id": "y",
        "km": 1.2, "offset_m": 0, "platform_km": [1.1, 1.3], "platform_source": "x", "zone_km": [0.9, 1.5], "zone_clipped": false,
        "osm_tunnel_at_station": false}]}'::jsonb,
      'geometry', jsonb_build_object('type', 'Point', 'coordinates', pg_temp.pt(181000, 661200))))),
  '[{"line_id": "y", "km": 0, "other_line_id": "x", "other_km": 1, "gap_m": 0}]', '[]', '[]') $t$, 'a small new version is imported');
select ok((select count(*) = 4 from app.track_nodes where geom_version = '2030-01-01.1')
          and app.track_step('2030-01-01.1', 'x', 500, 'y', 1200) = 1700, 'the import derived its nodes and distances');
select results_eq($$ select station_id, target_id from app.station_near where geom_version = '2030-01-01.1' $$,
  $$ values ('open', 'under') $$, 'and the stations near its underground one, which are asked from there only');

-- ---- track_candidates ------------------------------------------------------------------
create function pg_temp.kept(la text, ma double precision, v text default '2026-12-20.3') returns text language sql as $$
  select string_agg(c.line_id || ' ' || round(c.m::numeric), ', ' order by c.d)
  from (select extensions.st_transform(extensions.st_setsrid(app.track_point(v, la, ma), 2039), 4326) as p) g,
       lateral app.track_candidates(v, extensions.st_y(g.p), extensions.st_x(g.p)) c $$;
select is(pg_temp.kept('ayalon', 6188), 'ayalon 6188, a1 404', 'both lines beside each other at km 6.188 of ayalon are kept');
select is(pg_temp.kept('coast', 50000), 'coast 50000', 'elsewhere a point has one line');
update app.config set value = jsonb_set(value, '{line_tol_m}', '0.1') where key = 'server_checks';
select is(pg_temp.kept('ayalon', 6188), 'ayalon 6188', 'line_tol_m decides how much farther a kept line may be');
update app.config set value = jsonb_set(value, '{line_tol_m}', '4') where key = 'server_checks';
select is_empty($$ select * from app.track_candidates('2026-12-20.3', 31.5, 34.3) $$, 'a point far from every line has none');

-- ---- closed ----------------------------------------------------------------------------
select is_empty($$
  select r.role, t.rel, p.priv
  from (values ('anon'::name), ('authenticated'), ('service_role'), ('exporter')) r(role)
  cross join (values ('app.track_nodes'), ('app.track_node_dist'), ('app.station_near')) t(rel)
  cross join unnest(array['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER', 'MAINTAIN']) p(priv)
  where has_table_privilege(r.role, t.rel, p.priv)
$$, 'the three tables are closed to every role');

select * from finish();
rollback;
