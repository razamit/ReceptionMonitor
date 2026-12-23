// Every page type on a real local export (tools/export), on another origin as in
// production. Run with playwright.export.config.ts.
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { expect, test } from '@playwright/test';
import { collectErrors, isolate } from '../smoke/helpers.ts';

const DIR = process.env.RM_EXPORT_DIR ?? '';
const DATA = 'http://localhost:4331/';
const read = (p: string) => JSON.parse(readFileSync(join(DIR, p), 'utf8'));
const index = read('index.json');
const rides = read('rides/index.json').rides;
const tomb = read('tombstones.json').ride_ids;
const routeStats = read('route_stats.json');
const col = (name: string) => routeStats.columns.indexOf(name);
const shownRoute: string = routeStats.rows
  .filter((r: any[]) => r[col('period')] === 'all' && r[col('trust')] === 'attested' && r[col('platform')] === 'all')
  .sort((a: any[], b: any[]) => b[col('rides')] - a[col('rides')])[0][col('route_id')];

/** A ride with samples whose radio was not read, and its share of time with data in percent
 *  of the samples whose data state is known (ticket 0027). */
const partlyRead = rides.map((r: any) => {
  const { columns, rows } = read(`rides/${r.ride_id}.json`).samples;
  const at = (row: any[], c: string) => row[columns.indexOf(c)] ?? null;
  const known = rows.filter((row: any[]) => at(row, 'in_service') === false || (at(row, 'in_service') && at(row, 'data_state') !== 'unknown'));
  const connected = known.filter((row: any[]) => at(row, 'in_service') && at(row, 'data_state') === 'connected');
  return {
    id: r.ride_id,
    unread: rows.filter((row: any[]) => at(row, 'in_service') === null).length,
    share: known.length ? `${Math.round((connected.length / known.length) * 100)}%` : '-',
  };
}).find((r: any) => r.unread > 0 && r.share !== '-' && r.share !== '100%');

test('the build carries no sample data', () => {
  expect(index.fake).toBe(false);
  expect(existsSync('dist/data/v1')).toBe(false);
});

for (const lang of ['he', 'en'] as const) {
  const prefix = lang === 'he' ? '' : '/en';

  test(`map page in ${lang}`, async ({ page }) => {
    const errors = collectErrors(page);
    await isolate(page);
    await page.goto(`${prefix}/`);
    await expect(page.getByTestId('map-page')).toHaveAttribute('data-status', 'ready');
    const map = page.getByTestId('map');
    await expect(map).toHaveAttribute('data-loaded', 'true', { timeout: 30_000 });
    await expect(page.locator('[data-fake-banner], [data-sample-badge], [data-sample-notice]')).toHaveCount(0);
    // Segments with data are drawn.
    await page.locator('#map-metric').selectOption('latency_ms');
    await expect.poll(() => map.evaluate((el) =>
      (el as unknown as { rmMap: any }).rmMap.queryRenderedFeatures({ layers: ['seg-data'] }).length), { timeout: 20_000 }).toBeGreaterThan(0);
    // Every period of the export can be chosen and loads: all, months and ISO weeks.
    for (const p of index.periods) {
      await page.locator('#map-period').selectOption(p.id);
      await expect(page.getByTestId('map-page')).toHaveAttribute('data-status', 'ready');
    }
    expect(errors).toEqual([]);
  });

  test(`operators, line and data pages in ${lang}`, async ({ page }) => {
    const errors = collectErrors(page);
    await isolate(page);
    await page.goto(`${prefix}/operators`);
    await expect(page.getByTestId('operators-page')).toHaveAttribute('data-status', 'ready');
    await page.locator('#op-route').selectOption(shownRoute);
    const row = page.getByTestId('operators-table').locator('tbody tr').first();
    await expect(row.locator('td[data-metric="latency_ms"]')).not.toHaveAttribute('data-not-enough', /.*/);
    await page.goto(`${prefix}/line/${shownRoute}`);
    await expect(page.getByTestId('line-page')).toHaveAttribute('data-status', 'ready');
    await expect(page.getByTestId('line-strips')).toBeVisible();
    await page.goto(`${prefix}/data`);
    const links = await page.getByTestId('downloads').locator('a').evaluateAll((as) => as.map((a) => (a as HTMLAnchorElement).href));
    expect(links).toHaveLength(6);
    for (const href of links) {
      expect(href.startsWith(DATA)).toBe(true);
      expect(existsSync(join(DIR, href.slice(DATA.length))), href).toBe(true);
    }
    expect(errors).toEqual([]);
  });

  test(`ride pages in ${lang}: list, Android, iPhone, deleted`, async ({ page }) => {
    const errors = collectErrors(page);
    await isolate(page);
    await page.goto(`${prefix}/ride`);
    await expect(page.getByTestId('ride-page')).toHaveAttribute('data-status', 'ready');
    await expect(page.getByTestId('ride-list').locator('tbody tr').first()).toBeVisible();
    for (const platform of ['android', 'ios']) {
      const ride = rides.find((r: any) => r.platform === platform);
      await page.goto(`${prefix}/ride?id=${ride.ride_id}`);
      await expect(page.getByTestId('ride-page')).toHaveAttribute('data-ride', 'ready');
      await expect(page.getByTestId('ride-chart').first()).toBeVisible();
    }
    expect(partlyRead, 'the export has a ride with unread samples').toBeTruthy();
    await page.goto(`${prefix}/ride?id=${partlyRead.id}`);
    const label = lang === 'he' ? 'זמן עם חיבור נתונים' : 'Time with data';
    await expect(page.locator('dl > div', { hasText: label }).locator('dd')).toHaveText(partlyRead.share);
    await page.goto(`${prefix}/ride?id=${tomb[0]}`);
    await expect(page.getByTestId('ride-page')).toHaveAttribute('data-ride', 'deleted');
    expect(errors).toEqual([]);
  });

  test(`before the first release (no index.json) in ${lang}: a message, no crash`, async ({ page }) => {
    const errors = collectErrors(page);
    await isolate(page);
    await page.route(`${DATA}**`, (r) => r.fulfill({ status: 404, headers: { 'access-control-allow-origin': '*' }, body: '' }));
    for (const path of ['/', '/operators', `/line/${shownRoute}`, '/ride']) {
      await page.goto(`${prefix}${path}`);
      await expect(page.getByRole('alert').first(), path).toBeVisible();
    }
    expect(errors.filter((e) => !e.includes('404'))).toEqual([]);
  });
}
