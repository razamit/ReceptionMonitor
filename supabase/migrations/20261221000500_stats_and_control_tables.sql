-- ReceptionMonitor W05: statistics and control tables (plan sections 2 and 5).
-- W24 fills the statistics; W06 and W07 use the control tables. Control tables hold
-- hashed keys and counters only, never payloads.

-- Per segment, network group, radio class, platform, period and trust level, one row
-- per metric: ride count and median, p10, p90 of the ride medians.
create table app.segment_stats (
  geom_version text not null,
  segment_id text not null,
  network_group text not null references app.network_groups,
  rat_class text not null check (rat_class in ('5G', '4G', '3G', '2G', 'none')),
  platform text not null check (platform in ('android', 'ios', 'all')),
  period text not null,
  trust_level text not null check (trust_level in ('attested', 'all')),
  metric text not null check (metric ~ '^[a-z0-9_]{1,40}$'),
  ride_count integer not null check (ride_count >= 0),
  p10 real,
  p50 real,
  p90 real,
  primary key (geom_version, segment_id, network_group, rat_class, platform, period, trust_level, metric),
  foreign key (geom_version, segment_id) references app.segments on delete cascade
);

-- Per value of one header field. Never crossed with another field, a station pair or a
-- period (plan section 4).
create table app.field_stats (
  field text not null check (field in ('device_maker', 'device_model', 'os_version',
    'app_version', 'operator_brand', 'sim_operator', 'roaming', 'multi_sim',
    'budget_profile', 'filter_version', 'day_type')),
  value text not null,
  ride_count integer not null check (ride_count >= 0 and ride_count % 5 = 0),
  latency_med real,
  down_kbps_med real,
  up_kbps_med real,
  rsrp_med real,
  sinr_med real,
  primary key (field, value)
);

create table app.config (
  key text primary key check (key ~ '^[a-z0-9_]{1,60}$'),
  value jsonb not null,
  note text
);
comment on table app.config is 'Accepted versions, limits, budgets, breaker lines, publication rules (plan section 5).';

-- Per address limits. key_hash is an HMAC of the address (IPv6: of the /64).
create table app.rate_limits (
  scope text not null check (scope in ('requests_hour', 'rides_day')),
  key_hash bytea not null check (octet_length(key_hash) = 32),
  window_start timestamptz not null,
  count integer not null default 0 check (count >= 0),
  primary key (scope, key_hash, window_start)
);
create index rate_limits_window on app.rate_limits (window_start);

-- The daily HMAC key of the limiter. Rotates daily, deleted after 48 hours by
-- housekeeping. W07 may move it to the function's environment instead; then drop it.
create table app.limiter_keys (
  day date primary key,
  key bytea not null check (octet_length(key) = 32)
);

-- Daily budgets (rides, sample rows, archive bytes), per trust class.
create table app.ingest_counters (
  day date not null,
  counter text not null check (counter in ('rides', 'sample_rows', 'archive_bytes',
    'rejected', 'quarantined', 'budget_refused', 'limit_refused', 'breaker_refused')),
  trust_class text not null check (trust_class in ('unattested', 'attested')),
  value bigint not null default 0 check (value >= 0),
  primary key (day, counter, trust_class)
);
