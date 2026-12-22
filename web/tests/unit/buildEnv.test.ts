import { describe, expect, it } from 'vitest';
import { spawnSync } from 'node:child_process';
import { FIXTURE_BASE, LOCAL_INGEST_BASE, SiteEnvError, resolveSiteEnv } from '../../src/lib/site/buildEnv.mjs';
import { cspDirectives } from '../../src/lib/site/csp.mjs';
import { WEB } from './helpers.ts';

const REAL = { PUBLIC_DATA_BASE: 'https://data.example.org/v1/', PUBLIC_INGEST_BASE: 'https://api.example.org/functions/v1' };

describe('build environment', () => {
  it('fails without an explicit data source: fake data is never a fallback', () => {
    expect(() => resolveSiteEnv({})).toThrow(SiteEnvError);
    expect(() => resolveSiteEnv({ CONTEXT: 'production' })).toThrow(/PUBLIC_DATA_BASE/);
    expect(() => resolveSiteEnv({ PUBLIC_FAKE_DATA: '' })).toThrow(SiteEnvError);
  });

  it('accepts only PUBLIC_FAKE_DATA=1 as the opt-in', () => {
    expect(() => resolveSiteEnv({ PUBLIC_FAKE_DATA: 'true' })).toThrow(/must be 1/);
    expect(() => resolveSiteEnv({ PUBLIC_FAKE_DATA: '0' })).toThrow(/must be 1/);
    expect(resolveSiteEnv({ PUBLIC_FAKE_DATA: '1' })).toEqual({ fake: true, dataBase: FIXTURE_BASE, ingestBase: LOCAL_INGEST_BASE });
  });

  it('refuses fake data in production and next to a real data base', () => {
    expect(() => resolveSiteEnv({ PUBLIC_FAKE_DATA: '1', CONTEXT: 'production' })).toThrow(/production/);
    expect(() => resolveSiteEnv({ PUBLIC_FAKE_DATA: '1', ...REAL })).toThrow(/not both/);
  });

  it('needs the ingest base for real data, so the deletion form never posts to localhost', () => {
    expect(() => resolveSiteEnv({ PUBLIC_DATA_BASE: REAL.PUBLIC_DATA_BASE })).toThrow(/PUBLIC_INGEST_BASE/);
    expect(() => resolveSiteEnv({ PUBLIC_DATA_BASE: REAL.PUBLIC_DATA_BASE, CONTEXT: 'production' })).toThrow(/PUBLIC_INGEST_BASE/);
    const r = resolveSiteEnv({ ...REAL, CONTEXT: 'production' });
    expect(r).toEqual({ fake: false, dataBase: REAL.PUBLIC_DATA_BASE, ingestBase: REAL.PUBLIC_INGEST_BASE });
    expect(cspDirectives({ ...REAL, CONTEXT: 'production' }).join(';')).not.toContain('127.0.0.1');
  });

  it('wants https in production', () => {
    expect(() => resolveSiteEnv({ ...REAL, PUBLIC_INGEST_BASE: 'http://127.0.0.1:54321/functions/v1', CONTEXT: 'production' })).toThrow(/https/);
    expect(() => resolveSiteEnv({ ...REAL, PUBLIC_DATA_BASE: '/data/v1/', CONTEXT: 'production' })).toThrow(/https/);
    // A local build against a local stack may use http.
    expect(resolveSiteEnv({ PUBLIC_DATA_BASE: 'http://127.0.0.1:9000/v1/', PUBLIC_INGEST_BASE: LOCAL_INGEST_BASE }).fake).toBe(false);
  });
});

// The real entry points: loading the Astro config and the fixture step must stop the build.
function run(args: string[], extra: Record<string, string>) {
  const env: Record<string, string> = {};
  for (const [k, v] of Object.entries(process.env)) if (v !== undefined && !k.startsWith('PUBLIC_') && k !== 'CONTEXT') env[k] = v;
  return spawnSync(process.execPath, args, { cwd: WEB, env: { ...env, ...extra }, encoding: 'utf8', timeout: 60_000 });
}

describe('build entry points', () => {
  it('astro.config.mjs throws in a production build without the data variables', () => {
    const r = run(['-e', "import('./astro.config.mjs').then(() => process.exit(0), (e) => { console.error(e.message); process.exit(3); })"], { CONTEXT: 'production' });
    expect(r.status).toBe(3);
    expect(r.stderr).toContain('PUBLIC_DATA_BASE');
  });

  it('astro.config.mjs throws on the fake flag in production', () => {
    const r = run(['-e', "import('./astro.config.mjs').then(() => process.exit(0), (e) => { console.error(e.message); process.exit(3); })"], { CONTEXT: 'production', PUBLIC_FAKE_DATA: '1' });
    expect(r.status).toBe(3);
    expect(r.stderr).toContain('production');
  });

  it('astro.config.mjs loads with real https bases in production', () => {
    const r = run(['-e', "import('./astro.config.mjs').then(() => process.exit(0), (e) => { console.error(e.message); process.exit(3); })"], { CONTEXT: 'production', ...REAL });
    expect(r.stderr).toBe('');
    expect(r.status).toBe(0);
  });

  it('the fixture step (prebuild) exits non-zero without the fake flag or a data base', () => {
    const r = run(['--import', 'tsx', 'scripts/make-fixtures.mjs'], {});
    expect(r.status).toBe(1);
    expect(r.stderr).toContain('PUBLIC_DATA_BASE');
  });
});
