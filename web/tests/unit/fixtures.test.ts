// The fake fixtures match the public file format and keep its privacy rules.
import { describe, expect, it } from 'vitest';
import { join } from 'node:path';
import Ajv2020 from 'ajv/dist/2020.js';
import addFormats from 'ajv-formats';
import { DATA, PUBLIC_SCHEMAS, listJson, readJson } from './helpers.ts';

const ajv = new Ajv2020({ allErrors: true, strict: true, strictTypes: false, strictTuples: false });
addFormats(ajv, ['date']);
for (const f of listJson(PUBLIC_SCHEMAS)) ajv.addSchema(readJson(join(PUBLIC_SCHEMAS, f)));
const check = (name: string, data: unknown) => {
  const v = ajv.getSchema(`urn:receptionmonitor:public:v1:${name}`)!;
  const ok = v(data);
  return ok ? '' : ajv.errorsText(v.errors);
};

const index = readJson(join(DATA, 'index.json'));

describe('fixture files', () => {
  it('index.json is valid and marked fake', () => {
    expect(check('index', index)).toBe('');
    expect(index.fake).toBe(true);
    expect(index.notice).toMatch(/FAKE/);
  });

  it('every segment_stats file is valid', () => {
    let n = 0;
    for (const p of index.periods) {
      for (const t of index.trust_levels) {
        const f = readJson(join(DATA, index.files.segment_stats.replace('{period}', p.id).replace('{trust}', t)));
        expect(check('segment_stats', f)).toBe('');
        expect(f.fake).toBe(true);
        n++;
      }
    }
    expect(n).toBe(index.periods.length * index.trust_levels.length);
  });

  it('route_stats, rides index and tombstones are valid', () => {
    expect(check('route_stats', readJson(join(DATA, index.files.route_stats)))).toBe('');
    expect(check('rides_index', readJson(join(DATA, index.files.rides_index)))).toBe('');
    expect(check('tombstones', readJson(join(DATA, index.files.tombstones)))).toBe('');
  });

  it('every ride file is valid, listed, and carries no coordinates or cell ID', () => {
    const rides = readJson(join(DATA, index.files.rides_index)).rides;
    expect(rides.length).toBeGreaterThan(10);
    for (const r of rides) {
      const f = readJson(join(DATA, index.files.ride.replace('{ride_id}', r.ride_id)));
      expect(check('ride', f)).toBe('');
      expect(f.ride).toEqual(r);
      for (const c of ['lat', 'lon', 'cell_id']) expect(f.samples.columns).not.toContain(c);
      expect(f.samples.rows.length).toBe(f.ride.sample_count);
    }
  });

  it('the schema refuses a ride file with a lat column', () => {
    const rides = readJson(join(DATA, index.files.rides_index)).rides;
    const f = readJson(join(DATA, index.files.ride.replace('{ride_id}', rides[0].ride_id)));
    f.samples.columns = [...f.samples.columns, 'lat'];
    expect(check('ride', f)).not.toBe('');
  });

  it('the schema refuses a device field beside a ride', () => {
    const rides = readJson(join(DATA, index.files.rides_index)).rides;
    const bad = { ...readJson(join(DATA, index.files.rides_index)), rides: [{ ...rides[0], device_model: 'X' }] };
    expect(check('rides_index', bad)).not.toBe('');
  });
});
