-- ReceptionMonitor W0025 S4: the config of the server re-check
-- (docs/plans/2026-12-23-server-recheck.md, section 3).
--
-- `filter_recheck` holds the filter's own values that the server's rules read, copied from
-- schema/params.json by hand; supabase/harness/run_privacy_fixtures.py config compares them.
-- `position_tol_m`, `line_tol_m` and `c7_max_slow_stretch_s` come with config_v1.

insert into app.config (key, value, note) values
  ('filter_recheck', $rm_json${"f4_max_fix_gap_s":15,"f4_min_advance_m":60,"f4_min_fixes":3,"f4_min_speed_mps":8,"f5_station_stop_split_s":180,"f5_track_stop_max_s":480,"f6_same_place":[["hamifratz-central","hamifratz-central-emek"]],"f7_max_extension_s":1200,"f7_max_open_m":3000,"f7_max_track_m":20000}$rm_json$::jsonb,
   'params.json filter values the server re-check uses (W06 F7 checks, W0025 rules A to F)')
on conflict (key) do update set value = excluded.value, note = excluded.note;

-- The relations of the versions that are here already; they need the F7 reach from above.
select app.derive_geometry(g.geom_version) from app.geom_versions g order by g.geom_version;

-- Missing config fails closed: every value that the RPCs read, the new ones included.
create or replace function app.require_config() returns void
language plpgsql stable set search_path = ''
as $$
declare
  bad text;
begin
  select r.k || coalesce('.' || r.f, '') into bad
  from (values
    ('accepted_schema_versions', null, 'array'), ('accepted_filter_versions', null, 'array'),
    ('accepted_geom_versions', null, 'array'),
    ('server_checks', 'c1_max_track_distance_m', 'number'), ('server_checks', 'c2_max_age_days', 'number'),
    ('server_checks', 'c3_max_overshoot_m', 'number'), ('server_checks', 'c4_max_speed_mps', 'number'),
    ('server_checks', 'c4_max_stop_s', 'number'), ('server_checks', 'c4_min_progress_m', 'number'),
    ('server_checks', 'c5_mcc', 'string'), ('server_checks', 'c7_max_slow_stretch_s', 'number'),
    ('server_checks', 'position_tol_m', 'number'), ('server_checks', 'line_tol_m', 'number'),
    ('per_ride', 'max_chunks', 'number'), ('per_ride', 'max_samples_per_chunk', 'number'),
    ('per_address', 'rides_per_day_attested', 'number'), ('per_address', 'rides_per_day_pressure', 'number'),
    ('per_address', 'rides_per_day_unattested', 'number'),
    ('daily_budget', 'rides', 'number'), ('daily_budget', 'sample_rows', 'number'),
    ('daily_budget', 'archive_bytes', 'number'), ('daily_budget', 'unattested_share', 'number'),
    ('daily_budget', 'pressure_at', 'number'),
    ('summary_cap', 'ride_segments', 'number'), ('summary_cap', 'ride_events', 'number'),
    ('breaker', 'db_attested_only_bytes', 'number'), ('breaker', 'db_closed_bytes', 'number'),
    ('breaker', 'storage_attested_only_bytes', 'number'), ('breaker', 'storage_closed_bytes', 'number'),
    ('housekeeping', 'open_ride_hours', 'number'), ('housekeeping', 'rejected_stub_hours', 'number'),
    ('filter_recheck', 'f4_min_speed_mps', 'number'), ('filter_recheck', 'f4_max_fix_gap_s', 'number'),
    ('filter_recheck', 'f4_min_fixes', 'number'), ('filter_recheck', 'f4_min_advance_m', 'number'),
    ('filter_recheck', 'f5_station_stop_split_s', 'number'), ('filter_recheck', 'f5_track_stop_max_s', 'number'),
    ('filter_recheck', 'f6_same_place', 'array'), ('filter_recheck', 'f7_max_extension_s', 'number'),
    ('filter_recheck', 'f7_max_track_m', 'number'), ('filter_recheck', 'f7_max_open_m', 'number')
  ) r(k, f, t)
  left join app.config c on c.key = r.k
  where jsonb_typeof(case when r.f is null then c.value else c.value->r.f end) is distinct from r.t
  order by r.k, r.f
  limit 1;
  if bad is not null then
    raise exception 'app.config: % is missing or has the wrong type', bad;
  end if;
end;
$$;

-- C7, the longest slow stretch, is a hard check: its refusal leaves a stub like the others.
alter table app.ride_stubs drop constraint ride_stubs_check_name_check;
alter table app.ride_stubs add constraint ride_stubs_check_name_check
  check (check_name in ('schema', 'limits', 'C1', 'C2', 'C3', 'C7'));
