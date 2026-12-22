import { describe, expect, it, vi } from 'vitest';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { cspDirectives, DEFAULT_BASEMAP, DEFAULT_INGEST_BASE, originOf } from '../../src/lib/site/csp.mjs';
import { stripMarkdownComments } from '../../src/lib/site/stripComments.mjs';
import { DEFAULT_BASEMAP as STYLE_DEFAULT } from '../../src/lib/map/style.ts';
import { ingestBase } from '../../src/lib/delete/DeleteRideManager.ts';
import { lineOptions, segmentOptions } from '../../src/lib/map/picker.ts';
import { headersFor, loadNetlify, redirectFor } from '../../scripts/netlifyRules.mjs';
import { loadGeometry, WEB } from './helpers.ts';

const SLUGS = ['method', 'data', 'about', 'klita', 'app'];
const CONTENT = join(WEB, 'src', 'content', 'pages');
const POLICY = join(WEB, '..', 'docs', 'store', 'privacy');
const TRACKERS = /google-analytics|googletagmanager|doubleclick|facebook|hotjar|segment\.io|plausible|clarity\.ms|sentry/i;

describe('content security policy', () => {
  it('lists exactly the configured remote origins', () => {
    const d = cspDirectives({
      PUBLIC_DATA_BASE: 'https://data.example.org/v1/',
      PUBLIC_INGEST_BASE: 'https://api.example.org/functions/v1',
      PUBLIC_BASEMAP_STYLE: 'https://tiles.example.net/styles/x',
    });
    const connect = d.find((x) => x.startsWith('connect-src'))!;
    expect(connect.split(' ').sort()).toEqual(['connect-src', "'self'", 'https://api.example.org', 'https://data.example.org', 'https://tiles.example.net'].sort());
    expect(d.join(';')).not.toContain('127.0.0.1');
    expect(d).toContain("default-src 'self'");
    expect(d).toContain("object-src 'none'");
  });

  it('a PUBLIC_FAKE_DATA=1 build uses the bundled fixtures, the local stack and OpenFreeMap', () => {
    const connect = cspDirectives({ PUBLIC_FAKE_DATA: '1' }).find((x) => x.startsWith('connect-src'))!;
    expect(connect).toContain(originOf(DEFAULT_INGEST_BASE));
    expect(connect).toContain('https://tiles.openfreemap.org');
    expect(DEFAULT_BASEMAP).toBe(STYLE_DEFAULT);
    vi.stubEnv('PUBLIC_FAKE_DATA', '1');
    try {
      expect(ingestBase()).toBe(DEFAULT_INGEST_BASE);
    } finally {
      vi.unstubAllEnvs();
    }
  });

  it('ignores relative and malformed URLs', () => {
    expect(originOf('/data/v1/')).toBeNull();
    expect(originOf('https://')).toBeNull();
    expect(originOf('javascript:alert(1)')).toBeNull();
  });
});

describe('netlify.toml', () => {
  const cfg = loadNetlify(join(WEB, 'netlify.toml'));

  it('builds the static site into dist', () => {
    expect(cfg.build.publish).toBe('dist');
    expect(cfg.build.command).toBe('npm run build');
  });

  it('sends the security headers on every page and no third-party host', () => {
    const h = headersFor(cfg, '/en/privacy');
    expect(h['Content-Security-Policy']).toContain("frame-ancestors 'none'");
    expect(h['X-Frame-Options']).toBe('DENY');
    expect(h['X-Content-Type-Options']).toBe('nosniff');
    expect(h['Permissions-Policy']).toContain('geolocation=()');
    expect(h['Strict-Transport-Security']).toMatch(/max-age=\d+/);
    expect(readFileSync(join(WEB, 'netlify.toml'), 'utf8')).not.toMatch(TRACKERS);
  });

  it('caches hashed assets for a year and nothing else', () => {
    expect(headersFor(cfg, '/_astro/x.js')['Cache-Control']).toContain('immutable');
    expect(headersFor(cfg, '/privacy')['Cache-Control']).toBeUndefined();
  });

  it('redirects the Hebrew prefix and short names, and leaves existing pages alone', () => {
    expect(redirectFor(cfg, '/he/method', false)).toEqual({ to: '/method', status: 301 });
    expect(redirectFor(cfg, '/delete', false)).toEqual({ to: '/privacy#delete', status: 301 });
    expect(redirectFor(cfg, '/en/delete', false)).toEqual({ to: '/en/privacy#delete', status: 301 });
    expect(redirectFor(cfg, '/en/nothing', false)).toEqual({ to: '/en/404', status: 404 });
    expect(redirectFor(cfg, '/en/method', true)).toBeNull();
  });

  it('uses no Netlify Forms or plugins', () => {
    expect(cfg.plugins).toBeUndefined();
    expect(Object.keys(cfg).sort()).toEqual(['build', 'headers', 'redirects']);
  });
});

describe('text pages', () => {
  it('exist in both languages with a title, and contain no em dash', () => {
    for (const lang of ['he', 'en']) {
      for (const slug of SLUGS) {
        const p = join(CONTENT, lang, `${slug}.md`);
        expect(existsSync(p), p).toBe(true);
        const md = readFileSync(p, 'utf8');
        expect(md, p).toMatch(/^---\ntitle: .+\ndescription: .+\n---/);
        expect(md, p).not.toContain('\u2014');
      }
      expect(existsSync(join(POLICY, `${lang}.md`))).toBe(true);
    }
    expect(readdirSync(join(CONTENT, 'he')).sort()).toEqual(readdirSync(join(CONTENT, 'en')).sort());
  });

  it('link Hebrew pages to Hebrew paths and English pages to English paths', () => {
    for (const slug of SLUGS) {
      const he = readFileSync(join(CONTENT, 'he', `${slug}.md`), 'utf8');
      const en = readFileSync(join(CONTENT, 'en', `${slug}.md`), 'utf8');
      expect(he).not.toMatch(/\]\(\/en\//);
      for (const m of en.matchAll(/\]\((\/[^)]*)\)/g)) expect(m[1]).toMatch(/^\/en\//);
    }
  });

  it('strip review comments from the policy drafts', () => {
    expect(stripMarkdownComments('a\n<!-- REVIEW: x -->\nb <!-- TO CONFIRM --> c\n')).toBe('a\nb c\n');
    for (const lang of ['he', 'en']) {
      const out = stripMarkdownComments(readFileSync(join(POLICY, `${lang}.md`), 'utf8'));
      expect(out).not.toMatch(/REVIEW|TO CONFIRM|<!--/);
    }
  });
});

describe('segment picker', () => {
  const g = loadGeometry();

  it('lists every line that has segments, and each line segment once in km order', () => {
    const lines = lineOptions(g.lines, g.segments, 'en');
    const withSegments = new Set(g.segments.features.map((f) => f.properties.line_id));
    expect(lines.map((l) => l.value).sort()).toEqual([...withSegments].sort());
    let total = 0;
    for (const l of lines) {
      const opts = segmentOptions(g.segments, l.value, (a, b) => `${a}-${b}`);
      total += opts.length;
      const kms = opts.map((o) => Number(o.label.split('-')[0]));
      expect(kms).toEqual([...kms].sort((a, b) => a - b));
    }
    expect(total).toBe(g.segments.features.length);
    expect(lineOptions(g.lines, g.segments, 'he').every((l) => /[\u0590-\u05FF]/.test(l.label))).toBe(true);
  });
});
