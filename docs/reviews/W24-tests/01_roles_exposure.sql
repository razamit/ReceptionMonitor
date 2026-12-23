-- W24 review, S1: what each role can reach. Read only. Run as postgres on the local stack.
-- Expect: only "exporter SELECT api.*" lines, and service_role EXECUTE on rpc.* only.
\pset format unaligned
\pset tuples_only on
select 'REL ' || r.rolname || ' ' || p.priv || ' ' || n.nspname || '.' || c.relname
from pg_class c join pg_namespace n on n.oid = c.relnamespace,
     (values ('anon'), ('authenticated'), ('service_role'), ('exporter'), ('authenticator')) r(rolname),
     (values ('SELECT'), ('INSERT'), ('UPDATE'), ('DELETE'), ('TRUNCATE'), ('REFERENCES'), ('TRIGGER')) p(priv)
where n.nspname in ('app', 'api', 'rpc') and c.relkind in ('r', 'v', 'm', 'S', 'p')
  and c.relkind <> 'S'
  and has_table_privilege(r.rolname, c.oid, p.priv)
order by 1;
select 'COL ' || r.rolname || ' ' || n.nspname || '.' || c.relname || '.' || a.attname
from pg_class c join pg_namespace n on n.oid = c.relnamespace
join pg_attribute a on a.attrelid = c.oid and a.attnum > 0 and not a.attisdropped,
     (values ('anon'), ('authenticated'), ('service_role')) r(rolname)
where n.nspname in ('app', 'api') and c.relkind in ('r', 'v')
  and has_column_privilege(r.rolname, c.oid, a.attnum, 'SELECT')
order by 1;
select 'FUNC ' || r.rolname || ' ' || p.oid::regprocedure
from pg_proc p join pg_namespace n on n.oid = p.pronamespace,
     (values ('anon'), ('authenticated'), ('service_role'), ('exporter'), ('public')) r(rolname)
where n.nspname in ('app', 'api', 'rpc')
  and (case when r.rolname = 'public' then exists (select 1 from aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a where a.grantee = 0 and a.privilege_type = 'EXECUTE')
       else has_function_privilege(r.rolname, p.oid, 'EXECUTE') end)
order by 1;
select 'SCHEMA ' || r.rolname || ' ' || n.nspname || ' ' || p.priv
from pg_namespace n, (values ('anon'), ('authenticated'), ('service_role'), ('exporter')) r(rolname),
     (values ('USAGE'), ('CREATE')) p(priv)
where n.nspname in ('app', 'api', 'rpc') and has_schema_privilege(r.rolname, n.oid, p.priv) order by 1;
select 'SECDEF ' || p.oid::regprocedure from pg_proc p join pg_namespace n on n.oid = p.pronamespace
where n.nspname in ('app', 'api') and p.prosecdef order by 1;
select 'VIEW ' || c.relname || ' owner=' || pg_get_userbyid(c.relowner) || ' opts=' || coalesce(c.reloptions::text, '-')
from pg_class c where c.relnamespace = 'api'::regnamespace and c.relkind = 'v' order by 1;
select 'ROLE ' || rolname || ' login=' || rolcanlogin || ' bypassrls=' || rolbypassrls || ' super=' || rolsuper || ' connlimit=' || rolconnlimit
from pg_roles where rolname in ('exporter', 'service_role', 'anon', 'authenticated');
select 'MEMBER ' || pg_get_userbyid(m.roleid) || ' <- ' || pg_get_userbyid(m.member) from pg_auth_members m
where pg_get_userbyid(m.roleid) in ('exporter', 'service_role', 'postgres') or pg_get_userbyid(m.member) in ('exporter');
