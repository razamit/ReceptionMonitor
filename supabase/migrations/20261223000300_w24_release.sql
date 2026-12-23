-- ReceptionMonitor W24: the weekly release (plan section 4, "Time, publication and
-- identity"), tested against the W30 publication model (tools/ingest_ref/ingest_ref/
-- publication.py). Run as postgres by the weekly job; granted to nobody.
--
-- A ride is due when it is processed and staged, its filter version is in
-- publish_filter_versions, and the run's date is at least the Monday of its received
-- ISO week plus 14 days. Small pair rule (ticket 0020): the undecided due rides of one
-- batch (received ISO week) on one station pair (direction ignored) are counted; under
-- small_pair_rides they are held until every week of their batch month (the month of the
-- batch week's Thursday) is due and then carry that month, so all held rides of a month
-- leave in one run and none shows its week by the run it left in (ticket 0029). The others
-- go out with the ISO week of their start. Fewer than min_batch_rides releasable rides: nothing is
-- released and nothing is decided, so a deletion before the releasing run counts (W30
-- re-check). In a releasing run every undecided due ride keeps its decision for good.

-- The route a released ride belongs to: the shortest route of the current geometry
-- whose parts cover both stations of the ride (station position on a part's line within
-- the part's km range). Null when no route covers both.
create function app.ride_route(p_from text, p_to text) returns text
language sql stable set search_path = ''
as $$
  with gv as (select c.value #>> '{}' as v from app.config c where c.key = 'current_geom_version')
  select ro.route_id from app.routes ro, gv
  where ro.geom_version = gv.v
    and (select bool_and(exists (
           select 1 from app.route_parts p join app.station_lines sl
             on sl.geom_version = p.geom_version and sl.line_id = p.line_id
           where p.geom_version = ro.geom_version and p.route_id = ro.route_id
             and sl.station_id = st
             and sl.km between least(p.km_from, p.km_to) - 0.5 and greatest(p.km_from, p.km_to) + 0.5))
         from unnest(array[p_from, p_to]) st)
  order by ro.length_km, ro.route_id
  limit 1
$$;

create function app.weekly_release() returns jsonb
language plpgsql set search_path = ''
as $$
declare
  today date := app.israel_date(app.clock_now());
  pc jsonb := (select c.value from app.config c where c.key = 'publication');
  allowed int[] := (select array_agg(x::int) from app.config c,
                    jsonb_array_elements_text(c.value) x where c.key = 'publish_filter_versions');
  min_batch int := (pc->>'min_batch_rides')::int;
  small_pair int := (pc->>'small_pair_rides')::int;
  n int;
  batch text := app.week_label(today - 14);
begin
  -- A comparison with a null threshold is not true, so a missing or misspelt key would
  -- switch its rule off (W24 review, finding 3). Stop instead.
  if allowed is null or coalesce(min_batch, 0) < 1 or coalesce(small_pair, 0) < 1 then
    raise exception 'weekly_release: publication config missing';
  end if;
  -- One run at a time, and no ingest call changes a due ride while it runs: the RPCs
  -- lock per ride, so the run locks every due ride.
  perform pg_catalog.pg_advisory_xact_lock(6062, 0);
  perform app.ride_lock(r.ride_id::text) from app.rides r where r.status = 'processed' order by r.ride_id;

  create temp table pg_temp.w24_due on commit drop as
  select r.ride_id, r.period_rule, r.received_date, r.started_hour,
         app.week_label(r.received_date) as batch_week,
         least(r.from_station, r.to_station) || '|' || greatest(r.from_station, r.to_station) as pair
  from app.rides r
  where r.status = 'processed' and r.staged_on is not null
    and r.filter_version = any (allowed)
    and today >= r.received_date - (extract(isodow from r.received_date)::int - 1) + 14;

  alter table pg_temp.w24_due add column rule text, add column period text;
  update pg_temp.w24_due d set rule = coalesce(d.period_rule,
    case when (select count(*) from pg_temp.w24_due e where e.period_rule is null
               and e.batch_week = d.batch_week and e.pair = d.pair) < small_pair
         then 'month' else 'week' end);
  update pg_temp.w24_due d set period = case
    when d.rule = 'week' then app.week_label(app.started_local(d.started_hour)::date)
    -- today - 7 lies in the week after the newest due week. Once that week belongs to a
    -- later month, every week of the batch month is due.
    when app.batch_month(today - 7) > app.batch_month(d.received_date)
      then app.month_label(app.batch_month(d.received_date)) end;

  select count(*) into n from pg_temp.w24_due d where d.period is not null;
  if n < min_batch then
    drop table pg_temp.w24_due;
    return jsonb_build_object('released', 0);
  end if;

  update app.rides r set period_rule = d.rule
  from pg_temp.w24_due d where d.ride_id = r.ride_id and r.period_rule is null;
  update app.rides r
  set status = 'published', publish_batch = batch, period = d.period, published_on = today,
      day_part = app.day_part(extract(hour from app.started_local(r.started_hour))::int),
      route_id = app.ride_route(r.from_station, r.to_station)
  from pg_temp.w24_due d where d.ride_id = r.ride_id and d.period is not null;
  insert into app.releases (batch, released_on, rides) values (batch, today, n)
  on conflict on constraint releases_pkey do update set rides = app.releases.rides + excluded.rides;
  drop table pg_temp.w24_due;
  return jsonb_build_object('released', n, 'batch', batch);
end;
$$;
