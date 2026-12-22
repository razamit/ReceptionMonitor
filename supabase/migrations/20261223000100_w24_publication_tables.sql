-- ReceptionMonitor W24: tables and columns for staging, the weekly release and the public
-- statistics (plan sections 2 and 4, tickets 0015, 0019 and 0020).
--
-- rides.route_id and rides.day_part are set by the weekly release, like period and
-- period_rule, so the public ride view never reads started_hour and a released record
-- never changes. ride_segments gets the rat_class 'all' rows that staging writes from
-- the samples before they are deleted. ride_summaries holds one row per staged ride with
-- the ride level values that route_stats and field_stats need. ride_objects maps a ride
-- to its private Storage objects, which carry random keys (plan section 13, item 13).

alter table app.rides add column route_id text;
alter table app.rides add column day_part text
  check (day_part in ('morning', 'midday', 'evening', 'night'));
alter table app.rides add constraint rides_published_fields
  check (status <> 'published' or (period is not null and period_rule is not null
                                    and day_part is not null and publish_batch is not null
                                    and published_on is not null));

alter table app.ride_segments drop constraint ride_segments_rat_class_check;
alter table app.ride_segments add constraint ride_segments_rat_class_check
  check (rat_class in ('all', '5G', '4G', '3G', '2G', 'none'));

create table app.ride_summaries (
  ride_id uuid primary key references app.rides on delete cascade,
  sample_count smallint not null check (sample_count >= 1),
  seconds integer not null check (seconds >= 0),
  track_km real not null check (track_km >= 0),
  rsrp_med real,
  sinr_med real,
  latency_med real,
  down_kbps_med real,
  up_kbps_med real,
  connected_share real check (connected_share between 0 and 1),
  nr_share real check (nr_share between 0 and 1),
  dropouts smallint not null check (dropouts >= 0)
);
comment on table app.ride_summaries is 'Ride level values written at staging (W24), read by route_stats and field_stats.';

create table app.ride_objects (
  object_key text primary key check (object_key ~ '^(archive|staged)/[0-9a-f]{32}\.json\.gz$'),
  kind text not null check (kind in ('archive', 'staged')),
  ride_id uuid not null,
  unique (ride_id, kind)
);
comment on table app.ride_objects is 'Private Storage objects per ride under random keys. No foreign key: the rows outlive a deleted ride until the nightly job removes its files.';

create table app.releases (
  batch text primary key check (batch ~ '^[0-9]{4}-W[0-5][0-9]$'),
  released_on date not null unique,
  rides integer not null check (rides > 0)
);
comment on table app.releases is 'One row per weekly run that released rides.';

-- segment_stats: rat_class 'all', and the metric names of the public files. A metric row
-- carries the number of rides that measured it; metric 'rides' counts every ride.
alter table app.segment_stats drop constraint segment_stats_rat_class_check;
alter table app.segment_stats add constraint segment_stats_rat_class_check
  check (rat_class in ('all', '5G', '4G', '3G', '2G', 'none'));
alter table app.segment_stats drop constraint segment_stats_metric_check;
alter table app.segment_stats add constraint segment_stats_metric_check
  check (metric in ('rides', 'rsrp', 'latency_ms', 'down_kbps', 'up_kbps', 'connected_share'));
alter table app.segment_stats add constraint segment_stats_rides_positive
  check (ride_count > 0 or metric <> 'rides');

create table app.route_stats (
  route_id text not null,
  period text not null check (period ~ '^(all|[0-9]{4}-(W[0-5][0-9]|M[01][0-9]))$'),
  network_group text not null references app.network_groups,
  platform text not null check (platform in ('android', 'ios', 'all')),
  trust_level text not null check (trust_level in ('attested', 'all')),
  metric text not null check (metric in ('rides', 'rsrp', 'latency_ms', 'down_kbps', 'up_kbps',
                                         'connected_share', 'nr_share', 'dropouts_per_100km')),
  ride_count integer not null check (ride_count >= 0),
  p50 real,
  primary key (route_id, period, network_group, platform, trust_level, metric),
  check (ride_count > 0 or metric <> 'rides')
);
comment on table app.route_stats is 'Per route, period, network group, platform and trust: rides and medians of ride values (ticket 0019: one count per metric).';

-- field_stats: the W05 fix round checks (count a multiple of 5, a named value at least
-- 20 rides) hard-code the production config. They move into a trigger that reads the
-- publication config, so a test project with lower thresholds (plan re-check item 10)
-- keeps the same guard. A model under the floor folds into '<maker> (other models)',
-- which is named by the same rule (ticket 0015); everything left is 'other', which
-- alone may be smaller. kind says which of the three a row is.
alter table app.field_stats drop constraint field_stats_named_value_floor;
alter table app.field_stats drop constraint field_stats_ride_count_check;
alter table app.field_stats add column kind text not null default 'named'
  check (kind in ('named', 'fold', 'other'));
alter table app.field_stats alter column kind drop default;
alter table app.field_stats add constraint field_stats_kind_value
  check ((kind = 'other') = (value = 'other')
         and (kind <> 'fold' or (field = 'device_model' and value like '% (other models)')));
alter table app.field_stats add constraint field_stats_positive check (ride_count > 0);

create function app.field_stats_guard() returns trigger
language plpgsql set search_path = ''
as $$
declare
  pc jsonb := (select c.value from app.config c where c.key = 'publication');
begin
  if pc is null then
    raise exception 'field_stats: no publication config';
  end if;
  if new.ride_count % (pc->>'count_round_to')::int <> 0 then
    raise exception 'field_stats: count not rounded';
  end if;
  if new.kind <> 'other' and new.ride_count < (pc->>'field_value_min_rides')::int then
    raise exception 'field_stats: named value under the floor';
  end if;
  return new;
end;
$$;
create trigger field_stats_guard before insert or update on app.field_stats
  for each row execute function app.field_stats_guard();

do $$
declare
  t text;
begin
  foreach t in array array['app.ride_summaries', 'app.ride_objects', 'app.releases', 'app.route_stats'] loop
    execute format('alter table %s enable row level security', t);
    execute format('revoke all on %s from public, anon, authenticated, service_role, exporter', t);
  end loop;
end
$$;
