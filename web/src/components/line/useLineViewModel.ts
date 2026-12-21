// Line view state: one route, one metric; per network group a value for each km slot,
// plus the best and worst stretches.
import { useMemo, useState } from 'react';
import { getClient } from '../dataClient.ts';
import { useAsync } from '../useAsync.ts';
import { buildRouteAxis, segmentsByLine, stationsOnRoute, tunnelsOnRoute, type RouteStation } from '../../lib/data/routeAxis.ts';
import { cellValue, decodeSegmentStats, rankStretches, SegmentStatIndex, type CellValue, type Stretch } from '../../lib/data/stats.ts';
import type { MetricId, NetworkGroup, Trust } from '../../lib/data/types.ts';
import type { RatChoice } from '../map/useMapViewModel.ts';

export interface GroupStrip {
  group: NetworkGroup;
  cells: CellValue[];
  best: Stretch[];
  worst: Stretch[];
}

/** The stop nearest to a route km, for naming a stretch. */
export function nearestStation(stations: RouteStation[], km: number): RouteStation | null {
  let best: RouteStation | null = null;
  for (const s of stations) if (!best || Math.abs(s.route_km - km) < Math.abs(best.route_km - km)) best = s;
  return best;
}

export function useLineViewModel(base: string, routeId: string) {
  const client = getClient(base);
  const [metric, setMetric] = useState<MetricId>('rsrp');
  const [rat, setRat] = useState<RatChoice>('all');
  const [period, setPeriod] = useState('all');
  const [trust, setTrust] = useState<Trust>('attested');

  const geo = useAsync(async () => {
    const [index, geometry] = await Promise.all([client.index(), client.geometry()]);
    const route = geometry.routes.find((r) => r.id === routeId);
    if (!route) throw new Error(`unknown route ${routeId}`);
    const axis = buildRouteAxis(route, segmentsByLine(geometry.segments));
    return {
      index, route, axis,
      stations: stationsOnRoute(route, axis, geometry.stations),
      tunnels: tunnelsOnRoute(axis, geometry.lines),
    };
  }, [base, routeId]);

  const stats = useAsync(async () => new SegmentStatIndex(decodeSegmentStats(await client.segmentStats(period, trust))), [base, period, trust]);

  const ready = geo.status === 'ready' ? geo.data : null;
  const index = stats.status === 'ready' ? stats.data : null;

  const strips = useMemo<GroupStrip[] | null>(() => {
    if (!ready || !index) return null;
    return ready.index.network_groups.map((group) => {
      const cells = ready.axis.slots.map((slot) => cellValue(index.get(slot.segment_id, { network_group: group, rat_class: rat, platform: 'all' }), metric));
      const { best, worst } = rankStretches(ready.axis.slots, cells.map((c) => c.value), metric, { windowKm: 5, count: 3 });
      return { group, cells, best, worst };
    }).filter((s) => s.cells.some((c) => c.n > 0));
  }, [ready, index, metric, rat]);

  return {
    status: geo.status === 'error' || stats.status === 'error' ? 'error' : ready && index ? 'ready' : 'loading',
    geo: ready,
    strips,
    choices: { metric, rat, period, trust },
    set: { metric: setMetric, rat: setRat, period: setPeriod, trust: setTrust },
  } as const;
}

export type LineViewModel = ReturnType<typeof useLineViewModel>;
