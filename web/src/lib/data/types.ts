// Types of the public files the site reads (format_version 1). The JSON Schemas in
// schema/public/v1/ are the source of truth; these types mirror them.

export type Lang = 'he' | 'en';

export type NetworkGroup = 'partner_hot' | 'cellcom' | 'pelephone' | 'jawwal' | 'ooredoo_ps' | 'other';
export type RatClass = 'all' | '5G' | '4G' | '3G' | '2G' | 'none';
export type Trust = 'attested' | 'all';
export type PlatformFilter = 'all' | 'android' | 'ios';
export type DayPart = 'morning' | 'midday' | 'evening' | 'night';
export type MetricId = 'rsrp' | 'latency_ms' | 'down_kbps' | 'up_kbps' | 'connected_share';

export interface FileMeta {
  format_version: 1;
  /** True for generated sample data. Every island that renders the file shows a sample notice. */
  fake: boolean;
  notice?: string;
}

export interface Period {
  id: string; // "all", "2026-12" (month) or "2026-W51" (ISO week)
  kind: 'all' | 'month' | 'week';
}

export interface PublicIndex extends FileMeta {
  release: { batch: string; released_on: string };
  geom_version: string;
  data_license: string;
  geometry_license: string;
  periods: Period[];
  trust_levels: Trust[];
  network_groups: NetworkGroup[];
  files: {
    geometry: string;
    segment_stats: string; // template with {period} and {trust}
    route_stats: string;
    rides_index: string;
    ride: string; // template with {ride_id}
    tombstones: string;
  };
}

/** Columnar table: one array of column names and one array per row. */
export interface ColumnTable extends FileMeta {
  columns: string[];
  rows: (string | number | null)[][];
}

export interface SegmentStatsFile extends ColumnTable {
  geom_version: string;
  period: string;
  trust: Trust;
}

/** One row of segment_stats after decoding. Metric fields hold the median of ride medians. */
export interface SegmentStat {
  segment_id: string;
  network_group: NetworkGroup;
  rat_class: RatClass;
  platform: PlatformFilter;
  rides: number;
  metrics: Partial<Record<MetricId, MetricSummary>>;
}

export interface MetricSummary {
  n: number; // rides that measured this metric on the segment
  p50: number;
  p10: number | null;
  p90: number | null;
}

export interface RouteStatsFile extends ColumnTable {
  geom_version: string;
}

/** Metrics of route_stats. Each has a count of the rides that measured it and a median. */
export type RouteMetricId = MetricId | 'nr_share' | 'dropouts_per_100km';

export interface RouteStat {
  route_id: string;
  period: string;
  network_group: NetworkGroup;
  platform: PlatformFilter;
  trust: Trust;
  /** All rides in the row. A value is gated on its own <metric>_n, never on this. */
  rides: number;
  rsrp_n: number;
  rsrp_p50: number | null;
  latency_ms_n: number;
  latency_ms_p50: number | null;
  down_kbps_n: number;
  down_kbps_p50: number | null;
  up_kbps_n: number;
  up_kbps_p50: number | null;
  connected_share_n: number;
  connected_share_p50: number | null;
  nr_share_n: number;
  nr_share_p50: number | null;
  dropouts_per_100km_n: number;
  dropouts_per_100km_p50: number | null;
}

export interface PublicRide {
  ride_id: string;
  route_id: string | null;
  line_ids: string[];
  from_station: string;
  to_station: string;
  period: string;
  day_part: DayPart;
  network_group: NetworkGroup;
  platform: 'android' | 'ios';
  trust: 'attested' | 'unattested';
  schema_version: number;
  geom_version: string;
  duration_s: number;
  sample_count: number;
  test_bytes_down: number;
  test_bytes_up: number;
}

export interface RidesIndexFile extends FileMeta {
  rides: PublicRide[];
}

export type RideEventKind = 'dropout_start' | 'dropout_end' | 'rat_change' | 'cell_change';

export interface RideEvent {
  t_offset_s: number;
  kind: RideEventKind;
  line_id: string | null;
  track_km: number | null;
  from?: string;
  to?: string;
}

export interface RideFile extends FileMeta {
  ride: PublicRide;
  samples: { columns: string[]; rows: (string | number | boolean | null)[][] };
  events: RideEvent[];
}

export interface TombstonesFile extends FileMeta {
  ride_ids: string[];
}

/**
 * One decoded public sample. Only fields the site uses are typed.
 *
 * rat, in_service and data_state (with transport) come from one radio reading, so they are
 * all present or all absent. Absent means that the radio was not read at that moment: the
 * sample is unknown, never "no service". Test `in_service === false`, not `!in_service`.
 * In service, a data_state of 'unknown' means that only the data state was not read.
 */
export interface RideSample {
  t_offset_s: number;
  line_id: string | null;
  track_km: number | null;
  segment_id: string | null;
  rat?: string;
  in_service?: boolean;
  data_state?: string;
  rsrp?: number;
  sinr?: number;
  latency_ms?: number;
  probe_ok?: boolean;
  down_kbps?: number;
  up_kbps?: number;
  [key: string]: unknown;
}

// Geometry files (ODbL, copied from schema/geometry/<version>/).

export interface RoutePart {
  line_id: string;
  km_from: number;
  km_to: number;
}

export interface RouteDef {
  id: string;
  name_en: string;
  name_he: string;
  stops: string[];
  parts: RoutePart[];
  length_km: number;
}

export interface Tunnel {
  id: string;
  km_start: number;
  km_end: number;
}

export interface LineProps {
  line_id: string;
  name_en: string;
  name_he: string;
  length_km: number;
  tunnels: Tunnel[];
}

export interface StationLine {
  line_id: string;
  km: number;
  /** Platform range along the line. Routes start and end at a platform edge. */
  platform_km?: [number, number];
}

export interface StationProps {
  station_id: string;
  name_he: string;
  name_en: string;
  underground: boolean;
  lines: StationLine[];
}

export interface SegmentProps {
  segment_id: string;
  line_id: string;
  km_start: number;
  km_end: number;
  tunnel_share: number;
}

export interface Feature<P, G = unknown> {
  type: 'Feature';
  properties: P;
  geometry: G;
}

export interface FeatureCollection<P, G = unknown> {
  type: 'FeatureCollection';
  features: Feature<P, G>[];
}

export interface Geometry {
  routes: RouteDef[];
  lines: FeatureCollection<LineProps>;
  stations: FeatureCollection<StationProps>;
  segments: FeatureCollection<SegmentProps>;
}
