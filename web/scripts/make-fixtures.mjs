// Writes FAKE public files to public/data/v1/ so the site can be built and tested
// before the weekly release job (W24) exists. Only with PUBLIC_FAKE_DATA=1. Deterministic: same output every run.
// Geometry is copied unchanged from schema/geometry/<LATEST>/ (ODbL).
import { copyFileSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { segmentsByLine } from '../src/lib/data/routeAxis.ts';
import { makeRng } from './fixtures/rng.mjs';
import { GROUPS, PERIODS, makeField, routeInfo, simulateRides } from './fixtures/world.mjs';
import { ROUTE_COLUMNS, SEGMENT_COLUMNS, routeRows, segmentRows } from './fixtures/aggregate.mjs';
import { rideFile } from './fixtures/rideFiles.mjs';
import { SiteEnvError, resolveSiteEnv } from '../src/lib/site/buildEnv.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const GEOM_ROOT = join(ROOT, '..', 'schema', 'geometry');
const OUT = join(ROOT, 'public', 'data', 'v1');
const RIDES = 700;
const RIDE_FILES = 24;

export const NOTICE = 'FAKE SAMPLE DATA made by web/scripts/make-fixtures.mjs to build and test the site. '
  + 'These are not measurements and say nothing about any network.';
const META = { format_version: 1, fake: true, notice: NOTICE };

const readJson = (p) => JSON.parse(readFileSync(p, 'utf8'));
const write = (rel, data) => {
  const p = join(OUT, rel);
  mkdirSync(dirname(p), { recursive: true });
  writeFileSync(p, `${JSON.stringify(data)}\n`);
};

function main() {
  // Throws (and fails the build) unless PUBLIC_FAKE_DATA=1 or a real data base is set.
  const site = resolveSiteEnv(process.env);
  if (!site.fake) {
    // Real data: ship no fixtures.
    rmSync(OUT, { recursive: true, force: true });
    console.log('fixtures: skipped, PUBLIC_DATA_BASE is set');
    return;
  }
  const geomVersion = readFileSync(join(GEOM_ROOT, 'LATEST'), 'utf8').trim();
  const geomDir = join(GEOM_ROOT, geomVersion);
  rmSync(OUT, { recursive: true, force: true });
  const geomOut = join(OUT, 'geometry', geomVersion);
  mkdirSync(geomOut, { recursive: true });
  for (const f of ['routes.json', 'lines.geojson', 'stations.geojson', 'segments.geojson', 'ATTRIBUTION.md']) {
    copyFileSync(join(geomDir, f), join(geomOut, f));
  }

  const routes = readJson(join(geomDir, 'routes.json'));
  const segments = readJson(join(geomDir, 'segments.geojson'));
  const stations = readJson(join(geomDir, 'stations.geojson'));
  const byLine = segmentsByLine(segments);
  const rng = makeRng(20261221);
  const field = makeField(rng, segments);
  const infos = routeInfo(routes, byLine, stations);
  const rides = simulateRides(rng, infos, field, RIDES);

  const periods = ['all', ...PERIODS];
  for (const period of periods) {
    for (const trust of ['attested', 'all']) {
      write(`segment_stats/${period}/${trust}.json`, {
        ...META, geom_version: geomVersion, period, trust, columns: SEGMENT_COLUMNS, rows: segmentRows(rides, period, trust),
      });
    }
  }
  write('route_stats.json', { ...META, geom_version: geomVersion, columns: ROUTE_COLUMNS, rows: routeRows(rides, periods) });

  // Full ride files for a few rides, preferring Haifa to Jerusalem so the demo has one.
  const chosen = [
    ...rides.filter((r) => r.info.route.id === 'haifa-jerusalem' && r.platform === 'android').slice(0, 6),
    ...rides.filter((r) => r.info.route.id !== 'haifa-jerusalem').slice(0, RIDE_FILES - 6),
  ];
  const files = chosen.map((r) => rideFile(rng, r, byLine, geomVersion, META));
  for (const f of files) write(`rides/${f.ride.ride_id}.json`, f);
  const listed = files.map((f) => f.ride).sort((a, b) => a.ride_id.localeCompare(b.ride_id));
  write('rides/index.json', { ...META, rides: listed });
  write('tombstones.json', { ...META, ride_ids: [rng.uuid()] });

  write('index.json', {
    ...META,
    release: { batch: '2026-W51', released_on: '2026-12-28' },
    geom_version: geomVersion,
    data_license: 'CC-BY-4.0',
    geometry_license: 'ODbL-1.0',
    periods: [{ id: 'all', kind: 'all' }, ...PERIODS.map((id) => ({ id, kind: 'month' }))],
    trust_levels: ['attested', 'all'],
    network_groups: GROUPS,
    files: {
      geometry: `geometry/${geomVersion}/`,
      segment_stats: 'segment_stats/{period}/{trust}.json',
      route_stats: 'route_stats.json',
      rides_index: 'rides/index.json',
      ride: 'rides/{ride_id}.json',
      tombstones: 'tombstones.json',
    },
  });
  console.log(`fixtures: ${rides.length} simulated rides, ${files.length} ride files, geometry ${geomVersion} -> ${OUT}`);
}

try {
  main();
} catch (e) {
  if (!(e instanceof SiteEnvError)) throw e;
  console.error(`fixtures: ${e.message}`);
  process.exit(1);
}
