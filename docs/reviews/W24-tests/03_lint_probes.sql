-- W24 review: does the lineage lint of supabase/tests/03 see these views? Each probe is a
-- view that would publish a private value. "caught by" lists the checks of test 03 that
-- would fail. All rolled back. Expect every probe to be caught by at least one check.
\pset format unaligned
\pset tuples_only on
begin;
create view api.p1_nested_whole_row as select (x.r).ride_id from (select r from app.rides r) x;
create view api.p2_row_to_json as select row_to_json(x) as j from (select ride_id, secret_hash from app.rides) x;
create view api.p3_system_column as select r.ride_id, r.xmin::text as x from app.rides r;
create view api.p4_own_function as select app.ride_archive_json(r.ride_id) as j from app.rides r;
create view api.p5_order_leak as select r.ride_id from app.rides r order by r.received_date, r.ctid;
create view api.p6_query_to_xml as select query_to_xml('select secret_hash from app.rides', true, true, '') as x;
with reads as (
  select v.relname::text as view, d.refobjid::regclass::text as rel, coalesce(a.attname::text, '') as col
  from pg_class v join pg_rewrite rw on rw.ev_class = v.oid
  join pg_depend d on d.classid = 'pg_rewrite'::regclass and d.objid = rw.oid
                  and d.refclassid = 'pg_class'::regclass and d.refobjid <> v.oid
  left join pg_attribute a on a.attrelid = d.refobjid and a.attnum = d.refobjsubid and d.refobjsubid > 0
  where v.relnamespace = 'api'::regnamespace and v.relname like 'p_\_%'),
probes as (select relname::text as view, oid from pg_class where relnamespace = 'api'::regnamespace and relname like 'p_\_%')
select p.view || ': whole_row=' ||
  (select count(*) from pg_rewrite rw where rw.ev_class = p.oid and rw.ev_action::text ~ ':varattno 0 ')::text
  || ' own_function=' ||
  (select count(*) from pg_rewrite rw join pg_depend d on d.classid = 'pg_rewrite'::regclass and d.objid = rw.oid
     and d.refclassid = 'pg_proc'::regclass join pg_proc f on f.oid = d.refobjid
   where rw.ev_class = p.oid and f.pronamespace <> 'pg_catalog'::regnamespace)::text
  || ' reads=' || coalesce((select string_agg(distinct r.rel || '.' || r.col, ',') from reads r where r.view = p.view), '(none)')
  || '  [an unpinned view is also caught by the pinned column list]'
from probes p order by 1;
-- p6 passes every catalog check except the pinned view list. Does it leak as exporter?
grant exporter to postgres with inherit false, set true;
set local role exporter;
do $$ begin
  perform * from api.p6_query_to_xml;
  raise notice 'p6: exporter READ the secret hashes through query_to_xml';
exception when insufficient_privilege then
  raise notice 'p6: exporter is denied inside query_to_xml (the function runs as the caller)';
end $$;
reset role;
rollback;
