// params.json and operators.json agree with the schemas and with each other.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { join } from 'node:path';
import { SCHEMA_DIR, loadSchemas, readJson } from '../scripts/lib.mjs';

const params = readJson(join(SCHEMA_DIR, 'params.json'));
const ops = readJson(join(SCHEMA_DIR, 'operators.json'));
const s = loadSchemas();

test('params: filter values are numbers or booleans, and f6_same_place pairs of station IDs', () => {
  const { f6_same_place: pairs, ...filter } = params.filter;
  for (const [k, v] of Object.entries(filter)) {
    assert.ok(typeof v === 'number' || typeof v === 'boolean', k);
  }
  assert.ok(Array.isArray(pairs));
  for (const pair of pairs) {
    assert.equal(pair.length, 2);
    for (const id of pair) assert.match(id, /^[a-z0-9-]+$/);
    assert.notEqual(pair[0], pair[1]);
  }
});

test('params: upload limits match the schemas', () => {
  const u = params.upload;
  assert.equal(u.max_samples_per_chunk, s.chunk.properties.samples.maxItems);
  assert.equal(u.max_chunks, s.chunk.properties.seq.maximum + 1);
  assert.equal(u.max_chunks, s.finish.properties.chunk_count.maximum);
  assert.equal(u.max_samples_per_ride, s.ride.properties.sample_count.maximum);
  assert.equal(u.max_samples_per_ride, s.finish.properties.sample_count.maximum);
  assert.equal(params.recording.max_recording_s, s.ride.properties.duration_s.maximum);
  assert.equal(params.filter.f1_max_accuracy_m, s.sample.properties.accuracy_m.maximum);
  assert.equal(params.filter.filter_version, 1);
});

test('params: budget profiles match the ride schema enum', () => {
  const profiles = Object.keys(params.budgets).filter((k) => typeof params.budgets[k] === 'object');
  assert.deepEqual(profiles.sort(), [...s.ride.properties.budget_profile.enum].sort());
});

test('operators: every PLMN is MCC 425, unique, with a known group and a source', () => {
  const seen = new Set();
  const groupPattern = new RegExp(s.common.$defs.network_group.pattern);
  for (const g of Object.keys(ops.network_groups)) assert.match(g, groupPattern);
  for (const p of ops.plmns) {
    assert.match(p.mccmnc, /^425[0-9]{2}$/);
    assert.ok(!seen.has(p.mccmnc), `duplicate ${p.mccmnc}`);
    seen.add(p.mccmnc);
    assert.ok(ops.network_groups[p.network_group], `${p.mccmnc} group ${p.network_group}`);
    assert.match(p.source, /^https:\/\//);
    assert.equal(typeof p.verified, 'boolean');
  }
  for (const [k, g] of Object.entries(ops.network_groups)) {
    if (k !== 'other') assert.match(g.source, /^https:\/\//);
  }
});

test('operators: every picker brand maps to a listed PLMN', () => {
  const codes = new Set(ops.plmns.map((p) => p.mccmnc));
  for (const b of ops.picker_brands) assert.ok(codes.has(b.mccmnc), b.brand);
});

test('operators: the plan names Palestinian operators as their own groups', () => {
  assert.equal(ops.plmns.find((p) => p.mccmnc === '42505').network_group, 'jawwal');
  assert.equal(ops.plmns.find((p) => p.mccmnc === '42506').network_group, 'ooredoo_ps');
});

test('operators: the asn_group enum equals the network groups in operators.json', () => {
  assert.deepEqual([...s.common.$defs.network_group.enum].sort(), Object.keys(ops.network_groups).sort());
  assert.equal(s.sample.properties.asn_group.$ref, 'urn:receptionmonitor:v1:common#/$defs/network_group');
});

test('chunk: the iOS ban list equals the Android-only sample fields in disclosure.json', () => {
  const disclosure = readJson(join(SCHEMA_DIR, 'disclosure.json'));
  const androidOnly = disclosure.fields
    .filter((f) => f.schemas.includes('sample') && f.platforms.length === 1 && f.platforms[0] === 'android')
    .map((f) => f.field);
  const rule = s.chunk.allOf.find((r) => r.if?.properties?.ride);
  const banned = rule.then.properties.samples.items.not.anyOf.map((a) => a.required[0]);
  assert.deepEqual(banned.sort(), androidOnly.sort());
});
