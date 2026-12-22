// Segment and route statistics: decoding, lookup, comparison and stretch ranking.
import { MIN_RIDES, binOf, isBetter } from './metrics.ts';
import { decodeColumns } from './table.ts';
import type { AxisSlot } from './routeAxis.ts';
import type {
  MetricId, NetworkGroup, PlatformFilter, RatClass, RouteMetricId, RouteStat, RouteStatsFile, SegmentStat, SegmentStatsFile,
} from './types.ts';

export const STAT_METRICS: MetricId[] = ['rsrp', 'latency_ms', 'down_kbps', 'up_kbps', 'connected_share'];

const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

export function decodeSegmentStats(file: SegmentStatsFile): SegmentStat[] {
  return decodeColumns(file).map((r) => {
    const metrics: SegmentStat['metrics'] = {};
    for (const m of STAT_METRICS) {
      const n = num(r[`${m}_n`]);
      const p50 = num(r[`${m}_p50`]);
      if (n === null || p50 === null || n === 0) continue;
      metrics[m] = { n, p50, p10: num(r[`${m}_p10`]), p90: num(r[`${m}_p90`]) };
    }
    return {
      segment_id: String(r.segment_id),
      network_group: r.network_group as NetworkGroup,
      rat_class: r.rat_class as RatClass,
      platform: r.platform as PlatformFilter,
      rides: num(r.rides) ?? 0,
      metrics,
    };
  });
}

export const ROUTE_METRICS: RouteMetricId[] = [...STAT_METRICS, 'nr_share', 'dropouts_per_100km'];

export function decodeRouteStats(file: RouteStatsFile): RouteStat[] {
  return decodeColumns(file) as unknown as RouteStat[];
}

export interface RouteCell {
  /** Median over rides, or null when it may not be shown. */
  value: number | null;
  /** Rides that measured this metric. */
  n: number;
  /** True when n reaches MIN_RIDES. The row's ride count plays no part. */
  enough: boolean;
}

/** One route_stats value, gated on its own ride count (a missing count counts as 0). */
export function routeCell(stat: RouteStat, metric: RouteMetricId): RouteCell {
  const n = num((stat as unknown as Record<string, unknown>)[`${metric}_n`]) ?? 0;
  const p50 = num((stat as unknown as Record<string, unknown>)[`${metric}_p50`]);
  const enough = n >= MIN_RIDES && p50 !== null;
  return { value: enough ? p50 : null, n, enough };
}

export interface StatFilter {
  network_group: NetworkGroup;
  rat_class: RatClass;
  platform: PlatformFilter;
}

const key = (segmentId: string, f: StatFilter) => `${segmentId}|${f.network_group}|${f.rat_class}|${f.platform}`;

export class SegmentStatIndex {
  private readonly map = new Map<string, SegmentStat>();

  constructor(stats: SegmentStat[]) {
    for (const s of stats) this.map.set(key(s.segment_id, s), s);
  }

  get(segmentId: string, f: StatFilter): SegmentStat | undefined {
    return this.map.get(key(segmentId, f));
  }

  get size(): number {
    return this.map.size;
  }
}

export interface CellValue {
  /** Median of ride medians, or null when there is no measurement. */
  value: number | null;
  /** Rides that measured the metric. */
  n: number;
  /** True when n reaches MIN_RIDES, so the value may be shown. */
  enough: boolean;
  /** Colour bin 0 to 4, or null when the value is not shown. */
  bin: number | null;
}

export const EMPTY_CELL: CellValue = { value: null, n: 0, enough: false, bin: null };

export function cellValue(stat: SegmentStat | undefined, metric: MetricId): CellValue {
  const m = stat?.metrics[metric];
  if (!m) return EMPTY_CELL;
  const enough = m.n >= MIN_RIDES;
  return { value: enough ? m.p50 : null, n: m.n, enough, bin: enough ? binOf(metric, m.p50) : null };
}

/** All network groups side by side on one segment, every metric. */
export function segmentComparison(
  index: SegmentStatIndex,
  segmentId: string,
  groups: NetworkGroup[],
  rat: RatClass,
  platform: PlatformFilter,
): { network_group: NetworkGroup; rides: number; cells: Record<MetricId, CellValue> }[] {
  return groups.map((g) => {
    const stat = index.get(segmentId, { network_group: g, rat_class: rat, platform });
    const cells = Object.fromEntries(STAT_METRICS.map((m) => [m, cellValue(stat, m)])) as Record<MetricId, CellValue>;
    return { network_group: g, rides: stat?.rides ?? 0, cells };
  });
}

export interface Stretch {
  start_km: number;
  end_km: number;
  value: number;
}

/**
 * Finds the best and worst stretches along a route. Each window of windowKm starts at a
 * slot; its value is the length-weighted mean of slots with enough data, and counts only
 * when those slots cover at least minCoverage of the window. Picked windows never overlap.
 */
export function rankStretches(
  slots: AxisSlot[],
  values: (number | null)[],
  metric: MetricId,
  opts: { windowKm?: number; count?: number; minCoverage?: number } = {},
): { best: Stretch[]; worst: Stretch[] } {
  const windowKm = opts.windowKm ?? 5;
  const count = opts.count ?? 3;
  const minCoverage = opts.minCoverage ?? 0.6;
  const windows: Stretch[] = [];
  for (let i = 0; i < slots.length; i++) {
    const start = slots[i].route_km_start;
    let covered = 0;
    let sum = 0;
    let j = i;
    let end = start;
    while (j < slots.length && slots[j].route_km_start < start + windowKm - 1e-9) {
      const len = slots[j].route_km_end - slots[j].route_km_start;
      const v = values[j];
      if (v !== null && v !== undefined) {
        covered += len;
        sum += v * len;
      }
      end = slots[j].route_km_end;
      j++;
    }
    const span = end - start;
    if (span < windowKm * 0.8 || covered < span * minCoverage || covered === 0) continue;
    windows.push({ start_km: start, end_km: end, value: sum / covered });
  }
  const pick = (better: boolean): Stretch[] => {
    const sorted = [...windows].sort((a, b) =>
      better ? (isBetter(metric, a.value, b.value) ? -1 : isBetter(metric, b.value, a.value) ? 1 : a.start_km - b.start_km)
        : (isBetter(metric, b.value, a.value) ? -1 : isBetter(metric, a.value, b.value) ? 1 : a.start_km - b.start_km));
    const out: Stretch[] = [];
    for (const w of sorted) {
      if (out.length >= count) break;
      if (out.some((o) => w.start_km < o.end_km && o.start_km < w.end_km)) continue;
      out.push(w);
    }
    return out;
  };
  return { best: pick(true), worst: pick(false) };
}

/** Route rows for one period, trust and platform, sorted by network group order given. */
export function routeRows(
  stats: RouteStat[],
  f: { route_id?: string; period: string; trust: string; platform: PlatformFilter },
  groupOrder: NetworkGroup[],
): RouteStat[] {
  return stats
    .filter((s) => (f.route_id === undefined || s.route_id === f.route_id) && s.period === f.period && s.trust === f.trust && s.platform === f.platform)
    .sort((a, b) => a.route_id.localeCompare(b.route_id) || groupOrder.indexOf(a.network_group) - groupOrder.indexOf(b.network_group));
}
