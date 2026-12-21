// A made-up reception field and simulated rides. Every network group is drawn from the
// same distribution, so the fixtures make no claim about any real network.
import { buildRouteAxis, stationsOnRoute } from '../../src/lib/data/routeAxis.ts';

export const GROUPS = ['cellcom', 'partner_hot', 'pelephone', 'other'];
export const PERIODS = ['2026-11', '2026-12'];
export const DAY_PARTS = ['morning', 'midday', 'evening', 'night'];

const clamp = (x, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, x));

/** Smooth noise along a line: a sum of a few sines with random phases. */
function smooth(rng) {
  const waves = Array.from({ length: 3 }, (_, i) => ({ f: (i + 1) * rng.range(0.05, 0.12), p: rng.range(0, 6.3), a: 1 / (i + 1) }));
  return (km) => waves.reduce((s, w) => s + w.a * Math.sin(w.f * km + w.p), 0) / 1.8;
}

/** Quality 0..1 per segment and group, and the chance of 5G there. */
export function makeField(rng, segments) {
  const lineNoise = new Map();
  const field = new Map();
  for (const f of segments.features) {
    const s = f.properties;
    for (const g of GROUPS) {
      const k = `${s.line_id}|${g}`;
      if (!lineNoise.has(k)) lineNoise.set(k, { q: smooth(rng), nr: smooth(rng) });
    }
  }
  const shared = new Map();
  for (const f of segments.features) {
    const s = f.properties;
    if (!shared.has(s.line_id)) shared.set(s.line_id, smooth(rng));
    const base = shared.get(s.line_id)(s.km_start);
    for (const g of GROUPS) {
      const n = lineNoise.get(`${s.line_id}|${g}`);
      const q = clamp(0.62 + 0.18 * base + 0.05 * n.q(s.km_start) - 0.55 * s.tunnel_share);
      const nr = clamp(0.35 + 0.35 * n.nr(s.km_start) - 0.5 * s.tunnel_share, 0, 0.9);
      field.set(`${s.segment_id}|${g}`, { q, nr });
    }
  }
  return field;
}

/** Route axis and stop positions for every route. */
export function routeInfo(routes, byLine, stations) {
  return routes.map((r) => {
    const axis = buildRouteAxis(r, byLine);
    const onRoute = stationsOnRoute(r, axis, stations);
    const stops = r.stops.map((id) => onRoute.find((s) => s.station_id === id)).filter(Boolean);
    return { route: r, axis, stops };
  });
}

const ROUTE_WEIGHT = { 'haifa-jerusalem': 5, 'tel-aviv-jerusalem': 4, 'nahariya-beer-sheva': 3, 'binyamina-ashkelon': 2 };

/** Simulates rides: one record per ride with a median per metric for each segment passed. */
export function simulateRides(rng, infos, field, count) {
  const rides = [];
  const usable = infos.filter((i) => i.stops.length >= 2);
  for (let r = 0; r < count; r++) {
    const info = rng.weighted(usable.map((i) => [i, ROUTE_WEIGHT[i.route.id] ?? 1]));
    let a = rng.int(0, info.stops.length - 2);
    let b = rng.int(a + 1, info.stops.length - 1);
    if (rng.next() < 0.5) [a, b] = [b, a];
    const from = info.stops[a];
    const to = info.stops[b];
    const lo = Math.min(from.route_km, to.route_km);
    const hi = Math.max(from.route_km, to.route_km);
    const group = rng.weighted([['cellcom', 3], ['partner_hot', 3], ['pelephone', 3], ['other', 1]]);
    const platform = rng.next() < 0.65 ? 'android' : 'ios';
    const rideBias = 0.06 * rng.normal();
    const segs = [];
    for (const slot of info.axis.slots) {
      if (slot.route_km_end <= lo || slot.route_km_start >= hi) continue;
      const f = field.get(`${slot.segment_id}|${group}`);
      const q = clamp(f.q + rideBias + 0.05 * rng.normal());
      const nr = rng.next() < f.nr;
      const m = {
        latency_ms: Math.round(45 + 320 * (1 - q) ** 2 + 8 * Math.abs(rng.normal())),
        down_kbps: Math.round((nr ? 1.8 : 1) * 55000 * q ** 2.2 + 300),
        up_kbps: Math.round((nr ? 1.5 : 1) * 14000 * q ** 2 + 100),
        connected_share: Math.round(clamp(0.55 + 0.5 * q) * 1000) / 1000,
      };
      if (platform === 'android') m.rsrp = Math.round(-124 + 48 * q + 2 * rng.normal());
      segs.push({ slot, q, rat: nr ? '5G' : '4G', metrics: m });
    }
    const km = hi - lo;
    const dropouts = segs.filter((s) => s.q < 0.35 && rng.next() < 0.5).length;
    rides.push({
      ride_id: rng.uuid(),
      info,
      from,
      to,
      reversed: from.route_km > to.route_km,
      group,
      platform,
      trust: rng.next() < 0.8 ? 'attested' : 'unattested',
      period: rng.pick(PERIODS),
      day_part: rng.weighted([['morning', 4], ['midday', 2], ['evening', 3], ['night', 1]]),
      km,
      duration_s: Math.round((km / rng.range(70, 100)) * 3600),
      dropouts,
      segs,
    });
  }
  return rides;
}
