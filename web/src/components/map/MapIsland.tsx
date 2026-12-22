// Map page island: composes the controls, the map, the legend and the segment panel.
import { MapCanvas } from './MapCanvas.tsx';
import { MapControls } from './MapControls.tsx';
import { SegmentPanel } from './SegmentPanel.tsx';
import { SegmentPicker } from './SegmentPicker.tsx';
import { useMapViewModel } from './useMapViewModel.ts';
import { Legend } from '../Legend.tsx';
import { ErrorNote } from '../ui/Status.tsx';
import { Card, CardBody } from '../ui/Card.tsx';
import { SampleBadge, SampleNotice } from '../ui/SampleNotice.tsx';
import { t } from '../../i18n/index.ts';
import type { Lang } from '../../lib/data/types.ts';

export default function MapIsland({ lang, base, pageBanner }: { lang: Lang; base: string; pageBanner: boolean }) {
  const s = t(lang);
  const vm = useMapViewModel(base, lang);
  const fake = vm.index?.fake ?? false;
  return (
    <div className="space-y-6">
      <SampleNotice fake={fake} pageBanner={pageBanner} s={s} />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[300px_1fr]" data-testid="map-page" data-status={vm.status}>
        <aside className="space-y-6">
          <Card><CardBody><MapControls vm={vm} s={s} /></CardBody></Card>
          <Card><CardBody><SegmentPicker vm={vm} s={s} lang={lang} /></CardBody></Card>
          <Card className="hidden lg:block"><CardBody><Legend metric={vm.choices.metric} lang={lang} s={s} /></CardBody></Card>
        </aside>
        <div className="min-w-0 space-y-4">
          {vm.status === 'error' ? <ErrorNote text={s.common.error} /> : null}
          <div className="relative">
            <MapCanvas lang={lang} segments={vm.segments} stations={vm.stations} selected={vm.selected} onSelect={vm.select}
              railAttribution={s.footer.geometry} noMapText={s.map.noMap} />
            {fake ? <div className="pointer-events-none absolute start-3 top-3 z-10"><SampleBadge fake s={s} /></div> : null}
          </div>
          <Card><CardBody className="space-y-3"><SampleBadge fake={fake} s={s} /><SegmentPanel vm={vm} s={s} lang={lang} /></CardBody></Card>
          <Card className="lg:hidden"><CardBody><Legend metric={vm.choices.metric} lang={lang} s={s} /></CardBody></Card>
        </div>
      </div>
    </div>
  );
}
