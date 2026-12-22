import { describe, expect, it } from 'vitest';
import { join } from 'node:path';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { decodeRouteStats, ROUTE_METRICS, routeCell } from '../../src/lib/data/stats.ts';
import { OperatorsTable } from '../../src/components/operators/OperatorsTable.tsx';
import { SampleNotice } from '../../src/components/ui/SampleNotice.tsx';
import { t } from '../../src/i18n/index.ts';
import type { RouteDef, RouteStat } from '../../src/lib/data/types.ts';
import { DATA, readJson } from './helpers.ts';

// "All phones", 6 rides of which 1 is Android: the row has rides 6 but rsrp_n 1.
const mixed: RouteStat = {
  route_id: 'haifa-jerusalem', period: 'all', network_group: 'cellcom', platform: 'all', trust: 'all', rides: 6,
  rsrp_n: 1, rsrp_p50: -97,
  latency_ms_n: 6, latency_ms_p50: 61,
  down_kbps_n: 4, down_kbps_p50: 12000,
  up_kbps_n: 6, up_kbps_p50: 3100,
  connected_share_n: 6, connected_share_p50: 0.9,
  nr_share_n: 6, nr_share_p50: 0.25,
  dropouts_per_100km_n: 6, dropouts_per_100km_p50: 1.5,
};

describe('route stats: every value is gated on its own ride count', () => {
  it('hides a metric with fewer than 5 rides while the others show', () => {
    expect(routeCell(mixed, 'rsrp')).toEqual({ value: null, n: 1, enough: false });
    expect(routeCell(mixed, 'down_kbps')).toEqual({ value: null, n: 4, enough: false });
    expect(routeCell(mixed, 'latency_ms')).toEqual({ value: 61, n: 6, enough: true });
    expect(routeCell(mixed, 'nr_share').value).toBe(0.25);
  });

  it('treats a missing count as zero, so an old file shows nothing', () => {
    const old = { ...mixed } as Record<string, unknown>;
    delete old.latency_ms_n;
    expect(routeCell(old as unknown as RouteStat, 'latency_ms').enough).toBe(false);
  });

  it('renders "not enough data" in the gated cells only', () => {
    const route = { id: 'haifa-jerusalem', name_he: 'חיפה ירושלים', name_en: 'Haifa to Jerusalem' } as RouteDef;
    const html = renderToStaticMarkup(createElement(OperatorsTable, { table: { route, rows: [mixed] }, lang: 'en', s: t('en'), fake: false }));
    expect(html).toMatch(/data-metric="rsrp" data-not-enough="true"/);
    expect(html).toMatch(/data-metric="down_kbps" data-not-enough="true"/);
    expect(html).not.toContain('-97');
    expect(html).toMatch(/data-metric="latency_ms"><bdi[^>]*>61 ms/);
    expect(html).not.toContain('data-sample-badge');
  });

  it('every fixture row carries a count per metric, never above the ride count', () => {
    const rows = decodeRouteStats(readJson(join(DATA, 'route_stats.json')));
    expect(rows.length).toBeGreaterThan(0);
    for (const r of rows) {
      for (const m of ROUTE_METRICS) {
        const n = (r as unknown as Record<string, number>)[`${m}_n`];
        const p50 = (r as unknown as Record<string, number | null>)[`${m}_p50`];
        expect(Number.isInteger(n)).toBe(true);
        expect(n).toBeLessThanOrEqual(r.rides);
        expect(p50 === null).toBe(n === 0);
      }
    }
    // iPhones measure no signal: those rows have rides but rsrp_n 0, so signal is hidden.
    const ios = rows.filter((r) => r.platform === 'ios' && r.rides >= 5);
    expect(ios.length).toBeGreaterThan(0);
    expect(ios.every((r) => r.rsrp_n === 0 && !routeCell(r, 'rsrp').enough && routeCell(r, 'latency_ms').enough)).toBe(true);
  });
});

describe('sample data marks', () => {
  const s = t('en');
  it('a table from a fake file carries the badge', () => {
    const route = { id: 'x', name_he: 'x', name_en: 'x' } as RouteDef;
    const html = renderToStaticMarkup(createElement(OperatorsTable, { table: { route, rows: [mixed] }, lang: 'en', s, fake: true }));
    expect(html).toContain('data-sample-badge');
    expect(html).toContain(s.fake.badge);
  });

  it('the page note shows for fake files when the layout has no banner', () => {
    expect(renderToStaticMarkup(createElement(SampleNotice, { fake: true, pageBanner: false, s }))).toContain(s.fake.body);
    expect(renderToStaticMarkup(createElement(SampleNotice, { fake: true, pageBanner: true, s }))).toBe('');
    expect(renderToStaticMarkup(createElement(SampleNotice, { fake: false, pageBanner: false, s }))).toBe('');
  });
});
