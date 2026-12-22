-- ReceptionMonitor W06: the last sample of a ride counts 0 seconds in ride_segments, as
-- the process_ride migration defines. The first version wrote
-- least(lead(t) - t, 60), and Postgres' least ignores a null, so the last sample counted
-- 60 s (found by supabase/tests/08). Same function otherwise.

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
           least(coalesce(lead(s.t_offset_s) over (order by s.idx) - s.t_offset_s, 0), 60) as secs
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
