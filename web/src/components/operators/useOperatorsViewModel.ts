// Operators page state: route stats filtered by period, trust and phones, grouped by route.
import { useMemo, useState } from 'react';
import { getClient } from '../dataClient.ts';
import { useAsync } from '../useAsync.ts';
import { decodeRouteStats, routeRows } from '../../lib/data/stats.ts';
import type { PlatformFilter, RouteDef, RouteStat, Trust } from '../../lib/data/types.ts';

export interface RouteTable {
  route: RouteDef;
  rows: RouteStat[];
}

export function useOperatorsViewModel(base: string) {
  const client = getClient(base);
  const [routeId, setRouteId] = useState('all');
  const [period, setPeriod] = useState('all');
  const [trust, setTrust] = useState<Trust>('attested');
  const [platform, setPlatform] = useState<PlatformFilter>('all');

  const data = useAsync(async () => {
    const [index, geometry, file] = await Promise.all([client.index(), client.geometry(), client.routeStats()]);
    return { index, routes: geometry.routes, stats: decodeRouteStats(file) };
  }, [base]);

  const ready = data.status === 'ready' ? data.data : null;

  const tables = useMemo<RouteTable[]>(() => {
    if (!ready) return [];
    const groups = ready.index.network_groups;
    return ready.routes
      .filter((r) => routeId === 'all' || r.id === routeId)
      .map((route) => ({ route, rows: routeRows(ready.stats, { route_id: route.id, period, trust, platform }, groups) }))
      .filter((t) => t.rows.length > 0 || routeId !== 'all');
  }, [ready, routeId, period, trust, platform]);

  return {
    status: data.status,
    index: ready?.index ?? null,
    routes: ready?.routes ?? [],
    tables,
    choices: { routeId, period, trust, platform },
    set: { routeId: setRouteId, period: setPeriod, trust: setTrust, platform: setPlatform },
  } as const;
}

export type OperatorsViewModel = ReturnType<typeof useOperatorsViewModel>;
