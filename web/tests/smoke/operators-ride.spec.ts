import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { collectErrors, isolate } from './helpers.ts';

const rides = JSON.parse(readFileSync('public/data/v1/rides/index.json', 'utf8')).rides;
const tomb = JSON.parse(readFileSync('public/data/v1/tombstones.json', 'utf8')).ride_ids;
const android = rides.find((r: any) => r.platform === 'android');
const ios = rides.find((r: any) => r.platform === 'ios');

for (const lang of ['he', 'en'] as const) {
  const prefix = lang === 'he' ? '' : '/en';

  test(`operators page in ${lang}`, async ({ page }) => {
    const errors = collectErrors(page);
    await isolate(page);
    await page.goto(`${prefix}/operators`);
    await expect(page.locator('html')).toHaveAttribute('lang', lang);
    await expect(page.getByTestId('operators-page')).toHaveAttribute('data-status', 'ready');
    expect(await page.getByTestId('operators-table').count()).toBeGreaterThan(3);
    await page.locator('#op-route').selectOption('haifa-jerusalem');
    await page.locator('#op-platform').selectOption('ios');
    await page.locator('#op-trust').selectOption('all');
    await expect(page.getByTestId('operators-table')).toHaveCount(1);
    await expect(page.getByTestId('operators-table').locator('tbody tr').first()).toBeVisible();
    // iPhones measure no signal: that column is hidden on its own count, latency still shows.
    const first = page.getByTestId('operators-table').locator('tbody tr').first();
    await expect(first.locator('td[data-metric="rsrp"]')).toHaveAttribute('data-not-enough', 'true');
    await expect(first.locator('td[data-metric="latency_ms"]')).not.toHaveAttribute('data-not-enough', /.*/);
    // The fixture files say "fake": true, so the table card carries the sample mark.
    await expect(page.getByTestId('operators-table').locator('[data-sample-badge]')).toBeVisible();
    expect(errors).toEqual([]);
  });

  test(`ride page in ${lang}: list, Android ride, iPhone ride`, async ({ page }) => {
    const errors = collectErrors(page);
    await isolate(page);
    await page.goto(`${prefix}/ride`);
    await expect(page.getByTestId('ride-page')).toHaveAttribute('data-status', 'ready');
    await expect(page.getByTestId('ride-list').locator('tbody tr')).toHaveCount(rides.length);
    await page.goto(`${prefix}/ride?id=${android.ride_id}`);
    await expect(page.getByTestId('ride-page')).toHaveAttribute('data-ride', 'ready');
    await expect(page.getByTestId('ride-chart')).toHaveCount(3);
    await page.goto(`${prefix}/ride?id=${ios.ride_id}`);
    await expect(page.getByTestId('ride-page')).toHaveAttribute('data-ride', 'ready');
    await expect(page.getByTestId('ride-chart')).toHaveCount(2);
    expect(errors).toEqual([]);
  });
}

test('ride page states: invalid, deleted, not found, lookup form', async ({ page }) => {
  const errors = collectErrors(page);
  await isolate(page);
  await page.goto('/en/ride?id=../index');
  await expect(page.getByTestId('ride-page')).toHaveAttribute('data-ride', 'invalid');
  await page.goto(`/en/ride?id=${tomb[0]}`);
  await expect(page.getByTestId('ride-page')).toHaveAttribute('data-ride', 'deleted');
  // A missing ride answers 404 from the server; that request error is expected here.
  await page.goto('/en/ride?id=00000000-0000-4000-8000-000000000000');
  await expect(page.getByTestId('ride-page')).toHaveAttribute('data-ride', 'not_found');
  await page.locator('#ride-id').fill(android.ride_id);
  await page.getByRole('button', { name: 'Show ride' }).click();
  await expect(page.getByTestId('ride-details')).toBeVisible();
  expect(page.url()).toContain(android.ride_id);
  expect(errors.filter((e) => !e.includes('404'))).toEqual([]);
});

test('ride page of a ride whose radio was never read: a sentence instead of the radio bar', async ({ page }) => {
  const errors = collectErrors(page);
  await isolate(page);
  const ride = JSON.parse(readFileSync(`public/data/v1/rides/${ios.ride_id}.json`, 'utf8'));
  const radio = ['rat', 'display_override', 'in_service', 'data_state'].map((c) => ride.samples.columns.indexOf(c));
  for (const row of ride.samples.rows) for (const c of radio) row[c] = null;
  ride.events = [];
  await page.route(`**/rides/${ios.ride_id}.json`, (r) => r.fulfill({ json: ride }));
  for (const [prefix, text] of [['', 'הטלפון לא קרא את סוג הרשת בנסיעה הזו.'], ['/en', 'The phone did not read the radio type on this ride.']]) {
    await page.goto(`${prefix}/ride?id=${ios.ride_id}`);
    await expect(page.getByTestId('ride-details')).toContainText(text);
    await expect(page.getByTestId('radio-mix')).toHaveCount(0);
    // The tests ran, so their charts stay.
    await expect(page.getByTestId('ride-chart').first()).toBeVisible();
  }
  expect(errors).toEqual([]);
});
