import { describe, expect, it } from 'vitest';
import { join } from 'node:path';
import { binOf, binRanges, MIN_RIDES } from '../../src/lib/data/metrics.ts';
import { cellValue, decodeRouteStats, decodeSegmentStats, rankStretches, routeRows, SegmentStatIndex, segmentComparison } from '../../src/lib/data/stats.ts';
import { decodeColumns, encodeColumns } from '../../src/lib/data/table.ts';
import type { AxisSlot } from '../../src/lib/data/routeAxis.ts';
import type { SegmentStatsFile } from '../../src/lib/data/types.ts';
import { DATA, readJson } from './helpers.ts';

describe('columnar tables', () => {
  it('round-trips and rejects ragged rows', () => {
    const t = encodeColumns(['a', 'b'], [{ a: 1, b: 'x' }, { a: 2 }]);
    expect(decodeColumns(t)).toEqual([{ a: 1, b: 'x' }, { a: 2, b: null }]);
    expect(() => decodeColumns({ columns: ['a', 'b'], rows: [[1]] })).toThrow(/row 0/);
    expect(() => decodeColumns({ columns: ['a', 'a'], rows: [] })).toThrow(/duplicate/);
  });
});

describe('metric bins', () => {
  it('higher is better for signal, lower for latency, darker always better', () => {
    expect(binOf('rsrp', -120)).toBe(0);
    expect(binOf('rsrp', -115)).toBe(1);
    expect(binOf('rsrp', -80)).toBe(4);
    expect(binOf('latency_ms', 400)).toBe(0);
    expect(binOf('latency_ms', 300)).toBe(0);
    expect(binOf('latency_ms', 299)).toBe(1);
    expect(binOf('latency_ms', 50)).toBe(4);
    expect(binOf('connected_share', 1)).toBe(4);
  });

  it('legend ranges have five entries with open ends', () => {
    for (const m of ['rsrp', 'latency_ms', 'down_kbps', 'connected_share'] as const) {
      const r = binRanges(m);
      expect(r).toHaveLength(5);
      expect(r[0].includes(null)).toBe(true);
      expect(r[4].includes(null)).toBe(true);
    }
  });
});

const file = readJson<SegmentStatsFile>(join(DATA, 'segment_stats', 'all', 'attested.json'));
const stats = decodeSegmentStats(file);

describe('segment stats', () => {
  it('decodes every row', () => {
    expect(stats.length).toBe(file.rows.length);
    expect(stats[0].metrics.latency_ms!.n).toBeGreaterThan(0);
  });

  it('hides values under the ride minimum', () => {
    const s = { ...stats[0], metrics: { latency_ms: { n: MIN_RIDES - 1, p50: 80, p10: 60, p90: 100 } } };
    expect(cellValue(s, 'latency_ms')).toMatchObject({ enough: false, value: null, bin: null, n: MIN_RIDES - 1 });
    const ok = { ...s, metrics: { latency_ms: { n: MIN_RIDES, p50: 80, p10: 60, p90: 100 } } };
    expect(cellValue(ok, 'latency_ms')).toMatchObject({ enough: true, value: 80, bin: 3 });
    expect(cellValue(undefined, 'rsrp')).toMatchObject({ enough: false, n: 0 });
  });

  it('looks up and compares all groups on one segment', () => {
    const idx = new SegmentStatIndex(stats);
    const one = stats.find((s) => s.rat_class === 'all')!;
    const rows = segmentComparison(idx, one.segment_id, ['cellcom', 'partner_hot', 'pelephone', 'other'], 'all', 'all');
    expect(rows).toHaveLength(4);
    expect(rows.find((r) => r.network_group === one.network_group)!.rides).toBe(one.rides);
    const missing = segmentComparison(idx, 'nowhere-0', ['cellcom'], 'all', 'all');
    expect(missing[0].rides).toBe(0);
  });
});

describe('route stats', () => {
  it('decodes and filters one route', () => {
    const rs = decodeRouteStats(readJson(join(DATA, 'route_stats.json')));
    const rows = routeRows(rs, { route_id: 'haifa-jerusalem', period: 'all', trust: 'attested', platform: 'all' }, ['cellcom', 'partner_hot', 'pelephone', 'other']);
    expect(rows.length).toBeGreaterThan(0);
    expect(rows.every((r) => r.route_id === 'haifa-jerusalem' && r.platform === 'all')).toBe(true);
    expect(rows[0].network_group).toBe('cellcom');
  });
});

describe('best and worst stretches', () => {
  const slots: AxisSlot[] = Array.from({ length: 30 }, (_, i) => ({ segment_id: `x-${i}`, line_id: 'x', route_km_start: i, route_km_end: i + 1 }));

  it('finds the low and high stretches and never overlaps them', () => {
    const values = slots.map((_, i) => (i >= 10 && i < 15 ? -118 : i >= 20 && i < 25 ? -80 : -100));
    const r = rankStretches(slots, values, 'rsrp', { windowKm: 5, count: 3 });
    expect(r.worst[0]).toMatchObject({ start_km: 10, end_km: 15, value: -118 });
    expect(r.best[0]).toMatchObject({ start_km: 20, end_km: 25, value: -80 });
    for (const list of [r.best, r.worst]) {
      for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
        expect(list[i].end_km <= list[j].start_km || list[j].end_km <= list[i].start_km).toBe(true);
      }
    }
  });

  it('for latency the lowest value is best', () => {
    const values = slots.map((_, i) => (i < 5 ? 40 : 200));
    expect(rankStretches(slots, values, 'latency_ms').best[0].start_km).toBe(0);
  });

  it('skips windows without enough coverage', () => {
    const values = slots.map((_, i) => (i % 3 === 0 ? -90 : null));
    const r = rankStretches(slots, values, 'rsrp', { minCoverage: 0.6 });
    expect(r.best).toHaveLength(0);
  });
});
