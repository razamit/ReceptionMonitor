-- ReceptionMonitor W24: the public ride and statistics views in schema api (plan section
-- 2 "Postgres", section 4, ticket 0015). Only the role exporter reads them (default
-- privileges of 20261221000100). The jobs copy them to the public files.
--
-- Every view here is security_barrier, so a function in the caller's query cannot see a
-- row before the view's own filter (ticket 0015). The rules they carry:
-- - rides_public: released rides whose filter version is on publish_filter_versions.
--   The only time is period (ISO week, or YYYY-MM for a held ride) and day_part, both
--   set at release. No device, build, operator brand, SIM or hour field.
-- - samples_public, ride_events_public: rides that are processed and not yet staged,
--   which the nightly job stages. No lat, lon or cell_id; events carry no values (cell
--   and radio values stay server only until reviewed, plan section 2).
-- - segment_stats_public, route_stats_public, field_stats_public: the tables that
--   app.refresh_public_stats() wrote from visible rides; field_stats is thresholded and
--   rounded there.
-- - deletions_public: IDs of deleted rides that had been released (plan section 11, row 9
--   assumes a public list of released rides only).
-- - releases_public: batch label and date of each release.
-- Months are written YYYY-MM in public (schema/public/v1 period pattern).

create view api.rides_public with (security_barrier) as
select r.ride_id, r.route_id, r.line_ids, r.from_station, r.to_station,
       pg_catalog.regexp_replace(r.period, '-M', '-') as period, r.day_part,
       r.network_group, r.platform,
       case r.trust when 2 then 'attested' else 'unattested' end as trust,
       r.schema_version, r.geom_version, r.duration_s, r.sample_count,
       r.test_bytes_down, r.test_bytes_up
from app.rides r
where r.status = 'published'
  and r.filter_version in (select x::int from app.config c, jsonb_array_elements_text(c.value) x
                           where c.key = 'publish_filter_versions');

create view api.samples_public with (security_barrier) as
select s.ride_id, s.idx, s.t_offset_s, s.line_id, s.track_km, s.segment_id, s.loc_source,
       s.accuracy_m, s.speed_mps, s.rat, s.in_service, s.data_state, s.transport,
       s.display_override, s.rsrp, s.rsrq, s.rssi, s.sinr, s.cqi, s.timing_advance,
       s.nr_ss_rsrp, s.nr_ss_rsrq, s.nr_ss_sinr, s.pci, s.tac, s.arfcn, s.band,
       s.bandwidth_khz, s.neighbour_count, s.cell_info_age_ms, s.latency_ms, s.probe_ok,
       s.probe_err, s.conn_reused, s.connect_ms, s.colo, s.asn_group, s.down_kbps,
       s.down_bytes, s.down_ms, s.up_kbps, s.up_bytes, s.up_ms, s.test_err, s.battery_pct,
       s.charging, s.screen_on
from app.samples s
where s.ride_id in (select r.ride_id from app.rides r
                    where r.status = 'processed' and r.staged_on is null);

create view api.ride_events_public with (security_barrier) as
select e.ride_id, e.idx, e.kind, e.t_offset_s, e.duration_s, e.line_id, e.track_km, e.segment_id
from app.ride_events e
where e.ride_id in (select r.ride_id from app.rides r
                    where r.status = 'processed' and r.staged_on is null);

create view api.segment_stats_public with (security_barrier) as
select s.geom_version, s.segment_id, s.network_group, s.rat_class, s.platform,
       pg_catalog.regexp_replace(s.period, '-M', '-') as period, s.trust_level, s.metric,
       s.ride_count, s.p10, s.p50, s.p90
from app.segment_stats s;

create view api.route_stats_public with (security_barrier) as
select s.route_id, pg_catalog.regexp_replace(s.period, '-M', '-') as period, s.network_group,
       s.platform, s.trust_level, s.metric, s.ride_count, s.p50
from app.route_stats s;

create view api.field_stats_public with (security_barrier) as
select f.field, f.value, f.ride_count, f.latency_med, f.down_kbps_med, f.up_kbps_med,
       f.rsrp_med, f.sinr_med
from app.field_stats f
where f.ride_count > 0;

create view api.deletions_public with (security_barrier) as
select d.ride_id from app.deletions d where d.was_published;

create view api.releases_public with (security_barrier) as
select r.batch, r.released_on from app.releases r;

-- 20261221000700 granted SELECT on the views that existed then; default privileges
-- cover new views, this repeats it explicitly and revokes the rest.
do $$
declare
  v text;
begin
  foreach v in array array['api.rides_public', 'api.samples_public', 'api.ride_events_public',
    'api.segment_stats_public', 'api.route_stats_public', 'api.field_stats_public',
    'api.deletions_public', 'api.releases_public'] loop
    execute format('revoke all on %s from public, anon, authenticated, service_role, exporter', v);
    execute format('grant select on %s to exporter', v);
  end loop;
end
$$;
