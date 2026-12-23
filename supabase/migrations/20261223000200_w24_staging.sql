-- ReceptionMonitor W24: nightly staging (plan section 1 "Export jobs", section 5 ride
-- states). The nightly job (tools/export) runs these as postgres; they are granted to
-- nobody (default privileges revoke EXECUTE from PUBLIC).
--
-- For each finished ride the job first writes two private objects under random keys:
-- the archive (the ride as uploaded, read from app.samples) and, for a processed ride,
-- the staged public part (samples and events read through the api views). Then
-- app.stage_ride records the keys, writes the ride level summaries that need the
-- samples, deletes the samples and sets staged_on, in one transaction under the ride
-- lock that the RPCs take, so a delete cannot interleave. A quarantined ride is
-- archived only.
--
-- Definitions (the plan names the values, not the rules):
--   rat_class 'all' row  every sample of the ride on the segment, same medians as
--                        process_ride's per radio class rows.
--   signal               rsrp, or nr_ss_rsrp when rsrp is absent (5G standalone).
--   connected_share      seconds in service with a connected data state / seconds.
--   nr_share             seconds on NR / seconds.
--   track_km             sum of |track_km| steps between consecutive samples on one line.
--   dropouts             ride_events of kind 'dropout'.

create function app.week_label(p_day date) returns text
language sql immutable set search_path = ''
as $$ select pg_catalog.to_char(p_day, 'IYYY-"W"IW') $$;

-- Month of an ISO week: the month of its Thursday (W30 review finding 5).
create function app.batch_month(p_day date) returns date
language sql immutable set search_path = ''
as $$
  select pg_catalog.date_trunc('month',
           p_day - (extract(isodow from p_day)::int - 1) + 3)::date
$$;

create function app.month_label(p_first date) returns text
language sql immutable set search_path = ''
as $$ select pg_catalog.to_char(p_first, 'YYYY-"M"MM') $$;

create function app.day_part(p_hour int) returns text
language sql immutable set search_path = ''
as $$
  select case when p_hour between 5 and 9 then 'morning'
              when p_hour between 10 and 14 then 'midday'
              when p_hour between 15 and 19 then 'evening'
              else 'night' end
$$;

create function app.started_local(p_started timestamptz) returns timestamp
language sql immutable set search_path = ''
as $$ select p_started at time zone 'Asia/Jerusalem' $$;

-- The archive of a ride: its header and samples as uploaded, without ride ID, secret or
-- server columns. Read by the nightly job before stage_ride deletes the samples. The header
-- is an allow list, so a column added to app.rides later stays out until someone puts it
-- here (W24 review, note 15). Test 12 pins the keys of both parts.
create function app.ride_archive_json(p_ride_id uuid) returns jsonb
language sql stable set search_path = ''
as $$
  select jsonb_build_object(
    'ride', (select jsonb_object_agg(h.key, h.value) from jsonb_each(jsonb_strip_nulls(to_jsonb(r))) h
             where h.key = any (array['schema_version', 'geom_version', 'platform', 'app_version',
               'os_version', 'filter_version', 'budget_profile', 'consent_version', 'device_maker',
               'device_model', 'operator_mccmnc', 'operator_name', 'operator_source', 'sim_mccmnc',
               'roaming', 'multi_sim', 'started_hour', 'duration_s', 'sample_count',
               'test_bytes_down', 'test_bytes_up', 'lateral_p50_m', 'lateral_p90_m',
               'attestation_kind'])),
    'samples', coalesce((select jsonb_agg(jsonb_strip_nulls(to_jsonb(s) - array['ride_id', 'idx',
                           'seq', 'pos', 'line_id', 'track_km', 'segment_id']) order by s.idx)
                         from app.samples s where s.ride_id = r.ride_id), '[]'::jsonb))
  from app.rides r where r.ride_id = p_ride_id
$$;

-- Records the objects, writes the summaries, deletes the samples. Answers 'staged',
-- 'archived' (quarantined ride), or 'gone' when the ride was deleted or staged in the
-- meantime: the caller then removes the objects it wrote.
create function app.stage_ride(p_ride_id uuid, p_archive_key text, p_staged_key text)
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
      up_kbps_med, no_service_s, no_data_s, cell_ids)
    select p_ride_id, x.segment_id, 'all', count(*), sum(x.secs),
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
      select s.*, least(coalesce(lead(s.t_offset_s) over (order by s.idx) - s.t_offset_s, 0), 60) as secs
      from app.samples s where s.ride_id = p_ride_id
    ) x
    where x.segment_id is not null
      and exists (select 1 from app.ride_segments rs where rs.ride_id = p_ride_id)
    group by x.segment_id;

    insert into app.ride_summaries (ride_id, sample_count, seconds, track_km, rsrp_med, sinr_med,
      latency_med, down_kbps_med, up_kbps_med, connected_share, nr_share, dropouts)
    select p_ride_id, count(*), sum(x.secs), coalesce(sum(x.km_step), 0),
      percentile_cont(0.5) within group (order by coalesce(x.rsrp, x.nr_ss_rsrp)),
      percentile_cont(0.5) within group (order by coalesce(x.sinr, x.nr_ss_sinr)),
      percentile_cont(0.5) within group (order by case when x.probe_ok then x.latency_ms end),
      percentile_cont(0.5) within group (order by x.down_kbps),
      percentile_cont(0.5) within group (order by x.up_kbps),
      case when sum(x.secs) > 0 then
        (coalesce(sum(x.secs) filter (where x.in_service and x.data_state = 'connected'), 0)::real
         / sum(x.secs)) end,
      case when sum(x.secs) > 0 then
        (coalesce(sum(x.secs) filter (where x.rat = 'NR'), 0)::real / sum(x.secs)) end,
      (select count(*) from app.ride_events e where e.ride_id = p_ride_id and e.kind = 'dropout')
    from (
      select s.*,
             least(coalesce(lead(s.t_offset_s) over w - s.t_offset_s, 0), 60) as secs,
             case when lag(s.line_id) over w = s.line_id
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
