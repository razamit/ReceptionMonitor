-- W05 S2: the catalog proves schemas app and api are closed (plan section 2, T9).
-- Every check runs over every object in both schemas, so it also guards the tables,
-- views and functions that W06, W07 and W24 add later.
begin;
create extension if not exists pgtap with schema extensions;
select plan(27);

-- Roles that must never reach app or api. service_role is the ingest function: it gets
-- EXECUTE on W06's RPCs only, never a table. exporter reads api views only.
create temp table outsiders (role name) on commit drop;
insert into outsiders values ('anon'), ('authenticated'), ('service_role'), ('exporter');
grant select on outsiders to public;

-- 1-4 schema usage
select is_empty($$
  select r.role, s.nspname from outsiders r cross join (values ('app'::name)) s(nspname)
  where has_schema_privilege(r.role, s.nspname, 'USAGE') or has_schema_privilege(r.role, s.nspname, 'CREATE')
$$, 'anon, authenticated, service_role and exporter have no USAGE or CREATE on schema app');

select is_empty($$
  select r.role from outsiders r
  where r.role <> 'exporter'
    and (has_schema_privilege(r.role, 'api', 'USAGE') or has_schema_privilege(r.role, 'api', 'CREATE'))
$$, 'anon, authenticated and service_role have no USAGE or CREATE on schema api');

select ok(has_schema_privilege('exporter', 'api', 'USAGE')
          and not has_schema_privilege('exporter', 'api', 'CREATE'),
          'exporter has USAGE but not CREATE on schema api');

select is_empty($$
  select n.nspname, a.privilege_type
  from pg_namespace n, aclexplode(n.nspacl) a
  where n.nspname in ('app', 'api') and a.grantee = 0
$$, 'PUBLIC holds nothing on schemas app and api');

-- 5 every table in app has RLS on
select is_empty($$
  select c.relname from pg_class c
  where c.relnamespace = 'app'::regnamespace and c.relkind in ('r', 'p')
    and not c.relrowsecurity
$$, 'RLS is enabled on every table in app');

-- 6 no policy at all, so RLS lets nobody without BYPASSRLS see a row
select is_empty($$
  select schemaname, tablename, policyname from pg_policies where schemaname in ('app', 'api')
$$, 'no RLS policy exists in app or api');

-- 7 the expected table list, so a new table shows up here and gets a thought
select set_eq($$
  select c.relname::text from pg_class c
  where c.relnamespace = 'app'::regnamespace and c.relkind in ('r', 'p')
$$, array['geom_versions', 'lines', 'track', 'tunnels', 'segments', 'stations',
  'station_lines', 'junctions', 'routes', 'route_parts', 'underground_reach',
  'network_groups', 'operators', 'rides', 'ride_chunks', 'samples', 'ride_segments',
  'ride_events', 'ride_stubs', 'deletions', 'segment_stats', 'config',
  'rate_limits', 'ingest_counters', 'contract_schemas', 'size_measurements',
  'test_clock', 'ride_summaries', 'ride_objects', 'releases', 'route_stats',
  'track_nodes', 'track_node_dist', 'station_near'],
  'app holds exactly the W05, W06, W24 and W0025 tables (W07 dropped limiter_keys)');

-- 8 no table privilege of any kind for the outsiders on any relation in app
select is_empty($$
  select r.role, c.oid::regclass, p.priv
  from outsiders r
  cross join pg_class c
  cross join unnest(array['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER', 'MAINTAIN']) p(priv)
  where c.relnamespace = 'app'::regnamespace and c.relkind in ('r', 'p', 'v', 'm', 'f')
    and has_table_privilege(r.role, c.oid, p.priv)
$$, 'anon, authenticated, service_role and exporter hold no privilege on any relation in app');

-- 9 nor a column privilege
select is_empty($$
  select r.role, c.oid::regclass
  from outsiders r cross join pg_class c
  where c.relnamespace = 'app'::regnamespace and c.relkind in ('r', 'p', 'v', 'm', 'f')
    and has_any_column_privilege(r.role, c.oid, 'SELECT, INSERT, UPDATE, REFERENCES')
$$, 'no outsider holds a column privilege on any relation in app');

-- 10 PUBLIC holds nothing on any relation in app or api
select is_empty($$
  select c.oid::regclass, a.privilege_type
  from pg_class c, aclexplode(c.relacl) a
  where c.relnamespace in ('app'::regnamespace, 'api'::regnamespace) and a.grantee = 0
$$, 'PUBLIC holds no privilege on any relation in app or api');

-- 11 sequences: none in app or api, or none reachable
select is_empty($$
  select r.role, c.oid::regclass from outsiders r cross join pg_class c
  where c.relnamespace in ('app'::regnamespace, 'api'::regnamespace) and c.relkind = 'S'
    and (has_sequence_privilege(r.role, c.oid, 'USAGE') or has_sequence_privilege(r.role, c.oid, 'SELECT')
      or has_sequence_privilege(r.role, c.oid, 'UPDATE'))
$$, 'no outsider can use a sequence in app or api');

-- 12 anon, authenticated, service_role: nothing on api views either
select is_empty($$
  select r.role, c.oid::regclass, p.priv
  from outsiders r
  cross join pg_class c
  cross join unnest(array['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER', 'MAINTAIN']) p(priv)
  where r.role <> 'exporter'
    and c.relnamespace = 'api'::regnamespace
    and (has_table_privilege(r.role, c.oid, p.priv) or has_any_column_privilege(r.role, c.oid, 'SELECT, INSERT, UPDATE, REFERENCES'))
$$, 'anon, authenticated and service_role hold no privilege on any relation in api');

-- 13 exporter: SELECT on every api relation, and no other privilege
select is_empty($$
  select c.oid::regclass from pg_class c
  where c.relnamespace = 'api'::regnamespace and c.relkind in ('r', 'p', 'v', 'm', 'f')
    and not has_table_privilege('exporter', c.oid, 'SELECT')
$$, 'exporter can SELECT every relation in api');

select is_empty($$
  select c.oid::regclass, p.priv from pg_class c
  cross join unnest(array['INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER', 'MAINTAIN']) p(priv)
  where c.relnamespace = 'api'::regnamespace and has_table_privilege('exporter', c.oid, p.priv)
$$, 'exporter cannot write, truncate, reference, trigger or maintain any relation in api');

-- 15 api holds views only: no table that could hold data outside RLS
select is_empty($$
  select c.oid::regclass, c.relkind from pg_class c
  where c.relnamespace = 'api'::regnamespace and c.relkind not in ('v', 'i')
$$, 'schema api holds views only');

-- 16 functions in app and api: nobody but their owner may execute them
select is_empty($$
  select r.role, p.oid::regprocedure from outsiders r cross join pg_proc p
  where p.pronamespace in ('app'::regnamespace, 'api'::regnamespace)
    and has_function_privilege(r.role, p.oid, 'EXECUTE')
$$, 'no outsider can execute a function in app or api (W06 RPCs live in schema rpc, see 05)');

-- 16b schema rpc: only service_role executes, and only the three W06 RPCs and W07's
-- gate_request; every one is
-- SECURITY DEFINER with an empty search_path and VOLATILE (PostgREST answers GET for
-- STABLE and IMMUTABLE functions).
select set_eq($$
  select r.role || ' ' || p.oid::regprocedure::text from outsiders r cross join pg_proc p
  where p.pronamespace = 'rpc'::regnamespace and has_function_privilege(r.role, p.oid, 'EXECUTE')
$$, array['service_role rpc.delete_ride(jsonb)', 'service_role rpc.finish_ride(jsonb)',
          'service_role rpc.gate_request(bytea,boolean)',
          'service_role rpc.ingest_chunk(jsonb,bytea,boolean,integer)'],
  'in schema rpc only service_role executes, and only ingest_chunk, finish_ride, delete_ride and gate_request');
select is_empty($$
  select p.oid::regprocedure from pg_proc p
  where p.pronamespace = 'rpc'::regnamespace
    and (not p.prosecdef or p.provolatile <> 'v' or p.proowner <> 'postgres'::regrole
         or not coalesce(p.proconfig @> array['search_path=""'], false))
$$, 'every rpc function is a VOLATILE SECURITY DEFINER owned by postgres with an empty search_path');

-- 17 a null proacl means the default ACL, which lets PUBLIC execute
select is_empty($$
  select p.oid::regprocedure from pg_proc p
  where p.pronamespace in ('app'::regnamespace, 'api'::regnamespace)
    and (p.proacl is null or exists (select 1 from aclexplode(p.proacl) a where a.grantee = 0))
$$, 'every function in app and api has an explicit ACL without PUBLIC');

-- 18 role attributes
select is_empty($$
  select rolname from pg_roles
  where rolname in ('anon', 'authenticated', 'exporter')
    and (rolsuper or rolbypassrls or rolcreaterole or rolcreatedb or rolreplication)
$$, 'anon, authenticated and exporter are not superuser, BYPASSRLS, CREATEROLE, CREATEDB or REPLICATION');

-- Locally exporter has no login. On the hosted project the owner enables it out of band
-- with a connection limit (README), so the suite passes there too; a plain LOGIN fails.
select ok((select not rolcanlogin or rolconnlimit between 1 and 4 from pg_roles where rolname = 'exporter'),
          'exporter cannot log in, or only with the connection limit the owner sets out of band');

-- 20 nobody is a member of exporter except postgres, which created it (ADMIN only, no
-- INHERIT, no SET). A member such as authenticator could switch to exporter.
select is_empty($$
  select m.member::regrole, m.inherit_option, m.set_option from pg_auth_members m
  where m.roleid = 'exporter'::regrole
    and not (m.member = 'postgres'::regrole and not m.inherit_option and not m.set_option)
$$, 'no role but postgres (ADMIN only) is a member of exporter');

-- 21 no outsider inherits a stronger role
select is_empty($$
  select r.role, s.rolname from outsiders r cross join pg_roles s
  where r.role <> s.rolname
    and s.rolname in ('postgres', 'service_role', 'exporter', 'supabase_admin', 'anon', 'authenticated')
    and pg_has_role(r.role, s.rolname, 'USAGE')
$$, 'anon, authenticated, service_role and exporter inherit no other of these roles');

-- 22 ownership: every object in app and api belongs to postgres
select is_empty($$
  select c.oid::regclass, c.relowner::regrole from pg_class c
  where c.relnamespace in ('app'::regnamespace, 'api'::regnamespace) and c.relowner <> 'postgres'::regrole
$$, 'every relation in app and api is owned by postgres');

select is_empty($$
  select p.oid::regprocedure, p.proowner::regrole from pg_proc p
  where p.pronamespace in ('app'::regnamespace, 'api'::regnamespace) and p.proowner <> 'postgres'::regrole
$$, 'every function in app and api is owned by postgres');

-- 24 api views run with their owner's rights; security_invoker would need exporter
-- privileges on app
select is_empty($$
  select c.oid::regclass from pg_class c
  where c.relnamespace = 'api'::regnamespace and c.relkind = 'v'
    and coalesce(c.reloptions, '{}') @> array['security_invoker=true']
$$, 'no api view uses security_invoker, so exporter needs no privilege on app');

-- 25 SECURITY DEFINER functions in app and api pin an empty search_path. A list such as
-- `public, pg_temp` would let an object created in public shadow a built-in.
select is_empty($$
  select p.oid::regprocedure from pg_proc p
  where p.pronamespace in ('app'::regnamespace, 'api'::regnamespace) and p.prosecdef
    and not coalesce(p.proconfig, '{}') @> array['search_path=""']
$$, 'every SECURITY DEFINER function in app and api sets search_path to empty');

select * from finish();
rollback;
