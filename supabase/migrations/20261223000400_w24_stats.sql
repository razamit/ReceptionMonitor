-- ReceptionMonitor W24: segment_stats, route_stats and field_stats, rebuilt by the weekly
-- job right after app.weekly_release() (plan section 2 "Statistics", section 4
-- thresholds, tickets 0015 and 0019). Granted to nobody.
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
-- field_stats follows the model (publication.field_stats): a value is named with at
-- least field_value_min_rides rides from field_value_min_pairs station pairs in
-- field_value_min_batches publish batches; an unnamed device model folds into
-- '<maker> (other models)', named by the same rule; the rest is 'other'. Counts round
-- down to count_round_to and zero rows go. Medians (plan re-check item 6) are coarse:
-- latency to 10 ms, throughput to 2 significant digits, signal and SINR to 2 dB, and
-- only for a row with at least field_value_min_rides rides before rounding.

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

create function app.coarse(p_value double precision, p_kind text) returns real
language sql immutable set search_path = ''
as $$
  select case
    when p_value is null then null
    when p_kind = 'ms' then (round(p_value / 10) * 10)::real
    when p_kind = 'db' then (round(p_value / 2) * 2)::real
    when p_value <= 0 then 0::real
    else round(p_value::numeric, 1 - floor(log(p_value::numeric))::int)::real end
$$;

create function app.refresh_public_stats() returns jsonb
language plpgsql set search_path = ''
as $$
declare
  gv text := (select c.value #>> '{}' from app.config c where c.key = 'current_geom_version');
  pc jsonb := (select c.value from app.config c where c.key = 'publication');
  n_seg int; n_route int; n_field int;
begin
  delete from app.segment_stats;
  delete from app.route_stats;
  delete from app.field_stats;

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

  insert into app.field_stats (field, value, kind, ride_count, latency_med, down_kbps_med,
    up_kbps_med, rsrp_med, sinr_med)
  with v as (
    select r.*, s.latency_med, s.down_kbps_med, s.up_kbps_med, s.rsrp_med, s.sinr_med,
           least(r.from_station, r.to_station) || '|' || greatest(r.from_station, r.to_station) as pair,
           (select coalesce(o.brand, o.operator) from app.operators o where o.mccmnc = r.operator_mccmnc) as op_brand,
           (select coalesce(o.brand, o.operator) from app.operators o where o.mccmnc = r.sim_mccmnc) as sim_brand
    from app.rides r left join app.ride_summaries s on s.ride_id = r.ride_id
    where r.ride_id in (select p.ride_id from app.visible_ride_periods() p)),
  vals as (
    select v.*, f.field, f.value from v
    cross join lateral (values
      ('device_maker', v.device_maker), ('device_model', v.device_model),
      ('os_version', v.platform || ' ' || v.os_version),
      ('app_version', v.platform || ' ' || v.app_version),
      ('operator_brand', coalesce(v.op_brand, 'other')),
      ('sim_operator', case when v.platform = 'android' then coalesce(v.sim_brand, 'other') end),
      ('roaming', case when v.platform = 'android' then v.roaming::text end),
      ('multi_sim', case when v.platform = 'android' then v.multi_sim::text end),
      ('budget_profile', v.budget_profile), ('filter_version', v.filter_version::text),
      ('day_type', case extract(isodow from app.started_local(v.started_hour))
                     when 5 then 'friday' when 6 then 'saturday' else 'weekday' end)) f(field, value)
    where f.value is not null),
  named1 as (
    select field, value from vals group by field, value
    having count(*) >= (pc->>'field_value_min_rides')::int
       and count(distinct pair) >= (pc->>'field_value_min_pairs')::int
       and count(distinct publish_batch) >= (pc->>'field_value_min_batches')::int),
  step1 as (
    select vals.*, (n.value is not null) as is_named,
           case when n.value is null and vals.field = 'device_model'
                then vals.device_maker || ' (other models)' end as fold
    from vals left join named1 n on n.field = vals.field and n.value = vals.value),
  named2 as (
    select fold from step1 where fold is not null group by fold
    having count(*) >= (pc->>'field_value_min_rides')::int
       and count(distinct pair) >= (pc->>'field_value_min_pairs')::int
       and count(distinct publish_batch) >= (pc->>'field_value_min_batches')::int),
  final as (
    select s.*, case when s.is_named then s.value
                     when n2.fold is not null then s.fold else 'other' end as out_value,
                case when s.is_named and s.value <> 'other' then 'named'
                     when not s.is_named and n2.fold is not null then 'fold' else 'other' end as out_kind
    from step1 s left join named2 n2 on n2.fold = s.fold),
  grouped as (
    select field, out_value, min(out_kind) as out_kind, count(*) as n,
           percentile_cont(0.5) within group (order by latency_med) as lat,
           percentile_cont(0.5) within group (order by down_kbps_med) as down,
           percentile_cont(0.5) within group (order by up_kbps_med) as up,
           percentile_cont(0.5) within group (order by rsrp_med) as rsrp,
           percentile_cont(0.5) within group (order by sinr_med) as sinr
    from final group by field, out_value)
  select field, out_value, case when out_value = 'other' then 'other' else out_kind end,
         n / (pc->>'count_round_to')::int * (pc->>'count_round_to')::int,
         case when ok then app.coarse(lat, 'ms') end, case when ok then app.coarse(down, 'kbps') end,
         case when ok then app.coarse(up, 'kbps') end, case when ok then app.coarse(rsrp, 'db') end,
         case when ok then app.coarse(sinr, 'db') end
  from grouped, lateral (select n >= (pc->>'field_value_min_rides')::int as ok) k
  where n / (pc->>'count_round_to')::int > 0;
  get diagnostics n_field = row_count;

  drop table pg_temp.w24_rs;
  return jsonb_build_object('segment_stats', n_seg, 'route_stats', n_route, 'field_stats', n_field);
end;
$$;
