import { describe, expect, it } from 'vitest';
import { join } from 'node:path';
import { localizeStyle, labelExpression } from '../../src/lib/map/style.ts';
import { binCounts, segmentFeatures } from '../../src/lib/map/features.ts';
import { decodeSegmentStats, SegmentStatIndex } from '../../src/lib/data/stats.ts';
import { DATA, loadGeometry, readJson } from './helpers.ts';

describe('base map style', () => {
  const style = {
    version: 8,
    layers: [
      { id: 'place', type: 'symbol', layout: { 'text-field': ['coalesce', ['get', 'name_en'], ['get', 'name']] } },
      { id: 'shield', type: 'symbol', layout: { 'text-field': '{ref}' } },
      { id: 'water', type: 'fill', paint: {} },
    ],
  };

  it('switches name labels to the page language and leaves the rest', () => {
    const he = localizeStyle(style, 'he');
    expect(he.layers[0].layout!['text-field']).toEqual(labelExpression('he'));
    expect(he.layers[1].layout!['text-field']).toBe('{ref}');
    expect(style.layers[0].layout!['text-field']).toEqual(['coalesce', ['get', 'name_en'], ['get', 'name']]);
    expect(JSON.stringify(localizeStyle(style, 'en').layers[0])).toContain('name:en');
  });
});

describe('map features', () => {
  it('gives every segment a bin, or -1 for not enough data', () => {
    const geo = loadGeometry();
    const idx = new SegmentStatIndex(decodeSegmentStats(readJson(join(DATA, 'segment_stats', 'all', 'attested.json'))));
    const fc = segmentFeatures(geo.segments, idx, { network_group: 'cellcom', rat_class: 'all', platform: 'all' }, 'latency_ms');
    expect(fc.features).toHaveLength(geo.segments.features.length);
    const counts = binCounts(fc);
    expect(counts.reduce((a, b) => a + b, 0)).toBe(geo.segments.features.length);
    expect(counts[5]).toBeGreaterThan(0);
    expect(counts.slice(0, 5).reduce((a, b) => a + b, 0)).toBeGreaterThan(50);
    for (const f of fc.features) if (f.properties.bin === -1) expect(f.properties.value).toBeNull();
  });
});
