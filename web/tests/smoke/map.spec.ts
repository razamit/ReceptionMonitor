import { expect, test } from '@playwright/test';
import { collectErrors, isolate } from './helpers.ts';

for (const [lang, path] of [['he', '/'], ['en', '/en/']] as const) {
  test(`map page loads in ${lang} without console errors`, async ({ page }) => {
    const errors = collectErrors(page);
    await isolate(page);
    await page.goto(path);
    await expect(page.locator('html')).toHaveAttribute('lang', lang);
    await expect(page.locator('html')).toHaveAttribute('dir', lang === 'he' ? 'rtl' : 'ltr');
    await expect(page.locator('[data-fake-banner]')).toBeVisible();
    await expect(page.getByTestId('map-page')).toHaveAttribute('data-status', 'ready');
    await expect(page.getByTestId('map')).toHaveAttribute('data-loaded', 'true', { timeout: 30_000 });
    // The files say "fake": true: the map itself carries the mark, and the layout banner
    // already shows, so the island adds no second page note.
    await expect(page.locator('[data-sample-badge]').first()).toBeVisible();
    await expect(page.locator('[data-sample-notice]')).toHaveCount(0);
    expect(errors).toEqual([]);
  });
}

test('map pickers and segment panel work', async ({ page }) => {
  const errors = collectErrors(page);
  await isolate(page);
  await page.goto('/en/');
  await expect(page.getByTestId('map')).toHaveAttribute('data-loaded', 'true', { timeout: 30_000 });
  await page.locator('#map-metric').selectOption('latency_ms');
  await page.locator('#map-group').selectOption('pelephone');
  await page.getByText('5G', { exact: true }).click();
  await page.locator('#map-period').selectOption('2026-11');
  await expect(page.getByTestId('map-page')).toHaveAttribute('data-status', 'ready');
  await expect(page.getByTestId('legend').first()).toContainText('Latency');
  expect(errors).toEqual([]);
});

test('tapping a segment compares all networks there', async ({ page }) => {
  const errors = collectErrors(page);
  await isolate(page);
  await page.goto('/en/');
  const box = page.getByTestId('map');
  await expect(box).toHaveAttribute('data-loaded', 'true', { timeout: 30_000 });
  await expect(page.getByTestId('map-page')).toHaveAttribute('data-status', 'ready');
  // Wait until segments with data are drawn, then pick one and click its middle.
  const find = () => box.evaluate((el) => {
    const map = (el as unknown as { rmMap: any }).rmMap;
    const feats = map.queryRenderedFeatures({ layers: ['seg-data'] });
    const f = feats.find((x: any) => x.geometry.type === 'LineString' && x.geometry.coordinates.length >= 2);
    if (!f) return null;
    const [a, b] = f.geometry.coordinates;
    const p = map.project([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]);
    return { x: p.x, y: p.y };
  });
  await expect.poll(find, { timeout: 20_000 }).not.toBeNull();
  const point = (await find())!;
  const rect = (await box.boundingBox())!;
  await page.mouse.click(rect.x + point.x, rect.y + point.y);
  const panel = page.getByTestId('segment-panel');
  await expect(panel).toBeVisible();
  await expect(panel.locator('tbody tr')).toHaveCount(4);
  expect(errors).toEqual([]);
});
