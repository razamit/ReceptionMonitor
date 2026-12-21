-- ReceptionMonitor W05 fix round: close the schemas the Data API exposes
-- (docs/reviews/W05-review.md finding 1).
--
-- Supabase ships default privileges for role postgres in schemas public and storage that
-- hand every new table, sequence and function to anon, authenticated and service_role.
-- With them, a view or a SECURITY DEFINER function that a later migration puts in
-- public by mistake is readable or callable with the anon key at once, with no grant
-- statement anywhere in our migrations. Revoke them, so every object of ours in any
-- schema starts closed and needs an explicit grant that the suite can see.
--
-- public is exposed (config.jsonc api.schemas, and on the hosted project by default).
-- storage is not exposed, but postgres's defaults there are the same, so they go too.
-- graphql_public and graphql carry defaults of supabase_admin, which our migrations
-- never run as and cannot change; postgres has no CREATE there.

alter default privileges for role postgres in schema public
  revoke all on tables from public, anon, authenticated, service_role;
alter default privileges for role postgres in schema public
  revoke all on sequences from public, anon, authenticated, service_role;
alter default privileges for role postgres in schema public
  revoke all on functions from public, anon, authenticated, service_role;

alter default privileges for role postgres in schema storage
  revoke all on tables from public, anon, authenticated, service_role;
alter default privileges for role postgres in schema storage
  revoke all on sequences from public, anon, authenticated, service_role;
alter default privileges for role postgres in schema storage
  revoke all on functions from public, anon, authenticated, service_role;

-- Nothing of ours lives in public. If an object owned by postgres is there anyway (not
-- part of an extension), take every privilege away from the API roles. The suite then
-- fails on it, since public must hold nothing of ours.
do $$
declare
  r record;
begin
  for r in
    select c.oid::regclass as rel
    from pg_class c
    where c.relnamespace = 'public'::regnamespace
      and c.relowner = 'postgres'::regrole
      and c.relkind in ('r', 'p', 'v', 'm', 'f', 'S')
      and not exists (select 1 from pg_depend d
                      where d.classid = 'pg_class'::regclass and d.objid = c.oid and d.deptype = 'e')
  loop
    execute format('revoke all on %s from public, anon, authenticated, service_role', r.rel);
  end loop;

  for r in
    select p.oid::regprocedure as fn
    from pg_proc p
    where p.pronamespace = 'public'::regnamespace
      and p.proowner = 'postgres'::regrole
      and not exists (select 1 from pg_depend d
                      where d.classid = 'pg_proc'::regclass and d.objid = p.oid and d.deptype = 'e')
  loop
    execute format('revoke all on function %s from public, anon, authenticated, service_role', r.fn);
  end loop;
end
$$;
