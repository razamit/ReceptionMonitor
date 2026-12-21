import { describe, expect, it } from 'vitest';
import { join } from 'node:path';
import { buildRouteAxis, segmentsByLine } from '../../src/lib/data/routeAxis.ts';
import { decodeRideSamples, isRideId, rideSeries, summarizeRide } from '../../src/lib/data/ride.ts';
import type { RideFile } from '../../src/lib/data/types.ts';
import { DATA, loadGeometry, readJson } from './helpers.ts';

const rides = readJson(join(DATA, 'rides', 'index.json')).rides;
const file = readJson<RideFile>(join(DATA, 'rides', `${rides[0].ride_id}.json`));

describe('ride files', () => {
  it('accepts only lower-case UUID v4 ride IDs', () => {
    expect(isRideId(rides[0].ride_id)).toBe(true);
    expect(isRideId('../index')).toBe(false);
    expect(isRideId(rides[0].ride_id.toUpperCase())).toBe(false);
    expect(isRideId(null)).toBe(false);
  });

  it('decodes samples and refuses a coordinate column', () => {
    const s = decodeRideSamples(file);
    expect(s).toHaveLength(file.ride.sample_count);
    expect(s[0].t_offset_s).toBe(0);
    const bad = { ...file, samples: { columns: [...file.samples.columns, 'lon'], rows: [] } };
    expect(() => decodeRideSamples(bad)).toThrow(/forbidden/);
  });

  it('summarizes a ride', () => {
    const sum = summarizeRide(file, decodeRideSamples(file));
    expect(sum.samples).toBe(file.ride.sample_count);
    expect(sum.connected_share).toBeGreaterThan(0);
    expect(sum.connected_share).toBeLessThanOrEqual(1);
    expect(sum.dropouts).toBe(file.events.filter((e) => e.kind === 'dropout_start').length);
    const shares = Object.values(sum.rat_share).reduce((a, b) => a + b, 0);
    expect(shares).toBeCloseTo(1, 6);
  });

  it('places samples on the route axis, or on minutes without one', () => {
    const geo = loadGeometry();
    const route = geo.routes.find((r) => r.id === file.ride.route_id)!;
    const axis = buildRouteAxis(route, segmentsByLine(geo.segments));
    const samples = decodeRideSamples(file);
    const series = rideSeries(samples, axis);
    expect(series.length).toBeGreaterThan(samples.length * 0.9);
    for (const p of series) expect(p.x).toBeGreaterThanOrEqual(0);
    const byTime = rideSeries(samples, null);
    expect(byTime.at(-1)!.x).toBeCloseTo(samples.at(-1)!.t_offset_s / 60, 6);
  });
});
