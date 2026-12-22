// Line page island: pickers, strips per network, legend and stretch lists.
import { useLineViewModel } from './useLineViewModel.ts';
import { LineStrips } from './LineStrips.tsx';
import { StretchList } from './StretchList.tsx';
import { Legend } from '../Legend.tsx';
import { Card, CardBody } from '../ui/Card.tsx';
import { SampleBadge, SampleNotice } from '../ui/SampleNotice.tsx';
import { Select } from '../ui/Select.tsx';
import { Segmented } from '../ui/Segmented.tsx';
import { ErrorNote, Loading } from '../ui/Status.tsx';
import { periodLabel } from '../map/MapControls.tsx';
import { MAP_METRICS } from '../../lib/data/metrics.ts';
import { t } from '../../i18n/index.ts';
import type { Lang, Trust } from '../../lib/data/types.ts';

export default function LineIsland({ lang, base, routeId, pageBanner }: { lang: Lang; base: string; routeId: string; pageBanner: boolean }) {
  const s = t(lang);
  const vm = useLineViewModel(base, routeId);
  const fake = vm.geo?.index.fake ?? false;
  const { choices, set } = vm;
  return (
    <div className="space-y-6" data-testid="line-page" data-status={vm.status}>
      <SampleNotice fake={fake} pageBanner={pageBanner} s={s} />
      <Card>
        <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Select id="line-metric" label={s.common.metric} value={choices.metric} onChange={set.metric}
            options={MAP_METRICS.map((m) => ({ value: m, label: s.metrics[m] }))} />
          <Segmented name="line-rat" label={s.common.radio} value={choices.rat} onChange={set.rat}
            options={[{ value: 'all', label: s.common.ratAll }, { value: '4G', label: s.common.rat4G }, { value: '5G', label: s.common.rat5G }]} />
          <Select id="line-period" label={s.common.period} value={choices.period} onChange={set.period}
            options={(vm.geo?.index.periods ?? [{ id: 'all', kind: 'all' as const }]).map((p) => ({ value: p.id, label: periodLabel(p.id, s) }))} />
          <Select<Trust> id="line-trust" label={s.common.trust} value={choices.trust} onChange={set.trust}
            options={[{ value: 'attested', label: s.common.trustAttested }, { value: 'all', label: s.common.trustAll }]} />
        </CardBody>
      </Card>
      {vm.status === 'error' ? <ErrorNote text={s.common.error} /> : null}
      {vm.status === 'loading' ? <Loading text={s.common.loading} /> : null}
      {vm.geo && vm.strips ? (
        <>
          <Card>
            <CardBody className="grid grid-cols-1 gap-8 xl:grid-cols-[1fr_240px]">
              {fake ? <div className="xl:col-span-2"><SampleBadge fake s={s} /></div> : null}
              <LineStrips lang={lang} s={s} metric={choices.metric} length={vm.geo.axis.length_km} slots={vm.geo.axis.slots}
                strips={vm.strips} stations={vm.geo.stations} tunnels={vm.geo.tunnels} />
              <Legend metric={choices.metric} lang={lang} s={s} />
            </CardBody>
          </Card>
          <StretchList strips={vm.strips} metric={choices.metric} lang={lang} s={s} stations={vm.geo.stations} />
        </>
      ) : null}
    </div>
  );
}
