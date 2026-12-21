-- ReceptionMonitor W05: operators and ride tables (plan sections 2, 4 and 5).
--
-- W06 writes these through its RPCs (ingest_chunk, finish_ride, delete_ride,
-- process_ride). Check constraints repeat the hard bounds of schema/v1 so that a bug in
-- the RPCs cannot store a value the contract forbids. The full checks C1 to C5 are W06.

create table app.network_groups (
  network_group text primary key check (network_group ~ '^[a-z_]{1,30}$'),
  name text not null,
  verified boolean not null
);
comment on table app.network_groups is 'From schema/operators.json network_groups. A public ride carries only its group.';

create table app.operators (
  mccmnc text primary key check (mccmnc ~ '^[0-9]{5,6}$'),
  brand text,
  operator text not null,
  kind text not null,
  status text not null,
  network_group text not null references app.network_groups,
  host_note text,
  verified boolean not null
);
comment on table app.operators is 'From schema/operators.json plmns (operators_version in app.config).';

create table app.rides (
  ride_id uuid primary key,
  secret_hash bytea not null check (octet_length(secret_hash) = 32),
  status text not null check (status in ('open', 'processed', 'quarantined', 'published')),
  trust smallint not null default 1 check (trust in (1, 2)),
  -- Only while the ride is open, so housekeeping can drop it after 24 hours. Cleared at
  -- finish: a finished ride keeps no time beside its ID, only received_date.
  open_until timestamptz,
  received_date date not null,
  publish_batch text check (publish_batch ~ '^[0-9]{4}-(W[0-5][0-9]|M[01][0-9])$'),
  content_hash bytea unique check (octet_length(content_hash) = 32),
  staged_on date,
  published_on date,
  chunk_count smallint check (chunk_count between 1 and 8),

  -- Header from chunk 0 (schema/v1/ride.schema.json).
  schema_version smallint not null check (schema_version >= 1),
  geom_version text not null references app.geom_versions,
  platform text not null check (platform in ('android', 'ios')),
  app_version text not null check (app_version ~ '^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,4}$'),
  os_version text not null check (os_version ~ '^[0-9]{1,3}$'),
  filter_version integer not null check (filter_version between 1 and 1000),
  budget_profile text not null check (budget_profile in ('light', 'detailed')),
  consent_version integer not null check (consent_version between 1 and 1000),
  device_maker text not null check (device_maker ~ '^[A-Za-z0-9][A-Za-z0-9 ._,()+/-]{0,63}$'),
  device_model text not null check (device_model ~ '^[A-Za-z0-9][A-Za-z0-9 ._,()+/-]{0,63}$'),
  operator_mccmnc text not null check (operator_mccmnc ~ '^[0-9]{5,6}$'),
  operator_name text check (char_length(operator_name) between 1 and 64),
  operator_source text not null check (operator_source in ('api', 'user')),
  network_group text not null references app.network_groups,
  sim_mccmnc text check (sim_mccmnc ~ '^[0-9]{5,6}$'),
  roaming boolean,
  multi_sim boolean,
  -- On the hour. Israel offsets are whole hours, so the epoch is a multiple of 3600.
  started_hour timestamptz not null
    check (extract(epoch from started_hour)::bigint % 3600 = 0),
  duration_s integer not null check (duration_s between 0 and 18000),
  sample_count integer not null check (sample_count between 1 and 3600),
  test_bytes_down bigint not null check (test_bytes_down between 0 and 500000000),
  test_bytes_up bigint not null check (test_bytes_up between 0 and 500000000),
  lateral_p50_m real check (lateral_p50_m between 0 and 100),
  lateral_p90_m real check (lateral_p90_m between 0 and 100),
  attestation_kind text check (attestation_kind in ('play_integrity', 'app_attest')),
  attestation_token text check (char_length(attestation_token) between 16 and 8192),

  -- Set by process_ride from the snapped samples.
  line_ids text[],
  from_station text,
  to_station text,

  check ((status = 'open') = (open_until is not null)),
  check ((attestation_kind is null) = (attestation_token is null)),
  check (platform = 'android' or (sim_mccmnc is null and roaming is null and multi_sim is null)),
  check (platform = 'ios' or (roaming is not null and multi_sim is not null)),
  check ((platform = 'android') = (operator_source = 'api'))
);
create index rides_status_batch on app.rides (status, publish_batch);
create index rides_open_until on app.rides (open_until) where open_until is not null;
comment on table app.rides is 'One row per ride (station-to-station leg). Server only; public fields reach api views only.';
comment on column app.rides.secret_hash is 'SHA-256 of the ride secret. The secret itself is never stored.';

create table app.ride_chunks (
  ride_id uuid not null references app.rides on delete cascade,
  seq smallint not null check (seq between 0 and 7),
  sha256 bytea not null check (octet_length(sha256) = 32),
  sample_count smallint not null check (sample_count between 1 and 500),
  primary key (ride_id, seq)
);

-- One row per kept sample. Deleted once the nightly job has staged the ride.
create table app.samples (
  ride_id uuid not null references app.rides on delete cascade,
  idx smallint not null check (idx between 0 and 3599),
  t_offset_s integer not null check (t_offset_s between 0 and 18000),
  lat double precision not null check (lat between 29.4 and 33.4),
  lon double precision not null check (lon between 34.2 and 35.95),
  loc_source text not null check (loc_source in ('gps', 'interpolated', 'extrapolated')),
  accuracy_m real check (accuracy_m between 0 and 50),
  speed_mps real check (speed_mps between 0 and 100),
  rat text not null check (rat in ('NONE', '2G', '3G', 'LTE', 'NR')),
  in_service boolean not null,
  data_state text not null check (data_state in ('connected', 'connecting', 'disconnected', 'suspended', 'unknown')),
  transport text not null check (transport in ('cellular', 'wifi', 'none', 'other')),
  display_override text check (display_override in ('NONE', 'LTE_CA', 'LTE_ADVANCED_PRO', 'NR_NSA', 'NR_ADVANCED')),
  rsrp smallint check (rsrp between -156 and -31),
  rsrq smallint check (rsrq between -43 and 20),
  rssi smallint check (rssi between -120 and -25),
  sinr smallint check (sinr between -23 and 40),
  cqi smallint check (cqi between 0 and 15),
  timing_advance smallint check (timing_advance between 0 and 3846),
  nr_ss_rsrp smallint check (nr_ss_rsrp between -156 and -31),
  nr_ss_rsrq smallint check (nr_ss_rsrq between -43 and 20),
  nr_ss_sinr smallint check (nr_ss_sinr between -23 and 40),
  pci smallint check (pci between 0 and 1007),
  tac integer check (tac between 0 and 16777215),
  arfcn integer check (arfcn between 0 and 3279165),
  band smallint check (band between 1 and 1024),
  bandwidth_khz integer check (bandwidth_khz between 0 and 400000),
  neighbour_count smallint check (neighbour_count between 0 and 255),
  cell_info_age_ms integer check (cell_info_age_ms between 0 and 3600000),
  cell_id bigint check (cell_id between 0 and 68719476735),
  latency_ms real check (latency_ms between 0 and 60000),
  probe_ok boolean,
  probe_err text check (probe_err in ('timeout', 'no_network', 'dns', 'connect', 'tls', 'http', 'endpoint', 'other')),
  conn_reused boolean,
  connect_ms real check (connect_ms between 0 and 60000),
  colo text check (colo ~ '^[A-Z]{3}$'),
  asn_group text references app.network_groups,
  down_kbps real check (down_kbps between 0 and 10000000),
  down_bytes integer check (down_bytes between 0 and 16000000),
  down_ms integer check (down_ms between 0 and 60000),
  up_kbps real check (up_kbps between 0 and 10000000),
  up_bytes integer check (up_bytes between 0 and 16000000),
  up_ms integer check (up_ms between 0 and 60000),
  test_err text check (test_err in ('timeout', 'cut', 'no_network', 'dns', 'connect', 'tls', 'http', 'endpoint', 'other')),
  battery_pct smallint check (battery_pct between 0 and 100),
  charging boolean,
  screen_on boolean,
  -- Set by process_ride when the sample is snapped.
  line_id text,
  track_km double precision,
  segment_id text,
  primary key (ride_id, idx),
  check ((loc_source = 'gps') = (accuracy_m is not null))
);
comment on table app.samples is 'Samples of rides not yet staged. lat, lon and cell_id never leave the server.';

-- One row per ride, segment and radio class (plan section 2).
create table app.ride_segments (
  ride_id uuid not null references app.rides on delete cascade,
  segment_id text not null,
  rat_class text not null check (rat_class in ('5G', '4G', '3G', '2G', 'none')),
  sample_count smallint not null check (sample_count >= 0),
  seconds integer not null check (seconds >= 0),
  rsrp_med real, rsrq_med real, rssi_med real, sinr_med real,
  nr_ss_rsrp_med real, nr_ss_rsrq_med real, nr_ss_sinr_med real,
  probe_count smallint not null default 0 check (probe_count >= 0),
  probe_fail_count smallint not null default 0 check (probe_fail_count >= 0),
  latency_med real,
  down_test_count smallint not null default 0 check (down_test_count >= 0),
  down_kbps_med real,
  up_test_count smallint not null default 0 check (up_test_count >= 0),
  up_kbps_med real,
  no_service_s integer not null default 0 check (no_service_s >= 0),
  no_data_s integer not null default 0 check (no_data_s >= 0),
  cell_ids bigint[],
  primary key (ride_id, segment_id, rat_class)
);
create index ride_segments_segment_rat on app.ride_segments (segment_id, rat_class);
comment on column app.ride_segments.cell_ids is 'Server only until reviewed (plan section 2).';

create table app.ride_events (
  ride_id uuid not null references app.rides on delete cascade,
  idx smallint not null check (idx between 0 and 999),
  kind text not null check (kind in ('dropout', 'no_data', 'rat_change', 'cell_change')),
  t_offset_s integer not null check (t_offset_s between 0 and 18000),
  duration_s integer check (duration_s between 0 and 18000),
  line_id text,
  track_km double precision,
  segment_id text,
  from_value text,
  to_value text,
  primary key (ride_id, idx)
);
comment on table app.ride_events is 'Dropouts, radio type changes, cell changes. Cell values stay server only until reviewed.';

-- A ride refused by a hard check leaves only its ID for 24 hours, so a retry gets the
-- same 422 (plan section 5, ride states).
create table app.ride_stubs (
  ride_id uuid primary key,
  kind text not null check (kind in ('rejected')),
  expires_at timestamptz not null
);

-- Tombstones. A tombstoned ride_id is refused forever (plan section 4, deletion).
create table app.deletions (
  ride_id uuid primary key,
  deleted_date date not null,
  was_published boolean not null default false,
  publish_batch text,
  archive_removed boolean not null default false,
  staged_removed boolean not null default false,
  public_file_removed boolean not null default false
);
comment on table app.deletions is 'Tombstones. Only released rides may appear in a public list (open decision, plan section 11 row 9).';
