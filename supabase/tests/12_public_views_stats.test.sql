-- W24 S1: the public views and the statistics on seeded rides (plan sections 2 and 4,
-- tickets 0015 and 0019). Rides are written straight into the tables as postgres; the
-- ingest path has its own tests (06 to 11).
begin;
create extension if not exists pgtap with schema extensions;
select plan(33);

insert into app.test_clock values (true, extract(epoch from timestamptz '2027-03-01 08:00+02')::bigint);

-- concat_ws skips nulls, so a null median adds nothing to the text compared.
-- seed(n, status, platform, trust, filter, from, to, maker, model, batch, period) writes a
-- ride with ride_id derived from n. Published rides get the release columns.
create function pg_temp.rid(n int) returns uuid language sql immutable as $f$
  select (lpad(to_hex(n), 8, '0') || '-0000-4000-8000-000000000000')::uuid $f$;
create function pg_temp.seed(n int, st text, pf text, tr int, fv int, fr text, t text,
                             maker text, model text, batch text, per text, mcc text default '42502')
returns void language sql as $f$
  insert into app.rides (ride_id, secret_hash, status, trust, received_date, publish_batch,
    schema_version, geom_version, platform, app_version, os_version, filter_version,
    budget_profile, consent_version, device_maker, device_model, operator_mccmnc,
    operator_source, network_group, sim_mccmnc, roaming, multi_sim, started_hour, duration_s,
    sample_count, test_bytes_down, test_bytes_up, from_station, to_station, line_ids,
    staged_on, published_on, period, period_rule, day_part, route_id)
  select pg_temp.rid(n), sha256(n::text::bytea), st, tr, date '2027-01-04', batch,
    1, '2026-12-20.2', pf, '1.0.0', '16', fv, 'light', 1, maker, model, mcc,
    case pf when 'android' then 'api' else 'user' end,
    (select network_group from app.operators where mccmnc = mcc),
    case pf when 'android' then mcc end, case pf when 'android' then false end,
    case pf when 'android' then false end,
    timestamptz '2027-01-04 07:00+02', 3600, 100, 0, 0, fr, t, array['coast'],
    case when st in ('processed', 'published') then date '2027-01-05' end,
    case when st = 'published' then date '2027-01-18' end,
    case when st = 'published' then per end,
    case when st = 'published' then case when per like '%-M%' then 'month' else 'week' end end,
    case when st = 'published' then 'morning' end,
    case when st = 'published' then app.ride_route(fr, t) end
$f$;

-- 1..4 visible rides; 5 published under filter 2; 6 processed; 7 quarantined.
select pg_temp.seed(1, 'published', 'android', 2, 1, 'haifa-hof-hacarmel', 'tel-aviv-hahagana', 'samsung', 'SM-A', '2027-W01', '2027-W01');
select pg_temp.seed(2, 'published', 'android', 1, 1, 'haifa-hof-hacarmel', 'tel-aviv-hahagana', 'samsung', 'SM-A', '2027-W01', '2027-W01');
select pg_temp.seed(3, 'published', 'ios', 2, 1, 'tel-aviv-hahagana', 'haifa-hof-hacarmel', 'Apple', 'iPhone15,2', '2027-W01', '2027-W01', '42503');
select pg_temp.seed(4, 'published', 'android', 1, 1, 'akko', 'nahariya', 'google', 'Pixel 9', '2027-W01', '2027-M01');
select pg_temp.seed(5, 'published', 'android', 1, 2, 'akko', 'nahariya', 'google', 'Pixel 9', '2027-W01', '2027-W01');
select pg_temp.seed(6, 'processed', 'android', 1, 1, 'akko', 'nahariya', 'google', 'Pixel 9', null, null);
select pg_temp.seed(7, 'quarantined', 'android', 1, 1, 'akko', 'nahariya', 'google', 'Pixel 9', null, null);
update app.rides set staged_on = null where ride_id = pg_temp.rid(6);

insert into app.samples (ride_id, seq, pos, idx, t_offset_s, lat, lon, loc_source, accuracy_m, rat,
  in_service, data_state, transport, cell_id, line_id, track_km, segment_id)
select pg_temp.rid(n), 0, 0, 0, 0, 32.79412, 35.00231, 'gps', 10, 'LTE', true, 'connected',
       'cellular', 12345, 'coast', 1.0, 'coast-1'
from unnest(array[6, 7]) n;
insert into app.ride_events (ride_id, idx, kind, t_offset_s, from_value, to_value)
values (pg_temp.rid(6), 0, 'cell_change', 0, '1', '2'), (pg_temp.rid(7), 0, 'cell_change', 0, '1', '2');

-- ride_segments on one segment: rides 1 to 3 (rsrp only on Android), ride 4 on another.
insert into app.ride_segments (ride_id, segment_id, rat_class, sample_count, seconds, rsrp_med,
  latency_med, down_kbps_med, no_service_s, no_data_s)
values (pg_temp.rid(1), 'coast-1', '4G', 10, 100, -100, 50, 1000, 0, 0),
       (pg_temp.rid(1), 'coast-1', 'all', 10, 100, -100, 50, 1000, 0, 0),
       (pg_temp.rid(2), 'coast-1', 'all', 10, 100, -90, 70, null, 10, 10),
       (pg_temp.rid(3), 'coast-1', 'all', 10, 100, null, 90, 3000, 0, 50),
       (pg_temp.rid(4), 'coast-2', 'all', 10, 0, -80, null, null, 0, 0);
insert into app.ride_summaries (ride_id, sample_count, seconds, track_km, rsrp_med, latency_med,
  connected_share, nr_share, dropouts)
values (pg_temp.rid(1), 100, 3600, 50, -100, 50, 1, 0, 2),
       (pg_temp.rid(2), 100, 3600, 50, -90, 70, 0.8, 0.5, 0),
       (pg_temp.rid(3), 100, 3600, 0.5, null, 90, 0.5, 0, 1),
       (pg_temp.rid(4), 100, 3600, 20, -80, null, 1, 0, 0);

-- ---- rides_public --------------------------------------------------------------------
create temp table seen (what text, v text) on commit drop;
grant insert on seen to exporter;
grant exporter to postgres with inherit false, set true;
grant execute on function pg_temp.rid(int) to exporter;

set local role exporter;
insert into seen select 'ids', string_agg(ride_id::text, ',' order by ride_id) from api.rides_public;
insert into seen select 'r4', concat_ws('|', period, trust, day_part, route_id) from api.rides_public where ride_id = pg_temp.rid(4);
insert into seen select 'r1', concat_ws('|', period, trust, network_group, platform, route_id) from api.rides_public where ride_id = pg_temp.rid(1);
insert into seen select 'samples', string_agg(distinct ride_id::text, ',') from api.samples_public;
insert into seen select 'events', string_agg(distinct ride_id::text || ':' || kind, ',') from api.ride_events_public;
reset role;

select is((select v from seen where what = 'ids'),
  concat_ws(',', pg_temp.rid(1), pg_temp.rid(2), pg_temp.rid(3), pg_temp.rid(4)),
  'rides_public: published rides on the filter allowlist only (not processed, quarantined or filter 2)');
select is((select v from seen where what = 'r4'), '2027-01|unattested|morning|nahariya-beer-sheva',
  'a held ride carries its month as YYYY-MM, trust as a word, day part and route');
select is((select v from seen where what = 'r1'), '2027-W01|attested|cellcom|android|haifa-jerusalem',
  'a week ride carries its ISO week, network group and route');
select is((select v from seen where what = 'samples'), pg_temp.rid(6)::text,
  'samples_public: only processed rides not yet staged (not quarantined)');
select is((select v from seen where what = 'events'), pg_temp.rid(6)::text || ':cell_change',
  'ride_events_public: the same rides, without values');

update app.config set value = '[1, 2]' where key = 'publish_filter_versions';
set local role exporter;
insert into seen select 'ids2', count(*)::text from api.rides_public;
reset role;
select is((select v from seen where what = 'ids2'), '5', 'adding filter version 2 to the allowlist shows its ride');
update app.config set value = '[1]' where key = 'publish_filter_versions';

-- Ticket 0015 note 9: a cheap function in exporter's own WHERE clause sees only the rows
-- the view lets through (security_barrier).
create temp table leaked (id text) on commit drop;
grant insert, select on leaked to exporter;
set local role exporter;
create function pg_temp.leak(x text) returns boolean language plpgsql cost 0.0000001 as $f$
begin insert into leaked values (x); return true; end $f$;
insert into seen select 'leak', count(*)::text from api.rides_public where pg_temp.leak(ride_id::text);
insert into seen select 'leak_s', count(*)::text from api.samples_public where pg_temp.leak('s' || ride_id::text);
reset role;
select is((select v from seen where what = 'leak'), '4', 'the leaky query returns the 4 visible rides');
select is_empty($$ select id from leaked where id not in (select r::text from unnest(array[pg_temp.rid(1),
  pg_temp.rid(2), pg_temp.rid(3), pg_temp.rid(4)]) r) and id not like 's%' $$,
  'a function in the caller''s WHERE never sees a hidden ride (rides_public)');
select is_empty($$ select id from leaked where id like 's%' and id <> 's' || pg_temp.rid(6)::text $$,
  'nor a hidden ride''s samples (samples_public)');

-- ---- segment_stats and route_stats ---------------------------------------------------
select lives_ok($$ select app.refresh_public_stats() $$, 'refresh_public_stats runs');

create function pg_temp.seg(p_metric text, p_period text default 'all', p_trust text default 'all',
                            p_platform text default 'all', p_rat text default 'all', p_seg text default 'coast-1')
returns text language sql as $f$
  select concat_ws('|', ride_count, p10, p50, p90) from app.segment_stats s
  where s.segment_id = p_seg and s.rat_class = p_rat and s.platform = p_platform and s.period = p_period
    and s.trust_level = p_trust and s.metric = p_metric and s.network_group = 'cellcom' $f$;

select is(pg_temp.seg('rides'), '2', 'segment rides: the two Cellcom rides (ride 3 is Pelephone)');
select is(pg_temp.seg('rsrp'), '2|-99|-95|-91', 'rsrp: n and p10, p50, p90 of the ride medians');
select is(pg_temp.seg('down_kbps'), '1|1000|1000|1000', 'down_kbps counts only the ride that measured it (ticket 0019)');
select is(pg_temp.seg('connected_share'), '2|0.82|0.9|0.98', 'connected_share from seconds without service or data');
select is(pg_temp.seg('rides', 'all', 'attested'), '1', 'attested counts trust 2 only');
select is(pg_temp.seg('rides', '2027-W01'), '2', 'week rides count in their week');
select is(pg_temp.seg('rides', '2027-M01'), '2', 'and in the month of their week');
select is(pg_temp.seg('rides', '2027-M01', 'all', 'all', 'all', 'coast-2'), '1', 'a held ride counts in its month');
select is(pg_temp.seg('rides', '2027-W01', 'all', 'all', 'all', 'coast-2'), null, 'but never in a week');
select is(pg_temp.seg('rides', 'all', 'all', 'all', '4G'), '1', 'radio class rows count only rides with that class');
select is((select concat_ws('|', ride_count, p50) from app.segment_stats where segment_id = 'coast-1'
           and network_group = 'pelephone' and platform = 'ios' and period = 'all' and trust_level = 'all'
           and rat_class = 'all' and metric = 'rsrp'), '0', 'an iPhone ride counts in rides, never in rsrp_n');

create function pg_temp.route(p_metric text, p_grp text default 'cellcom') returns text language sql as $f$
  select concat_ws('|', ride_count, p50) from app.route_stats where route_id = 'haifa-jerusalem'
    and period = 'all' and network_group = p_grp and platform = 'all' and trust_level = 'all'
    and metric = p_metric $f$;
select is(pg_temp.route('rides'), '2', 'route_stats rides');
select is(pg_temp.route('latency_ms'), '2|60', 'route_stats latency median over rides');
select is(pg_temp.route('dropouts_per_100km'), '2|2', 'dropouts per 100 km');
select is(pg_temp.route('dropouts_per_100km', 'pelephone'), '0', 'no dropout rate under 1 km of track');
select is((select count(*)::int from app.route_stats where route_id = 'nahariya-beer-sheva'
           and period = '2027-W01'), 0, 'route_stats: a held ride is not in a week either');

-- ---- exporter reads the statistics views ------------------------------------------------
set local role exporter;
insert into seen select 'seg_public', count(*)::text from api.segment_stats_public where period = '2027-01';
insert into seen select 'route_public', count(*)::text from api.route_stats_public where period = '2027-01';
reset role;
select is((select v from seen where what = 'seg_public')::int > 0, true, 'segment_stats_public writes months as YYYY-MM');
select is((select v from seen where what = 'route_public')::int > 0, true, 'route_stats_public too');

-- ---- staging: what the archive holds, and the samples are gone after it --------------------
update app.rides set operator_name = 'Cellcom', lateral_p50_m = 5, lateral_p90_m = 12,
  attestation_kind = 'play_integrity', finish_answer = '{"status": "accepted"}'
where ride_id = pg_temp.rid(6);
select is((select array_agg(k order by k) from jsonb_object_keys(app.ride_archive_json(pg_temp.rid(6))->'ride') k),
  array['app_version', 'attestation_kind', 'budget_profile', 'consent_version', 'device_maker', 'device_model',
        'duration_s', 'filter_version', 'geom_version', 'lateral_p50_m', 'lateral_p90_m', 'multi_sim',
        'operator_mccmnc', 'operator_name', 'operator_source', 'os_version', 'platform', 'roaming',
        'sample_count', 'schema_version', 'sim_mccmnc', 'started_hour', 'test_bytes_down', 'test_bytes_up'],
  'the archive holds the uploaded header and no server column (allow list, note 15)');
select is((select array_agg(a.attname::text order by a.attname) from pg_catalog.pg_attribute a
           where a.attrelid = 'app.samples'::regclass and a.attnum > 0 and not a.attisdropped
             and a.attname <> all (array['ride_id', 'idx', 'seq', 'pos', 'line_id', 'track_km', 'segment_id'])),
  string_to_array('accuracy_m arfcn asn_group band bandwidth_khz battery_pct cell_id cell_info_age_ms charging '
    'colo conn_reused connect_ms cqi data_state display_override down_bytes down_kbps down_ms in_service lat '
    'latency_ms loc_source lon neighbour_count nr_ss_rsrp nr_ss_rsrq nr_ss_sinr pci probe_err probe_ok rat '
    'rsrp rsrq rssi screen_on sinr speed_mps t_offset_s tac test_err timing_advance transport up_bytes '
    'up_kbps up_ms', ' '),
  'a new column of app.samples would reach the archive: decide it, then change this list');
select is(app.stage_ride(pg_temp.rid(6), 'archive/' || repeat('a', 32) || '.json.gz', 'staged/' || repeat('b', 32) || '.json.gz'),
  'staged', 'a processed ride is staged');
select is(app.stage_ride(pg_temp.rid(7), 'archive/' || repeat('c', 32) || '.json.gz', null),
  'archived', 'a quarantined ride is archived only');
select is((select count(*)::int from app.samples where ride_id in (pg_temp.rid(6), pg_temp.rid(7))), 0,
  'and the samples of both are gone from the database');

select * from finish();
rollback;
