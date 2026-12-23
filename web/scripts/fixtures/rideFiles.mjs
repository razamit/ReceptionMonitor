// Public ride files for a few simulated rides: samples every 5 s along the route,
// with line_id, track_km and segment_id and never coordinates.
import { routeKmToLineKm, segmentAt } from '../../src/lib/data/routeAxis.ts';
import { makeRng, round } from './rng.mjs';

export const SAMPLE_COLUMNS = [
  't_offset_s', 'line_id', 'track_km', 'segment_id', 'loc_source', 'speed_mps', 'rat', 'display_override',
  'in_service', 'data_state', 'rsrp', 'rsrq', 'sinr', 'band', 'latency_ms', 'probe_ok', 'down_kbps', 'up_kbps', 'test_err',
];

export function publicRecord(ride, geomVersion) {
  return {
    ride_id: ride.ride_id,
    route_id: ride.info.route.id,
    line_ids: [...new Set(ride.segs.map((s) => s.slot.line_id))],
    from_station: ride.from.station_id,
    to_station: ride.to.station_id,
    period: ride.period,
    day_part: ride.day_part,
    network_group: ride.group,
    platform: ride.platform,
    trust: ride.trust,
    schema_version: 1,
    geom_version: geomVersion,
    duration_s: ride.duration_s,
    sample_count: Math.floor(ride.duration_s / 5) + 1,
    test_bytes_down: 0,
    test_bytes_up: 0,
  };
}

export function rideFile(rng, ride, byLine, geomVersion, meta) {
  const record = publicRecord(ride, geomVersion);
  const segByKm = (km) => ride.segs.find((s) => km >= s.slot.route_km_start && km < s.slot.route_km_end) ?? ride.segs[ride.segs.length - 1];
  const start = ride.from.route_km;
  const dir = ride.reversed ? -1 : 1;
  const rows = [];
  let downBytes = 0;
  let upBytes = 0;
  for (let i = 0; i < record.sample_count; i++) {
    const t = i * 5;
    const frac = t / ride.duration_s;
    const routeKm = start + dir * ride.km * Math.min(1, frac);
    const at = routeKmToLineKm(ride.info.axis, routeKm);
    if (!at) continue;
    const seg = segAt(byLine, at);
    const s = segByKm(routeKm);
    const q = Math.min(1, Math.max(0, s.q + 0.08 * rng.normal()));
    const dropout = q < 0.3 && rng.next() < 0.6;
    const rat = dropout ? 'NONE' : s.rat === '5G' ? 'NR' : 'LTE';
    const android = ride.platform === 'android';
    const down = !dropout && i % 12 === 6 ? Math.round(s.metrics.down_kbps * (0.7 + 0.6 * rng.next())) : null;
    const up = !dropout && i % 24 === 18 ? Math.round(s.metrics.up_kbps * (0.7 + 0.6 * rng.next())) : null;
    if (down) downBytes += 1_000_000;
    if (up) upBytes += 250_000;
    const probeOk = !dropout && rng.next() > 0.02;
    rows.push([
      t, at.line_id, at.km, seg ? seg.segment_id : null, 'gps', round(22 + 8 * rng.next(), 1), rat,
      android ? (rat === 'NR' ? 'NR_NSA' : 'NONE') : null,
      !dropout, dropout ? 'disconnected' : 'connected',
      android && !dropout ? Math.round(s.metrics.rsrp + 3 * rng.normal()) : null,
      android && !dropout ? Math.round(-8 - 10 * (1 - q) + rng.normal()) : null,
      android && !dropout ? Math.round(-2 + 24 * q + 2 * rng.normal()) : null,
      android && !dropout ? rng.pick([3, 7, 20, 28]) : null,
      probeOk ? Math.round(s.metrics.latency_ms * (0.8 + 0.4 * rng.next())) : null,
      probeOk, down, up, dropout && i % 12 === 6 ? 'no_network' : null,
    ]);
  }
  addUnread(makeRng(parseInt(ride.ride_id.slice(0, 8), 16)), rows);
  record.sample_count = rows.length;
  record.test_bytes_down = downBytes;
  record.test_bytes_up = upBytes;
  return { ...meta, ride: record, samples: { columns: SAMPLE_COLUMNS, rows }, events: rideEvents(rows) };
}

const COL = Object.fromEntries(SAMPLE_COLUMNS.map((c, i) => [c, i]));
/** Everything that comes from the radio reading. It is null together when there was none. */
const RADIO_COLUMNS = ['rat', 'display_override', 'in_service', 'data_state', 'rsrp', 'rsrq', 'sinr', 'band'];

/**
 * Samples whose radio, or only its data state, was not read (ticket 0027). The generator is
 * its own, so the other values of the files do not depend on it.
 */
function addUnread(rng, rows) {
  const unread = (i) => RADIO_COLUMNS.forEach((c) => { rows[i][COL[c]] = null; });
  const off = (i) => rows[i]?.[COL.in_service] === false;
  // The middle of the first dropout of three samples or more.
  const inside = rows.findIndex((_, i) => off(i - 1) && off(i) && off(i + 1));
  const start = rng.int(0, Math.max(0, rows.length - 12));
  const length = rng.int(3, 8);
  for (let i = start; i < Math.min(rows.length, start + length); i++) unread(i);
  if (inside >= 0) unread(inside);
  const from = rng.int(0, Math.max(0, rows.length - 12));
  for (const row of rows.slice(from, from + rng.int(2, 6))) if (row[COL.in_service]) row[COL.data_state] = 'unknown';
}

/** Events by the rules of the server: a dropout looks past unread samples between two samples out of service. */
function rideEvents(rows) {
  const events = [];
  const place = (row) => ({ line_id: row[COL.line_id], track_km: row[COL.track_km] });
  const add = (row, kind, more = {}) => events.push({ t_offset_s: row[COL.t_offset_s], kind, ...place(row), ...more });
  let last = -1; // the last sample of the open dropout
  rows.forEach((row, i) => {
    const service = row[COL.in_service];
    if (service === null) return;
    if (!service) {
      if (last < 0) add(row, 'dropout_start');
      last = i;
      return;
    }
    if (last >= 0) add(rows[last + 1], 'dropout_end');
    last = -1;
    const before = rows[i - 1];
    if (before?.[COL.in_service] && before[COL.rat] !== row[COL.rat]) add(row, 'rat_change', { from: before[COL.rat], to: row[COL.rat] });
  });
  if (last >= 0) add(rows[Math.min(last + 1, rows.length - 1)], 'dropout_end');
  return events;
}

function segAt(byLine, at) {
  return segmentAt(byLine, at.line_id, at.km);
}
