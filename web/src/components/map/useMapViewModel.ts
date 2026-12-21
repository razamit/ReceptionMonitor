// Map page state: the choices, the loaded files and the derived map features.
import { useMemo, useState } from 'react';
import { getClient } from '../dataClient.ts';
import { useAsync } from '../useAsync.ts';
import { decodeSegmentStats, SegmentStatIndex, segmentComparison } from '../../lib/data/stats.ts';
import { segmentFeatures, stationFeatures } from '../../lib/map/features.ts';
import type { Lang, MetricId, NetworkGroup, Trust } from '../../lib/data/types.ts';

export type RatChoice = 'all' | '4G' | '5G';

export function useMapViewModel(base: string, lang: Lang) {
  const client = getClient(base);
  const [group, setGroup] = useState<NetworkGroup | null>(null);
  const [rat, setRat] = useState<RatChoice>('all');
  const [metric, setMetric] = useState<MetricId>('rsrp');
  const [period, setPeriod] = useState('all');
  const [trust, setTrust] = useState<Trust>('attested');
  const [selected, setSelected] = useState<string | null>(null);

  const base0 = useAsync(async () => {
    const [index, geometry] = await Promise.all([client.index(), client.geometry()]);
    return { index, geometry };
  }, [base]);

  const stats = useAsync(async () => {
    const file = await client.segmentStats(period, trust);
    return new SegmentStatIndex(decodeSegmentStats(file));
  }, [base, period, trust]);

  const ready = base0.status === 'ready' ? base0.data : null;
  const index = stats.status === 'ready' ? stats.data : null;
  const groups = ready?.index.network_groups ?? [];
  const activeGroup = group ?? groups[0] ?? 'cellcom';
  const filter = { network_group: activeGroup, rat_class: rat, platform: 'all' as const };

  const segments = useMemo(
    () => (ready && index ? segmentFeatures(ready.geometry.segments, index, filter, metric) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [ready, index, activeGroup, rat, metric],
  );
  const stations = useMemo(() => (ready ? stationFeatures(ready.geometry.stations, lang) : null), [ready, lang]);

  const selection = useMemo(() => {
    if (!ready || !index || !selected) return null;
    const seg = ready.geometry.segments.features.find((f) => f.properties.segment_id === selected)?.properties;
    if (!seg) return null;
    const line = ready.geometry.lines.features.find((f) => f.properties.line_id === seg.line_id)?.properties;
    return { segment: seg, line, rows: segmentComparison(index, selected, groups, rat, 'all') };
  }, [ready, index, selected, groups, rat]);

  return {
    status: base0.status === 'error' || stats.status === 'error' ? 'error' : ready && index ? 'ready' : 'loading',
    index: ready?.index ?? null,
    geometry: ready?.geometry ?? null,
    groups,
    choices: { group: activeGroup, rat, metric, period, trust },
    set: { group: setGroup, rat: setRat, metric: setMetric, period: setPeriod, trust: setTrust },
    segments,
    stations,
    selected,
    select: setSelected,
    selection,
  } as const;
}

export type MapViewModel = ReturnType<typeof useMapViewModel>;
