// Accessibility pass: axe on every page type in both languages, WCAG 2.1 A and AA rules.
import { readFileSync } from 'node:fs';
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { isolate } from './helpers.ts';

const rides = JSON.parse(readFileSync('public/data/v1/rides/index.json', 'utf8')).rides;
const PAGES: { path: string; ready?: string; attr?: string }[] = [
  { path: '/', ready: 'map-page' },
  { path: '/line/' },
  { path: '/line/haifa-jerusalem' },
  { path: '/operators', ready: 'operators-page' },
  { path: '/ride', ready: 'ride-page' },
  { path: `/ride?id=${rides[0].ride_id}`, ready: 'ride-page', attr: 'data-ride' },
  { path: '/method' }, { path: '/data' }, { path: '/privacy' }, { path: '/about' }, { path: '/klita' }, { path: '/app' },
  { path: '/no-such-page' },
];

for (const lang of ['he', 'en'] as const) {
  for (const p of PAGES) {
    const url = lang === 'he' ? p.path : `/en${p.path === '/' ? '/' : p.path}`;
    test(`axe ${lang} ${p.path}`, async ({ page }) => {
      await isolate(page);
      await page.goto(url);
      if (p.ready) await expect(page.getByTestId(p.ready)).toHaveAttribute(p.attr ?? 'data-status', 'ready');
      // Let the reveal motion finish, so axe measures final colours.
      await page.evaluate(() => document.querySelectorAll('[data-reveal]').forEach((e) => e.classList.add('is-visible')));
      await page.waitForTimeout(500);
      const result = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        // MapLibre's canvas and controls are third-party; the list picker is the accessible path.
        .exclude('.maplibregl-canvas-container')
        .analyze();
      const summary = result.violations.map((v) => `${v.id}: ${v.nodes.length} (${v.nodes.slice(0, 3).map((n) => n.target.join(' ')).join(' | ')})`);
      expect(summary).toEqual([]);
    });
  }
}
