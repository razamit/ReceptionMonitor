-- ReceptionMonitor W05: extensions, schemas and roles (plan section 2, "Postgres").
--
-- Split:
--   app  server-only tables and functions. RLS on every table, no policies, no grants to
--        anon or authenticated. Never listed in the Data API schemas.
--   api  public views the export jobs copy to files. Only the role `exporter` reads them.
--
-- Nothing here is exposed to the anon key. The apps reach the server only through the
-- ingest function, which runs with the service role.

create extension if not exists postgis with schema extensions;

create schema if not exists app;
create schema if not exists api;

comment on schema app is 'ReceptionMonitor server-only data. RLS on every table, no policies; anon and authenticated have no access.';
comment on schema api is 'ReceptionMonitor public views. Read only by the exporter role; not exposed in the Data API.';

-- Supabase grants usage on new schemas to nobody by default, but be explicit.
revoke all on schema app from public, anon, authenticated, service_role;
revoke all on schema api from public, anon, authenticated, service_role;

-- Postgres grants EXECUTE on every new function to PUBLIC. That default is global and
-- cannot be revoked per schema, so it is revoked for functions created by postgres in
-- any schema. Supabase's own per-schema grants for `public` stay as they are.
alter default privileges for role postgres revoke execute on functions from public;
alter default privileges for role postgres in schema app revoke all on tables from public, anon, authenticated, service_role;
alter default privileges for role postgres in schema app revoke all on sequences from public, anon, authenticated, service_role;
alter default privileges for role postgres in schema app revoke all on functions from public, anon, authenticated, service_role;
alter default privileges for role postgres in schema api revoke all on tables from public, anon, authenticated, service_role;
alter default privileges for role postgres in schema api revoke all on functions from public, anon, authenticated, service_role;

-- exporter: the nightly and weekly jobs (W24) log in as this role and read only `api`.
-- It is created without login and without a password; the owner sets both on the hosted
-- project out of band (never in git): alter role exporter with login password '...';
do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'exporter') then
    create role exporter nologin noinherit nocreatedb nocreaterole nobypassrls;
  end if;
end
$$;
comment on role exporter is 'ReceptionMonitor export jobs: SELECT on views in schema api only.';

grant usage on schema api to exporter;
-- Every view W24 adds to `api` becomes readable by exporter, and by nobody else.
alter default privileges for role postgres in schema api grant select on tables to exporter;
