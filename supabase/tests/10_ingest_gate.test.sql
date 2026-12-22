-- W07: the ingest function's hour limit (rpc.gate_request), its cleanup
-- (app.gate_housekeeping), the dropped limiter key table (ticket 0016) and the envelope
-- fix of ingest_chunk (migration 20261222200100). Plan section 5; tools/ingest_ref gate.py.
begin;
create extension if not exists pgtap with schema extensions;
select plan(16);

-- 2027-01-05 08:20 Israel time: 40 minutes to the next hour.
insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:20+02')::bigint);
update app.config set value = value || '{"requests_per_hour": 3}' where key = 'per_address';
delete from app.rate_limits;
delete from app.ingest_counters;

create function pg_temp.gate(k text, attested boolean default false) returns jsonb language plpgsql as $$
declare
  out jsonb;
begin
  set local role service_role;
  out := rpc.gate_request(sha256(convert_to(k, 'UTF8')), attested);
  reset role;
  return out;
end;
$$;

select hasnt_table('app', 'limiter_keys', 'the daily key table is gone: the key lives in the function environment');

select is(pg_temp.gate('a'), jsonb_build_object('payload', (select value from app.config where key = 'payload')),
  'an admitted request gets the payload caps of app.config');
select is(pg_temp.gate('a') ? 'payload', true, 'second request admitted');
select is(pg_temp.gate('a') ? 'payload', true, 'third request admitted (the limit is 3)');
select is(pg_temp.gate('a', true), '{"http": 429, "body": {"status": "rate_limited", "retry_after_s": 2400}}'::jsonb,
  'the fourth is refused with 429 and retry_after_s to the next hour');
select is((select count from app.rate_limits where scope = 'requests_hour'
           and key_hash = sha256('a'::bytea)), 3, 'the window counts admitted requests only');
select is((select value from app.ingest_counters where counter = 'limit_refused' and trust_class = 'attested'), 1::bigint,
  'one limit_refused row in the class of the verdict');
select is(pg_temp.gate('b') ? 'payload', true, 'another address key has its own window');
select is((select count(*) from app.rate_limits where scope = 'requests_hour')::int, 2, 'one window per key');

update app.test_clock set now_epoch = now_epoch + 2400;
select is(pg_temp.gate('a') ? 'payload', true, 'the next hour opens a new window');
select is((select value from app.ingest_counters where counter = 'limit_refused')::int, 1, 'no new refusal counted');

select is(app.gate_housekeeping(), '{"requests_hour_windows": 2}'::jsonb, 'housekeeping drops the ended hour windows');
select is((select count(*) from app.rate_limits where scope = 'requests_hour')::int, 1, 'the current window stays');

set local role service_role;
select throws_ok($$ select rpc.gate_request('\x00'::bytea, false) $$, 'P0001',
  'gate_request: p_addr_key must be 32 bytes', 'a key of the wrong length is refused without a value in the message');
select is(rpc.ingest_chunk('{"a": 1}', sha256('a'::bytea), false, 7),
  '{"http": 422, "body": {"status": "invalid", "check": "schema"}}'::jsonb,
  'a chunk without ride_id, secret or seq answers 422 schema (no 503 from a null ride ID)');
reset role;
select is((select count(*) from app.ride_stubs where ride_id is null)::int, 0, 'and leaves no stub');

select * from finish();
rollback;
