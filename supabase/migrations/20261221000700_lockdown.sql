-- ReceptionMonitor W05: lock down schemas app and api (plan section 2, T9).
--
-- RLS is enabled on every table in app, with no policy for anyone. Table and function
-- privileges are revoked from PUBLIC, anon, authenticated and service_role. The service
-- role (the ingest function) gets EXECUTE on W06's RPCs only, granted where W06 defines
-- them; it has no direct table access. exporter reads the views in api and nothing else.
-- Later migrations that add tables or functions must keep this state; the pgTAP suite in
-- supabase/tests checks it over every object in both schemas.

do $$
declare
  r record;
begin
  for r in
    select c.oid::regclass as rel, c.relkind
    from pg_class c
    where c.relnamespace in ('app'::regnamespace, 'api'::regnamespace)
      and c.relkind in ('r', 'p', 'v', 'm', 'f', 'S')
  loop
    if r.relkind in ('r', 'p') then
      execute format('alter table %s enable row level security', r.rel);
    end if;
    execute format('revoke all on %s from public, anon, authenticated, service_role, exporter', r.rel);
  end loop;

  for r in
    select p.oid::regprocedure as fn
    from pg_proc p
    where p.pronamespace in ('app'::regnamespace, 'api'::regnamespace)
  loop
    execute format('revoke all on function %s from public, anon, authenticated, service_role, exporter', r.fn);
  end loop;
end
$$;

-- exporter: SELECT on the api views, nothing else.
grant select on all tables in schema api to exporter;
