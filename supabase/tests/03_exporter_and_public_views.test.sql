-- W05 S2: exporter reads the public views, and the views carry no server-only column
-- (plan section 2: no lat/lon, no cell_id, no device or build field beside a ride).
-- The column rules run over every view in api, so they also guard W24's ride views.
-- Three layers (W05 fix round, review finding 2): output names, the exact pinned column
-- list, and the base columns each view reads (pg_depend), so an alias cannot hide a
-- private column.
begin;
create extension if not exists pgtap with schema extensions;
select plan(22);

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
        'stations_public', 'station_lines_public', 'routes_public', 'route_parts_public',
        'rides_public', 'samples_public', 'ride_events_public', 'segment_stats_public',
        'route_stats_public', 'field_stats_public', 'deletions_public', 'releases_public'],
  'api holds the W05 geometry views and the W24 ride and statistics views');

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
('tunnels_public', 'portals', 'jsonb'),
-- W24 (reviewed: the public ride record of plan section 4, the public sample fields of
-- section 2 without lat, lon and cell_id, events without values, the statistics)
('deletions_public', 'ride_id', 'uuid'),
('field_stats_public', 'field', 'text'),
('field_stats_public', 'value', 'text'),
('field_stats_public', 'ride_count', 'integer'),
('field_stats_public', 'latency_med', 'real'),
('field_stats_public', 'down_kbps_med', 'real'),
('field_stats_public', 'up_kbps_med', 'real'),
('field_stats_public', 'rsrp_med', 'real'),
('field_stats_public', 'sinr_med', 'real'),
('releases_public', 'batch', 'text'),
('releases_public', 'released_on', 'date'),
('ride_events_public', 'ride_id', 'uuid'),
('ride_events_public', 'idx', 'smallint'),
('ride_events_public', 'kind', 'text'),
('ride_events_public', 't_offset_s', 'integer'),
('ride_events_public', 'duration_s', 'integer'),
('ride_events_public', 'line_id', 'text'),
('ride_events_public', 'track_km', 'double precision'),
('ride_events_public', 'segment_id', 'text'),
('rides_public', 'ride_id', 'uuid'),
('rides_public', 'route_id', 'text'),
('rides_public', 'line_ids', 'text[]'),
('rides_public', 'from_station', 'text'),
('rides_public', 'to_station', 'text'),
('rides_public', 'period', 'text'),
('rides_public', 'day_part', 'text'),
('rides_public', 'network_group', 'text'),
('rides_public', 'platform', 'text'),
('rides_public', 'trust', 'text'),
('rides_public', 'schema_version', 'smallint'),
('rides_public', 'geom_version', 'text'),
('rides_public', 'duration_s', 'integer'),
('rides_public', 'sample_count', 'integer'),
('rides_public', 'test_bytes_down', 'bigint'),
('rides_public', 'test_bytes_up', 'bigint'),
('route_stats_public', 'route_id', 'text'),
('route_stats_public', 'period', 'text'),
('route_stats_public', 'network_group', 'text'),
('route_stats_public', 'platform', 'text'),
('route_stats_public', 'trust_level', 'text'),
('route_stats_public', 'metric', 'text'),
('route_stats_public', 'ride_count', 'integer'),
('route_stats_public', 'p50', 'real'),
('samples_public', 'ride_id', 'uuid'),
('samples_public', 'idx', 'smallint'),
('samples_public', 't_offset_s', 'integer'),
('samples_public', 'line_id', 'text'),
('samples_public', 'track_km', 'double precision'),
('samples_public', 'segment_id', 'text'),
('samples_public', 'loc_source', 'text'),
('samples_public', 'accuracy_m', 'real'),
('samples_public', 'speed_mps', 'real'),
('samples_public', 'rat', 'text'),
('samples_public', 'in_service', 'boolean'),
('samples_public', 'data_state', 'text'),
('samples_public', 'transport', 'text'),
('samples_public', 'display_override', 'text'),
('samples_public', 'rsrp', 'smallint'),
('samples_public', 'rsrq', 'smallint'),
('samples_public', 'rssi', 'smallint'),
('samples_public', 'sinr', 'smallint'),
('samples_public', 'cqi', 'smallint'),
('samples_public', 'timing_advance', 'smallint'),
('samples_public', 'nr_ss_rsrp', 'smallint'),
('samples_public', 'nr_ss_rsrq', 'smallint'),
('samples_public', 'nr_ss_sinr', 'smallint'),
('samples_public', 'pci', 'smallint'),
('samples_public', 'tac', 'integer'),
('samples_public', 'arfcn', 'integer'),
('samples_public', 'band', 'smallint'),
('samples_public', 'bandwidth_khz', 'integer'),
('samples_public', 'neighbour_count', 'smallint'),
('samples_public', 'cell_info_age_ms', 'integer'),
('samples_public', 'latency_ms', 'real'),
('samples_public', 'probe_ok', 'boolean'),
('samples_public', 'probe_err', 'text'),
('samples_public', 'conn_reused', 'boolean'),
('samples_public', 'connect_ms', 'real'),
('samples_public', 'colo', 'text'),
('samples_public', 'asn_group', 'text'),
('samples_public', 'down_kbps', 'real'),
('samples_public', 'down_bytes', 'integer'),
('samples_public', 'down_ms', 'integer'),
('samples_public', 'up_kbps', 'real'),
('samples_public', 'up_bytes', 'integer'),
('samples_public', 'up_ms', 'integer'),
('samples_public', 'test_err', 'text'),
('samples_public', 'battery_pct', 'smallint'),
('samples_public', 'charging', 'boolean'),
('samples_public', 'screen_on', 'boolean'),
('segment_stats_public', 'geom_version', 'text'),
('segment_stats_public', 'segment_id', 'text'),
('segment_stats_public', 'network_group', 'text'),
('segment_stats_public', 'rat_class', 'text'),
('segment_stats_public', 'platform', 'text'),
('segment_stats_public', 'period', 'text'),
('segment_stats_public', 'trust_level', 'text'),
('segment_stats_public', 'metric', 'text'),
('segment_stats_public', 'ride_count', 'integer'),
('segment_stats_public', 'p10', 'real'),
('segment_stats_public', 'p50', 'real'),
('segment_stats_public', 'p90', 'real');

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
  where rel in ('app.rate_limits', 'app.ingest_counters',
                'app.ride_stubs', 'app.ride_chunks')
$$, 'no api view reads a control table');

-- The geometry views read only the geometry tables.
select is_empty($$
  select distinct view, rel from view_reads
  where view not in (select view from public_columns where view in ('rides_public',
          'samples_public', 'ride_events_public', 'segment_stats_public', 'route_stats_public',
          'field_stats_public', 'deletions_public', 'releases_public'))
    and rel not in ('app.geom_versions', 'app.lines', 'app.track', 'app.tunnels',
                    'app.segments', 'app.stations', 'app.station_lines', 'app.routes',
                    'app.route_parts')
$$, 'the geometry views read only the geometry tables');

-- W24 ride and statistics views: every base column each one reads, select list and
-- filters alike, pinned and reviewed (ticket 0015). Filters read: rides.status,
-- staged_on and filter_version, config key and value (publish_filter_versions),
-- deletions.was_published, field_stats.ride_count. Never secret_hash, received_date,
-- started_hour, device or build fields, lat, lon, cell IDs or event values.
create temp table ride_view_reads (view text, rel text, col text) on commit drop;
insert into ride_view_reads
select 'deletions_public', 'app.deletions', unnest(array['ride_id', 'was_published'])
union all select 'field_stats_public', 'app.field_stats', unnest(array['field', 'value', 'ride_count',
  'latency_med', 'down_kbps_med', 'up_kbps_med', 'rsrp_med', 'sinr_med'])
union all select 'releases_public', 'app.releases', unnest(array['batch', 'released_on'])
union all select 'ride_events_public', 'app.ride_events', unnest(array['ride_id', 'idx', 'kind',
  't_offset_s', 'duration_s', 'line_id', 'track_km', 'segment_id'])
union all select 'ride_events_public', 'app.rides', unnest(array['ride_id', 'status', 'staged_on'])
union all select 'rides_public', 'app.config', unnest(array['key', 'value'])
union all select 'rides_public', 'app.rides', unnest(array['ride_id', 'route_id', 'line_ids',
  'from_station', 'to_station', 'period', 'day_part', 'network_group', 'platform', 'trust',
  'schema_version', 'geom_version', 'duration_s', 'sample_count', 'test_bytes_down',
  'test_bytes_up', 'status', 'filter_version'])
union all select 'route_stats_public', 'app.route_stats', unnest(array['route_id', 'period',
  'network_group', 'platform', 'trust_level', 'metric', 'ride_count', 'p50'])
union all select 'samples_public', 'app.rides', unnest(array['ride_id', 'status', 'staged_on'])
union all select 'samples_public', 'app.samples', unnest(array['ride_id', 'idx', 't_offset_s',
  'line_id', 'track_km', 'segment_id', 'loc_source', 'accuracy_m', 'speed_mps', 'rat',
  'in_service', 'data_state', 'transport', 'display_override', 'rsrp', 'rsrq', 'rssi', 'sinr',
  'cqi', 'timing_advance', 'nr_ss_rsrp', 'nr_ss_rsrq', 'nr_ss_sinr', 'pci', 'tac', 'arfcn',
  'band', 'bandwidth_khz', 'neighbour_count', 'cell_info_age_ms', 'latency_ms', 'probe_ok',
  'probe_err', 'conn_reused', 'connect_ms', 'colo', 'asn_group', 'down_kbps', 'down_bytes',
  'down_ms', 'up_kbps', 'up_bytes', 'up_ms', 'test_err', 'battery_pct', 'charging', 'screen_on'])
union all select 'segment_stats_public', 'app.segment_stats', unnest(array['geom_version',
  'segment_id', 'network_group', 'rat_class', 'platform', 'period', 'trust_level', 'metric',
  'ride_count', 'p10', 'p50', 'p90']);

select set_eq($$
  select view, rel, col from view_reads
  where view in (select distinct view from ride_view_reads)
$$, $$ select view, rel, col from ride_view_reads $$,
  'each ride and statistics view reads exactly its reviewed base columns');

-- Ticket 0015: a view with a WHERE clause is security_barrier, so a function in the
-- caller's query cannot see a row before the view's filter. Every W24 view is.
select is_empty($$
  select c.relname from pg_class c
  where c.relnamespace = 'api'::regnamespace and c.relkind = 'v'
    and (pg_get_viewdef(c.oid) ~* '\mwhere\M' or c.relname in (select view from ride_view_reads))
    and not coalesce('security_barrier=true' = any (c.reloptions), false)
$$, 'every api view with a WHERE clause, and every ride view, is security_barrier');

-- Ticket 0015 finding 14: a whole-row reference such as to_jsonb(r) depends on no column
-- in pg_depend, so the read checks above cannot see what it publishes. No api view may
-- hold one: in the stored rule a whole-row Var has varattno 0.
create function pg_temp.whole_row_views() returns setof text language sql as $f$
  select v.relname::text from pg_class v join pg_rewrite rw on rw.ev_class = v.oid
  where v.relnamespace = 'api'::regnamespace and rw.ev_action::text ~ ':varattno 0 '
$f$;
select is_empty($$ select * from pg_temp.whole_row_views() $$,
  'no api view holds a whole-row reference');
create view api.w24_probe_whole_row as
  select to_jsonb(r) ->> 'secret_hash' as x from app.rides r;
select results_eq($$ select * from pg_temp.whole_row_views() $$,
  array['w24_probe_whole_row'],
  'the whole-row check catches to_jsonb(r) over app.rides (mutation N01)');
select ok((select count(*) = 0 from view_reads where view = 'w24_probe_whole_row' and col = 'secret_hash'),
  'pg_depend alone does not see it, which is why the rule check exists');
drop view api.w24_probe_whole_row;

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
