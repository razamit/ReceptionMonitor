// S1: every valid fixture passes its schema, every invalid one fails for the
// reason named in _expect.json, and the files on disk match the generator.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { FIXTURE_DIR, SENT_SCHEMAS, makeAjv, readJson, validator } from '../scripts/lib.mjs';
import { fixtureFiles, serialize } from '../scripts/make-fixtures.mjs';

const ajv = makeAjv();
const kinds = [...SENT_SCHEMAS, 'response'];
const list = (dir) => (existsSync(dir) ? readdirSync(dir).filter((f) => f.endsWith('.json') && !f.startsWith('_')) : []);

for (const kind of kinds) {
  const validate = validator(ajv, kind);
  const validDir = join(FIXTURE_DIR, kind, 'valid');
  const invalidDir = join(FIXTURE_DIR, kind, 'invalid');

  test(`${kind}: has valid and invalid fixtures`, () => {
    assert.ok(list(validDir).length >= 1, 'no valid fixtures');
    assert.ok(list(invalidDir).length >= 2, 'too few invalid fixtures');
  });

  for (const file of list(validDir)) {
    test(`${kind} valid ${file}`, () => {
      const ok = validate(readJson(join(validDir, file)));
      assert.ok(ok, JSON.stringify(validate.errors, null, 1));
    });
  }

  const expect = existsSync(join(invalidDir, '_expect.json')) ? readJson(join(invalidDir, '_expect.json')) : {};
  for (const file of list(invalidDir)) {
    test(`${kind} invalid ${file}`, () => {
      assert.ok(expect[file], `no _expect entry for ${file}`);
      const ok = validate(readJson(join(invalidDir, file)));
      assert.equal(ok, false, 'fixture was accepted');
      const { keyword, instancePath } = expect[file];
      const hit = validate.errors.some((e) => e.keyword === keyword && e.instancePath === instancePath);
      assert.ok(hit, `expected ${keyword} at "${instancePath}", got ${JSON.stringify(validate.errors.map((e) => [e.keyword, e.instancePath]))}`);
    });
  }
}

test('fixtures on disk match the generator', () => {
  const files = fixtureFiles();
  for (const [rel, obj] of Object.entries(files)) {
    const path = join(FIXTURE_DIR, rel);
    assert.ok(existsSync(path), `missing ${rel}; run npm run fixtures`);
    assert.equal(readFileSync(path, 'utf8'), serialize(obj), `${rel} differs; run npm run fixtures`);
  }
  for (const kind of kinds) {
    for (const sub of ['valid', 'invalid']) {
      for (const f of readdirSync(join(FIXTURE_DIR, kind, sub))) {
        assert.ok(files[join(kind, sub, f)], `stray fixture ${kind}/${sub}/${f}`);
      }
    }
  }
});

test('the plan section 2 chunk example validates', () => {
  const plan = {
    ride_id: '6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f10', ride_secret: 'AQIDBAUGBwgJCgsMDQ4PEBESExQVFhcYGRobHB0eHyA', seq: 0,
    ride: { schema_version: 1, platform: 'android', app_version: '1.0.0', os_version: '16', device_maker: 'samsung', device_model: 'SM-S921B', operator_mccmnc: '42502', operator_source: 'api', started_hour: '2027-01-05T07:00:00+02:00', duration_s: 6120, geom_version: '2026-12-28.1', filter_version: 1, budget_profile: 'light', consent_version: 1, sample_count: 1210, roaming: false, multi_sim: false, test_bytes_down: 0, test_bytes_up: 0 },
    samples: [{ t_offset_s: 0, lat: 32.79412, lon: 35.00231, loc_source: 'gps', accuracy_m: 12, speed_mps: 21.4, rat: 'LTE', in_service: true, data_state: 'connected', transport: 'cellular', rsrp: -104, rsrq: -13, sinr: 4, pci: 211, band: 3, cell_info_age_ms: 900, latency_ms: 84, probe_ok: true, conn_reused: true, colo: 'TLV' }],
  };
  const validate = validator(ajv, 'chunk');
  assert.ok(validate(plan), JSON.stringify(validate.errors));
});
