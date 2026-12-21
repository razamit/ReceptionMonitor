-- W05 S2: exporter reads the public views, and the views carry no server-only column
-- (plan section 2: no lat/lon, no cell_id, no device or build field beside a ride).
-- The column rule runs over every view in api, so it also guards W24's ride views.
begin;
create extension if not exists pgtap with schema extensions;
select plan(12);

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
