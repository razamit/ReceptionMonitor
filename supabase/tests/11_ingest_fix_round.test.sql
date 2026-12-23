-- W06 fix round (docs/reviews/W06-review.md): missing envelope keys fail closed (finding
-- 1), missing config fails closed (5), chunk 0 backs its declared count (6), integers
-- with a zero fraction (7), and the tests for the surviving mutants M17, M18 and M24 (8).
-- M14 (admission lock) needs two sessions: supabase/harness/race_admission.py.
-- Rides as in test 06: coast line, Binyamina to Hadera West, 66 samples at 30 m/s.
begin;
create extension if not exists pgtap with schema extensions;
select plan(93);

insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint);

create function pg_temp.smp(i0 int, i1 int) returns jsonb language sql as $$
  select coalesce(jsonb_agg(jsonb_build_object(
    't_offset_s', case when i = 65 then 327 else i * 5 end,
    'lat', round(extensions.st_y(p)::numeric, 5), 'lon', round(extensions.st_x(p)::numeric, 5),
    'loc_source', 'gps', 'accuracy_m', 8, 'speed_mps', 30, 'rat', 'LTE', 'in_service', true,
    'data_state', 'connected', 'transport', 'cellular', 'rsrp', -90 - i % 15) order by i), '[]')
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
create function pg_temp.sec() returns text language sql as $$ select repeat('A', 43) $$;

create function pg_temp.body(n int, seq int, i0 int, i1 int, h jsonb default null) returns jsonb
language sql as $$
  select jsonb_build_object('ride_id', pg_temp.rid(n), 'ride_secret', pg_temp.sec(),
           'seq', seq, 'samples', pg_temp.smp(i0, i1))
         || case when seq = 0 then jsonb_build_object('ride', coalesce(h, pg_temp.hdr())) else '{}' end
$$;

create function pg_temp.ic(b jsonb, addr text default 'addr-a', attested boolean default false)
returns jsonb language sql as $$
  select rpc.ingest_chunk(b, pg_catalog.sha256(addr::bytea), attested, 1000) $$;
create function pg_temp.fin(n int, chunks int, samples int default 66) returns jsonb language sql as $$
  select rpc.finish_ride(jsonb_build_object('ride_id', pg_temp.rid(n), 'ride_secret', pg_temp.sec(),
    'chunk_count', chunks, 'sample_count', samples)) $$;
create function pg_temp.st(r jsonb) returns text language sql as $$
  select r->>'http' || ' ' || (r->'body'->>'status')
         || coalesce(' ' || coalesce(r->'body'->>'check', r->'body'->>'conflict'), '') $$;
create function pg_temp.open_rows(n int) returns text language sql as $$
  select coalesce((select r.status || ' ' || (select count(*) from app.samples s where s.ride_id = r.ride_id)
                   from app.rides r where r.ride_id = pg_temp.rid(n)::uuid), 'gone')
         || case when exists (select 1 from app.ride_stubs s where s.ride_id = pg_temp.rid(n)::uuid)
                 then ' stub' else '' end $$;

-- ---- finding 1: a missing envelope key never reaches the open ride ----------------------
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 0, 0, 30))), '200 stored', 'ride 1 is open with chunk 0');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 1, 30, 66) - 'ride_secret')), '422 invalid schema',
  'chunk 1 without ride_secret is 422 schema');
select is(pg_temp.open_rows(1), 'open 30', 'and the open ride keeps its samples, no stub');
select is(pg_temp.st(pg_temp.ic(jsonb_build_object('ride_id', pg_temp.rid(1), 'seq', 1))), '422 invalid schema',
  'the review''s probe {ride_id, seq} is 422 schema');
select is(pg_temp.open_rows(1), 'open 30', 'and the open ride is intact');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 1, 30, 66) - 'seq')), '422 invalid schema',
  'chunk 1 without seq is 422 schema');
select is(pg_temp.open_rows(1), 'open 30', 'and the open ride is intact');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(1, 1, 30, 66) - 'ride_id')), '422 invalid schema',
  'chunk 1 without ride_id is 422 schema');
select is(pg_temp.st(pg_temp.ic(jsonb_set(pg_temp.body(1, 1, 30, 66), '{ride_secret}', 'null'))), '422 invalid schema',
  'a JSON null ride_secret is 422 schema');
select is(pg_temp.st(pg_temp.ic('{}'::jsonb)), '422 invalid schema', 'an empty body is 422 schema, not an error');
select is(pg_temp.st(pg_temp.ic('[1]'::jsonb)), '422 invalid schema', 'an array body is 422 schema');
select is(pg_temp.open_rows(1), 'open 30', 'after every probe the open ride is intact');
select is(app.chunk_envelope_ok('{}'::jsonb), false, 'chunk_envelope_ok is false, not null, for a missing key');
select is(app.secret_matches(pg_catalog.sha256('x'::bytea), null), false, 'secret_matches is false for a null secret');
select is(app.secret_matches(null, 'x'), false, 'secret_matches is false for a null hash');
select is(pg_temp.st(rpc.delete_ride(jsonb_build_object('ride_id', pg_temp.rid(1)))), '422 invalid schema',
  'delete without ride_secret is 422 schema');
select is(pg_temp.st(rpc.finish_ride(jsonb_build_object('ride_id', pg_temp.rid(1), 'chunk_count', 1, 'sample_count', 30))),
  '422 invalid schema', 'finish without ride_secret is 422 schema');
select is(pg_temp.open_rows(1), 'open 30', 'and the ride is still open');

-- ---- finding 5: missing config fails closed ------------------------------------------------
-- Removes a key (or one field of it) inside a block that is always undone, calls the RPC
-- and returns the error text, or 'no error'.
create function pg_temp.cfg_probe(k text, f text, rpc_name text default 'chunk') returns text
language plpgsql as $$
declare
  msg text;
begin
  begin
    if f is null then
      delete from app.config where key = k;
    else
      update app.config set value = value - f where key = k;
    end if;
    if rpc_name = 'chunk' then
      perform pg_temp.ic(pg_temp.body(90, 0, 0, 66));
    else
      perform pg_temp.fin(1, 1, 30);
    end if;
    msg := 'no error';
    raise exception 'undo';
  exception when others then
    if msg is null then
      msg := sqlerrm;
    end if;
  end;
  return msg;
end;
$$;

select is(pg_temp.cfg_probe(k, f), 'app.config: ' || k || coalesce('.' || f, '') || ' is missing or has the wrong type',
          'chunk without config ' || k || coalesce('.' || f, '') || ' raises')
from (values ('accepted_schema_versions', null), ('accepted_filter_versions', null), ('accepted_geom_versions', null),
  ('server_checks', 'c1_max_track_distance_m'), ('server_checks', 'c2_max_age_days'),
  ('server_checks', 'c3_max_overshoot_m'), ('server_checks', 'c4_max_speed_mps'),
  ('server_checks', 'c4_max_stop_s'), ('server_checks', 'c4_min_progress_m'), ('server_checks', 'c5_mcc'),
  ('server_checks', 'c7_max_slow_stretch_s'), ('server_checks', 'position_tol_m'), ('server_checks', 'line_tol_m'),
  ('per_ride', 'max_chunks'), ('per_ride', 'max_samples_per_chunk'),
  ('per_address', 'rides_per_day_attested'), ('per_address', 'rides_per_day_pressure'),
  ('per_address', 'rides_per_day_unattested'),
  ('daily_budget', 'rides'), ('daily_budget', 'sample_rows'), ('daily_budget', 'archive_bytes'),
  ('daily_budget', 'unattested_share'), ('daily_budget', 'pressure_at'),
  ('summary_cap', 'ride_segments'), ('summary_cap', 'ride_events'),
  ('breaker', 'db_attested_only_bytes'), ('breaker', 'db_closed_bytes'),
  ('breaker', 'storage_attested_only_bytes'), ('breaker', 'storage_closed_bytes'),
  ('housekeeping', 'open_ride_hours'), ('housekeeping', 'rejected_stub_hours'),
  ('filter_recheck', 'f4_min_speed_mps'), ('filter_recheck', 'f4_max_fix_gap_s'), ('filter_recheck', 'f4_min_fixes'),
  ('filter_recheck', 'f4_min_advance_m'), ('filter_recheck', 'f5_station_stop_split_s'),
  ('filter_recheck', 'f5_track_stop_max_s'), ('filter_recheck', 'f6_same_place'), ('filter_recheck', 'f7_max_extension_s'),
  ('filter_recheck', 'f7_max_track_m'), ('filter_recheck', 'f7_max_open_m')) v(k, f);
select is(pg_temp.cfg_probe('server_checks', null), 'app.config: server_checks.c1_max_track_distance_m is missing or has the wrong type',
  'a whole key removed raises for its first field');
select is(pg_temp.cfg_probe('breaker', null, 'finish'), 'app.config: breaker.db_attested_only_bytes is missing or has the wrong type',
  'finish raises too');
select is(pg_temp.cfg_probe('no-such-key', null), 'no error',
  'with the whole config the probe chunk goes through (the probe itself works)');
update app.config set value = jsonb_set(value, '{c1_max_track_distance_m}', '"10"') where key = 'server_checks';
select throws_ok($$select pg_temp.ic(pg_temp.body(91, 0, 0, 66))$$, 'P0001',
  'app.config: server_checks.c1_max_track_distance_m is missing or has the wrong type',
  'a threshold of the wrong type raises');
update app.config set value = jsonb_set(value, '{c1_max_track_distance_m}', '10') where key = 'server_checks';
select is(pg_temp.st(pg_temp.ic(pg_temp.body(92, 0, 0, 30))), '200 stored', 'ride 92 is open');
create temp table cfg_copy as select * from app.config where key = 'daily_budget';
delete from app.config where key = 'daily_budget';
select is(pg_temp.st(rpc.delete_ride(jsonb_build_object('ride_id', pg_temp.rid(92), 'ride_secret', pg_temp.sec()))),
  '200 deleted', 'delete reads no config and still works without it');
insert into app.config select * from cfg_copy;

-- ---- W0025: C7 is a check that a stub can hold ------------------------------------------------
prepare ins_stub(uuid, text) as
insert into app.ride_stubs (ride_id, kind, expires_at, check_name)
values ($1, 'rejected', '2027-01-06T08:00:00+02:00', $2);
select lives_ok($$execute ins_stub('00000000-0000-4000-8000-000000000777', 'C7')$$, 'a stub can hold C7');
select throws_ok($$execute ins_stub('00000000-0000-4000-8000-000000000778', 'C4')$$, '23514', null,
  'a soft check makes no stub');

-- ---- finding 7: integers written with a zero fraction ----------------------------------------
select is(pg_temp.st(pg_temp.ic(
  jsonb_set(jsonb_set(jsonb_set(pg_temp.body(20, 0, 0, 30, pg_temp.hdr('{"duration_s": 327.0, "sample_count": 66.00}')),
    '{seq}', '0.0'), '{samples,1,t_offset_s}', '5.0'), '{samples,1,rsrp}', '-91.000'))),
  '200 stored', 'chunk 0 with 0.0, 5.0, -91.000, 327.0 and 66.00 is stored');
select is((select s.t_offset_s || ' ' || s.rsrp from app.samples s where s.ride_id = pg_temp.rid(20)::uuid and s.pos = 1),
  '5 -91', 'and the values are stored as integers');
select is((select r.duration_s || ' ' || r.sample_count from app.rides r where r.ride_id = pg_temp.rid(20)::uuid),
  '327 66', 'header integers too');
select is(pg_temp.st(pg_temp.ic(
  jsonb_set(jsonb_set(jsonb_set(pg_temp.body(20, 0, 0, 30, pg_temp.hdr('{"duration_s": 327.0, "sample_count": 66.00}')),
    '{seq}', '0.0'), '{samples,1,t_offset_s}', '5.0'), '{samples,1,rsrp}', '-91.000'))),
  '200 duplicate', 'the same bytes again are a duplicate');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(20, 0, 0, 30, pg_temp.hdr('{"duration_s": 327, "sample_count": 66}')))),
  '409 conflict seq_content', 'the chunk hash is over the body as sent: 5 and 5.0 differ, as in the model');
select is(pg_temp.st(pg_temp.ic(jsonb_set(pg_temp.body(20, 1, 30, 66), '{seq}', '1.0'))), '200 stored',
  'chunk 1 with seq 1.0 is stored');
select is(pg_temp.st(rpc.finish_ride(jsonb_build_object('ride_id', pg_temp.rid(20), 'ride_secret', pg_temp.sec(),
    'chunk_count', 2.0, 'sample_count', 66.0))), '200 accepted', 'finish with 2.0 and 66.0 is accepted');
select is(pg_temp.st(pg_temp.ic(jsonb_set(pg_temp.body(21, 0, 0, 30), '{samples,1,t_offset_s}', '5.5'))),
  '422 invalid schema', 'a real fraction in an integer field is still a schema failure');

-- ---- finding 8: the surviving mutants ---------------------------------------------------------
-- M17: the finish count equals the stored samples but not the header's sample_count.
select is(pg_temp.st(pg_temp.ic(pg_temp.body(30, 0, 0, 30))), '200 stored', 'ride 30: chunk 0 of a 66 sample ride');
select is(pg_temp.st(pg_temp.fin(30, 1, 30)), '409 conflict count_mismatch',
  'finish with the stored count (30) but a header count of 66 is 409 count_mismatch');
-- M18: a stored chunk at seq = chunk_count.
select is(pg_temp.st(pg_temp.ic(pg_temp.body(31, 0, 0, 30))), '200 stored', 'ride 31: chunk 0');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(31, 1, 30, 66))), '200 stored', 'ride 31: chunk 1');
select is(pg_temp.st(pg_temp.fin(31, 1, 66)), '409 conflict count_mismatch',
  'finish with chunk_count 1 while chunk 1 is stored is 409 count_mismatch');
select is(pg_temp.open_rows(31), 'open 66', 'and the ride stays open');
-- M24: an attested verdict without an attestation in the header.
select is(pg_temp.st(pg_temp.ic(pg_temp.body(32, 0, 0, 66), 'addr-m24', true)), '200 stored', 'ride 32 is stored');
select is((select r.trust::int from app.rides r where r.ride_id = pg_temp.rid(32)::uuid), 1,
  'p_attested without an attestation field opens an unattested ride');
select is(app.counter_value(app.clock_now(), 'rides', 'attested'), 0::bigint, 'and charges no attested ride');

-- ---- finding 6: chunk 0 backs its declared sample_count ---------------------------------------
select is(pg_temp.st(pg_temp.ic(pg_temp.body(40, 0, 0, 1, pg_temp.hdr('{"sample_count": 3600, "duration_s": 18000}')), 'addr-f6')),
  '422 invalid limits', 'one sample declaring 3,600 is 422 limits');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(41, 0, 0, 1, pg_temp.hdr('{"sample_count": 501}')), 'addr-f6')),
  '422 invalid limits', 'one sample declaring 501 is 422 limits');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(42, 0, 0, 1, pg_temp.hdr('{"sample_count": 500}')), 'addr-f6')),
  '200 stored', 'one sample declaring 500 (max_samples_per_chunk) is stored');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(43, 0, 0, 62, pg_temp.hdr('{"sample_count": 497}')), 'addr-f6')),
  '200 stored', '62 samples declaring 497 is stored (500 is the floor)');
create temp table w06_before as
  select app.counter_value(app.clock_now(), 'sample_rows', 'unattested') as rows_used,
         app.counter_value(app.clock_now(), 'rides', 'unattested') as rides_used;
-- The review's attack: 11 chunk 0 of one sample from 4 address keys, declaring 3,600.
select is((select string_agg(distinct pg_temp.st(pg_temp.ic(pg_temp.body(100 + i, 0, 0, 1,
             pg_temp.hdr('{"sample_count": 3600, "duration_s": 18000}')), 'attack-' || (i % 4))), ', ')
           from generate_series(1, 11) i), '422 invalid limits', '11 one sample rides declaring 3,600 are all refused');
select is(app.counter_value(app.clock_now(), 'sample_rows', 'unattested') - (select rows_used from w06_before), 0::bigint,
  'and charge no rows');
-- The most one sample rides may reserve: 500 each.
select is((select string_agg(distinct pg_temp.st(pg_temp.ic(pg_temp.body(200 + i, 0, 0, 1,
             pg_temp.hdr('{"sample_count": 500}')), 'attack-' || (i % 4))), ', ')
           from generate_series(1, 11) i), '200 stored', '11 one sample rides declaring 500 are stored');
select is(app.counter_value(app.clock_now(), 'sample_rows', 'unattested') - (select rows_used from w06_before), 5500::bigint,
  'and reserve 5,500 rows of the 40,000 row share');
select is(pg_temp.st(pg_temp.ic(pg_temp.body(300, 0, 0, 66), 'honest')), '200 stored',
  'an honest ride from another address still gets in');

select * from finish();
rollback;
