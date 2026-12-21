-- W05 S2: exporter reads the public views, and the views carry no server-only column
-- (plan section 2: no lat/lon, no cell_id, no device or build field beside a ride).
-- The column rules run over every view in api, so they also guard W24's ride views.
-- Three layers (W05 fix round, review finding 2): output names, the exact pinned column
-- list, and the base columns each view reads (pg_depend), so an alias cannot hide a
-- private column.
begin;
create extension if not exists pgtap with schema extensions;
select plan(17);

-- Columns that must never appear in a public view. Device and build fields reach the
-- public only through field_stats tables, which W24 builds with other column names.
select is_empty($$
  select c.relname, a.attname
  from pg_class c join pg_attribute a on a.attrelid = c.oid
  where c.relnamespace = 'api'::regnamespace and a.attnum > 0 and not a.attisdropped
    and a.attname in ('lat', 'lon', 'cell_id', 'cell_ids', 'secret_hash', 'ride_secret',
      'received_date', 'open_until', 'content_hash', 'started_hour', 'attestation_token',
      'device_maker', 'device_model', 'os_version', 'app_version', 'operator_mccmnc',
      'operator_name', 'sim_mccmnc', 'roaming', 'multi_sim', 'budget_profile',
      'filter_version', 'key', 'key_hash', 'staged_on', 'published_on')
$$, 'no api view has a server-only column');

select set_eq($$ select c.relname::text from pg_class c where c.relnamespace = 'api'::regnamespace $$,
  array['geom_versions_public', 'lines_public', 'tunnels_public', 'segments_public',
        'stations_public', 'station_lines_public', 'routes_public', 'route_parts_public'],
  'api holds the W05 geometry views (W24 adds the ride views)');

-- The exact output of every api view: name, column and type. A new or renamed column
-- fails here and gets a review. W24 adds its ride views to this list.
create temp table public_columns (view text, col text, type text) on commit drop;
insert into public_columns values
('geom_versions_public', 'geom_version', 'text'),
('geom_versions_public', 'source_url', 'text'),
('geom_versions_public', 'replication_timestamp', 'timestamp with time zone'),
('geom_versions_public', 'license', 'text'),
('geom_versions_public', 'attribution', 'text'),
('geom_versions_public', 'counts', 'jsonb'),
('geom_versions_public', 'notes', 'text[]'),
('lines_public', 'geom_version', 'text'),
('lines_public', 'line_id', 'text'),
('lines_public', 'name_en', 'text'),
('lines_public', 'name_he', 'text'),
('lines_public', 'length_km', 'double precision'),
('lines_public', 'bridges_km', 'jsonb'),
('lines_public', 'geojson', 'text'),
('route_parts_public', 'geom_version', 'text'),
('route_parts_public', 'route_id', 'text'),
('route_parts_public', 'part_idx', 'smallint'),
('route_parts_public', 'line_id', 'text'),
('route_parts_public', 'km_from', 'double precision'),
('route_parts_public', 'km_to', 'double precision'),
('routes_public', 'geom_version', 'text'),
('routes_public', 'route_id', 'text'),
('routes_public', 'name_en', 'text'),
('routes_public', 'name_he', 'text'),
('routes_public', 'stops', 'text[]'),
('routes_public', 'length_km', 'double precision'),
('segments_public', 'geom_version', 'text'),
('segments_public', 'segment_id', 'text'),
('segments_public', 'line_id', 'text'),
('segments_public', 'km_start', 'double precision'),
('segments_public', 'km_end', 'double precision'),
('segments_public', 'length_m', 'double precision'),
('segments_public', 'tunnel_share', 'double precision'),
('segments_public', 'geojson', 'text'),
('station_lines_public', 'geom_version', 'text'),
('station_lines_public', 'station_id', 'text'),
('station_lines_public', 'line_id', 'text'),
('station_lines_public', 'km', 'double precision'),
('station_lines_public', 'platform_km_start', 'double precision'),
('station_lines_public', 'platform_km_end', 'double precision'),
('station_lines_public', 'zone_km_start', 'double precision'),
('station_lines_public', 'zone_km_end', 'double precision'),
('station_lines_public', 'zone_clipped', 'boolean'),
('stations_public', 'geom_version', 'text'),
('stations_public', 'station_id', 'text'),
('stations_public', 'name_he', 'text'),
('stations_public', 'name_en', 'text'),
('stations_public', 'name_ar', 'text'),
('stations_public', 'osm', 'text'),
('stations_public', 'underground', 'boolean'),
('stations_public', 'geojson', 'text'),
('tunnels_public', 'geom_version', 'text'),
('tunnels_public', 'tunnel_id', 'text'),
('tunnels_public', 'line_id', 'text'),
('tunnels_public', 'km_start', 'double precision'),
('tunnels_public', 'km_end', 'double precision'),
('tunnels_public', 'length_m', 'double precision'),
('tunnels_public', 'portals', 'jsonb');

select set_eq($$
  select c.relname::text, a.attname::text, format_type(a.atttypid, a.atttypmod)
  from pg_class c join pg_attribute a on a.attrelid = c.oid
  where c.relnamespace = 'api'::regnamespace and a.attnum > 0 and not a.attisdropped
$$, $$ select view, col, type from public_columns $$,
  'every api view has exactly its pinned columns and types');

-- What each api view reads, from the dependencies of its rewrite rule. Postgres records
-- every column a view references (select list, joins, WHERE), so an alias such as
-- `s.lat as km_start` still shows up as app.samples.lat.
create temp view view_reads as
select v.relname::text as view, d.refobjid::regclass::text as rel,
       coalesce(a.attname::text, '') as col
from pg_class v
join pg_rewrite rw on rw.ev_class = v.oid
join pg_depend d on d.classid = 'pg_rewrite'::regclass and d.objid = rw.oid
                and d.refclassid = 'pg_class'::regclass and d.refobjid <> v.oid
left join pg_attribute a on a.attrelid = d.refobjid and a.attnum = d.refobjsubid and d.refobjsubid > 0
where v.relnamespace = 'api'::regnamespace;

-- Base columns that no public view may read at all, not even in a filter.
select is_empty($$
  select view, rel, col from view_reads
  where (rel, col) in (('app.samples', 'lat'), ('app.samples', 'lon'), ('app.samples', 'cell_id'),
    ('app.ride_segments', 'cell_ids'), ('app.ride_events', 'from_value'),
    ('app.ride_events', 'to_value'), ('app.rides', 'secret_hash'),
    ('app.rides', 'attestation_token'), ('app.rides', 'open_until'),
    ('app.rides', 'content_hash'))
$$, 'no api view reads lat, lon, cell IDs, event values, the secret hash, the token or open_until');

-- Control tables never feed a public view.
select is_empty($$
  select distinct view, rel from view_reads
  where rel in ('app.rate_limits', 'app.limiter_keys', 'app.ingest_counters',
                'app.ride_stubs', 'app.ride_chunks')
$$, 'no api view reads a control table');

-- The tables the views may read today: geometry only. W24 adds its ride tables here,
-- each with a review of the columns its view reads.
select is_empty($$
  select distinct view, rel from view_reads
  where rel not in ('app.geom_versions', 'app.lines', 'app.track', 'app.tunnels',
                    'app.segments', 'app.stations', 'app.station_lines', 'app.routes',
                    'app.route_parts')
$$, 'api views read only the geometry tables (W24 adds the ride tables)');

-- A function in a view could read a private column out of sight of pg_depend. Views may
-- call only built-in functions and extension functions (PostGIS), never one of ours.
select is_empty($$
  select distinct v.relname, d.refobjid::regprocedure
  from pg_class v
  join pg_rewrite rw on rw.ev_class = v.oid
  join pg_depend d on d.classid = 'pg_rewrite'::regclass and d.objid = rw.oid
                  and d.refclassid = 'pg_proc'::regclass
  join pg_proc p on p.oid = d.refobjid
  where v.relnamespace = 'api'::regnamespace
    and p.pronamespace <> 'pg_catalog'::regnamespace
    and not exists (select 1 from pg_depend e where e.classid = 'pg_proc'::regclass
                    and e.objid = p.oid and e.deptype = 'e')
$$, 'api views call only built-in and extension functions');

-- try(sql) runs one statement as the current role and returns its SQLSTATE, or 'ok'.
create function pg_temp.try(sql text) returns text language plpgsql as $f$
begin
  execute sql;
  return 'ok';
exception when others then
  return sqlstate;
end;
$f$;
grant execute on function pg_temp.try(text) to exporter;

-- exporter has no USAGE on schema extensions, where pgTAP lives, so it records what it
-- sees in temp tables and the checks run after RESET ROLE.
create temp table seen (what text, n bigint, txt text) on commit drop;
grant insert on seen to exporter;

grant exporter to postgres with inherit false, set true;
set local role exporter;
insert into seen select 'geom_versions', count(*), max(attribution) from api.geom_versions_public where geom_version = '2026-12-20.1';
insert into seen select 'lines', count(*), null from api.lines_public where geom_version = '2026-12-20.1';
insert into seen select 'segments', count(*), null from api.segments_public where geom_version = '2026-12-20.1';
insert into seen select 'stations', count(*), null from api.stations_public where geom_version = '2026-12-20.1';
insert into seen select 'tunnels', count(*), null from api.tunnels_public where geom_version = '2026-12-20.1';
insert into seen select 'routes', count(*), null from api.routes_public where geom_version = '2026-12-20.1';
insert into seen select 'line_types', count(*), string_agg(distinct (geojson::jsonb)->>'type', ',') from api.lines_public;
insert into seen select 'read_base', null, pg_temp.try('select * from app.lines');
insert into seen select 'write_view', null, pg_temp.try($q$insert into api.tunnels_public
  (geom_version, tunnel_id, line_id, km_start, km_end, length_m, portals)
  values ('2026-12-20.1', 'x', 'coast', 1, 2, 1000, '[]')$q$);
reset role;

select is((select n from seen where what = 'geom_versions')::int, 1, 'exporter reads api.geom_versions_public');
select is((select n from seen where what = 'lines')::int, 16, 'exporter reads 16 lines');
select is((select n from seen where what = 'segments')::int, 627, 'exporter reads 627 segments');
select is((select n from seen where what = 'stations')::int, 70, 'exporter reads 70 stations');
select is((select n from seen where what = 'tunnels')::int, 23, 'exporter reads 23 tunnels');
select is((select n from seen where what = 'routes')::int, 10, 'exporter reads 10 routes');
select is((select txt from seen where what = 'line_types'), 'LineString', 'line geometry comes out as GeoJSON LineStrings');
select ok((select txt from seen where what = 'geom_versions') like '%OpenStreetMap contributors%',
          'the ODbL credit travels with the geometry');
select is((select txt from seen where what = 'read_base'), '42501', 'exporter cannot read the base table behind a view');
select is((select txt from seen where what = 'write_view'), '42501', 'exporter cannot write through an updatable api view');

select * from finish();
rollback;
