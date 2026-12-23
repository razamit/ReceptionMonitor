-- Ticket 0027 (decision 27): a sample without a radio reading is unknown, and a sample in
-- service whose data state is "unknown" is service with an unread data state. Rides go
-- through the RPCs and the staging job's function. The rules and their reference are in
-- tools/ingest_ref/ingest_ref/summaries.py; supabase/harness/run_summary_cases.py compares
-- random rides with it.
begin;
create extension if not exists pgtap with schema extensions;
select plan(52);

insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint);

-- 66 samples, 5 s and 150 m apart, on the coast line from km 71.3: samples 0 to 4 are in
-- segment coast-71. One letter per sample: o connected, x out of service, d in service
-- without data, u in service with an unread data state, n on 5G and another cell, ? radio
-- not read. Sample 40 moves 2 m per ride number, so that no ride is a replay. probe is the index of a sample with a passed probe of 70 ms.
create function pg_temp.smp(states text, probe int, n int) returns jsonb language sql as $$
  select jsonb_agg(jsonb_build_object(
    't_offset_s', case when i = 65 then 327 else i * 5 end,
    'lat', round(extensions.st_y(p)::numeric, 5), 'lon', round(extensions.st_x(p)::numeric, 5),
    'loc_source', 'gps', 'accuracy_m', 8, 'speed_mps', 30)
    || case substr(states, i + 1, 1)
         when 'o' then '{"rat": "LTE", "in_service": true, "data_state": "connected", "transport": "cellular", "rsrp": -90, "cell_id": 1}'
         when 'x' then '{"rat": "NONE", "in_service": false, "data_state": "disconnected", "transport": "none"}'
         when 'd' then '{"rat": "LTE", "in_service": true, "data_state": "disconnected", "transport": "cellular"}'
         when 'u' then '{"rat": "LTE", "in_service": true, "data_state": "unknown", "transport": "cellular"}'
         when 'n' then '{"rat": "NR", "in_service": true, "data_state": "connected", "transport": "cellular", "cell_id": 2}'
         when '?' then '{}' end::jsonb
    || case when i = probe then '{"probe_ok": true, "latency_ms": 70, "conn_reused": true, "asn_group": "cellcom"}' else '{}' end::jsonb
    order by i)
  from generate_series(0, 65) i,
       lateral (select extensions.st_transform(extensions.st_setsrid(
                  app.track_point('2026-12-20.2', 'coast', case when i = 65 then 81100 when i = 40 then 77300 + 2 * n else 71300 + 150 * i end), 2039), 4326) as p) g
$$;
create function pg_temp.rid(n int) returns uuid language sql immutable as $$
  select ('00000000-0000-4000-8000-' || lpad(n::text, 12, '0'))::uuid $$;

-- Send the samples as chunk 0 of ride n, which holds the whole ride.
create function pg_temp.send(n int, samples jsonb) returns jsonb language sql as $$
  select rpc.ingest_chunk(jsonb_build_object('ride_id', pg_temp.rid(n), 'ride_secret', repeat('A', 43), 'seq', 0,
    'samples', samples,
    'ride', jsonb_build_object('schema_version', 1, 'geom_version', '2026-12-20.2', 'platform', 'android',
      'app_version', '1.0.0', 'os_version', '16', 'filter_version', 1, 'budget_profile', 'light',
      'consent_version', 1, 'device_maker', 'samsung', 'device_model', 'SM-S921B',
      'operator_mccmnc', '42502', 'operator_source', 'api', 'sim_mccmnc', '42502', 'roaming', false,
      'multi_sim', false, 'started_hour', '2027-01-05T07:00:00+02:00', 'duration_s', 327,
      'sample_count', 66, 'test_bytes_down', 1000000, 'test_bytes_up', 200000)),
    pg_catalog.sha256(n::text::bytea), false, 1000) $$;

-- Upload and finish ride n. states is filled up to 66 samples with its fill letter.
create function pg_temp.up(n int, states text, fill text default 'o', probe int default null)
returns text language plpgsql as $$
declare
  sec text := repeat('A', 43);
  r jsonb;
begin
  r := pg_temp.send(n, pg_temp.smp(rpad(states, 66, fill), probe, n));
  if r->>'http' <> '200' then
    return r::text;
  end if;
  r := rpc.finish_ride(jsonb_build_object('ride_id', pg_temp.rid(n), 'ride_secret', sec,
    'chunk_count', 1, 'sample_count', 66));
  return r->'body'->>'status';
end $$;
create function pg_temp.stage(n int) returns text language sql as $$
  select app.stage_ride(pg_temp.rid(n), 'archive/' || md5('a' || n) || '.json.gz', 'staged/' || md5('s' || n) || '.json.gz') $$;
create function pg_temp.ev(n int) returns text language sql as $$
  select coalesce(string_agg(concat_ws(':', kind, t_offset_s, duration_s), ' ' order by idx), 'none')
  from app.ride_events where ride_id = pg_temp.rid(n) $$;
-- samples|seconds|no service|no data|data state unread, over the ride's rows of one class
create function pg_temp.seg(n int, class text) returns text language plpgsql as $$
begin
  return (select concat_ws('|', sum(sample_count), sum(seconds), sum(no_service_s), sum(no_data_s), sum(data_unknown_s))
          from app.ride_segments where ride_id = pg_temp.rid(n) and rat_class = class);
end $$;
create function pg_temp.sum(n int) returns text language sql as $$
  select concat_ws('|', sample_count, seconds, round(track_km::numeric, 2),
    coalesce(round(connected_share::numeric, 4)::text, '-'), coalesce(round(nr_share::numeric, 4)::text, '-'), dropouts)
  from app.ride_summaries where ride_id = pg_temp.rid(n) $$;

-- ---- the ticket's case: three samples without a reading ----------------------------------
select is(pg_temp.up(1, 'oo???'), 'accepted', 'a ride with three unread samples is accepted');
select is(pg_temp.ev(1), 'none', 'three unread samples make no event (they became a 15 s dropout in W12)');
select is((select count(*)::int from api.samples_public where ride_id = pg_temp.rid(1) and rat is null
           and in_service is null and data_state is null and transport is null), 3,
  'the public samples show them without any of the four values');
select is((select array_agg(distinct rat_class) from app.ride_segments where ride_id = pg_temp.rid(1)),
  '{4G}'::text[], 'and no radio class row "none" stands for them');
select is(pg_temp.seg(1, '4G'), '63|312|0|0|0', 'the class rows count the 63 samples that were read');
select ok((select not (j->2 ?| array['rat', 'in_service', 'data_state', 'transport']) and j->1 ? 'rat'
           from (select app.ride_archive_json(pg_temp.rid(1))->'samples' as j) x),
  'the archive keeps an unread sample as sent, without the group');
select is(pg_temp.stage(1), 'staged', 'the ride is staged');
select is(pg_temp.seg(1, 'all'), '66|312|0|0|0', 'row all: every sample, 15 s less, no second without service or data');
select is(pg_temp.sum(1), '66|312|9.35|1.0000|0.0000|0', 'ride values: 312 known seconds and 9.35 km, all with data, no dropout');

-- ---- dropouts and no_data runs around unread samples ----------------------------------------
select is(pg_temp.up(2, 'ox??xo'), 'accepted', 'ride 2 is accepted');
select is(pg_temp.ev(2), 'dropout:5:20', 'out of service on both sides of the stretch is one dropout');
select is(pg_temp.stage(2), 'staged', 'ride 2 is staged');
select is(pg_temp.seg(2, 'all'), '66|317|10|0|0', 'with 10 s without service: the 10 s nobody saw are in no total');
select is(split_part(pg_temp.sum(2), '|', 6), '1', 'and one dropout in the ride values');
select pg_temp.up(3, 'ox??o');
select is(pg_temp.ev(3), 'dropout:5:5', 'service after the stretch: the dropout ends at its first unread sample');
select pg_temp.up(4, 'o??xxo');
select is(pg_temp.ev(4), 'dropout:15:10', 'out of service first seen after the stretch: the dropout starts there');
select pg_temp.up(5, repeat('o', 63) || 'x??');
select is(pg_temp.ev(5), 'dropout:315:5', 'a stretch to the end of the ride: the dropout ends at its first sample');
select pg_temp.up(6, 'd?do');
select is(pg_temp.ev(6), 'no_data:0:15', 'a no_data run looks past the stretch too');
select pg_temp.up(7, 'x?do');
select is(pg_temp.ev(7), 'dropout:0:5 no_data:10:5', 'a dropout and a no_data run never join');
select pg_temp.up(8, 'on', 'n');
select is(pg_temp.ev(8), 'rat_change:5 cell_change:5', 'another radio type and cell in the next sample are two events');
select pg_temp.up(9, 'o?n', 'n');
select is(pg_temp.ev(9), 'none', 'across an unread sample they are none');

-- ---- tests in an unread sample, and a ride that was never read ------------------------------
select pg_temp.up(10, 'o?', 'o', 1);
select pg_temp.stage(10);
select is((select string_agg(rat_class || ' ' || probe_count || coalesce(' ' || latency_med, ''), ', ' order by rat_class)
           from app.ride_segments where ride_id = pg_temp.rid(10) and segment_id = 'coast-71'),
  '4G 0, all 1 70', 'a test in an unread sample counts in row all, in no radio class');
select is(pg_temp.up(11, '?', '?', 3), 'accepted', 'a ride that was never read is accepted');
select is(pg_temp.ev(11) || (select count(*) from app.ride_segments where ride_id = pg_temp.rid(11)), 'none0',
  'it has no event and no radio class row');
select is(pg_temp.stage(11), 'staged', 'it is staged');
select is(pg_temp.seg(11, 'all'), '66|0|0|0|0', 'its rows all have its samples and no second');
select is(pg_temp.sum(11), '66|0|0.00|-|-|0', 'its shares are absent, not 0 or 1');
select is((select latency_med from app.ride_summaries where ride_id = pg_temp.rid(11)), 70::real, 'its test counts');

-- ---- in service with an unread data state -----------------------------------------------------
select pg_temp.up(12, 'ouudx');
select is(pg_temp.ev(12), 'no_data:15:5 dropout:20:5', 'an unread data state makes no no_data event');
select pg_temp.stage(12);
select is(pg_temp.seg(12, 'all'), '66|327|5|5|10', 'its seconds are service, and not seconds without data');
select is(pg_temp.sum(12), format('66|327|9.80|%s|0.0000|1', round(307 / 317.0, 4)),
  'the share of data time leaves them out of the total');
select pg_temp.up(13, 'duduoxuxo');
select is(pg_temp.ev(13), 'no_data:0:15 dropout:25:5 dropout:35:5',
  'a no_data run looks past an unread data state; a dropout ends at it, since service was seen');
select pg_temp.up(14, 'x?uxo');
select is(pg_temp.ev(14), 'dropout:0:5 dropout:15:5', 'also with an unread sample before it');
select is(pg_temp.up(15, 'u', 'u'), 'accepted', 'a ride whose data state was never read is accepted');
select pg_temp.stage(15);
select is(pg_temp.sum(15), '66|327|9.80|-|0.0000|0', 'it has no share of data time, and a dropout rate');

-- ---- statistics of rides 11, 12 and 15 ----------------------------------------------------------
update app.rides set status = 'published', publish_batch = '2027-W01', period = '2027-W01', period_rule = 'week',
  day_part = 'morning', published_on = date '2027-01-18', route_id = 'haifa-jerusalem'
where ride_id in (pg_temp.rid(11), pg_temp.rid(12), pg_temp.rid(15));
select lives_ok($$ select app.refresh_public_stats() $$, 'refresh_public_stats runs');
select is((select string_agg(concat_ws(' ', metric, ride_count, round(p50::numeric, 3)), ', ' order by metric)
           from app.route_stats where period = 'all' and platform = 'all' and trust_level = 'all'
             and metric in ('rides', 'connected_share', 'nr_share', 'dropouts_per_100km')),
  format('connected_share 1 %s, dropouts_per_100km 2 %s, nr_share 2 0.000, rides 3', round(307 / 317.0, 3), round(50 / 9.8, 3)),
  'route_stats: a ride without a value counts in rides, not in that metric');
select is((select string_agg(concat_ws(' ', rat_class, ride_count, round(p50::numeric, 3)), ', ' order by rat_class)
           from app.segment_stats where period = 'all' and platform = 'all' and trust_level = 'all'
             and segment_id = 'coast-71' and metric = 'connected_share'),
  '4G 1 0.500, all 1 0.333, none 1 0.000', 'segment_stats: the same total, without the unread data time');

-- ---- table constraints -------------------------------------------------------------------------
create function pg_temp.ins(cols text, vals text) returns void language plpgsql as $$
begin
  execute format('insert into app.samples (ride_id, seq, pos, idx, t_offset_s, lat, lon, loc_source%s)
    values (%L, 0, 100, 100, 400, 32.79412, 35.00231, ''interpolated''%s)', cols, pg_temp.rid(3), vals);
end $$;
select throws_ok($$ select pg_temp.ins(', rat', ', ''LTE''') $$, '23514', null, 'a radio type alone is refused');
select throws_ok($$ select pg_temp.ins(', rat, in_service, data_state', ', ''LTE'', true, ''connected''') $$,
  '23514', null, 'three of the four are refused');
select throws_ok($$ select pg_temp.ins(', transport', ', ''cellular''') $$, '23514', null, 'transport alone is refused');
select throws_ok($$ select pg_temp.ins(', rsrp', ', -90') $$, '23514', null, 'a signal value needs the group');
select throws_ok($$ select pg_temp.ins(', cell_id', ', 5') $$, '23514', null, 'a cell needs the group');
select lives_ok($$ select pg_temp.ins('', '') $$, 'none of them is accepted');
-- ---- the same through the RPC: pg_jsonschema lets a partial group pass, the constraints do not ----
-- Rides 21 and 22 are ride 20 with sample 5 changed.
create function pg_temp.stored(n int) returns text language sql as $$
  select concat_ws('|', (select count(*) from app.rides where ride_id = pg_temp.rid(n)),
    (select count(*) from app.ride_chunks where ride_id = pg_temp.rid(n)),
    (select count(*) from app.samples where ride_id = pg_temp.rid(n))) $$;
create function pg_temp.smp5(n int, states text, gone text, extra jsonb) returns jsonb language sql as $$
  select jsonb_set(s, '{5}', (s->5) - gone || extra) from pg_temp.smp(rpad(states, 66, 'o'), null, n) s $$;
select is(pg_temp.send(20, pg_temp.smp5(20, 'ooooo?', '', '{}'))->>'http', '200', 'the ride with sample 5 unread is taken');
select is(pg_temp.stored(20), '1|1|66', 'and stored');
select is(pg_temp.send(21, pg_temp.smp5(21, 'o', 'transport', '{}')),
  '{"http": 422, "body": {"status": "invalid", "check": "schema"}}'::jsonb, 'without transport in it: 422 schema');
select is(pg_temp.stored(21), '0|0|0', 'and nothing of the ride is stored');
select is(pg_temp.send(22, pg_temp.smp5(22, 'ooooo?', '', '{"rsrp": -90}')),
  '{"http": 422, "body": {"status": "invalid", "check": "schema"}}'::jsonb, 'a signal value in the unread sample: 422 schema');
select is(pg_temp.stored(22), '0|0|0', 'and nothing of the ride is stored');
select is((select string_agg(check_name, ' ') from app.ride_stubs where ride_id in (pg_temp.rid(21), pg_temp.rid(22))),
  'schema schema', 'both rides leave a stub, so a later chunk of them is refused too');

select is((select app.rat_class(null)), null, 'rat_class of an unread sample is null, not none');

select * from finish();
rollback;
