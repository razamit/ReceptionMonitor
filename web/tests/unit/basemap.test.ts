import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { neutralizeStyle, prepareStyle } from '../../src/lib/map/style.ts';

// A copy of the OpenFreeMap Positron style the site loads by default (saved 2026-12-22).
type Layer = { id: string; type: string; 'source-layer'?: string; filter?: unknown; layout?: Record<string, unknown> };
type Style = { layers: Layer[]; sources: Record<string, unknown> };
const upstream = JSON.parse(readFileSync(join(__dirname, 'fixtures', 'openfreemap-positron.json'), 'utf8')) as Style;

describe('neutral base map (decision 25)', () => {
  const shipped = { he: prepareStyle(upstream, 'he'), en: prepareStyle(upstream, 'en') };

  it('the upstream copy really has the layers we remove', () => {
    const ids = upstream.layers.map((l) => l.id);
    expect(ids).toEqual(expect.arrayContaining(['boundary_2', 'boundary_disputed', 'label_state', 'label_country_1', 'label_other']));
  });

  for (const lang of ['he', 'en'] as const) {
    it(`${lang}: has no country, state, region or boundary layer`, () => {
      for (const l of shipped[lang].layers) {
        expect(l.id).not.toMatch(/country|state|region|province|boundary|border|disputed|admin|label_other/i);
        expect(l['source-layer']).not.toBe('boundary');
      }
    });

    it(`${lang}: keeps only city place labels, pinned to class city`, () => {
      const symbols = shipped[lang].layers.filter((l) => l.type === 'symbol');
      expect(symbols.map((l) => l.id).sort()).toEqual(['label_city', 'label_city_capital']);
      for (const l of symbols) {
        expect(l['source-layer']).toBe('place');
        expect(l.filter).toEqual(expect.arrayContaining(['all', ['==', ['get', 'class'], 'city']]));
        expect(JSON.stringify(l.layout!['text-field'])).toContain(lang === 'he' ? 'name:he' : 'name:en');
      }
    });
  }

  it('keeps the rail lines, the background and the sources (OSM attribution)', () => {
    const ids = shipped.he.layers.map((l) => l.id);
    expect(ids).toEqual(expect.arrayContaining(['background', 'water', 'railway']));
    expect(shipped.he.sources).toEqual(upstream.sources);
  });

  it('a symbol layer with an unknown id or source is dropped', () => {
    const style = { version: 8, layers: [
      { id: 'new_region_label', type: 'symbol', 'source-layer': 'place', filter: ['==', ['get', 'class'], 'region'], layout: {} },
      { id: 'poi', type: 'symbol', 'source-layer': 'poi', layout: {} },
      { id: 'admin_lines', type: 'line', 'source-layer': 'boundary' },
      { id: 'land', type: 'fill', 'source-layer': 'landcover' },
    ] };
    expect(neutralizeStyle(style).layers.map((l) => l.id)).toEqual(['land']);
  });
});
