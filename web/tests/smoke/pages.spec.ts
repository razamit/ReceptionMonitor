import { gunzipSync } from 'node:zlib';
import { expect, test } from '@playwright/test';
import { collectErrors, isolate } from './helpers.ts';

const SLUGS = ['method', 'data', 'privacy', 'about', 'klita', 'app'] as const;
const ID = '3f2b6c1e-8a4d-4b7e-9c21-5d0e6f7a8b9c';
const CODE = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJ-_0123w';
const DELETE_URL = /127\.0\.0\.1:54321\/functions\/v1\/ingest\/v1\/delete$/;

for (const lang of ['he', 'en'] as const) {
  const prefix = lang === 'he' ? '' : '/en';

  test(`text pages in ${lang}`, async ({ page }) => {
    const errors = collectErrors(page);
    await isolate(page);
    for (const slug of SLUGS) {
      const res = await page.goto(`${prefix}/${slug}`);
      expect(res?.status(), slug).toBe(200);
      await expect(page.locator('html')).toHaveAttribute('lang', lang);
      await expect(page.locator('html')).toHaveAttribute('dir', lang === 'he' ? 'rtl' : 'ltr');
      await expect(page.getByTestId('text-page').locator('h1')).toHaveCount(1);
      // Review notes of the drafts never reach the page.
      expect(await page.content(), slug).not.toMatch(/REVIEW|TO CONFIRM/);
      // The footer links every text page in the same language.
      await expect(page.locator(`footer a[href="${prefix}/${slug}"]`)).toHaveAttribute('aria-current', 'page');
    }
    await page.goto(`${prefix}/data`);
    await expect(page.getByTestId('downloads').locator('a')).toHaveCount(6);
    await page.goto(`${prefix}/klita`);
    await expect(page.locator('a[href="https://klita-rail.vercel.app/"]')).toHaveCount(1);
    expect(errors).toEqual([]);
  });

  test(`deletion form in ${lang}: checks input, posts gzip JSON, shows the result`, async ({ page }) => {
    const errors = collectErrors(page);
    await isolate(page);
    const bodies: unknown[] = [];
    let answer = { status: 403, body: { status: 'wrong_secret' } };
    await page.route(DELETE_URL, async (route) => {
      const req = route.request();
      expect(req.method()).toBe('POST');
      expect(req.headers()['content-encoding']).toBe('gzip');
      expect(req.url()).not.toContain(ID);
      bodies.push(JSON.parse(gunzipSync(req.postDataBuffer()!).toString('utf8')));
      await route.fulfill({ status: answer.status, contentType: 'application/json', body: JSON.stringify(answer.body),
        headers: { 'access-control-allow-origin': '*' } });
    });
    await page.goto(`${prefix}/privacy`);
    const form = page.getByTestId('delete-form');
    await form.locator('button[type="submit"]').click();
    await expect(page.locator('#del-ride-id')).toHaveAttribute('aria-invalid', 'true');
    await expect(page.locator('#del-code')).toHaveAttribute('aria-invalid', 'true');
    expect(bodies).toHaveLength(0);

    await page.locator('#del-ride-id').fill(` ${ID} `);
    await page.locator('#del-code').fill(CODE);
    await form.locator('button[type="submit"]').click();
    await expect(form).toHaveAttribute('data-state', 'wrong_code');
    answer = { status: 200, body: { status: 'deleted' } };
    await form.locator('button[type="submit"]').click();
    await expect(form).toHaveAttribute('data-state', 'deleted');
    await expect(page.locator('#del-code')).toHaveValue('');
    expect(bodies).toEqual([{ ride_id: ID, ride_secret: CODE }, { ride_id: ID, ride_secret: CODE }]);
    // A refused 403 shows in the console as a failed request; nothing else may.
    expect(errors.filter((e) => !e.includes('403'))).toEqual([]);
  });

  test(`map segments can be reached by keyboard in ${lang}`, async ({ page }) => {
    const errors = collectErrors(page);
    await isolate(page);
    await page.goto(`${prefix}/`);
    await expect(page.getByTestId('map-page')).toHaveAttribute('data-status', 'ready');
    await page.locator('#pick-line').focus();
    await page.keyboard.press('ArrowDown');
    await expect(page.locator('#pick-line')).not.toHaveValue('');
    await page.keyboard.press('Tab');
    await expect(page.locator('#pick-segment')).toBeFocused();
    await page.keyboard.press('ArrowDown');
    await expect(page.getByTestId('segment-panel')).toBeVisible();
    await expect(page.getByTestId('segment-panel').locator('tbody tr').first()).toBeVisible();
    expect(errors).toEqual([]);
  });
}

test('skip link moves focus to the content', async ({ page }) => {
  await isolate(page);
  await page.goto('/en/method');
  await page.keyboard.press('Tab');
  const skip = page.locator('a[href="#main"]');
  await expect(skip).toBeFocused();
  await expect(skip).toBeVisible();
});

test('redirects and not found pages follow netlify.toml', async ({ page, request }) => {
  await isolate(page);
  const he = await request.get('/he/method', { maxRedirects: 0 });
  expect(he.status()).toBe(301);
  expect(he.headers()['location']).toBe('/method');
  const del = await request.get('/delete', { maxRedirects: 0 });
  expect(del.headers()['location']).toBe('/privacy#delete');
  const en = await page.goto('/en/no-such-page');
  expect(en?.status()).toBe(404);
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  const heNf = await page.goto('/no-such-page');
  expect(heNf?.status()).toBe(404);
  await expect(page.locator('html')).toHaveAttribute('lang', 'he');
  const headers = (await request.get('/privacy')).headers();
  expect(headers['content-security-policy']).toContain("frame-ancestors 'none'");
  expect(headers['x-frame-options']).toBe('DENY');
});
