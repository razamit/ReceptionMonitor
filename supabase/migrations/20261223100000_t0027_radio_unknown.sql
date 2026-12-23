-- ReceptionMonitor ticket 0027 (decision 27): a sample without a radio reading is unknown,
-- and an unread data state is not missing data. The rules and their reference:
-- tools/ingest_ref/ingest_ref/summaries.py; tests: supabase/tests/14 and the random cases
-- of supabase/harness/run_summary_cases.py.
--
-- rat, in_service, data_state and transport are all set or all null, and every other radio
-- field needs them. This changes the definitions of 20261222100400 (process_ride),
-- 20261223000200 (staging) and 20261223000400 (statistics):
--   seconds         of samples whose radio was read, in ride_segments and ride_summaries.
--   data_unknown_s  of those, seconds in service with data_state 'unknown'. They are
--                   service, not in no_data_s, and no part of a share of data time.
--   track_km        steps that start at a sample whose radio was read.
--   radio classes   rows of samples whose radio was read; the row 'all' has every sample.
--   dropout         looks past unread samples: out of service before and after them is one
--                   event. In service with an unread data state ends it.
--   no_data         looks past unread samples and past an unread data state.
--   connected_share connected seconds / seconds whose data state is known.
--   nr_share        seconds on NR / seconds. Both are null when their total is 0.

alter table app.samples alter column rat drop not null, alter column in_service drop not null,
  alter column data_state drop not null, alter column transport drop not null;
-- These two constraints are the check of the group. The contract says it with
-- dependentRequired, which pg_jsonschema ignores, so app.contract_valid lets a partial group
-- pass. The insert then fails here, and rpc.ingest_chunk answers 422 "schema" and stores
-- nothing (supabase/tests/14).
alter table app.samples add constraint samples_radio_group
  check (num_nulls(rat, in_service, data_state, transport) in (0, 4));
alter table app.samples add constraint samples_radio_details
  check (rat is not null or num_nonnulls(display_override, rsrp, rsrq, rssi, sinr, cqi, timing_advance,
    nr_ss_rsrp, nr_ss_rsrq, nr_ss_sinr, pci, tac, arfcn, band, bandwidth_khz, neighbour_count,
    cell_info_age_ms, cell_id) = 0);

alter table app.ride_segments add column data_unknown_s integer not null default 0 check (data_unknown_s >= 0);
comment on column app.ride_segments.data_unknown_s is 'Seconds in service whose data state was not read (ticket 0027).';

create or replace function app.rat_class(p_rat text) returns text
language sql immutable set search_path = ''
as $$
  select case p_rat when 'NR' then '5G' when 'LTE' then '4G' when '3G' then '3G'
                    when '2G' then '2G' when 'NONE' then 'none' end
$$;

-- Event rows of a ride, in offset order, without writing them.
create or replace function app.ride_event_rows(p_ride_id uuid)
returns table (kind text, t_offset_s int, duration_s int, line_id text, track_km double precision,
               segment_id text, from_value text, to_value text)
language sql stable set search_path = ''
as $$
  with s as (
    select x.*, lag(x.in_service) over w as prev_service, lag(x.rat) over w as prev_rat,
           lag(x.cell_id) over w as prev_cell, lag(x.pci) over w as prev_pci,
           lead(x.t_offset_s) over w as next_t, max(x.t_offset_s) over () as last_t,
           case when x.rat is null then null
                when not x.in_service then 'dropout'
                when x.data_state = 'unknown' then 'unread'
                when x.data_state = 'connected' then 'connected'
                else 'no_data' end as state
    from app.samples x where x.ride_id = p_ride_id
    window w as (order by x.idx)
  ), seen as (
    -- The samples that can carry on or end a run of each kind; it looks past the others.
    select k.kind, s.idx, s.t_offset_s, s.state = k.kind as hit
    from s cross join (values ('dropout'), ('no_data')) k(kind)
    where s.state is not null and (s.state <> 'unread' or k.kind = 'dropout')
  ), runs as (
    select n.*, count(*) filter (where not n.hit) over (partition by n.kind order by n.idx) as run_no
    from seen n
  ), run_rows as (
    select r.kind, min(r.t_offset_s) as t0, min(r.idx) as first_idx, max(r.idx) as last_idx
    from runs r where r.hit
    group by r.kind, r.run_no
  )
  select q.kind, q.t_offset_s, q.duration_s, q.line_id, q.track_km, q.segment_id, q.from_value, q.to_value
  from (
    select rr.kind, rr.t0 as t_offset_s, coalesce(e.next_t, e.last_t) - rr.t0 as duration_s,
           s.line_id, s.track_km, s.segment_id, null::text as from_value, null::text as to_value,
           rr.first_idx as ord, 0 as sub
    from run_rows rr join s on s.idx = rr.first_idx join s e on e.idx = rr.last_idx
    union all
    select 'rat_change', s.t_offset_s, null, s.line_id, s.track_km, s.segment_id, s.prev_rat, s.rat, s.idx, 1
    from s where s.prev_service and s.in_service and s.prev_rat <> s.rat
    union all
    select 'cell_change', s.t_offset_s, null, s.line_id, s.track_km, s.segment_id,
           coalesce(s.prev_cell::text, s.prev_pci::text), coalesce(s.cell_id::text, s.pci::text), s.idx, 2
    from s
    where (s.prev_cell is not null and s.cell_id is not null and s.prev_cell <> s.cell_id)
       or ((s.prev_cell is null or s.cell_id is null) and s.prev_pci is not null and s.pci is not null
           and s.prev_pci <> s.pci and s.prev_rat = s.rat)
  ) q
  order by q.ord, q.sub
$$;

-- Snap, then write ride_segments and ride_events unless a count passes the cap.
-- Returns the two counts.
create or replace function app.process_ride(p_ride_id uuid, out segment_rows int, out event_rows int)
language plpgsql set search_path = ''
as $$
declare
  cap jsonb := (select c.value from app.config c where c.key = 'summary_cap');
begin
  perform app.snap_ride(p_ride_id);
  select count(*) into event_rows from app.ride_event_rows(p_ride_id);
  select count(distinct (s.segment_id, app.rat_class(s.rat))) into segment_rows
  from app.samples s where s.ride_id = p_ride_id and s.segment_id is not null and s.rat is not null;
  if segment_rows > (cap->>'ride_segments')::int or event_rows > (cap->>'ride_events')::int then
    return;
  end if;

  insert into app.ride_segments (ride_id, segment_id, rat_class, sample_count, seconds,
    rsrp_med, rsrq_med, rssi_med, sinr_med, nr_ss_rsrp_med, nr_ss_rsrq_med, nr_ss_sinr_med,
    probe_count, probe_fail_count, latency_med, down_test_count, down_kbps_med, up_test_count,
    up_kbps_med, no_service_s, no_data_s, data_unknown_s, cell_ids)
  select p_ride_id, x.segment_id, x.rat_class, count(*), sum(x.secs),
    percentile_cont(0.5) within group (order by x.rsrp),
    percentile_cont(0.5) within group (order by x.rsrq),
    percentile_cont(0.5) within group (order by x.rssi),
    percentile_cont(0.5) within group (order by x.sinr),
    percentile_cont(0.5) within group (order by x.nr_ss_rsrp),
    percentile_cont(0.5) within group (order by x.nr_ss_rsrq),
    percentile_cont(0.5) within group (order by x.nr_ss_sinr),
    count(x.probe_ok), count(*) filter (where x.probe_ok = false),
    percentile_cont(0.5) within group (order by case when x.probe_ok then x.latency_ms end),
    count(x.down_kbps), percentile_cont(0.5) within group (order by x.down_kbps),
    count(x.up_kbps), percentile_cont(0.5) within group (order by x.up_kbps),
    coalesce(sum(x.secs) filter (where not x.in_service), 0),
    coalesce(sum(x.secs) filter (where x.in_service and x.data_state not in ('connected', 'unknown')), 0),
    coalesce(sum(x.secs) filter (where x.in_service and x.data_state = 'unknown'), 0),
    array_agg(distinct x.cell_id order by x.cell_id) filter (where x.cell_id is not null)
  from (
    select s.*, app.rat_class(s.rat) as rat_class,
           least(coalesce(lead(s.t_offset_s) over (order by s.idx) - s.t_offset_s, 0), 60) as secs
    from app.samples s where s.ride_id = p_ride_id
  ) x
  where x.segment_id is not null and x.rat is not null
  group by x.segment_id, x.rat_class;

  insert into app.ride_events (ride_id, idx, kind, t_offset_s, duration_s, line_id, track_km,
    segment_id, from_value, to_value)
  select p_ride_id, e.ord - 1, e.kind, e.t_offset_s, e.duration_s, e.line_id,
         e.track_km, e.segment_id, e.from_value, e.to_value
  from app.ride_event_rows(p_ride_id) with ordinality as e(kind, t_offset_s, duration_s, line_id,
    track_km, segment_id, from_value, to_value, ord);
end;
$$;

-- Records the objects, writes the summaries, deletes the samples. Answers as before. The
-- 'all' rows no longer need a radio class row, since a ride that was never read has none.
create or replace function app.stage_ride(p_ride_id uuid, p_archive_key text, p_staged_key text)
returns text
language plpgsql set search_path = ''
as $$
declare
  ride app.rides;
  today date := app.israel_date(app.clock_now());
begin
  perform app.ride_lock(p_ride_id::text);
  select * into ride from app.rides r where r.ride_id = p_ride_id;
  if not found or ride.status not in ('processed', 'quarantined')
     or exists (select 1 from app.ride_objects o where o.ride_id = p_ride_id and o.kind = 'archive') then
    return 'gone';
  end if;
  if (ride.status = 'processed') <> (p_staged_key is not null) then
    raise exception 'stage_ride: staged key must be given for a processed ride only';
  end if;

  insert into app.ride_objects (object_key, kind, ride_id) values (p_archive_key, 'archive', p_ride_id);
  if ride.status = 'processed' then
    insert into app.ride_objects (object_key, kind, ride_id) values (p_staged_key, 'staged', p_ride_id);

    insert into app.ride_segments (ride_id, segment_id, rat_class, sample_count, seconds,
      rsrp_med, rsrq_med, rssi_med, sinr_med, nr_ss_rsrp_med, nr_ss_rsrq_med, nr_ss_sinr_med,
      probe_count, probe_fail_count, latency_med, down_test_count, down_kbps_med, up_test_count,
      up_kbps_med, no_service_s, no_data_s, data_unknown_s, cell_ids)
    select p_ride_id, x.segment_id, 'all', count(*), coalesce(sum(x.secs) filter (where x.rat is not null), 0),
      percentile_cont(0.5) within group (order by x.rsrp),
      percentile_cont(0.5) within group (order by x.rsrq),
      percentile_cont(0.5) within group (order by x.rssi),
      percentile_cont(0.5) within group (order by x.sinr),
      percentile_cont(0.5) within group (order by x.nr_ss_rsrp),
      percentile_cont(0.5) within group (order by x.nr_ss_rsrq),
      percentile_cont(0.5) within group (order by x.nr_ss_sinr),
      count(x.probe_ok), count(*) filter (where x.probe_ok = false),
      percentile_cont(0.5) within group (order by case when x.probe_ok then x.latency_ms end),
      count(x.down_kbps), percentile_cont(0.5) within group (order by x.down_kbps),
      count(x.up_kbps), percentile_cont(0.5) within group (order by x.up_kbps),
      coalesce(sum(x.secs) filter (where not x.in_service), 0),
      coalesce(sum(x.secs) filter (where x.in_service and x.data_state not in ('connected', 'unknown')), 0),
      coalesce(sum(x.secs) filter (where x.in_service and x.data_state = 'unknown'), 0),
      array_agg(distinct x.cell_id order by x.cell_id) filter (where x.cell_id is not null)
    from (
      select s.*, least(coalesce(lead(s.t_offset_s) over (order by s.idx) - s.t_offset_s, 0), 60) as secs
      from app.samples s where s.ride_id = p_ride_id
    ) x
    where x.segment_id is not null
    group by x.segment_id;

    insert into app.ride_summaries (ride_id, sample_count, seconds, track_km, rsrp_med, sinr_med,
      latency_med, down_kbps_med, up_kbps_med, connected_share, nr_share, dropouts)
    select p_ride_id, count(*), coalesce(sum(x.secs) filter (where x.rat is not null), 0), coalesce(sum(x.km_step), 0),
      percentile_cont(0.5) within group (order by coalesce(x.rsrp, x.nr_ss_rsrp)),
      percentile_cont(0.5) within group (order by coalesce(x.sinr, x.nr_ss_sinr)),
      percentile_cont(0.5) within group (order by case when x.probe_ok then x.latency_ms end),
      percentile_cont(0.5) within group (order by x.down_kbps),
      percentile_cont(0.5) within group (order by x.up_kbps),
      (coalesce(sum(x.secs) filter (where x.in_service and x.data_state = 'connected'), 0)::double precision
       / nullif(sum(x.secs) filter (where not x.in_service or x.data_state <> 'unknown'), 0)),
      (coalesce(sum(x.secs) filter (where x.rat = 'NR'), 0)::double precision
       / nullif(sum(x.secs) filter (where x.rat is not null), 0)),
      (select count(*) from app.ride_events e where e.ride_id = p_ride_id and e.kind = 'dropout')
    from (
      select s.*,
             least(coalesce(lead(s.t_offset_s) over w - s.t_offset_s, 0), 60) as secs,
             case when lag(s.rat) over w is not null and lag(s.line_id) over w = s.line_id
                  then abs(s.track_km - lag(s.track_km) over w) end as km_step
      from app.samples s where s.ride_id = p_ride_id
      window w as (order by s.idx)
    ) x;

    update app.rides set staged_on = today where ride_id = p_ride_id;
  end if;
  delete from app.samples where ride_id = p_ride_id;
  return case when ride.status = 'processed' then 'staged' else 'archived' end;
end;
$$;

create or replace function app.refresh_public_stats() returns jsonb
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
         case when rs.seconds > rs.data_unknown_s then
           greatest(0, rs.seconds - rs.data_unknown_s - rs.no_service_s - rs.no_data_s)::double precision
             / (rs.seconds - rs.data_unknown_s) end as connected_share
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
