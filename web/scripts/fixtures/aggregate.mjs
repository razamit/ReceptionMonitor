// Aggregates simulated rides the way the export job will: one ride counts once per
// segment, and a segment value is the median of the ride medians (plan section 2).
import { quantile, round } from './rng.mjs';
import { GROUPS } from './world.mjs';

export const METRICS = ['rsrp', 'latency_ms', 'down_kbps', 'up_kbps', 'connected_share'];
const DIGITS = { rsrp: 0, latency_ms: 0, down_kbps: 0, up_kbps: 0, connected_share: 3 };

export const SEGMENT_COLUMNS = [
  'segment_id', 'network_group', 'rat_class', 'platform', 'rides',
  ...METRICS.flatMap((m) => [`${m}_n`, `${m}_p50`, `${m}_p10`, `${m}_p90`]),
];

const inPeriod = (ride, period) => period === 'all' || ride.period === period;
const inTrust = (ride, trust) => trust === 'all' || ride.trust === 'attested';

function summarize(values, digits) {
  const s = [...values].sort((a, b) => a - b);
  return [s.length, round(quantile(s, 0.5), digits), round(quantile(s, 0.1), digits), round(quantile(s, 0.9), digits)];
}

/** segment_stats rows for one period and trust level, platform "all" only. */
export function segmentRows(rides, period, trust) {
  const buckets = new Map();
  for (const ride of rides) {
    if (!inPeriod(ride, period) || !inTrust(ride, trust)) continue;
    for (const s of ride.segs) {
      for (const rat of ['all', s.rat]) {
        const k = `${s.slot.segment_id}|${ride.group}|${rat}`;
        let b = buckets.get(k);
        if (!b) {
          b = { segment_id: s.slot.segment_id, group: ride.group, rat, rides: 0, values: Object.fromEntries(METRICS.map((m) => [m, []])) };
          buckets.set(k, b);
        }
        b.rides += 1;
        for (const m of METRICS) if (s.metrics[m] !== undefined) b.values[m].push(s.metrics[m]);
      }
    }
  }
  const rows = [...buckets.values()].sort((a, b) =>
    a.segment_id.localeCompare(b.segment_id) || GROUPS.indexOf(a.group) - GROUPS.indexOf(b.group) || a.rat.localeCompare(b.rat));
  return rows.map((b) => [
    b.segment_id, b.group, b.rat, 'all', b.rides,
    ...METRICS.flatMap((m) => (b.values[m].length ? summarize(b.values[m], DIGITS[m]) : [0, null, null, null])),
  ]);
}

export const ROUTE_METRICS = [...METRICS, 'nr_share', 'dropouts_per_100km'];

export const ROUTE_COLUMNS = [
  'route_id', 'period', 'network_group', 'platform', 'trust', 'rides',
  ...ROUTE_METRICS.flatMap((m) => [`${m}_n`, `${m}_p50`]),
];

const med = (xs, d) => (xs.length ? round(quantile([...xs].sort((a, b) => a - b), 0.5), d) : null);
const rideMedian = (ride, m) => med(ride.segs.map((s) => s.metrics[m]).filter((v) => v !== undefined), DIGITS[m]);
const nrShare = (ride) => (ride.segs.length ? ride.segs.filter((s) => s.rat === '5G').length / ride.segs.length : null);
const dropoutRate = (ride) => (ride.km > 0 ? (100 * ride.dropouts) / ride.km : null);

/** Count and median over the rides that measured a value: [n, p50]. */
const countMedian = (values, digits) => {
  const xs = values.filter((v) => v !== null);
  return [xs.length, med(xs, digits)];
};

export function routeRows(rides, periods) {
  const rows = [];
  const routeIds = [...new Set(rides.map((r) => r.info.route.id))].sort();
  for (const route_id of routeIds) {
    for (const period of periods) {
      for (const trust of ['attested', 'all']) {
        for (const platform of ['all', 'android', 'ios']) {
          for (const group of GROUPS) {
            const sel = rides.filter((r) => r.info.route.id === route_id && r.group === group && inPeriod(r, period)
              && inTrust(r, trust) && (platform === 'all' || r.platform === platform));
            if (sel.length === 0) continue;
            rows.push([
              route_id, period, group, platform, trust, sel.length,
              ...METRICS.flatMap((m) => countMedian(sel.map((r) => rideMedian(r, m)), DIGITS[m])),
              ...countMedian(sel.map(nrShare), 3),
              ...countMedian(sel.map(dropoutRate), 2),
            ]);
          }
        }
      }
    }
  }
  return rows;
}
