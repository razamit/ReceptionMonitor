// Metric definitions: units, direction and the five-step colour bins. Bin 4 is always
// the best class and bin 0 the worst, so darker blue always means better.
import type { MetricId } from './types.ts';

/** Below this many rides a value is shown as "not enough data" (plan section 2). */
export const MIN_RIDES = 5;

export interface MetricDef {
  id: MetricId;
  higherIsBetter: boolean;
  /** Four thresholds splitting values into five bins, from worst to best. */
  thresholds: [number, number, number, number];
  /** True when only Android phones can measure it. */
  androidOnly: boolean;
}

export const METRICS: Record<MetricId, MetricDef> = {
  rsrp: { id: 'rsrp', higherIsBetter: true, thresholds: [-115, -105, -95, -85], androidOnly: true },
  latency_ms: { id: 'latency_ms', higherIsBetter: false, thresholds: [300, 200, 120, 70], androidOnly: false },
  down_kbps: { id: 'down_kbps', higherIsBetter: true, thresholds: [1000, 5000, 15000, 40000], androidOnly: false },
  up_kbps: { id: 'up_kbps', higherIsBetter: true, thresholds: [500, 2000, 5000, 15000], androidOnly: false },
  connected_share: { id: 'connected_share', higherIsBetter: true, thresholds: [0.7, 0.85, 0.95, 0.99], androidOnly: false },
};

export const MAP_METRICS: MetricId[] = ['rsrp', 'latency_ms', 'down_kbps', 'connected_share'];

/** Bin 0 (worst) to 4 (best). */
export function binOf(metric: MetricId, value: number): number {
  const def = METRICS[metric];
  let bin = 0;
  for (const t of def.thresholds) {
    if (def.higherIsBetter ? value >= t : value < t) bin += 1;
  }
  return bin;
}

/** True when a is a better value than b for this metric. */
export function isBetter(metric: MetricId, a: number, b: number): boolean {
  return METRICS[metric].higherIsBetter ? a > b : a < b;
}

/** Legend ranges per bin, worst first: [low, high), with null for an open end. */
export function binRanges(metric: MetricId): [number | null, number | null][] {
  const def = METRICS[metric];
  const t = def.thresholds;
  if (def.higherIsBetter) {
    return [[null, t[0]], [t[0], t[1]], [t[1], t[2]], [t[2], t[3]], [t[3], null]];
  }
  return [[t[0], null], [t[1], t[0]], [t[2], t[1]], [t[3], t[2]], [null, t[3]]];
}
