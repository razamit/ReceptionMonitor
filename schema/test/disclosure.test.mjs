// S2: the disclosure check passes on the real files and fails on each kind of gap.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, writeFileSync, cpSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { SCHEMA_DIR, V1_DIR, loadSchemas, readJson } from '../scripts/lib.mjs';
import { checkDisclosure, closedObjectProblems, schemaFields } from '../scripts/check-disclosure.mjs';

const schemas = () => structuredClone(loadSchemas());
const disclosure = () => readJson(join(SCHEMA_DIR, 'disclosure.json'));
const shape = readJson(join(SCHEMA_DIR, 'disclosure.schema.json'));

test('real schemas and disclosure.json have no gaps', () => {
  assert.deepEqual(checkDisclosure(schemas(), disclosure(), shape), []);
});

test('field walk finds nested, conditional and container fields', () => {
  const s = schemas();
  const ride = schemaFields(s, 'ride');
  assert.ok(ride.has('attestation.kind') && ride.has('attestation.token') && ride.has('lateral_p90_m'));
  const chunk = schemaFields(s, 'chunk');
  assert.deepEqual([...chunk].sort(), ['ride', 'ride_id', 'ride_secret', 'samples', 'seq']);
  assert.ok(schemaFields(s, 'sample').has('cell_id'));
});

test('a new schema field without a mapping fails', () => {
  const s = schemas();
  s.sample.properties.wifi_ssid = { type: 'string' };
  const problems = checkDisclosure(s, disclosure(), shape);
  assert.deepEqual(problems, ['sample.wifi_ssid: field has no entry in disclosure.json']);
});

test('a field added only inside a conditional branch fails too', () => {
  const s = schemas();
  s.ride.allOf[0].then.properties.carrier_name = { type: 'string' };
  assert.ok(checkDisclosure(s, disclosure(), shape).includes('ride.carrier_name: field has no entry in disclosure.json'));
});

test('a nested field without a mapping fails', () => {
  const s = schemas();
  s.ride.properties.attestation.properties.nonce = { type: 'string' };
  assert.ok(checkDisclosure(s, disclosure(), shape).includes('ride.attestation.nonce: field has no entry in disclosure.json'));
});

test('an entry for a field no schema has fails', () => {
  const d = disclosure();
  d.fields.push({ ...d.fields[0], field: 'imei', schemas: ['sample'] });
  assert.ok(checkDisclosure(schemas(), d, shape).includes('sample.imei: disclosure entry names no schema field'));
});

test('an unknown consent line, a double mapping and a bad store type fail', () => {
  const d = disclosure();
  d.fields[0].consent_line = 'tick.nothing';
  assert.ok(checkDisclosure(schemas(), d, shape).some((p) => p.includes('tick.nothing is not defined')));
  const d2 = disclosure();
  d2.fields.push(d2.fields[3]);
  assert.ok(checkDisclosure(schemas(), d2, shape).some((p) => p.includes('mapped twice')));
  const d3 = disclosure();
  d3.fields[0].play_data_type = 'Personal info: Name';
  assert.ok(checkDisclosure(schemas(), d3, shape).some((p) => p.startsWith('disclosure.json')));
});

test('a store type of none needs a reason', () => {
  const d = disclosure();
  const entry = d.fields.find((e) => e.none_reason);
  delete entry.none_reason;
  assert.ok(checkDisclosure(schemas(), d, shape).some((p) => p.includes('none_reason')));
});

test('the CLI exits 1 on an unmapped field and 0 on the real files', () => {
  const dir = mkdtempSync(join(tmpdir(), 'rm-disclosure-'));
  try {
    cpSync(V1_DIR, dir, { recursive: true });
    const sample = readJson(join(dir, 'sample.schema.json'));
    sample.properties.wifi_ssid = { type: 'string' };
    writeFileSync(join(dir, 'sample.schema.json'), JSON.stringify(sample));
    const script = join(SCHEMA_DIR, 'scripts', 'check-disclosure.mjs');
    const bad = spawnSync(process.execPath, [script, dir], { encoding: 'utf8' });
    assert.equal(bad.status, 1);
    assert.match(bad.stderr, /sample\.wifi_ssid/);
    const good = spawnSync(process.execPath, [script], { encoding: 'utf8' });
    assert.equal(good.status, 0, good.stderr);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('every sent schema is closed', () => {
  const s = schemas();
  for (const name of ['ride', 'sample', 'chunk', 'finish', 'delete']) assert.deepEqual(closedObjectProblems(s, name), [], name);
});

test('removing additionalProperties: false from a sent object fails', () => {
  const s = schemas();
  delete s.sample.additionalProperties;
  assert.ok(checkDisclosure(s, disclosure(), shape).some((p) => p.includes('sample/: object schema without additionalProperties: false')));
  const s2 = schemas();
  delete s2.ride.properties.attestation.additionalProperties;
  assert.ok(checkDisclosure(s2, disclosure(), shape).some((p) => p.includes('ride/attestation: object schema without')));
  const s3 = schemas();
  s3.finish.additionalProperties = { type: 'string' };
  assert.ok(checkDisclosure(s3, disclosure(), shape).some((p) => p.includes('additionalProperties must be false')));
});

test('keywords that admit unlisted fields fail', () => {
  for (const [kw, value] of [
    ['patternProperties', { '^x_': { type: 'string' } }],
    ['dependentSchemas', { rat: { properties: { extra: { type: 'string' } } } }],
    ['unevaluatedProperties', true],
  ]) {
    const s = schemas();
    s.sample.allOf.push({ [kw]: value });
    assert.ok(checkDisclosure(s, disclosure(), shape).some((p) => p.includes(`${kw} is not allowed`)), kw);
  }
});

test('a field named only inside an if does not count as a field', () => {
  const s = schemas();
  assert.ok(!schemaFields(s, 'chunk').has('ride.platform'));
});

test('a never-published destination with public yes fails', () => {
  const d = disclosure();
  d.fields.find((e) => e.field === 'ride_id').destination = 'server';
  assert.ok(checkDisclosure(schemas(), d, shape).includes('ride_id: destination server is never published, but public is yes'));
});
