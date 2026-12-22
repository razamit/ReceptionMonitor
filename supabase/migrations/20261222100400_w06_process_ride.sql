-- ReceptionMonitor W06: process_ride, the snapping and the summaries of a finished ride
-- (plan section 2 tables ride_segments and ride_events, section 5 summary cap).
--
-- Snapping uses the current geometry version (config current_geom_version), so every
-- summary row of every ride refers to the same segments, whatever version the phone
-- used for its filter. A sample gets the line, chainage (track_km) and 1 km segment of
-- its nearest track.
--
-- Definitions (the plan names the columns, not the rules):
--   rat_class   NR 5G, LTE 4G, 3G, 2G, NONE none (5G includes NSA, decision 19).
--   seconds     time a sample stands for: the gap to the next sample, at most 60 s; the
--               last sample counts 0. no_service_s and no_data_s sum the same seconds
--               of samples out of service, or in service without a connected data state.
--   dropout     a run of samples out of service; no_data a run in service whose data
--               state is not connected. duration_s runs to the first sample after the
--               run, or to the last sample of the ride.
--   rat_change  consecutive samples both in service with a different rat.
--   cell_change consecutive samples with different cell_id (both present), else, on the
--               same rat, a different pci (both present).
-- Medians are percentile_cont(0.5) over the samples that carry the value; latency over
-- successful probes. Called by finish_ride only. When the counts pass the summary cap,
-- nothing is written and finish_ride quarantines the ride.

create function app.rat_class(p_rat text) returns text
language sql immutable set search_path = ''
as $$
  select case p_rat when 'NR' then '5G' when 'LTE' then '4G' when '3G' then '3G'
                    when '2G' then '2G' else 'none' end
$$;

-- Snap every sample of a ride to the current geometry. Returns the geometry version used.
create function app.snap_ride(p_ride_id uuid) returns text
language plpgsql set search_path = ''
as $$
declare
  gv text := coalesce((select c.value #>> '{}' from app.config c where c.key = 'current_geom_version'),
                      (select r.geom_version from app.rides r where r.ride_id = p_ride_id));
begin
  update app.samples s
  set line_id = n.line_id,
      track_km = round((n.m / 1000)::numeric, 4)::double precision,
      segment_id = (select g.segment_id from app.segments g
                    where g.geom_version = gv and g.line_id = n.line_id
                      and g.km_start <= n.m / 1000
                    order by g.km_start desc limit 1)
  from app.samples s2
  cross join lateral app.track_nearest(gv, s2.lat, s2.lon) n
  where s2.ride_id = p_ride_id and s.ride_id = s2.ride_id and s.seq = s2.seq and s.pos = s2.pos;

  update app.rides r
  set line_ids = (select array_agg(x.line_id order by x.first_idx)
                  from (select s.line_id, min(s.idx) as first_idx from app.samples s
                        where s.ride_id = p_ride_id and s.line_id is not null
                        group by s.line_id) x)
  where r.ride_id = p_ride_id;
  return gv;
end;
$$;

-- Event rows of a ride, in offset order, without writing them.
create function app.ride_event_rows(p_ride_id uuid)
returns table (kind text, t_offset_s int, duration_s int, line_id text, track_km double precision,
               segment_id text, from_value text, to_value text)
language sql stable set search_path = ''
as $$
  with s as (
    select x.*, lag(x.in_service) over w as prev_service, lag(x.rat) over w as prev_rat,
           lag(x.cell_id) over w as prev_cell, lag(x.pci) over w as prev_pci,
           lag(x.data_state) over w as prev_data, lead(x.t_offset_s) over w as next_t,
           max(x.t_offset_s) over () as last_t,
           lag(case when not x.in_service then 'dropout'
                    when x.data_state <> 'connected' then 'no_data' end) over w as prev_state,
           case when not x.in_service then 'dropout'
                when x.data_state <> 'connected' then 'no_data' end as state
    from app.samples x where x.ride_id = p_ride_id
    window w as (order by x.idx)
  ), runs as (
    select s.*, sum(case when s.state is distinct from s.prev_state then 1 else 0 end)
                  over (order by s.idx) as run_no
    from s
  ), run_rows as (
    select r.state as kind, min(r.t_offset_s) as t0, min(r.idx) as first_idx, max(r.idx) as last_idx
    from runs r where r.state is not null
    group by r.state, r.run_no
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
create function app.process_ride(p_ride_id uuid, out segment_rows int, out event_rows int)
language plpgsql set search_path = ''
as $$
declare
  cap jsonb := (select c.value from app.config c where c.key = 'summary_cap');
begin
  perform app.snap_ride(p_ride_id);
  select count(*) into event_rows from app.ride_event_rows(p_ride_id);
  select count(distinct (s.segment_id, app.rat_class(s.rat))) into segment_rows
  from app.samples s where s.ride_id = p_ride_id and s.segment_id is not null;
  if segment_rows > (cap->>'ride_segments')::int or event_rows > (cap->>'ride_events')::int then
    return;
  end if;

  insert into app.ride_segments (ride_id, segment_id, rat_class, sample_count, seconds,
    rsrp_med, rsrq_med, rssi_med, sinr_med, nr_ss_rsrp_med, nr_ss_rsrq_med, nr_ss_sinr_med,
    probe_count, probe_fail_count, latency_med, down_test_count, down_kbps_med, up_test_count,
    up_kbps_med, no_service_s, no_data_s, cell_ids)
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
    coalesce(sum(x.secs) filter (where x.in_service and x.data_state <> 'connected'), 0),
    array_agg(distinct x.cell_id order by x.cell_id) filter (where x.cell_id is not null)
  from (
    select s.*, app.rat_class(s.rat) as rat_class,
           coalesce(least(lead(s.t_offset_s) over (order by s.idx) - s.t_offset_s, 60), 0) as secs
    from app.samples s where s.ride_id = p_ride_id
  ) x
  where x.segment_id is not null
  group by x.segment_id, x.rat_class;

  insert into app.ride_events (ride_id, idx, kind, t_offset_s, duration_s, line_id, track_km,
    segment_id, from_value, to_value)
  select p_ride_id, e.ord - 1, e.kind, e.t_offset_s, e.duration_s, e.line_id,
         e.track_km, e.segment_id, e.from_value, e.to_value
  from app.ride_event_rows(p_ride_id) with ordinality as e(kind, t_offset_s, duration_s, line_id,
    track_km, segment_id, from_value, to_value, ord);
end;
$$;
