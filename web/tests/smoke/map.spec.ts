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
    expect(errors).toEqual([]);
  });
}
