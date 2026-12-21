import { describe, expect, it, vi } from 'vitest';
import { readFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { DataClient, DataError } from '../../src/lib/data/client.ts';
import { DATA } from './helpers.ts';

function diskFetcher() {
  return vi.fn(async (url: string) => {
    const p = join(DATA, url.replace(/^\/data\/v1\//, ''));
    if (!existsSync(p)) return { ok: false, status: 404, json: async () => null };
    return { ok: true, status: 200, json: async () => JSON.parse(readFileSync(p, 'utf8')) };
  });
}

describe('DataClient', () => {
  it('loads index, geometry, stats and rides from the base', async () => {
    const f = diskFetcher();
    const c = new DataClient('/data/v1', f);
    const idx = await c.index();
    expect(idx.fake).toBe(true);
    const geo = await c.geometry();
    expect(geo.routes.length).toBeGreaterThan(5);
    const st = await c.segmentStats('all', 'attested');
    expect(st.rows.length).toBeGreaterThan(0);
    const list = await c.ridesIndex();
    const ride = await c.ride(list.rides[0].ride_id);
    expect(ride.ride.ride_id).toBe(list.rides[0].ride_id);
    expect(f.mock.calls.every(([u]) => u.startsWith('/data/v1/'))).toBe(true);
  });

  it('fetches each file once', async () => {
    const f = diskFetcher();
    const c = new DataClient('/data/v1/', f);
    await Promise.all([c.index(), c.index(), c.routeStats(), c.routeStats()]);
    expect(f.mock.calls.filter(([u]) => u.endsWith('index.json'))).toHaveLength(1);
    expect(f.mock.calls.filter(([u]) => u.endsWith('route_stats.json'))).toHaveLength(1);
  });

  it('refuses a bad ride ID or period without fetching', async () => {
    const f = diskFetcher();
    const c = new DataClient('/data/v1/', f);
    await expect(c.ride('../index')).rejects.toBeInstanceOf(DataError);
    await expect(c.segmentStats('../../x', 'all')).rejects.toBeInstanceOf(DataError);
    expect(f).not.toHaveBeenCalled();
  });

  it('reports a missing ride as a 404 and retries later', async () => {
    const f = diskFetcher();
    const c = new DataClient('/data/v1/', f);
    const id = '00000000-0000-4000-8000-000000000000';
    await expect(c.ride(id)).rejects.toMatchObject({ status: 404 });
    await expect(c.ride(id)).rejects.toMatchObject({ status: 404 });
    expect(f.mock.calls.filter(([u]) => u.includes(id))).toHaveLength(2);
  });

  it('refuses paths in index.json that leave the base', async () => {
    const c = new DataClient('/data/v1/', async () => ({
      ok: true, status: 200,
      json: async () => ({ files: { route_stats: 'https://evil.example/x.json' } }),
    }));
    await expect(c.routeStats()).rejects.toBeInstanceOf(DataError);
  });
});
