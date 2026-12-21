// Joins segment statistics to the segment geometry for the map.
import { cellValue, type SegmentStatIndex, type StatFilter } from '../data/stats.ts';
import type { FeatureCollection, MetricId, SegmentProps, StationProps } from '../data/types.ts';

export interface MapSegmentProps {
  segment_id: string;
  line_id: string;
  km_start: number;
  /** Colour bin 0 to 4, or -1 when there is not enough data. */
  bin: number;
  value: number | null;
  n: number;
}

export function segmentFeatures(
  segments: FeatureCollection<SegmentProps>,
  index: SegmentStatIndex,
  filter: StatFilter,
  metric: MetricId,
): FeatureCollection<MapSegmentProps> {
  return {
    type: 'FeatureCollection',
    features: segments.features.map((f) => {
      const c = cellValue(index.get(f.properties.segment_id, filter), metric);
      return {
        type: 'Feature',
        geometry: f.geometry,
        properties: {
          segment_id: f.properties.segment_id,
          line_id: f.properties.line_id,
          km_start: f.properties.km_start,
          bin: c.bin ?? -1,
          value: c.value,
          n: c.n,
        },
      };
    }),
  };
}

export function stationFeatures(stations: FeatureCollection<StationProps>, lang: 'he' | 'en') {
  return {
    type: 'FeatureCollection' as const,
    features: stations.features.map((f) => ({
      type: 'Feature' as const,
      geometry: f.geometry,
      properties: { station_id: f.properties.station_id, label: lang === 'he' ? f.properties.name_he : f.properties.name_en },
    })),
  };
}

/** Counts per bin, for the legend and for tests. Index 5 holds "not enough data". */
export function binCounts(fc: FeatureCollection<MapSegmentProps>): number[] {
  const out = [0, 0, 0, 0, 0, 0];
  for (const f of fc.features) out[f.properties.bin >= 0 ? f.properties.bin : 5] += 1;
  return out;
}
