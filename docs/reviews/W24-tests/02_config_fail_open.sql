-- W24 review finding: app.weekly_release() fails open when a threshold key is missing
-- from config 'publication' (a null comparison is not true, so the guard does not fire).
-- Needs a database with at least 3 released rides (for example after
-- attack_field_stats_diff.py). Everything is rolled back.
\pset format unaligned
\pset tuples_only on
begin;
create temp table t3 on commit drop as
  select ride_id from app.rides where status = 'published' order by ride_id limit 3;
-- three rides on (most likely) three pairs go back to "due and undecided"
update app.rides set status = 'processed', period = null, period_rule = null, day_part = null,
  publish_batch = null, published_on = null, route_id = null
where ride_id in (select ride_id from t3);
select 'config before: ' || value::text from app.config where key = 'publication';
savepoint a;
select 'with the full config: ' || app.weekly_release()::text;
rollback to a;
update app.config set value = value - 'min_batch_rides' - 'small_pair_rides' where key = 'publication';
select 'keys missing: ' || app.weekly_release()::text;
select 'released under the minimum, rule ' || period_rule || ', period ' || period
from app.rides where ride_id in (select ride_id from t3);
rollback;
