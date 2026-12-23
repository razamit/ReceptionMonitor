// One ride: header facts, summary numbers, radio mix and the charts.
import { ArrowLeft, ArrowRight } from 'lucide-react';
import { formatDuration, formatMetric, formatNumber } from '../../lib/data/format.ts';
import { Num } from '../Legend.tsx';
import { Badge } from '../ui/Badge.tsx';
import { RideChart, type ChartPoint } from './RideChart.tsx';
import type { Lang } from '../../lib/data/types.ts';
import type { Strings } from '../../i18n/index.ts';
import type { RideViewModel } from './useRideViewModel.ts';

type View = NonNullable<RideViewModel['view']>;

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-border p-4">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="mt-1 text-lg font-semibold">{children}</dd>
    </div>
  );
}

export function RideDetails({ view, lang, s, fake }: { view: View; lang: Lang; s: Strings; fake: boolean }) {
  const r = view.file.ride;
  const sum = view.summary;
  const name = (st: View['from'], id: string) => (st ? (lang === 'he' ? st.name_he : st.name_en) : id);
  const Arrow = lang === 'he' ? ArrowLeft : ArrowRight;
  const xMax = view.axis ? view.axis.length_km : Math.max(1, r.duration_s / 60);
  const xLabel = view.axis ? (lang === 'he' ? view.route!.name_he : view.route!.name_en) + ' · ' + s.line.km : s.ride.chartTime;
  const series = (key: string): ChartPoint[] => view.series.map((p) => ({ x: p.x, y: typeof p.sample[key] === 'number' ? (p.sample[key] as number) : null }));
  const mix = Object.entries(sum.rat_share).sort((a, b) => b[1] - a[1]);
  return (
    <article className="space-y-6" data-testid="ride-details">
      <header className="space-y-3">
        <h2 className="flex flex-wrap items-center gap-2 text-2xl font-semibold tracking-tight">
          {name(view.from, r.from_station)} <Arrow aria-hidden className="size-5 text-subtle-foreground" /> {name(view.to, r.to_station)}
        </h2>
        <div className="flex flex-wrap gap-2">
          {fake ? <Badge tone="notice">{s.fake.badge}</Badge> : null}
          <Badge tone="accent">{s.groups[r.network_group]}</Badge>
          <Badge>{r.platform === 'android' ? s.ride.platformAndroid : s.ride.platformIos}</Badge>
          <Badge>{r.trust === 'attested' ? s.ride.trustAttested : s.ride.trustUnattested}</Badge>
          <Badge><bdi>{r.ride_id}</bdi></Badge>
        </div>
      </header>
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Fact label={s.ride.week}><Num>{r.period}</Num></Fact>
        <Fact label={s.ride.dayPart}><Num>{s.dayParts[r.day_part]}</Num></Fact>
        <Fact label={s.ride.duration}>{formatDuration(r.duration_s, lang)}</Fact>
        <Fact label={s.ride.samples}><Num>{formatNumber(sum.samples, lang)}</Num></Fact>
        <Fact label={s.metrics.connected_share}><Num>{formatMetric('connected_share', sum.connected_share, lang)}</Num></Fact>
        <Fact label={s.metrics.latency_ms}><Num>{formatMetric('latency_ms', sum.latency_ms_p50, lang)}</Num></Fact>
        <Fact label={s.metrics.down_kbps}><Num>{formatMetric('down_kbps', sum.down_kbps_p50, lang)}</Num></Fact>
        <Fact label={s.ride.dropouts}><Num>{sum.dropouts === null ? '-' : formatNumber(sum.dropouts, lang)}</Num></Fact>
      </dl>
      <section className="space-y-2">
        <h3 className="text-sm font-medium">{s.ride.radioMix}</h3>
        {mix.length > 0 ? (
          <div className="space-y-2" data-testid="radio-mix">
            <div className="flex h-3 overflow-hidden rounded-full bg-muted">
              {mix.map(([rat, share], i) => (
                <div key={rat} style={{ width: `${share * 100}%`, background: `var(--color-data-${Math.max(0, 4 - i * 2)})` }} />
              ))}
            </div>
            <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted-foreground">
              {mix.map(([rat, share], i) => (
                <li key={rat} className="flex items-center gap-1.5">
                  <span aria-hidden className="size-2.5 rounded-sm" style={{ background: `var(--color-data-${Math.max(0, 4 - i * 2)})` }} />
                  <bdi>{rat === 'NR' ? '5G' : rat === 'LTE' ? '4G' : rat}</bdi> <Num>{formatNumber(share * 100, lang)}%</Num>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">{s.ride.radioMixNone}</p>
        )}
      </section>
      <div className="space-y-8">
        {r.platform === 'android'
          ? <RideChart title={s.ride.chartSignal} points={series('rsrp')} xMax={xMax} xLabel={xLabel} kind="line" bands={view.dropouts} lang={lang} format={(v) => formatNumber(v, lang)} />
          : <p className="text-sm text-muted-foreground">{s.ride.noSignal}</p>}
        <RideChart title={s.ride.chartLatency} points={series('latency_ms')} xMax={xMax} xLabel={xLabel} kind="line" bands={view.dropouts} lang={lang} format={(v) => formatNumber(v, lang)} />
        <RideChart title={s.ride.chartSpeed} points={series('down_kbps')} xMax={xMax} xLabel={xLabel} kind="dots" bands={view.dropouts} lang={lang} format={(v) => formatMetric('down_kbps', v, lang)} />
      </div>
    </article>
  );
}
