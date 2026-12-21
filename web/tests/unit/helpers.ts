import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import type { Geometry } from '../../src/lib/data/types.ts';

export const WEB = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
export const DATA = join(WEB, 'public', 'data', 'v1');
export const PUBLIC_SCHEMAS = join(WEB, '..', 'schema', 'public', 'v1');

export const readJson = <T = any>(p: string): T => JSON.parse(readFileSync(p, 'utf8'));
export const listJson = (dir: string) => readdirSync(dir).filter((f) => f.endsWith('.json'));

export function loadGeometry(): Geometry {
  const idx = readJson(join(DATA, 'index.json'));
  const dir = join(DATA, idx.files.geometry);
  return {
    routes: readJson(join(dir, 'routes.json')),
    lines: readJson(join(dir, 'lines.geojson')),
    stations: readJson(join(dir, 'stations.geojson')),
    segments: readJson(join(dir, 'segments.geojson')),
  };
}
