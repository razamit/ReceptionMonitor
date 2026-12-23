-- ReceptionMonitor W24: segment_stats and route_stats, rebuilt by the weekly job right
-- after app.weekly_release() (plan section 2 "Statistics", tickets 0015 and 0019).
-- Granted to nobody.
--
-- Visible rides: status published and filter version in publish_filter_versions. One
-- ride counts once per segment and radio class. A ride counts in its own period (ISO
-- week, or month for a held ride), in 'all', and a week ride also in the month of its
-- week (the month of the week's Thursday); a held ride never counts in a week. Trust
-- 'attested' counts trust 2 only, 'all' every visible ride; platform 'all' both.
--
-- segment_stats metrics (one value per ride and segment, from ride_segments):
--   rsrp            rsrp_med, else nr_ss_rsrp_med
--   latency_ms      latency_med (successful probes)
--   down_kbps, up_kbps
--   connected_share (seconds - no_service_s - no_data_s) / seconds, when seconds > 0
-- route_stats metrics (one value per ride, from ride_summaries) add nr_share and
-- dropouts_per_100km (dropouts * 100 / track_km, when track_km >= 1). Each metric row
-- counts the rides that measured it (ticket 0019); p10, p50, p90 are percentile_cont over
-- those rides.
--
-- Every value here is computed from fields that stand in the public ride files, so a
-- change between two weekly copies says nothing that the ride files do not say. There
-- are no statistics by phone, version or SIM (decision 29). A new input that is not in
-- the ride file breaks that: tools/export/tests/checks.py recomputes both tables from
-- the public files alone.

create function app.visible_ride_periods() returns table (ride_id uuid, period text)
language sql stable set search_path = ''
as $$
  with v as (
    select r.* from app.rides r
    where r.status = 'published'
      and r.filter_version in (select x::int from app.config c, jsonb_array_elements_text(c.value) x
                               where c.key = 'publish_filter_versions'))
  select v.ride_id, 'all' from v
  union all select v.ride_id, v.period from v
  union all select v.ride_id, app.month_label(app.batch_month(app.started_local(v.started_hour)::date))
  from v where v.period_rule = 'week'
$$;

create function app.refresh_public_stats() returns jsonb
language plpgsql set search_path = ''
as $$
declare
  gv text := (select c.value #>> '{}' from app.config c where c.key = 'current_geom_version');
  n_seg int; n_route int;
begin
  -- A missing key must not read as "no rides" (W24 review, finding 3).
  if gv is null or not exists (select 1 from app.config c where c.key = 'publish_filter_versions'
                                and jsonb_typeof(c.value) = 'array') then
    raise exception 'refresh_public_stats: config missing';
  end if;
  delete from app.segment_stats;
  delete from app.route_stats;

  -- one row per ride, segment, radio class, period, platform and trust level
  create temp table pg_temp.w24_rs on commit drop as
  select rs.segment_id, r.network_group, rs.rat_class, pl.platform, p.period, t.trust_level,
         rs.ride_id,
         coalesce(rs.rsrp_med, rs.nr_ss_rsrp_med) as rsrp, rs.latency_med as latency_ms,
         rs.down_kbps_med as down_kbps, rs.up_kbps_med as up_kbps,
         case when rs.seconds > 0 then
           greatest(0, (rs.seconds - rs.no_service_s - rs.no_data_s))::double precision / rs.seconds end
           as connected_share
  from app.visible_ride_periods() p
  join app.rides r on r.ride_id = p.ride_id
  join app.ride_segments rs on rs.ride_id = r.ride_id
  join app.segments g on g.geom_version = gv and g.segment_id = rs.segment_id
  cross join lateral (values (r.platform), ('all')) pl(platform)
  cross join lateral (select 'all' union all select 'attested' where r.trust = 2) t(trust_level);

  insert into app.segment_stats (geom_version, segment_id, network_group, rat_class, platform,
    period, trust_level, metric, ride_count, p10, p50, p90)
  select gv, x.segment_id, x.network_group, x.rat_class, x.platform, x.period, x.trust_level,
         m.metric, case when m.metric = 'rides' then count(*) else count(m.v) end,
         percentile_cont(0.1) within group (order by m.v),
         percentile_cont(0.5) within group (order by m.v),
         percentile_cont(0.9) within group (order by m.v)
  from pg_temp.w24_rs x
  cross join lateral (values ('rides', null::double precision), ('rsrp', x.rsrp),
    ('latency_ms', x.latency_ms), ('down_kbps', x.down_kbps), ('up_kbps', x.up_kbps),
    ('connected_share', x.connected_share)) m(metric, v)
  group by x.segment_id, x.network_group, x.rat_class, x.platform, x.period, x.trust_level, m.metric;
  get diagnostics n_seg = row_count;

  insert into app.route_stats (route_id, period, network_group, platform, trust_level, metric,
    ride_count, p50)
  select r.route_id, p.period, r.network_group, pl.platform, t.trust_level, m.metric,
         case when m.metric = 'rides' then count(*) else count(m.v) end,
         percentile_cont(0.5) within group (order by m.v)
  from app.visible_ride_periods() p
  join app.rides r on r.ride_id = p.ride_id
  join app.ride_summaries s on s.ride_id = r.ride_id
  cross join lateral (values (r.platform), ('all')) pl(platform)
  cross join lateral (select 'all' union all select 'attested' where r.trust = 2) t(trust_level)
  cross join lateral (values ('rides', null::double precision), ('rsrp', s.rsrp_med::double precision),
    ('latency_ms', s.latency_med), ('down_kbps', s.down_kbps_med), ('up_kbps', s.up_kbps_med),
    ('connected_share', s.connected_share), ('nr_share', s.nr_share),
    ('dropouts_per_100km', case when s.track_km >= 1 then s.dropouts * 100.0 / s.track_km end)) m(metric, v)
  where r.route_id is not null
  group by r.route_id, p.period, r.network_group, pl.platform, t.trust_level, m.metric;
  get diagnostics n_route = row_count;

  drop table pg_temp.w24_rs;
  return jsonb_build_object('segment_stats', n_seg, 'route_stats', n_route);
end;
$$;
