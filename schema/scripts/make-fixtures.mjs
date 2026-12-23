// Builds the v1 fixtures from the bases and writes them to fixtures/v1/.
// Every invalid fixture changes one thing in a valid base; _expect.json names
// the keyword and path that must appear in the errors, so a fixture cannot
// pass the test by failing for another reason.
// Usage: node scripts/make-fixtures.mjs        (writes files)
import { mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { FIXTURE_DIR } from './lib.mjs';
import * as B from './fixture-bases.mjs';

const omit = (obj, ...keys) => {
  const copy = { ...obj };
  for (const k of keys) delete copy[k];
  return copy;
};
// Ticket 0027: every partial radio group, named by the fields it still has.
const partialRadioGroups = () => {
  const out = [];
  for (let mask = 1; mask < 2 ** B.RADIO_GROUP.length - 1; mask++) {
    const kept = B.RADIO_GROUP.filter((_, i) => mask & (1 << i));
    const missing = B.RADIO_GROUP.filter((k) => !kept.includes(k));
    out.push([`radio-only-${kept.join('-').replaceAll('_', '-')}`, omit(B.sampleIos(), ...missing), 'dependentRequired', '']);
  }
  return out;
};
// Every other radio field comes from the same reading, so it needs the group too.
const RADIO_DETAILS = {
  display_override: 'NONE', rsrp: -104, rsrq: -13, rssi: -75, sinr: 4, cqi: 9, timing_advance: 12,
  nr_ss_rsrp: -98, nr_ss_rsrq: -11, nr_ss_sinr: 7, pci: 211, tac: 31042, arfcn: 1850, band: 3,
  bandwidth_khz: 20000, neighbour_count: 0, cell_info_age_ms: 900, cell_id: 123456789,
};
const detailsWithoutGroup = () => Object.entries(RADIO_DETAILS).map(([k, v]) => [
  `no-radio-with-${k.replaceAll('_', '-')}`, { ...B.sampleNoRadio(), [k]: v }, 'dependentRequired', '']);
const chunk0 = (ride = B.rideAndroid(), samples = [B.sampleAndroidFull()]) => ({
  ride_id: B.RIDE_ID, ride_secret: B.SECRET, seq: 0, ride, samples,
});
const chunk1 = () => ({
  ride_id: B.RIDE_ID, ride_secret: B.SECRET, seq: 1, samples: B.samplesSeries(3, 500),
});
const finish = () => ({ ride_id: B.RIDE_ID, ride_secret: B.SECRET, chunk_count: 3, sample_count: 1210 });
const del = () => ({ ride_id: B.RIDE_ID, ride_secret: B.SECRET });

export function buildFixtures() {
  const valid = {
    ride: {
      'android-full': B.rideAndroid(),
      'android-minimal': omit(B.rideAndroid(), 'operator_name', 'sim_mccmnc'),
      'android-attested-track-fit': { ...B.rideAndroid(), lateral_p50_m: 3.2, lateral_p90_m: 9.75, attestation: { kind: 'play_integrity', token: 'eyJhbGciOiJBMjU2S1ciLCJlbmMiOiJBMjU2R0NNIn0.sample-token' } },
      'android-model-names': { ...B.rideAndroid(), device_maker: 'Xiaomi', device_model: 'Redmi Note 12 Pro+ (22101316G)', operator_name: 'סלקום' },
      'android-roaming-dual-sim': { ...B.rideAndroid(), operator_mccmnc: '42501', sim_mccmnc: '42519', roaming: true, multi_sim: true, budget_profile: 'detailed' },
      'ios-minimal': B.rideIos(),
      'ios-attested': { ...B.rideIos(), attestation: { kind: 'app_attest', token: 'o2NmbXRvYXBwbGUtYXBwYXR0ZXN0Z2F0dFN0bXSi' } },
      'limits-max': { ...B.rideAndroid(), duration_s: 18000, sample_count: 3600, started_hour: '2027-03-27T02:00:00+03:00' },
    },
    sample: {
      'android-full': B.sampleAndroidFull(),
      'ios-wifi-default': B.sampleIos(),
      'tunnel-no-service': B.sampleTunnel(),
      'extrapolated-endpoint-error': B.sampleExtrapolated(),
      'minimal': { t_offset_s: 10, lat: 32.0, lon: 34.8, loc_source: 'interpolated', rat: 'LTE', in_service: true, data_state: 'unknown', transport: 'other' },
      // The radio was read, the data state was not: service, and no missing data.
      'data-state-unread': { ...B.sampleIos(), data_state: 'unknown' },
      'no-radio': B.sampleNoRadio(),
      'no-radio-with-tests': B.sampleNoRadioTests(),
      'no-radio-probe-failed': { ...B.sampleNoRadio(), probe_ok: false, probe_err: 'timeout', down_bytes: 0, down_ms: 5000, test_err: 'timeout' },
      'no-radio-minimal': { t_offset_s: 0, lat: 32.0, lon: 34.8, loc_source: 'interpolated' },
      'edge-values': { ...B.sampleAndroidFull(), t_offset_s: 18000, lat: 29.4, lon: 35.95, accuracy_m: 50, rsrp: -156, rsrq: 20, sinr: -23, pci: 1007, cell_id: 68719476735, battery_pct: 0 },
    },
    chunk: {
      'seq0-android': chunk0(),
      'seq0-ios': chunk0(B.rideIos(), [B.sampleIos()]),
      // A dropout with one tick of no reading inside it, then service again.
      'seq0-android-radio-gap': chunk0(B.rideAndroid(), [
        { ...B.sampleAndroidFull(), t_offset_s: 0 },
        { ...omit(B.sampleNoRadio(), 'speed_mps'), t_offset_s: 5, rat: 'NONE', in_service: false, data_state: 'disconnected', transport: 'none' },
        { ...B.sampleNoRadio(), t_offset_s: 10 },
        { ...B.sampleNoRadio(), t_offset_s: 15, rat: 'NONE', in_service: false, data_state: 'disconnected', transport: 'none' },
        { ...B.sampleAndroidFull(), t_offset_s: 20 },
      ]),
      'seq0-ios-no-radio': chunk0(B.rideIos(), [B.sampleNoRadio(), { ...B.sampleNoRadioTests(), t_offset_s: 20 }]),
      'seq1': chunk1(),
      'seq7-500-samples': { ...chunk1(), seq: 7, samples: B.samplesSeries(500, 3100) },
    },
    finish: { 'finish': finish(), 'finish-max': { ...finish(), chunk_count: 8, sample_count: 3600 } },
    delete: { 'delete': del() },
    response: {
      'stored': { status: 'stored' },
      'duplicate': { status: 'duplicate' },
      'accepted': { status: 'accepted', release_not_before: '2027-01-18' },
      'quarantined': { status: 'quarantined' },
      'deleted': { status: 'deleted' },
      'invalid-c1': { status: 'invalid', check: 'C1' },
      'invalid-c7': { status: 'invalid', check: 'C7' },
      'conflict': { status: 'conflict', conflict: 'missing_chunk' },
      'rate-limited': { status: 'rate_limited', retry_after_s: 3600 },
      'unavailable': { status: 'unavailable', retry_after_s: 86400 },
      'wrong-secret': { status: 'wrong_secret' },
      'gone': { status: 'gone' },
    },
  };

  // [name, object, keyword, instancePath]
  const R = B.rideAndroid;
  const S = B.sampleAndroidFull;
  const invalid = {
    ride: [
      ['server-field-status', { ...R(), status: 'processed' }, 'additionalProperties', ''],
      ['server-field-trust', { ...R(), trust: 2 }, 'additionalProperties', ''],
      ['schema-version-2', { ...R(), schema_version: 2 }, 'const', '/schema_version'],
      ['platform-unknown', { ...R(), platform: 'windows' }, 'enum', '/platform'],
      ['os-version-minor', { ...R(), os_version: '16.1' }, 'pattern', '/os_version'],
      ['started-hour-minutes', { ...R(), started_hour: '2027-01-05T07:30:00+02:00' }, 'pattern', '/started_hour'],
      ['started-hour-utc', { ...R(), started_hour: '2027-01-05T05:00:00Z' }, 'pattern', '/started_hour'],
      ['started-hour-other-zone', { ...R(), started_hour: '2027-01-05T07:00:00+05:00' }, 'pattern', '/started_hour'],
      ['ios-with-sim', { ...B.rideIos(), sim_mccmnc: '42503' }, 'not', ''],
      ['ios-with-roaming', { ...B.rideIos(), roaming: false }, 'not', ''],
      ['ios-source-api', { ...B.rideIos(), operator_source: 'api' }, 'const', '/operator_source'],
      ['ios-play-integrity', { ...B.rideIos(), attestation: { kind: 'play_integrity', token: 'abcdefghijklmnopqrstuvwxyz' } }, 'const', '/attestation/kind'],
      ['android-source-user', { ...R(), operator_source: 'user' }, 'const', '/operator_source'],
      ['android-no-roaming', omit(R(), 'roaming'), 'required', ''],
      ['duration-over-5h', { ...R(), duration_s: 18001 }, 'maximum', '/duration_s'],
      ['sample-count-zero', { ...R(), sample_count: 0 }, 'minimum', '/sample_count'],
      ['sample-count-over', { ...R(), sample_count: 3601 }, 'maximum', '/sample_count'],
      ['lateral-p50-only', { ...R(), lateral_p50_m: 4 }, 'not', ''],
      ['missing-device-model', omit(R(), 'device_model'), 'required', ''],
      ['device-model-control-char', { ...R(), device_model: 'SM-S921B\n' }, 'pattern', '/device_model'],
      ['device-model-bidi', { ...R(), device_model: 'SM-S921B\u202e' }, 'pattern', '/device_model'],
      ['device-model-zero-width', { ...R(), device_model: 'SM\u200bS921B' }, 'pattern', '/device_model'],
      ['device-model-c1-control', { ...R(), device_model: 'SM-S921B\u0085' }, 'pattern', '/device_model'],
      ['device-model-email', { ...R(), device_model: 'dana@example.com' }, 'pattern', '/device_model'],
      ['device-model-phone', { ...R(), device_model: 'Pixel 050-1234567' }, 'not', '/device_model'],
      ['device-maker-intl-phone', { ...R(), device_maker: 'call +972501234567' }, 'not', '/device_maker'],
      ['operator-name-email', { ...R(), operator_name: 'x@y.co' }, 'pattern', '/operator_name'],
      ['operator-name-rlo', { ...R(), operator_name: '\u202eCellcom' }, 'pattern', '/operator_name'],
      ['mccmnc-short', { ...R(), operator_mccmnc: '4250' }, 'pattern', '/operator_mccmnc'],
      ['null-operator-name', { ...R(), operator_name: null }, 'type', '/operator_name'],
      ['attestation-extra-field', { ...R(), attestation: { kind: 'play_integrity', token: 'abcdefghijklmnopqrstuvwxyz', nonce: 'x' } }, 'additionalProperties', '/attestation'],
      ['geom-version-format', { ...R(), geom_version: 'latest' }, 'pattern', '/geom_version'],
    ],
    sample: [
      ['dns-ms-reserved', { ...S(), dns_ms: 12 }, 'additionalProperties', ''],
      ['unknown-field', { ...S(), imei: '0' }, 'additionalProperties', ''],
      ['lat-outside-israel', { ...S(), lat: 40.1 }, 'maximum', '/lat'],
      ['lat-string', { ...S(), lat: '32.79412' }, 'type', '/lat'],
      ['rat-5g-label', { ...S(), rat: '5G' }, 'enum', '/rat'],
      ['gps-without-accuracy', omit(S(), 'accuracy_m'), 'required', ''],
      ['interpolated-with-accuracy', { ...B.sampleTunnel(), accuracy_m: 20 }, 'not', ''],
      ['accuracy-over-50', { ...S(), accuracy_m: 51 }, 'maximum', '/accuracy_m'],
      ['probe-ok-with-error', { ...S(), probe_err: 'timeout' }, 'not', ''],
      ['probe-failed-without-error', omit(B.sampleTunnel(), 'probe_err'), 'required', ''],
      ['latency-without-probe-ok', omit(S(), 'probe_ok'), 'dependentRequired', ''],
      ['down-kbps-without-bytes', omit(S(), 'down_bytes'), 'dependentRequired', ''],
      ['offset-negative', { ...S(), t_offset_s: -5 }, 'minimum', '/t_offset_s'],
      ['offset-fraction', { ...S(), t_offset_s: 1.5 }, 'type', '/t_offset_s'],
      ['colo-lowercase', { ...S(), colo: 'tlv' }, 'pattern', '/colo'],
      ['asn-group-raw-asn', { ...S(), asn_group: 'as12400' }, 'enum', '/asn_group'],
      ['asn-group-unknown', { ...S(), asn_group: 'hot_mobile' }, 'enum', '/asn_group'],
      ['rsrp-too-high', { ...S(), rsrp: -20 }, 'maximum', '/rsrp'],
      ['pci-too-high', { ...S(), pci: 1008 }, 'maximum', '/pci'],
      ['battery-over-100', { ...S(), battery_pct: 101 }, 'maximum', '/battery_pct'],
      ['null-rsrp', { ...S(), rsrp: null }, 'type', '/rsrp'],
      ['missing-rat', omit(S(), 'rat'), 'dependentRequired', ''],
      ...partialRadioGroups(),
      ...detailsWithoutGroup(),
      ['null-radio-group', { ...B.sampleNoRadio(), rat: null, in_service: null, data_state: null, transport: null }, 'enum', '/data_state'],
    ],
    chunk: [
      ['seq0-without-ride', omit(chunk0(), 'ride'), 'required', ''],
      ['seq1-with-ride', { ...chunk1(), ride: B.rideAndroid() }, 'not', ''],
      ['seq-8', { ...chunk1(), seq: 8 }, 'maximum', '/seq'],
      ['empty-samples', { ...chunk1(), samples: [] }, 'minItems', '/samples'],
      ['501-samples', { ...chunk1(), samples: B.samplesSeries(501) }, 'maxItems', '/samples'],
      ['ride-id-uppercase', { ...chunk1(), ride_id: B.RIDE_ID.toUpperCase() }, 'pattern', '/ride_id'],
      ['ride-id-uuid-v1', { ...chunk1(), ride_id: '6f1c0c1e-8f0a-1b7e-9d53-2a4c1e7b9f10' }, 'pattern', '/ride_id'],
      ['secret-padded', { ...chunk1(), ride_secret: `${B.SECRET}=` }, 'pattern', '/ride_secret'],
      ['secret-short', { ...chunk1(), ride_secret: B.SECRET.slice(0, 42) }, 'pattern', '/ride_secret'],
      ['secret-bad-last-char', { ...chunk1(), ride_secret: `${B.SECRET.slice(0, 42)}B` }, 'pattern', '/ride_secret'],
      ['unknown-field', { ...chunk1(), device_id: 'abc' }, 'additionalProperties', ''],
      ['bad-sample-inside', { ...chunk1(), samples: [{ ...B.sampleIos(), rat: 'LTE+' }] }, 'enum', '/samples/0/rat'],
      ['partial-radio-inside', { ...chunk1(), samples: [B.sampleNoRadio(), { ...omit(B.sampleIos(), 'transport'), t_offset_s: 20 }] }, 'dependentRequired', '/samples/1'],
      ['ios-with-android-sample', chunk0(B.rideIos(), [B.sampleAndroidFull()]), 'not', '/samples/0'],
      ['bad-header-inside', chunk0({ ...B.rideAndroid(), status: 'published' }), 'additionalProperties', '/ride'],
    ],
    finish: [
      ['chunk-count-zero', { ...finish(), chunk_count: 0 }, 'minimum', '/chunk_count'],
      ['chunk-count-9', { ...finish(), chunk_count: 9 }, 'maximum', '/chunk_count'],
      ['missing-sample-count', omit(finish(), 'sample_count'), 'required', ''],
      ['extra-field', { ...finish(), finished_at: '2027-01-05T09:00:00+02:00' }, 'additionalProperties', ''],
    ],
    delete: [
      ['missing-secret', omit(del(), 'ride_secret'), 'required', ''],
      ['extra-field', { ...del(), reason: 'x' }, 'additionalProperties', ''],
    ],
    response: [
      ['rate-limited-no-retry', { status: 'rate_limited' }, 'oneOf', ''],
      ['invalid-without-check', { status: 'invalid' }, 'oneOf', ''],
      ['accepted-without-date', { status: 'accepted' }, 'oneOf', ''],
      ['stored-echoes-ride-id', { status: 'stored', ride_id: B.RIDE_ID }, 'oneOf', ''],
      ['unknown-status', { status: 'ok' }, 'oneOf', ''],
      ['retry-on-conflict', { status: 'conflict', conflict: 'seq_content', retry_after_s: 60 }, 'oneOf', ''],
    ],
  };
  return { valid, invalid };
}

export function fixtureFiles() {
  const { valid, invalid } = buildFixtures();
  const files = {};
  for (const [schema, cases] of Object.entries(valid)) {
    for (const [name, obj] of Object.entries(cases)) files[join(schema, 'valid', `${name}.json`)] = obj;
  }
  for (const [schema, cases] of Object.entries(invalid)) {
    const expect = {};
    for (const [name, obj, keyword, path] of cases) {
      files[join(schema, 'invalid', `${name}.json`)] = obj;
      expect[`${name}.json`] = { keyword, instancePath: path };
    }
    files[join(schema, 'invalid', '_expect.json')] = expect;
  }
  return files;
}

export const serialize = (obj) => `${JSON.stringify(obj, null, 2)}\n`;

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  rmSync(FIXTURE_DIR, { recursive: true, force: true });
  const files = fixtureFiles();
  for (const [rel, obj] of Object.entries(files)) {
    const path = join(FIXTURE_DIR, rel);
    mkdirSync(join(path, '..'), { recursive: true });
    writeFileSync(path, serialize(obj));
  }
  console.log(`wrote ${Object.keys(files).length} files to ${FIXTURE_DIR}`);
}
