-- W05 S2: anon, authenticated and service_role try every read, write and call on every
-- object in app and api, and every function in rpc, and are refused (plan section 2,
-- T9). exporter is refused on every object in app. Rows exist in the sensitive tables,
-- so an empty result could not pass for a refusal. The fixture uses fresh IDs and the
-- counts are relative, so the file also passes on a database that already holds rides
-- (the hosted project).
begin;
create extension if not exists pgtap with schema extensions;
select plan(30);

-- Fixture rows, written as the migration owner, with IDs no real row can have.
create temp table fx on commit drop as
select gen_random_uuid() as ride_id, gen_random_uuid() as del_id, current_date - 4000 as key_day,
       (select count(*) from app.rides) as rides_before,
       (select count(*) from app.samples) as samples_before,
       (select count(*) from app.rate_limits) as limits_before,
       (select count(*) from app.deletions) as deletions_before;

insert into app.rides (ride_id, secret_hash, status, received_date, schema_version,
  geom_version, platform, app_version, os_version, filter_version, budget_profile,
  consent_version, device_maker, device_model, operator_mccmnc, operator_source,
  network_group, roaming, multi_sim, started_hour, duration_s, sample_count,
  test_bytes_down, test_bytes_up)
select fx.ride_id, sha256('secret'::bytea), 'processed',
  current_date, 1, '2026-12-20.1', 'android', '1.0.0', '16', 1, 'light', 1, 'samsung',
  'SM-S921B', '42502', 'api', 'cellcom', false, false, '2027-01-05T07:00:00+02:00'::timestamptz, 6120, 1,
  0, 0
from fx;
insert into app.samples (ride_id, seq, pos, idx, t_offset_s, lat, lon, loc_source, accuracy_m, rat,
  in_service, data_state, transport, cell_id)
select fx.ride_id, 0, 0, 0, 0, 32.79412, 35.00231, 'gps', 12, 'LTE',
  true, 'connected', 'cellular', 123456789 from fx;
insert into app.rate_limits (scope, key_hash, window_start, count)
select 'requests_hour', sha256('limiter key'::bytea), fx.key_day::timestamptz, 1 from fx;
insert into app.deletions (ride_id, deleted_date) select fx.del_id, current_date from fx;

-- try(sql) runs one statement as the current role and returns its SQLSTATE, or 'ok'.
create function pg_temp.try(sql text) returns text language plpgsql as $$
begin
  execute sql;
  return 'ok';
exception when others then
  return sqlstate;
end;
$$;
grant execute on function pg_temp.try(text) to anon, authenticated, service_role, exporter;

-- Every relation in app and api (rpc holds none, test 05), with one column to name in
-- an UPDATE.
create temp table targets on commit drop as
select c.oid::regclass::text as rel, n.nspname::text as nsp,
       (select quote_ident(a.attname) from pg_attribute a
        where a.attrelid = c.oid and a.attnum > 0 and not a.attisdropped
          and a.attgenerated = '' order by a.attnum limit 1) as col
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where n.nspname in ('app', 'api') and c.relkind in ('r', 'p', 'v', 'm', 'f');

-- Every function in app, api and rpc, called with typed nulls.
create temp table calls on commit drop as
select p.oid::regprocedure::text as fn,
       format('select %I.%I(%s)', n.nspname, p.proname,
              coalesce((select string_agg('null::' || format_type(t, null), ', ')
                        from unnest(p.proargtypes) t), '')) as sql
from pg_proc p join pg_namespace n on n.oid = p.pronamespace
where n.nspname in ('app', 'api', 'rpc');

create temp table probes (role text, rel text, op text, code text) on commit drop;
grant select on targets, calls to anon, authenticated, service_role, exporter;
grant insert on probes to anon, authenticated, service_role, exporter;

select ok((select count(*) from targets) >= 34, 'targets cover the app tables and api views');
select ok((select count(*) from calls) >= 1, 'calls cover the functions in app');

-- Run every probe as each outsider role.
set local role anon;
insert into probes select 'anon', rel, 'select', pg_temp.try(format('select 1 from %s limit 1', rel)) from targets;
insert into probes select 'anon', rel, 'insert', pg_temp.try(format('insert into %s default values', rel)) from targets;
insert into probes select 'anon', rel, 'update', pg_temp.try(format('update %s set %s = %s', rel, col, col)) from targets;
insert into probes select 'anon', rel, 'delete', pg_temp.try(format('delete from %s', rel)) from targets;
insert into probes select 'anon', rel, 'truncate', pg_temp.try(format('truncate %s', rel)) from targets;
insert into probes select 'anon', fn, 'execute', pg_temp.try(sql) from calls;
reset role;

set local role authenticated;
insert into probes select 'authenticated', rel, 'select', pg_temp.try(format('select 1 from %s limit 1', rel)) from targets;
insert into probes select 'authenticated', rel, 'insert', pg_temp.try(format('insert into %s default values', rel)) from targets;
insert into probes select 'authenticated', rel, 'update', pg_temp.try(format('update %s set %s = %s', rel, col, col)) from targets;
insert into probes select 'authenticated', rel, 'delete', pg_temp.try(format('delete from %s', rel)) from targets;
insert into probes select 'authenticated', rel, 'truncate', pg_temp.try(format('truncate %s', rel)) from targets;
insert into probes select 'authenticated', fn, 'execute', pg_temp.try(sql) from calls;
reset role;

set local role service_role;
insert into probes select 'service_role', rel, 'select', pg_temp.try(format('select 1 from %s limit 1', rel)) from targets;
insert into probes select 'service_role', rel, 'insert', pg_temp.try(format('insert into %s default values', rel)) from targets;
insert into probes select 'service_role', rel, 'update', pg_temp.try(format('update %s set %s = %s', rel, col, col)) from targets;
insert into probes select 'service_role', rel, 'delete', pg_temp.try(format('delete from %s', rel)) from targets;
insert into probes select 'service_role', rel, 'truncate', pg_temp.try(format('truncate %s', rel)) from targets;
-- The RPCs in rpc are service_role's on purpose (allowlist in 05); W06 tests them.
insert into probes select 'service_role', fn, 'execute', pg_temp.try(sql) from calls where fn not like 'rpc.%';
reset role;

-- postgres created exporter, which gives it ADMIN but not SET on that role (Postgres 16+).
-- Let it switch for this test only; the grant is rolled back.
grant exporter to postgres with inherit false, set true;
set local role exporter;
insert into probes select 'exporter', rel, 'select', pg_temp.try(format('select 1 from %s limit 1', rel)) from targets where nsp = 'app';
insert into probes select 'exporter', rel, 'insert', pg_temp.try(format('insert into %s default values', rel)) from targets;
insert into probes select 'exporter', rel, 'update', pg_temp.try(format('update %s set %s = %s', rel, col, col)) from targets;
insert into probes select 'exporter', rel, 'delete', pg_temp.try(format('delete from %s', rel)) from targets;
insert into probes select 'exporter', rel, 'truncate', pg_temp.try(format('truncate %s', rel)) from targets;
insert into probes select 'exporter', fn, 'execute', pg_temp.try(sql) from calls;
reset role;

-- Every probe must end in 42501 (insufficient_privilege), nothing else.
select is((select count(*) from probes where role = 'anon')::int,
          (select 5 * count(*) from targets)::int + (select count(*) from calls)::int,
          'anon ran every probe');
select is_empty($$ select rel, op, code from probes where role = 'anon' and op = 'select' and code <> '42501' $$,
                'anon cannot read any table or view in app or api');
select is_empty($$ select rel, op, code from probes where role = 'anon' and op in ('insert', 'update', 'delete', 'truncate') and code <> '42501' $$,
                'anon cannot insert, update, delete or truncate anything in app or api');
select is_empty($$ select rel, op, code from probes where role = 'anon' and op = 'execute' and code <> '42501' $$,
                'anon cannot execute any function in app, api or rpc');

select is((select count(*) from probes where role = 'authenticated')::int,
          (select 5 * count(*) from targets)::int + (select count(*) from calls)::int,
          'authenticated ran every probe');
select is_empty($$ select rel, op, code from probes where role = 'authenticated' and op = 'select' and code <> '42501' $$,
                'authenticated cannot read any table or view in app or api');
select is_empty($$ select rel, op, code from probes where role = 'authenticated' and op in ('insert', 'update', 'delete', 'truncate') and code <> '42501' $$,
                'authenticated cannot insert, update, delete or truncate anything in app or api');
select is_empty($$ select rel, op, code from probes where role = 'authenticated' and op = 'execute' and code <> '42501' $$,
                'authenticated cannot execute any function in app, api or rpc');

select is_empty($$ select rel, op, code from probes where role = 'service_role' and op = 'select' and code <> '42501' $$,
                'service_role cannot read any table directly (it has BYPASSRLS, so privileges are the wall)');
select is_empty($$ select rel, op, code from probes where role = 'service_role' and op in ('insert', 'update', 'delete', 'truncate') and code <> '42501' $$,
                'service_role cannot write any table directly; writes go through W06 RPCs');
select is_empty($$ select rel, op, code from probes where role = 'service_role' and op = 'execute' and code <> '42501' $$,
                'service_role can execute nothing in app or api (its RPCs are in rpc)');

select is_empty($$ select rel, op, code from probes where role = 'exporter' and op = 'select' and code <> '42501' $$,
                'exporter cannot read any table in app');
-- exporter has USAGE on api, so on a view Postgres may refuse for another reason first:
-- 55000 (a join view cannot take writes) or 42809 (TRUNCATE on a view). Both refuse.
select is_empty($$ select rel, op, code from probes where role = 'exporter' and op in ('insert', 'update', 'delete', 'truncate')
                   and not (code = '42501' or (rel like 'api.%' and code in ('55000', '42809'))) $$,
                'exporter cannot write anything in app or api');
select is_empty($$ select rel, op, code from probes where role = 'exporter' and op = 'execute' and code <> '42501' $$,
                'exporter cannot execute any function in app, api or rpc');

-- The rows are still there and unchanged: the refusals were real.
select ok((select count(*) from app.rides) = (select rides_before + 1 from fx)
          and exists (select 1 from app.rides r join fx using (ride_id) where r.status = 'processed'),
          'the fixture ride survived every probe, and no other ride changed in number');
select ok((select count(*) from app.samples) = (select samples_before + 1 from fx)
          and exists (select 1 from app.samples s join fx using (ride_id) where s.cell_id = 123456789),
          'the fixture sample survived every probe');
select ok((select count(*) from app.rate_limits) = (select limits_before + 1 from fx)
          and (select count(*) from app.deletions) = (select deletions_before + 1 from fx),
          'the limiter row and the tombstone survived every probe');
select is((select count(*) from app.lines where geom_version = '2026-12-20.1')::int, 16, 'the geometry survived every probe');

-- Named cases, for readable failures on the tables that matter most.
set local role anon;
select throws_ok($$ select ride_id, secret_hash from app.rides $$, '42501', null, 'anon: select app.rides is refused');
select throws_ok($$ select lat, lon, cell_id from app.samples $$, '42501', null, 'anon: select app.samples is refused');
select throws_ok($$ select key_hash from app.rate_limits $$, '42501', null, 'anon: select app.rate_limits is refused');
select throws_ok($$ update app.config set value = '[]' where key = 'accepted_geom_versions' $$, '42501', null, 'anon: update app.config is refused');
select throws_ok($$ delete from app.deletions $$, '42501', null, 'anon: delete app.deletions (tombstones) is refused');
select throws_ok($$ select * from api.lines_public $$, '42501', null, 'anon: select api.lines_public is refused');
reset role;

-- Defense in depth: even with a table grant by mistake, RLS without a policy shows
-- no row to a role without BYPASSRLS.
grant usage on schema app to authenticated;
grant select on app.rides, app.samples to authenticated;
set local role authenticated;
select is((select count(*) from app.rides)::int, 0, 'RLS: a mistaken grant on app.rides still shows authenticated no row');
select is((select count(*) from app.samples)::int, 0, 'RLS: a mistaken grant on app.samples still shows authenticated no row');
reset role;

-- New objects are closed by default (default privileges of the migration owner).
create function app.w05_probe_fn() returns int language sql as 'select 1';
create table app.w05_probe_table (x int);
select ok(not has_function_privilege('anon', 'app.w05_probe_fn()', 'EXECUTE')
          and not has_function_privilege('authenticated', 'app.w05_probe_fn()', 'EXECUTE')
          and not has_function_privilege('service_role', 'app.w05_probe_fn()', 'EXECUTE'),
          'a new function in app is not executable by anon, authenticated or service_role');
select ok(not has_table_privilege('anon', 'app.w05_probe_table', 'SELECT')
          and not has_table_privilege('authenticated', 'app.w05_probe_table', 'INSERT')
          and not has_table_privilege('service_role', 'app.w05_probe_table', 'SELECT'),
          'a new table in app grants nothing to anon, authenticated or service_role');

select * from finish();
rollback;
