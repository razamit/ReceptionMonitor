import { expect, test } from '@playwright/test';
import { collectErrors, isolate } from './helpers.ts';

for (const lang of ['he', 'en'] as const) {
  const prefix = lang === 'he' ? '' : '/en';

  test(`line index lists routes in ${lang}`, async ({ page }) => {
    const errors = collectErrors(page);
    await isolate(page);
    await page.goto(`${prefix}/line/`);
    await expect(page.locator('html')).toHaveAttribute('lang', lang);
    const links = page.getByTestId('route-list').locator('a');
    await expect(links).toHaveCount(10);
    expect(errors).toEqual([]);
  });

  test(`Haifa to Jerusalem line view in ${lang}`, async ({ page }) => {
    const errors = collectErrors(page);
    await isolate(page);
    await page.goto(`${prefix}/line/haifa-jerusalem`);
    await expect(page.getByTestId('line-page')).toHaveAttribute('data-status', 'ready');
    const strips = page.getByTestId('line-strips').locator('[role="img"]');
    await expect(strips).toHaveCount(4);
    await expect(page.locator('[data-sample-badge]')).toBeVisible();
    await expect(page.getByTestId('stretches').locator('section')).toHaveCount(4);
    // Switching the measure redraws without errors.
    await page.locator('#line-metric').selectOption('latency_ms');
    await page.locator('#line-period').selectOption('2026-12');
    await expect(page.getByTestId('line-page')).toHaveAttribute('data-status', 'ready');
    expect(errors).toEqual([]);
  });
}

test('every route page loads', async ({ page }) => {
  const errors = collectErrors(page);
  await isolate(page);
  await page.goto('/en/line/');
  const hrefs = await page.getByTestId('route-list').locator('a').evaluateAll((as) => as.map((a) => (a as HTMLAnchorElement).getAttribute('href')!));
  for (const href of hrefs) {
    await page.goto(href);
    await expect(page.getByTestId('line-page')).toHaveAttribute('data-status', 'ready');
    await expect(page.getByTestId('line-strips')).toBeVisible();
  }
  expect(errors).toEqual([]);
});
