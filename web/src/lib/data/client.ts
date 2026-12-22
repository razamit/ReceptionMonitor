// Loads the public files. One instance per page; each file is fetched once.
import { isRideId } from './ride.ts';
import { resolveSiteEnv } from '../site/buildEnv.mjs';
import type {
  FeatureCollection, Geometry, LineProps, PublicIndex, RideFile, RidesIndexFile, RouteDef, RouteStatsFile,
  SegmentProps, SegmentStatsFile, StationProps, TombstonesFile, Trust,
} from './types.ts';

export type Fetcher = (url: string) => Promise<{ ok: boolean; status: number; json(): Promise<unknown> }>;

export class DataError extends Error {
  constructor(message: string, readonly status: number | null) {
    super(message);
  }
}

const PERIOD = /^(all|\d{4}-\d{2}|\d{4}-W\d{2})$/;

export class DataClient {
  private readonly cache = new Map<string, Promise<unknown>>();
  private readonly base: string;

  constructor(base: string, private readonly fetcher: Fetcher = (u) => fetch(u)) {
    this.base = base.endsWith('/') ? base : `${base}/`;
  }

  private get<T>(path: string): Promise<T> {
    // Paths in index.json are relative to the base; they never leave it.
    if (/^[a-z]+:|^\/|\.\./i.test(path)) throw new DataError(`bad path ${path}`, null);
    const url = this.base + path;
    let p = this.cache.get(url);
    if (!p) {
      p = this.fetcher(url).then(async (res) => {
        if (!res.ok) throw new DataError(`${res.status} for ${path}`, res.status);
        return res.json();
      });
      p.catch(() => this.cache.delete(url));
      this.cache.set(url, p);
    }
    return p as Promise<T>;
  }

  index(): Promise<PublicIndex> {
    return this.get<PublicIndex>('index.json');
  }

  async geometry(): Promise<Geometry> {
    const idx = await this.index();
    const dir = idx.files.geometry.endsWith('/') ? idx.files.geometry : `${idx.files.geometry}/`;
    const [routes, lines, stations, segments] = await Promise.all([
      this.get<RouteDef[]>(`${dir}routes.json`),
      this.get<FeatureCollection<LineProps>>(`${dir}lines.geojson`),
      this.get<FeatureCollection<StationProps>>(`${dir}stations.geojson`),
      this.get<FeatureCollection<SegmentProps>>(`${dir}segments.geojson`),
    ]);
    return { routes, lines, stations, segments };
  }

  async segmentStats(period: string, trust: Trust): Promise<SegmentStatsFile> {
    if (!PERIOD.test(period)) throw new DataError(`bad period ${period}`, null);
    const idx = await this.index();
    return this.get(idx.files.segment_stats.replace('{period}', period).replace('{trust}', trust));
  }

  async routeStats(): Promise<RouteStatsFile> {
    return this.get((await this.index()).files.route_stats);
  }

  async ridesIndex(): Promise<RidesIndexFile> {
    return this.get((await this.index()).files.rides_index);
  }

  async tombstones(): Promise<TombstonesFile> {
    return this.get((await this.index()).files.tombstones);
  }

  async ride(rideId: string): Promise<RideFile> {
    if (!isRideId(rideId)) throw new DataError('bad ride id', null);
    return this.get((await this.index()).files.ride.replace('{ride_id}', rideId));
  }
}

// Plain import.meta.env so Vite and Vitest substitute it.
const viteEnv = (): Record<string, string | undefined> => (import.meta.env ?? {}) as unknown as Record<string, string | undefined>;

/** Base URL of the public files: PUBLIC_DATA_BASE, or the fixtures when PUBLIC_FAKE_DATA=1. */
export function dataBase(): string {
  return resolveSiteEnv(viteEnv()).dataBase;
}

/** True only when the build opted in to the bundled fake fixtures with PUBLIC_FAKE_DATA=1. */
export function usingFixtures(): boolean {
  return resolveSiteEnv(viteEnv()).fake;
}
