import { describe, expect, it } from 'vitest';
import {
  buildRouteAxis, lineKmToRouteKm, routeKmToLineKm, segmentAt, segmentsByLine, stationsOnRoute, tunnelsOnRoute,
} from '../../src/lib/data/routeAxis.ts';
import type { RouteDef, SegmentProps } from '../../src/lib/data/types.ts';
import { loadGeometry } from './helpers.ts';

const geo = loadGeometry();
const byLine = segmentsByLine(geo.segments);
const route = (id: string) => geo.routes.find((r) => r.id === id)!;

describe('route axis on real geometry', () => {
  const hj = buildRouteAxis(route('haifa-jerusalem'), byLine);

  it('Haifa to Jerusalem is about as long as the geometry says', () => {
    expect(Math.abs(hj.length_km - route('haifa-jerusalem').length_km)).toBeLessThan(0.5);
  });

  it('slots are contiguous and in order', () => {
    for (let i = 1; i < hj.slots.length; i++) {
      expect(hj.slots[i].route_km_start).toBeCloseTo(hj.slots[i - 1].route_km_end, 2);
    }
    expect(hj.slots[0].route_km_start).toBe(0);
  });

  it('stations start in Haifa and end at Jerusalem Navon, with every stop on the route', () => {
    const st = stationsOnRoute(route('haifa-jerusalem'), hj, geo.stations);
    const stops = st.filter((s) => s.is_stop).map((s) => s.station_id);
    expect(stops).toEqual(route('haifa-jerusalem').stops);
    expect(st[0].station_id).toBe('haifa-hof-hacarmel');
    expect(st[st.length - 1].station_id).toBe('jerusalem-navon');
  });

  it('finds the tunnels of the Jerusalem line', () => {
    const t = tunnelsOnRoute(hj, geo.lines);
    expect(t.some((x) => x.id.startsWith('a1-'))).toBe(true);
    for (const x of t) expect(x.end_km).toBeGreaterThan(x.start_km);
  });

  it('line km and route km round-trip, also on a reversed part', () => {
    const kb = buildRouteAxis(route('karmiel-beer-sheva'), byLine);
    expect(kb.parts[0].reversed).toBe(true);
    for (const rk of [0.5, 10, 25, 100, 200]) {
      const at = routeKmToLineKm(kb, rk)!;
      expect(at).not.toBeNull();
      expect(lineKmToRouteKm(kb, at.line_id, at.km)).toBeCloseTo(rk, 2);
    }
    expect(routeKmToLineKm(kb, kb.length_km + 5)).toBeNull();
  });

  it('segmentAt finds the 1 km segment, including the end of a line', () => {
    expect(segmentAt(byLine, 'coast', 39.5)!.segment_id).toBe('coast-39');
    const last = byLine.get('coast')!.at(-1)!;
    expect(segmentAt(byLine, 'coast', last.km_end)!.segment_id).toBe(last.segment_id);
    expect(segmentAt(byLine, 'nope', 1)).toBeNull();
  });
});

describe('route axis on a made-up line', () => {
  const seg = (km: number, len = 1): SegmentProps => ({ segment_id: `x-${km}`, line_id: 'x', km_start: km, km_end: km + len, tunnel_share: 0 });
  const map = new Map([['x', [seg(0), seg(1), seg(2), seg(3, 0.5)]]]);
  const r: RouteDef = { id: 'r', name_en: '', name_he: '', stops: [], length_km: 0, parts: [{ line_id: 'x', km_from: 3.5, km_to: 0.5 }] };

  it('clips the end segments and reverses the order', () => {
    const a = buildRouteAxis(r, map);
    expect(a.slots.map((s) => s.segment_id)).toEqual(['x-3', 'x-2', 'x-1', 'x-0']);
    expect(a.length_km).toBeCloseTo(3, 6);
    expect(a.slots[0].route_km_end).toBeCloseTo(0.5, 6);
    expect(lineKmToRouteKm(a, 'x', 3.5)).toBe(0);
    expect(lineKmToRouteKm(a, 'x', 0.5)).toBe(3);
    expect(lineKmToRouteKm(a, 'x', 0.2)).toBeNull();
    expect(lineKmToRouteKm(a, 'x', 0.45, 0.1)).toBe(3);
  });
});
