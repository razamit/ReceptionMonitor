-- W06 S1: soft checks C4 and C5 and the replay rule (plan section 4 "Server re-check",
-- model decisions 2 and 7). A soft failure finishes the ride as quarantined: the ride
-- row stays (the function keeps the archive), no summary row is kept, and it is never
-- published. Rides and helpers as in 06_ingest_states.test.sql.
begin;
create extension if not exists pgtap with schema extensions;
select plan(13);

-- Clock: one hour after the ride's started_hour (2027-01-05 07:00 Israel time).
insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint);

create function pg_temp.smp(i0 int, i1 int) returns jsonb language sql as $$
  select coalesce(jsonb_agg(jsonb_build_object(
    't_offset_s', case when i = 65 then 327 else i * 5 end,
    'lat', round(extensions.st_y(p)::numeric, 5), 'lon', round(extensions.st_x(p)::numeric, 5),
    'loc_source', 'gps', 'accuracy_m', 8, 'speed_mps', 30,
    'rat', case when i % 7 = 3 then 'NR' else 'LTE' end, 'in_service', i % 20 <> 10,
    'data_state', case when i % 20 = 10 then 'disconnected' else 'connected' end,
    'transport', 'cellular', 'rsrp', -90 - i % 15, 'pci', 100 + i / 10)
    || case when i % 4 = 0 then jsonb_build_object('probe_ok', true, 'latency_ms', 80 + i,
                                'conn_reused', true, 'asn_group', 'cellcom') else '{}' end
    order by i), '[]')
  from generate_series(i0, i1 - 1) i,
       lateral (select extensions.st_transform(extensions.st_setsrid(
                  app.track_point('2026-12-20.2', 'coast', case when i = 65 then 81100 else 71300 + 150 * i end), 2039), 4326) as p) g
$$;

create function pg_temp.hdr(extra jsonb default '{}') returns jsonb language sql as $$
  select jsonb_build_object('schema_version', 1, 'geom_version', '2026-12-20.2', 'platform', 'android',
    'app_version', '1.0.0', 'os_version', '16', 'filter_version', 1, 'budget_profile', 'light',
    'consent_version', 1, 'device_maker', 'samsung', 'device_model', 'SM-S921B',
    'operator_mccmnc', '42502', 'operator_source', 'api', 'sim_mccmnc', '42502', 'roaming', false,
    'multi_sim', false, 'started_hour', '2027-01-05T07:00:00+02:00', 'duration_s', 327,
    'sample_count', 66, 'test_bytes_down', 1000000, 'test_bytes_up', 200000) || extra
$$;

create function pg_temp.rid(n int) returns text language sql as $$
  select '00000000-0000-4000-8000-' || lpad(n::text, 12, '0') $$;
create function pg_temp.sec(c text default 'A') returns text language sql as $$
  select repeat(c, 42) || 'A' $$;

create function pg_temp.body(n int, seq int, i0 int, i1 int, h jsonb default null,
  secret text default null) returns jsonb language sql as $$
  select jsonb_build_object('ride_id', pg_temp.rid(n), 'ride_secret', coalesce(secret, pg_temp.sec()),
           'seq', seq, 'samples', pg_temp.smp(i0, i1))
         || case when seq = 0 then jsonb_build_object('ride', coalesce(h, pg_temp.hdr())) else '{}' end
$$;

create function pg_temp.ic(b jsonb) returns jsonb language sql as $$
  select rpc.ingest_chunk(b, pg_catalog.sha256('addr-a'::bytea), false, 1000) $$;
create function pg_temp.fin(n int, chunks int, samples int default 66, secret text default null)
returns jsonb language sql as $$
  select rpc.finish_ride(jsonb_build_object('ride_id', pg_temp.rid(n),
    'ride_secret', coalesce(secret, pg_temp.sec()), 'chunk_count', chunks, 'sample_count', samples)) $$;
create function pg_temp.del(n int, secret text default null) returns jsonb language sql as $$
  select rpc.delete_ride(jsonb_build_object('ride_id', pg_temp.rid(n),
    'ride_secret', coalesce(secret, pg_temp.sec()))) $$;
create function pg_temp.st(r jsonb) returns text language sql as $$
  select r->>'http' || ' ' || (r->'body'->>'status')
         || coalesce(' ' || coalesce(r->'body'->>'check', r->'body'->>'conflict'), '') $$;

create function pg_temp.q(n int) returns text language sql as $$
  select status || ' ' || array_to_string(quarantine_reasons, ',') from app.rides where ride_id = pg_temp.rid(n)::uuid $$;

-- A clean ride first: processed, with summary rows.
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 0, 0, 66))), '200 stored', 'a clean ride is stored');
select is(pg_temp.st(pg_temp.fin(1, 1)), '200 accepted', 'and accepted');
select ok((select count(*) from app.ride_segments where ride_id = pg_temp.rid(1)::uuid) > 0
          and (select count(*) from app.ride_events where ride_id = pg_temp.rid(1)::uuid) > 0,
  'a processed ride has ride_segments and ride_events rows');

-- C4: 150 m in 1 s.
select is(pg_temp.st(pg_temp.ic(jsonb_set(pg_temp.body(2, 0, 0, 1, pg_temp.hdr('{"duration_s": 323, "sample_count": 66}')),
  '{samples}', pg_temp.smp(0, 31)
    || (select jsonb_agg(s || jsonb_build_object('t_offset_s', (s->>'t_offset_s')::int - 4) order by o)
        from jsonb_array_elements(pg_temp.smp(31, 66)) with ordinality x(s, o))))), '200 stored',
  'a ride with a jump passes the hard checks');
select is(pg_temp.st(pg_temp.fin(2, 1)), '200 quarantined', 'a jump of 150 m in 1 s quarantines the ride');
-- C4: the train stands 1,300 s at one place (a stop over 20 minutes). C4 still sees it, but the
-- finish refuses the ride before: no filter publishes such a stop (W0025, rule C).
select is(pg_temp.st(pg_temp.ic(jsonb_set(pg_temp.body(5, 0, 0, 1, pg_temp.hdr('{"duration_s": 1627, "sample_count": 67}')),
  '{samples}', pg_temp.smp(0, 31)
    || jsonb_build_array(pg_temp.smp(30, 31)->0 || '{"t_offset_s": 1450}')
    || (select jsonb_agg(s || jsonb_build_object('t_offset_s', (s->>'t_offset_s')::int + 1300) order by o)
        from jsonb_array_elements(pg_temp.smp(31, 66)) with ordinality x(s, o))))), '200 stored',
  'a ride with a long stop is stored');
select is(app.soft_checks(pg_temp.rid(5)::uuid), '{C4}', 'a stop over 20 minutes fails C4');
select is(pg_temp.st(pg_temp.fin(5, 1, 67)), '422 invalid C3', 'and the finish refuses the ride with C3');
-- C5: an operator outside MCC 425.
select is(pg_temp.st(pg_temp.ic(pg_temp.body(3, 0, 0, 66, pg_temp.hdr('{"operator_mccmnc": "31026", "sim_mccmnc": "31026"}')))),
  '200 stored', 'a ride on a foreign operator is stored');
select is(pg_temp.st(pg_temp.fin(3, 1)), '200 quarantined', 'a foreign operator quarantines the ride (C5)');
-- Replay: the same offsets and positions as ride 1.
select is(pg_temp.st(pg_temp.ic(pg_temp.body(4, 0, 0, 66, pg_temp.hdr('{"device_model": "Pixel 9", "device_maker": "Google"}')))),
  '200 stored', 'a copy of ride 1 is stored');
select is(pg_temp.q(2) || ' | ' || pg_temp.q(3) || ' | ' || (pg_temp.st(pg_temp.fin(4, 1)) || ' ' || pg_temp.q(4)),
  'quarantined C4 | quarantined replay,C5 | 200 quarantined quarantined replay',
  'the reasons are kept: C4; replay (same track as ride 1) and C5; replay for the copy');
select ok(not exists (select 1 from app.ride_segments where ride_id in (pg_temp.rid(2)::uuid, pg_temp.rid(3)::uuid, pg_temp.rid(4)::uuid))
          and not exists (select 1 from app.ride_events where ride_id in (pg_temp.rid(2)::uuid, pg_temp.rid(3)::uuid, pg_temp.rid(4)::uuid))
          and (select content_hash is null from app.rides where ride_id = pg_temp.rid(4)::uuid)
          and app.counter_value(app.clock_now(), 'quarantined', 'unattested') = 3,
  'quarantined rides keep no summary rows, the copy keeps no hash, and the counter shows 3');

select * from finish();
rollback;
