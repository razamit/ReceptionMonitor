// Best and weakest stretches of each network, named by the nearest station.
import { formatMetric, formatNumber } from '../../lib/data/format.ts';
import { Num } from '../Legend.tsx';
import { nearestStation, type GroupStrip } from './useLineViewModel.ts';
import type { RouteStation } from '../../lib/data/routeAxis.ts';
import type { Lang, MetricId } from '../../lib/data/types.ts';
import type { Strings } from '../../i18n/index.ts';
import type { Stretch } from '../../lib/data/stats.ts';

function Item({ st, metric, lang, s, stations }: { st: Stretch; metric: MetricId; lang: Lang; s: Strings; stations: RouteStation[] }) {
  const near = nearestStation(stations, (st.start_km + st.end_km) / 2);
  return (
    <li className="flex items-baseline justify-between gap-3 py-1.5 text-sm">
      <span>
        {s.line.stretch(formatNumber(st.start_km, lang), formatNumber(st.end_km, lang))}
        {near ? <span className="text-subtle-foreground"> · {lang === 'he' ? near.name_he : near.name_en}</span> : null}
      </span>
      <span className="font-medium"><Num>{formatMetric(metric, st.value, lang)}</Num></span>
    </li>
  );
}

export function StretchList({ strips, metric, lang, s, stations }: { strips: GroupStrip[]; metric: MetricId; lang: Lang; s: Strings; stations: RouteStation[] }) {
  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3" data-testid="stretches">
      {strips.map((strip) => (
        <section key={strip.group} className="rounded-2xl border border-border p-5">
          <h3 className="text-base font-semibold">{s.groups[strip.group]}</h3>
          {strip.best.length === 0 ? <p className="mt-2 text-sm text-muted-foreground">{s.line.noStretches}</p> : (
            <div className="mt-3 space-y-3">
              <div>
                <h4 className="text-sm font-medium text-muted-foreground">{s.line.best}</h4>
                <ul className="divide-y divide-border">{strip.best.map((st) => <Item key={st.start_km} st={st} metric={metric} lang={lang} s={s} stations={stations} />)}</ul>
              </div>
              <div>
                <h4 className="text-sm font-medium text-muted-foreground">{s.line.worst}</h4>
                <ul className="divide-y divide-border">{strip.worst.map((st) => <Item key={st.start_km} st={st} metric={metric} lang={lang} s={s} stations={stations} />)}</ul>
              </div>
            </div>
          )}
        </section>
      ))}
    </div>
  );
}
