// Public ride files: decoding, a short summary and the series along the route.
import { decodeColumns } from './table.ts';
import { lineKmToRouteKm, type RouteAxis } from './routeAxis.ts';
import type { RideFile, RideSample } from './types.ts';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

/** Ride IDs are UUID v4 in lower case. Anything else is refused before a fetch. */
export function isRideId(id: string | null | undefined): id is string {
  return typeof id === 'string' && UUID.test(id);
}

/** Columns a public ride file may never carry (plan sections 2 and 4). */
export const FORBIDDEN_SAMPLE_COLUMNS = ['lat', 'lon', 'cell_id', 'ride_secret'];

export function decodeRideSamples(file: RideFile): RideSample[] {
  for (const c of file.samples.columns) {
    if (FORBIDDEN_SAMPLE_COLUMNS.includes(c)) throw new Error(`forbidden column ${c}`);
  }
  return decodeColumns(file.samples).map((r) => {
    const out: RideSample = { t_offset_s: 0, line_id: null, track_km: null, segment_id: null };
    for (const [k, v] of Object.entries(r)) {
      if (v !== null) out[k] = v;
    }
    return out;
  });
}

const median = (xs: number[]): number | null => {
  if (xs.length === 0) return null;
  const s = [...xs].sort((a, b) => a - b);
  const mid = Math.floor(s.length / 2);
  return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
};

export interface RideSummary {
  samples: number;
  /** Share of the samples whose data state is known. Null when there are none. */
  connected_share: number | null;
  latency_ms_p50: number | null;
  rsrp_p50: number | null;
  down_kbps_p50: number | null;
  up_kbps_p50: number | null;
  probe_fail_share: number | null;
  /** Null when the radio was never read: the number is unknown, not 0. */
  dropouts: number | null;
  /** Shares of the samples whose radio was read. Empty when there are none. */
  rat_share: Record<string, number>;
}

export function summarizeRide(file: RideFile, samples: RideSample[]): RideSummary {
  const nums = (k: string) => samples.map((s) => s[k]).filter((v): v is number => typeof v === 'number');
  // Samples whose data state is known. Out of service there is no data, whatever data_state
  // says. In service, 'unknown' means that the data state was not read (ticket 0027).
  const withState = samples.filter((s) => s.in_service === false || (s.in_service === true && s.data_state !== 'unknown'));
  const connected = withState.filter((s) => s.in_service && s.data_state === 'connected').length;
  const probes = samples.filter((s) => typeof s.probe_ok === 'boolean');
  const failed = probes.filter((s) => s.probe_ok === false).length;
  const rats: Record<string, number> = {};
  for (const s of samples) if (typeof s.rat === 'string') rats[s.rat] = (rats[s.rat] ?? 0) + 1;
  const ratTotal = Object.values(rats).reduce((a, b) => a + b, 0);
  for (const k of Object.keys(rats)) rats[k] = rats[k] / ratTotal;
  return {
    samples: samples.length,
    connected_share: withState.length ? connected / withState.length : null,
    latency_ms_p50: median(nums('latency_ms')),
    rsrp_p50: median(nums('rsrp')),
    down_kbps_p50: median(nums('down_kbps')),
    up_kbps_p50: median(nums('up_kbps')),
    probe_fail_share: probes.length ? failed / probes.length : null,
    dropouts: samples.some((s) => typeof s.in_service === 'boolean')
      ? file.events.filter((e) => e.kind === 'dropout_start').length
      : null,
    rat_share: rats,
  };
}

export interface SeriesPoint {
  x: number; // route km, or minutes from the start when the ride has no route
  sample: RideSample;
}

/** Places samples on the route axis. Without an axis, x is minutes from the start. */
export function rideSeries(samples: RideSample[], axis: RouteAxis | null): SeriesPoint[] {
  const out: SeriesPoint[] = [];
  for (const s of samples) {
    if (!axis) {
      out.push({ x: s.t_offset_s / 60, sample: s });
      continue;
    }
    if (s.line_id === null || s.track_km === null) continue;
    const km = lineKmToRouteKm(axis, s.line_id, s.track_km, 0.05);
    if (km !== null) out.push({ x: km, sample: s });
  }
  return out;
}
