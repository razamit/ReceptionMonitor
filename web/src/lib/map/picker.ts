// Keyboard and screen reader path to a map segment: pick a line, then a stretch by km.
import type { FeatureCollection, LineProps, SegmentProps } from '../data/types.ts';

export interface PickerOption { value: string; label: string }

/** Lines that have segments, sorted by name in the page language. */
export function lineOptions(lines: FeatureCollection<LineProps>, segments: FeatureCollection<SegmentProps>, lang: 'he' | 'en'): PickerOption[] {
  const withSegments = new Set(segments.features.map((f) => f.properties.line_id));
  return lines.features
    .map((f) => f.properties)
    .filter((l) => withSegments.has(l.line_id))
    .map((l) => ({ value: l.line_id, label: lang === 'he' ? l.name_he : l.name_en }))
    .sort((a, b) => a.label.localeCompare(b.label, lang));
}

/** The segments of one line in track order, labelled by their km range. */
export function segmentOptions(segments: FeatureCollection<SegmentProps>, lineId: string, label: (from: string, to: string) => string): PickerOption[] {
  return segments.features
    .map((f) => f.properties)
    .filter((p) => p.line_id === lineId)
    .sort((a, b) => a.km_start - b.km_start)
    .map((p) => ({ value: p.segment_id, label: label(String(p.km_start), String(p.km_end)) }));
}
