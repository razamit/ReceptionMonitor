// A list path to every map segment, for keyboards and screen readers. Picking a stretch
// selects it on the map and fills the comparison panel, the same as a tap.
import { useMemo, useState } from 'react';
import { Select } from '../ui/Select.tsx';
import { lineOptions, segmentOptions } from '../../lib/map/picker.ts';
import type { MapViewModel } from './useMapViewModel.ts';
import type { Strings } from '../../i18n/index.ts';
import type { Lang } from '../../lib/data/types.ts';

export function SegmentPicker({ vm, s, lang }: { vm: MapViewModel; s: Strings; lang: Lang }) {
  const geometry = vm.geometry;
  const [picked, setPicked] = useState('');
  const selectedLine = vm.selection?.segment.line_id ?? '';
  const line = picked || selectedLine;
  const lines = useMemo(() => (geometry ? lineOptions(geometry.lines, geometry.segments, lang) : []), [geometry, lang]);
  const segs = useMemo(() => (geometry && line ? segmentOptions(geometry.segments, line, s.line.stretch) : []), [geometry, line, s]);
  if (!geometry) return null;
  const segValue = segs.some((o) => o.value === vm.selected) ? (vm.selected as string) : '';
  return (
    <fieldset className="space-y-4" data-testid="segment-picker">
      <legend className="mb-3 text-sm font-semibold">{s.picker.title}</legend>
      <Select id="pick-line" label={s.picker.line} value={line}
        onChange={(v) => { setPicked(v); vm.select(null); }}
        options={[{ value: '', label: s.picker.choose }, ...lines]} />
      <Select id="pick-segment" label={s.picker.segment} value={segValue}
        onChange={(v) => vm.select(v || null)}
        options={[{ value: '', label: s.picker.choose }, ...segs]} />
    </fieldset>
  );
}
