// Build-time access to the rail routes, for static paths and page titles. Reads the
// geometry version in the repo (schema/geometry/LATEST), the same files the release copies.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { RouteDef } from './data/types.ts';

const GEOM_ROOT = join(process.cwd(), '..', 'schema', 'geometry');

export function buildRoutes(): RouteDef[] {
  const version = readFileSync(join(GEOM_ROOT, 'LATEST'), 'utf8').trim();
  return JSON.parse(readFileSync(join(GEOM_ROOT, version, 'routes.json'), 'utf8'));
}

export function routeName(route: RouteDef, lang: 'he' | 'en'): string {
  return lang === 'he' ? route.name_he : route.name_en;
}
