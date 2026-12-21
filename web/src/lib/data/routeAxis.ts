// Maps a rider-facing route onto one km axis. A route is an ordered list of line
// parts; a part can run against the line's chainage (km_from > km_to), and a line can
// appear in more than one part.
import type { FeatureCollection, LineProps, RouteDef, SegmentProps, StationProps } from './types.ts';

export interface AxisPart {
  line_id: string;
  lo: number; // line km, lower end
  hi: number; // line km, upper end
  reversed: boolean;
  route_start: number; // route km where the part starts
}

/** One 1 km segment (or the clipped piece of it) in route order. */
export interface AxisSlot {
  segment_id: string;
  line_id: string;
  route_km_start: number;
  route_km_end: number;
}

export interface RouteAxis {
  route_id: string;
  length_km: number;
  parts: AxisPart[];
  slots: AxisSlot[];
}

export interface RouteStation {
  station_id: string;
  name_he: string;
  name_en: string;
  route_km: number;
  underground: boolean;
  is_stop: boolean;
}

export interface RouteRange {
  id: string;
  start_km: number;
  end_km: number;
}

const round3 = (x: number) => Math.round(x * 1000) / 1000;

export function segmentsByLine(segments: FeatureCollection<SegmentProps>): Map<string, SegmentProps[]> {
  const out = new Map<string, SegmentProps[]>();
  for (const f of segments.features) {
    const list = out.get(f.properties.line_id) ?? [];
    list.push(f.properties);
    out.set(f.properties.line_id, list);
  }
  for (const list of out.values()) list.sort((a, b) => a.km_start - b.km_start);
  return out;
}

export function buildRouteAxis(route: RouteDef, byLine: Map<string, SegmentProps[]>): RouteAxis {
  const parts: AxisPart[] = [];
  const slots: AxisSlot[] = [];
  let cursor = 0;
  for (const p of route.parts) {
    const lo = Math.min(p.km_from, p.km_to);
    const hi = Math.max(p.km_from, p.km_to);
    const reversed = p.km_from > p.km_to;
    parts.push({ line_id: p.line_id, lo, hi, reversed, route_start: round3(cursor) });
    const segs = (byLine.get(p.line_id) ?? []).filter((s) => s.km_end > lo && s.km_start < hi);
    if (reversed) segs.reverse();
    for (const s of segs) {
      const len = Math.min(s.km_end, hi) - Math.max(s.km_start, lo);
      if (len <= 0) continue;
      slots.push({ segment_id: s.segment_id, line_id: p.line_id, route_km_start: round3(cursor), route_km_end: round3(cursor + len) });
      cursor += len;
    }
  }
  return { route_id: route.id, length_km: round3(cursor), parts, slots };
}

/** Route km of a point on a line, or null when the route does not use that stretch. */
export function lineKmToRouteKm(axis: RouteAxis, lineId: string, km: number, toleranceKm = 0): number | null {
  for (const p of axis.parts) {
    if (p.line_id !== lineId) continue;
    if (km < p.lo - toleranceKm || km > p.hi + toleranceKm) continue;
    const clamped = Math.min(Math.max(km, p.lo), p.hi);
    const offset = p.reversed ? p.hi - clamped : clamped - p.lo;
    return round3(p.route_start + offset);
  }
  return null;
}

/** Stations along the route, in route order. Stops of the route are flagged. */
export function stationsOnRoute(
  route: RouteDef,
  axis: RouteAxis,
  stations: FeatureCollection<StationProps>,
): RouteStation[] {
  const out: RouteStation[] = [];
  for (const f of stations.features) {
    const s = f.properties;
    let best: number | null = null;
    for (const l of s.lines) {
      // The station node may lie just past a route end, which stops at the platform edge.
      const reach = l.platform_km ? Math.max(Math.abs(l.km - l.platform_km[0]), Math.abs(l.km - l.platform_km[1])) : 0;
      const km = lineKmToRouteKm(axis, l.line_id, l.km, Math.max(0.05, reach + 0.05));
      if (km !== null) {
        best = km;
        break;
      }
    }
    if (best === null) continue;
    out.push({
      station_id: s.station_id,
      name_he: s.name_he,
      name_en: s.name_en,
      route_km: best,
      underground: s.underground,
      is_stop: route.stops.includes(s.station_id),
    });
  }
  return out.sort((a, b) => a.route_km - b.route_km);
}

/** Tunnel ranges in route km. */
export function tunnelsOnRoute(axis: RouteAxis, lines: FeatureCollection<LineProps>): RouteRange[] {
  const out: RouteRange[] = [];
  for (const f of lines.features) {
    for (const t of f.properties.tunnels ?? []) {
      const a = lineKmToRouteKm(axis, f.properties.line_id, t.km_start);
      const b = lineKmToRouteKm(axis, f.properties.line_id, t.km_end);
      if (a === null || b === null) continue;
      out.push({ id: t.id, start_km: Math.min(a, b), end_km: Math.max(a, b) });
    }
  }
  return out.sort((a, b) => a.start_km - b.start_km);
}

/** Line and line km at a route km, or null outside the route. */
export function routeKmToLineKm(axis: RouteAxis, routeKm: number): { line_id: string; km: number } | null {
  for (let i = 0; i < axis.parts.length; i++) {
    const p = axis.parts[i];
    const len = p.hi - p.lo;
    const last = i === axis.parts.length - 1;
    if (routeKm < p.route_start - 1e-9) continue;
    if (routeKm > p.route_start + len + 1e-9 && !last) continue;
    if (routeKm > p.route_start + len + 1e-9) return null;
    const off = routeKm - p.route_start;
    return { line_id: p.line_id, km: round3(p.reversed ? p.hi - off : p.lo + off) };
  }
  return null;
}

/** The 1 km segment of a line that holds a line km. */
export function segmentAt(byLine: Map<string, SegmentProps[]>, lineId: string, km: number): SegmentProps | null {
  const list = byLine.get(lineId);
  if (!list) return null;
  for (const s of list) if (km >= s.km_start && km < s.km_end) return s;
  const last = list[list.length - 1];
  return last && Math.abs(km - last.km_end) < 1e-6 ? last : null;
}
