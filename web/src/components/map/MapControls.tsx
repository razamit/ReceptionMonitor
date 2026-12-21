// Pickers of the map page: network, radio, measure, period and which rides count.
import { Select } from '../ui/Select.tsx';
import { Segmented } from '../ui/Segmented.tsx';
import { MAP_METRICS } from '../../lib/data/metrics.ts';
import type { MapViewModel } from './useMapViewModel.ts';
import type { Strings } from '../../i18n/index.ts';
import type { Trust } from '../../lib/data/types.ts';

export function periodLabel(id: string, s: Strings): string {
  return id === 'all' ? s.common.periodAll : id;
}

export function MapControls({ vm, s }: { vm: MapViewModel; s: Strings }) {
  const { choices, set, groups, index } = vm;
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-1">
      <Select id="map-group" label={s.common.network} value={choices.group} onChange={set.group}
        options={groups.map((g) => ({ value: g, label: s.groups[g] }))} />
      <Segmented name="map-rat" label={s.common.radio} value={choices.rat} onChange={set.rat}
        options={[{ value: 'all', label: s.common.ratAll }, { value: '4G', label: s.common.rat4G }, { value: '5G', label: s.common.rat5G }]} />
      <Select id="map-metric" label={s.common.metric} value={choices.metric} onChange={set.metric}
        options={MAP_METRICS.map((m) => ({ value: m, label: s.metrics[m] }))} />
      <Select id="map-period" label={s.common.period} value={choices.period} onChange={set.period}
        options={(index?.periods ?? [{ id: 'all', kind: 'all' }]).map((p) => ({ value: p.id, label: periodLabel(p.id, s) }))} />
      <Select<Trust> id="map-trust" label={s.common.trust} value={choices.trust} onChange={set.trust}
        options={[{ value: 'attested', label: s.common.trustAttested }, { value: 'all', label: s.common.trustAll }]} />
    </div>
  );
}
