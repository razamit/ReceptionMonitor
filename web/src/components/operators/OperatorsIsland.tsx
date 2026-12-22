// Operators page island: pickers and one table per route.
import { useOperatorsViewModel } from './useOperatorsViewModel.ts';
import { OperatorsTable } from './OperatorsTable.tsx';
import { Card, CardBody } from '../ui/Card.tsx';
import { SampleNotice } from '../ui/SampleNotice.tsx';
import { Select } from '../ui/Select.tsx';
import { ErrorNote, Loading } from '../ui/Status.tsx';
import { periodLabel } from '../map/MapControls.tsx';
import { t } from '../../i18n/index.ts';
import type { Lang, PlatformFilter, Trust } from '../../lib/data/types.ts';

export default function OperatorsIsland({ lang, base, pageBanner }: { lang: Lang; base: string; pageBanner: boolean }) {
  const s = t(lang);
  const vm = useOperatorsViewModel(base);
  const fake = vm.index?.fake ?? false;
  const { choices, set } = vm;
  return (
    <div className="space-y-6" data-testid="operators-page" data-status={vm.status}>
      <SampleNotice fake={fake} pageBanner={pageBanner} s={s} />
      <Card>
        <CardBody className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Select id="op-route" label={s.operators.route} value={choices.routeId} onChange={set.routeId}
            options={[{ value: 'all', label: s.operators.allRoutes },
              ...vm.routes.map((r) => ({ value: r.id, label: lang === 'he' ? r.name_he : r.name_en }))]} />
          <Select id="op-period" label={s.common.period} value={choices.period} onChange={set.period}
            options={(vm.index?.periods ?? [{ id: 'all', kind: 'all' as const }]).map((p) => ({ value: p.id, label: periodLabel(p.id, s) }))} />
          <Select<Trust> id="op-trust" label={s.common.trust} value={choices.trust} onChange={set.trust}
            options={[{ value: 'attested', label: s.common.trustAttested }, { value: 'all', label: s.common.trustAll }]} />
          <Select<PlatformFilter> id="op-platform" label={s.operators.platform} value={choices.platform} onChange={set.platform}
            options={[{ value: 'all', label: s.operators.platformAll }, { value: 'android', label: s.operators.platformAndroid }, { value: 'ios', label: s.operators.platformIos }]} />
        </CardBody>
      </Card>
      <p className="text-sm text-muted-foreground">{s.operators.signalAndroid}</p>
      {vm.status === 'error' ? <ErrorNote text={s.common.error} /> : null}
      {vm.status === 'loading' ? <Loading text={s.common.loading} /> : null}
      <div className="space-y-6">
        {vm.tables.map((table) => <OperatorsTable key={table.route.id} table={table} lang={lang} s={s} fake={fake} />)}
      </div>
    </div>
  );
}
