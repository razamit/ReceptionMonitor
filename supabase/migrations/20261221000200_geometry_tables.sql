-- ReceptionMonitor W05: rail geometry tables (plan sections 2 and 6).
--
-- Every geometry table is keyed by geom_version, because a ride is checked and snapped
-- against the version its phone used. Metric work uses EPSG:2039 (Israel TM Grid);
-- the original WGS84 coordinates from W02 are kept for the public views.
-- Rows come from W02's server files through app.import_geometry (next migration) and a
-- generated migration per geometry version.

create table app.geom_versions (
  geom_version text primary key check (geom_version ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}\.[0-9]{1,3}$'),
  source_url text not null,
  replication_timestamp timestamptz not null,
  license text not null,
  attribution text not null,
  counts jsonb not null,
  params jsonb not null,
  file_sha256 jsonb not null,
  notes text[] not null default '{}'
);
comment on table app.geom_versions is 'One row per imported W02 geometry version (manifest.json). ODbL data.';

create table app.lines (
  geom_version text not null references app.geom_versions on delete cascade,
  line_id text not null check (line_id ~ '^[a-z0-9-]{1,40}$'),
  name_en text not null,
  name_he text not null,
  length_km double precision not null check (length_km > 0),
  primary key (geom_version, line_id)
);
comment on table app.lines is 'Infrastructure lines. Each stretch of track belongs to one line.';

create table app.track (
  geom_version text not null,
  line_id text not null,
  -- Full resolution centerline in EPSG:2039 with M = chainage in metres from W02.
  geom extensions.geometry(LineStringM, 2039) not null,
  geom_4326 extensions.geometry(LineString, 4326) not null,
  bridges_km jsonb not null default '[]',
  primary key (geom_version, line_id),
  foreign key (geom_version, line_id) references app.lines on delete cascade
);
create index track_geom_gist on app.track using gist (geom);
comment on table app.track is 'Centerline per line and geometry version. M values are chainage in metres.';

create table app.tunnels (
  geom_version text not null,
  tunnel_id text not null,
  line_id text not null,
  km_start double precision not null,
  km_end double precision not null,
  length_m double precision not null,
  portals jsonb not null,
  primary key (geom_version, tunnel_id),
  foreign key (geom_version, line_id) references app.lines on delete cascade,
  check (km_end > km_start)
);
create index tunnels_line on app.tunnels (geom_version, line_id, km_start);

create table app.segments (
  geom_version text not null,
  segment_id text not null check (segment_id ~ '^[a-z0-9-]{1,40}-[0-9]{1,4}$'),
  line_id text not null,
  km_start double precision not null,
  km_end double precision not null,
  length_m double precision not null check (length_m > 0 and length_m <= 1000.5),
  tunnel_share double precision not null check (tunnel_share between 0 and 1),
  geom_4326 extensions.geometry(LineString, 4326) not null,
  geom extensions.geometry(LineString, 2039)
    generated always as (extensions.st_transform(geom_4326, 2039)) stored,
  primary key (geom_version, segment_id),
  foreign key (geom_version, line_id) references app.lines on delete cascade,
  check (km_end > km_start)
);
create index segments_geom_gist on app.segments using gist (geom);
create index segments_line_km on app.segments (geom_version, line_id, km_start);
comment on table app.segments is '1 km pieces of each line, segment_id = <line_id>-<km>.';

create table app.stations (
  geom_version text not null references app.geom_versions on delete cascade,
  station_id text not null check (station_id ~ '^[a-z0-9-]{1,60}$'),
  name_he text not null,
  name_en text not null,
  name_ar text,
  osm text,
  underground boolean not null,
  geom_4326 extensions.geometry(Point, 4326) not null,
  geom extensions.geometry(Point, 2039)
    generated always as (extensions.st_transform(geom_4326, 2039)) stored,
  primary key (geom_version, station_id)
);

-- A station's position and zone on each line it lies on (plan section 6, F6 and C3).
create table app.station_lines (
  geom_version text not null,
  station_id text not null,
  line_id text not null,
  km double precision not null,
  offset_m double precision not null,
  platform_km_start double precision not null,
  platform_km_end double precision not null,
  platform_source text not null,
  zone_km_start double precision not null,
  zone_km_end double precision not null,
  zone_clipped boolean not null,
  osm_tunnel_at_station boolean not null,
  primary key (geom_version, station_id, line_id),
  foreign key (geom_version, station_id) references app.stations on delete cascade,
  foreign key (geom_version, line_id) references app.lines on delete cascade,
  check (platform_km_end >= platform_km_start),
  check (zone_km_end > zone_km_start),
  -- A clipped zone (two stations close together, W02 report item 1) may end inside the
  -- platform range; every other zone covers its platform.
  check (zone_clipped or (zone_km_start <= platform_km_start and zone_km_end >= platform_km_end))
);
create index station_lines_line_zone on app.station_lines (geom_version, line_id, zone_km_start);

create table app.junctions (
  geom_version text not null,
  line_id text not null,
  km double precision not null,
  other_line_id text not null,
  other_km double precision not null,
  gap_m double precision not null,
  primary key (geom_version, line_id, km, other_line_id),
  foreign key (geom_version, line_id) references app.lines on delete cascade,
  foreign key (geom_version, other_line_id) references app.lines on delete cascade
);

create table app.routes (
  geom_version text not null references app.geom_versions on delete cascade,
  route_id text not null check (route_id ~ '^[a-z0-9-]{1,60}$'),
  name_en text not null,
  name_he text not null,
  stops text[] not null,
  length_km double precision not null,
  nodes_off_lines integer not null,
  primary key (geom_version, route_id)
);
comment on table app.routes is 'Rider-facing routes, built from ordered parts of infrastructure lines.';

create table app.route_parts (
  geom_version text not null,
  route_id text not null,
  part_idx smallint not null check (part_idx >= 0),
  line_id text not null,
  km_from double precision not null,
  km_to double precision not null,
  primary key (geom_version, route_id, part_idx),
  foreign key (geom_version, route_id) references app.routes on delete cascade,
  foreign key (geom_version, line_id) references app.lines on delete cascade
);

-- Reach of underground stations to open track (plan section 4, F7).
create table app.underground_reach (
  geom_version text not null,
  station_id text not null,
  line_id text not null,
  direction text not null check (direction in ('up', 'down')),
  first_portal_m double precision,
  reach_m double precision not null,
  open_m_within_reach double precision not null,
  available_m double precision not null,
  primary key (geom_version, station_id, line_id, direction),
  foreign key (geom_version, station_id) references app.stations on delete cascade,
  foreign key (geom_version, line_id) references app.lines on delete cascade
);
