-- W05 fix round: every schema that is not Supabase's is closed, public holds nothing of
-- ours, and the only door for service_role is the allowlist of RPCs in schema rpc
-- (docs/reviews/W05-review.md findings 1, 3 and 7). Files 01 to 04 look at app and api;
-- this file looks at every schema, so an object put in public or in a new schema by
-- mistake fails here.
begin;
create extension if not exists pgtap with schema extensions;
select plan(21);

-- The roles the Data API runs requests as, plus exporter.
create temp table api_roles (role name) on commit drop;
insert into api_roles values ('anon'), ('authenticated'), ('exporter');

-- Our schemas: every schema except the system ones, those owned by a Supabase role, and
-- the three Supabase schemas that postgres owns. A schema of a new Supabase release
-- that postgres owns fails test 1 loudly instead of slipping past.
create temp table our_schemas on commit drop as
select n.oid, n.nspname::text as nspname from pg_namespace n
where n.nspname not like 'pg\_%' and n.nspname <> 'information_schema'
  and n.nspowner in ('postgres'::regrole, 'pg_database_owner'::regrole)
  and n.nspname not in ('extensions', '_realtime', 'supabase_migrations');

-- Functions service_role may execute. W06 adds one line per RPC, with its argument
-- types, such as ('rpc.ingest_chunk(jsonb)').
create temp table rpc_allowlist (fn text) on commit drop;
insert into rpc_allowlist values
  ('rpc.ingest_chunk(jsonb,bytea,boolean,integer)'),
  ('rpc.finish_ride(jsonb)'),
  ('rpc.delete_ride(jsonb)'),
  ('rpc.gate_request(bytea,boolean)');

-- 1-2 which schemas are ours, and who owns schemas
select set_eq($$ select nspname from our_schemas $$, array['public', 'app', 'api', 'rpc'],
  'the schemas outside Supabase are exactly public, app, api and rpc');

select is_empty($$
  select n.nspname, n.nspowner::regrole from pg_namespace n
  where n.nspowner in (select r.oid from pg_roles r
                       where r.rolname in ('anon', 'authenticated', 'service_role', 'exporter', 'authenticator'))
$$, 'no schema is owned by an API role or exporter');

-- 3-4 nothing of ours outside app, api and rpc, in any schema (public included).
-- Supabase's own objects belong to supabase_admin and its service roles; PostGIS and
-- other extension members are skipped; postgres owns one Supabase table, the migration
-- history.
select is_empty($$
  select c.oid::regclass, c.relkind from pg_class c join pg_namespace n on n.oid = c.relnamespace
  where c.relowner in ('postgres'::regrole, 'exporter'::regrole)
    and c.relkind in ('r', 'p', 'v', 'm', 'f', 'S')
    and n.nspname not in ('app', 'api', 'rpc') and n.nspname not like 'pg\_temp%'
    and c.oid <> 'supabase_migrations.schema_migrations'::regclass
    and not exists (select 1 from pg_depend d where d.classid = 'pg_class'::regclass
                    and d.objid = c.oid and d.deptype = 'e')
$$, 'no table, view, sequence or foreign table of ours lives outside app, api and rpc');

select is_empty($$
  select p.oid::regprocedure from pg_proc p join pg_namespace n on n.oid = p.pronamespace
  where p.proowner in ('postgres'::regrole, 'exporter'::regrole)
    and n.nspname not in ('app', 'api', 'rpc') and n.nspname not like 'pg\_temp%'
    and not exists (select 1 from pg_depend d where d.classid = 'pg_proc'::regclass
                    and d.objid = p.oid and d.deptype = 'e')
$$, 'no function of ours lives outside app, api and rpc');

-- 5-8 in our schemas, anon and authenticated reach no relation or sequence, nor
-- CREATE on a schema; exporter reaches only the api views (01 and 03 cover them).
select is_empty($$
  select r.role, c.oid::regclass, p.priv
  from api_roles r
  cross join pg_class c
  cross join unnest(array['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER', 'MAINTAIN']) p(priv)
  where c.relnamespace in (select oid from our_schemas) and c.relkind in ('r', 'p', 'v', 'm', 'f')
    and case when r.role = 'exporter' and c.relnamespace = 'api'::regnamespace
             then p.priv <> 'SELECT' and (has_table_privilege(r.role, c.oid, p.priv)
                  or has_any_column_privilege(r.role, c.oid, 'INSERT, UPDATE, REFERENCES'))
             else has_table_privilege(r.role, c.oid, p.priv)
                  or has_any_column_privilege(r.role, c.oid, 'SELECT, INSERT, UPDATE, REFERENCES') end
$$, 'anon, authenticated and exporter hold no table or column privilege in our schemas (exporter: SELECT on api only)');

select is_empty($$
  select r.role, c.oid::regclass from api_roles r cross join pg_class c
  where c.relnamespace in (select oid from our_schemas) and c.relkind = 'S'
    and (has_sequence_privilege(r.role, c.oid, 'USAGE') or has_sequence_privilege(r.role, c.oid, 'SELECT')
         or has_sequence_privilege(r.role, c.oid, 'UPDATE'))
$$, 'anon, authenticated and exporter can use no sequence in our schemas');

select is_empty($$
  select r.role, c.oid::regclass, p.priv
  from pg_class c
  cross join (values ('service_role'::name)) r(role)
  cross join unnest(array['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER', 'MAINTAIN']) p(priv)
  where c.relnamespace in (select oid from our_schemas) and c.relkind in ('r', 'p', 'v', 'm', 'f', 'S')
    and (case when c.relkind = 'S'
              then has_sequence_privilege(r.role, c.oid, 'USAGE') or has_sequence_privilege(r.role, c.oid, 'SELECT')
              else has_table_privilege(r.role, c.oid, p.priv)
                   or has_any_column_privilege(r.role, c.oid, 'SELECT, INSERT, UPDATE, REFERENCES') end)
$$, 'service_role holds no privilege on any relation or sequence in our schemas (it has BYPASSRLS)');

select is_empty($$
  select r.role, s.nspname from api_roles r cross join our_schemas s
  where has_schema_privilege(r.role, s.oid, 'CREATE')
     or (s.nspname = 'rpc' and has_schema_privilege(r.role, s.oid, 'USAGE'))
$$, 'anon, authenticated and exporter cannot create in our schemas or use schema rpc');

-- 9-10 functions in our schemas: no API role, exporter or PUBLIC executes any of them
select is_empty($$
  select r.role, p.oid::regprocedure from api_roles r cross join pg_proc p
  where p.pronamespace in (select oid from our_schemas)
    and has_function_privilege(r.role, p.oid, 'EXECUTE')
$$, 'anon, authenticated and exporter can execute no function in our schemas');

select is_empty($$
  select p.oid::regprocedure from pg_proc p
  where p.pronamespace in (select oid from our_schemas)
    and (p.proacl is null or exists (select 1 from aclexplode(p.proacl) a where a.grantee = 0))
$$, 'every function in our schemas has an explicit ACL without PUBLIC');

-- 11-12 service_role executes exactly the allowlist
select is_empty($$
  select p.oid::regprocedure::text from pg_proc p
  where p.pronamespace in (select oid from our_schemas)
    and has_function_privilege('service_role', p.oid, 'EXECUTE')
  except select fn from rpc_allowlist
$$, 'service_role can execute only the functions on the rpc allowlist');

select is_empty($$
  select a.fn from rpc_allowlist a
  where a.fn not like 'rpc.%'
     or to_regprocedure(a.fn) is null
     or not has_function_privilege('service_role', to_regprocedure(a.fn), 'EXECUTE')
$$, 'every allowlisted RPC exists in schema rpc and service_role can execute it');

-- 13-15 the shape of schema rpc
select is_empty($$
  select c.oid::regclass, c.relkind from pg_class c where c.relnamespace = 'rpc'::regnamespace
$$, 'schema rpc holds no table, view or sequence');

select is_empty($$
  select p.oid::regprocedure from pg_proc p
  where p.pronamespace = 'rpc'::regnamespace
    and not (p.prosecdef and p.proowner = 'postgres'::regrole
             and coalesce(p.proconfig, '{}') @> array['search_path=""'])
$$, 'every function in rpc is SECURITY DEFINER, owned by postgres, with an empty search_path');

select ok(has_schema_privilege('service_role', 'rpc', 'USAGE')
          and not has_schema_privilege('service_role', 'rpc', 'CREATE')
          and not has_schema_privilege('service_role', 'app', 'USAGE'),
          'service_role has USAGE on rpc only, and no USAGE on app');

-- 16 SECURITY DEFINER functions of ours, in any schema, pin an empty search_path
select is_empty($$
  select p.oid::regprocedure from pg_proc p join pg_namespace n on n.oid = p.pronamespace
  where p.prosecdef and p.proowner in ('postgres'::regrole, 'exporter'::regrole)
    and n.nspname not like 'pg\_temp%'
    and not exists (select 1 from pg_depend d where d.classid = 'pg_proc'::regclass
                    and d.objid = p.oid and d.deptype = 'e')
    and not coalesce(p.proconfig, '{}') @> array['search_path=""']
$$, 'every SECURITY DEFINER function of ours sets search_path to empty');

-- 17-18 default privileges: whatever postgres creates next, in any schema, starts closed
select is_empty($$
  select d.defaclnamespace::regnamespace, d.defaclobjtype, a.grantee::regrole, a.privilege_type
  from pg_default_acl d, aclexplode(d.defaclacl) a
  where d.defaclrole in ('postgres'::regrole, 'exporter'::regrole)
    and (a.grantee = 0 or a.grantee in (select r.oid from pg_roles r
         where r.rolname in ('anon', 'authenticated', 'service_role', 'authenticator')))
$$, 'no default privilege of postgres gives anything to PUBLIC, anon, authenticated or service_role');

select ok(exists (select 1 from pg_default_acl d
                  where d.defaclrole = 'postgres'::regrole and d.defaclnamespace = 0
                    and d.defaclobjtype = 'f'
                    and not exists (select 1 from aclexplode(d.defaclacl) a where a.grantee = 0)),
          'new functions by postgres get no EXECUTE for PUBLIC (global default privilege)');

-- 19 nothing of ours is published to Realtime
select is_empty($$
  select pt.pubname, pt.schemaname, pt.tablename from pg_publication_tables pt
  where pt.schemaname in (select nspname from our_schemas)
$$, 'no table in our schemas is in a Realtime publication');

-- 20 a new table, view, sequence and function in public, made with no grant statement,
-- are closed to the API roles (the default privileges revoked in 20261222000100).
create table public.w05_probe_t (x int);
create view public.w05_probe_v as select x from public.w05_probe_t;
create sequence public.w05_probe_s;
create function public.w05_probe_f() returns int language sql as 'select 1';
select ok(not exists (
  select 1 from (values ('anon'::name), ('authenticated'), ('service_role')) r(role)
  where has_table_privilege(r.role, 'public.w05_probe_t', 'SELECT')
     or has_table_privilege(r.role, 'public.w05_probe_t', 'INSERT')
     or has_table_privilege(r.role, 'public.w05_probe_v', 'SELECT')
     or has_sequence_privilege(r.role, 'public.w05_probe_s', 'USAGE')
     or has_function_privilege(r.role, 'public.w05_probe_f()', 'EXECUTE')),
  'new objects in public get no grant for anon, authenticated or service_role');

-- 21 the W06 RPCs (grant pattern of 20261222000200_rpc_schema.sql): service_role calls
-- them and they read app; anon, authenticated and exporter are refused; service_role
-- still cannot read app itself. A delete of an unknown ride answers 200 and writes
-- nothing, so the probe changes no state.
create function pg_temp.try(sql text) returns text language plpgsql as $f$
begin
  execute sql;
  return 'ok';
exception when others then
  return sqlstate;
end;
$f$;
grant execute on function pg_temp.try(text) to anon, authenticated, service_role, exporter;
create temp table seen (role text, what text, code text) on commit drop;
grant insert on seen to anon, authenticated, service_role, exporter;
grant exporter to postgres with inherit false, set true;

set local role service_role;
insert into seen values ('service_role', 'rpc', pg_temp.try($q$select rpc.delete_ride('{"ride_id": "00000000-0000-4000-8000-000000000001", "ride_secret": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"}')$q$)),
                        ('service_role', 'app', pg_temp.try('select count(*) from app.geom_versions'));
reset role;
set local role anon;
insert into seen values ('anon', 'rpc', pg_temp.try($q$select rpc.delete_ride('{}')$q$));
reset role;
set local role authenticated;
insert into seen values ('authenticated', 'rpc', pg_temp.try($q$select rpc.delete_ride('{}')$q$));
reset role;
set local role exporter;
insert into seen values ('exporter', 'rpc', pg_temp.try($q$select rpc.delete_ride('{}')$q$));
reset role;

select set_eq($$ select role, what, code from seen $$,
  $$ values ('service_role', 'rpc', 'ok'), ('service_role', 'app', '42501'),
            ('anon', 'rpc', '42501'), ('authenticated', 'rpc', '42501'),
            ('exporter', 'rpc', '42501') $$,
  'grant pattern: service_role calls an rpc function that reads app; others are refused; app stays closed');

select * from finish();
rollback;
