// Ride page state: the ID in the address, the released ride list, one ride and its series.
import { useCallback, useEffect, useMemo, useState } from 'react';
import { getClient } from '../dataClient.ts';
import { useAsync } from '../useAsync.ts';
import { DataError } from '../../lib/data/client.ts';
import { buildRouteAxis, lineKmToRouteKm, segmentsByLine, type RouteAxis } from '../../lib/data/routeAxis.ts';
import { decodeRideSamples, isRideId, rideSeries, summarizeRide } from '../../lib/data/ride.ts';
import type { RideEvent, RideFile } from '../../lib/data/types.ts';

export type RideLoad =
  | { state: 'none' }
  | { state: 'invalid' }
  | { state: 'deleted' }
  | { state: 'not_found' }
  | { state: 'error' }
  | { state: 'loading' }
  | { state: 'ready'; file: RideFile };

/** Dropout ranges as [start, end] on the x axis (route km, or minutes without a route). */
export function dropoutRanges(events: RideEvent[], axis: RouteAxis | null): [number, number][] {
  const x = (e: RideEvent) => {
    if (!axis) return e.t_offset_s / 60;
    return e.line_id !== null && e.track_km !== null ? lineKmToRouteKm(axis, e.line_id, e.track_km, 0.05) : null;
  };
  const out: [number, number][] = [];
  let start: number | null = null;
  for (const e of [...events].sort((a, b) => a.t_offset_s - b.t_offset_s)) {
    if (e.kind === 'dropout_start') start = x(e);
    if (e.kind === 'dropout_end' && start !== null) {
      const end = x(e);
      if (end !== null) out.push([Math.min(start, end), Math.max(start, end)]);
      start = null;
    }
  }
  return out;
}

export function useRideViewModel(base: string) {
  const client = getClient(base);
  const [id, setId] = useState<string | null>(null);
  const [load, setLoad] = useState<RideLoad>({ state: 'none' });

  useEffect(() => {
    const read = () => setId(new URLSearchParams(window.location.search).get('id'));
    read();
    window.addEventListener('popstate', read);
    return () => window.removeEventListener('popstate', read);
  }, []);

  const list = useAsync(async () => {
    const [index, geometry, rides, tomb] = await Promise.all([client.index(), client.geometry(), client.ridesIndex(), client.tombstones()]);
    return { index, geometry, rides: rides.rides, deleted: new Set(tomb.ride_ids) };
  }, [base]);
  const ready = list.status === 'ready' ? list.data : null;

  useEffect(() => {
    if (id === null) return setLoad({ state: 'none' });
    const clean = id.trim().toLowerCase();
    if (!isRideId(clean)) return setLoad({ state: 'invalid' });
    if (!ready) return setLoad({ state: 'loading' });
    if (ready.deleted.has(clean)) return setLoad({ state: 'deleted' });
    let live = true;
    setLoad({ state: 'loading' });
    client.ride(clean).then(
      (file) => live && setLoad({ state: 'ready', file }),
      (e) => live && setLoad({ state: e instanceof DataError && e.status === 404 ? 'not_found' : 'error' }),
    );
    return () => {
      live = false;
    };
  }, [id, ready, client]);

  const open = useCallback((next: string) => {
    const url = new URL(window.location.href);
    url.searchParams.set('id', next.trim());
    window.history.pushState(null, '', url);
    setId(next.trim());
  }, []);

  const view = useMemo(() => {
    if (load.state !== 'ready' || !ready) return null;
    const file = load.file;
    const route = ready.geometry.routes.find((r) => r.id === file.ride.route_id) ?? null;
    const axis = route ? buildRouteAxis(route, segmentsByLine(ready.geometry.segments)) : null;
    const samples = decodeRideSamples(file);
    const station = (sid: string) => ready.geometry.stations.features.find((f) => f.properties.station_id === sid)?.properties ?? null;
    return {
      file, route, axis, samples,
      summary: summarizeRide(file, samples),
      series: rideSeries(samples, axis),
      dropouts: dropoutRanges(file.events, axis),
      from: station(file.ride.from_station),
      to: station(file.ride.to_station),
    };
  }, [load, ready]);

  return { id, load, open, list: ready, listStatus: list.status, view } as const;
}

export type RideViewModel = ReturnType<typeof useRideViewModel>;
