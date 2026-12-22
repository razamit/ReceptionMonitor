// One route: a row per network group with the medians over rides.
import { formatMetric, formatNumber } from '../../lib/data/format.ts';
import { routeCell } from '../../lib/data/stats.ts';
import { Num } from '../Legend.tsx';
import { SampleBadge } from '../ui/SampleNotice.tsx';
import type { Lang, MetricId, RouteMetricId } from '../../lib/data/types.ts';
import type { Strings } from '../../i18n/index.ts';
import type { RouteTable } from './useOperatorsViewModel.ts';

type Col = { key: RouteMetricId; label: string; render: (v: number) => string };

export function OperatorsTable({ table, lang, s, fake }: { table: RouteTable; lang: Lang; s: Strings; fake: boolean }) {
  const m = (metric: MetricId) => (v: number) => formatMetric(metric, v, lang);
  const pctFmt = (v: number) => `${formatNumber(v * 100, lang)}%`;
  const cols: Col[] = [
    { key: 'rsrp', label: s.metrics.rsrp, render: m('rsrp') },
    { key: 'latency_ms', label: s.metrics.latency_ms, render: m('latency_ms') },
    { key: 'down_kbps', label: s.metrics.down_kbps, render: m('down_kbps') },
    { key: 'up_kbps', label: s.metrics.up_kbps, render: m('up_kbps') },
    { key: 'connected_share', label: s.metrics.connected_share, render: pctFmt },
    { key: 'nr_share', label: s.operators.nrShare, render: pctFmt },
    { key: 'dropouts_per_100km', label: s.operators.dropouts, render: (v) => formatNumber(v, lang, 1) },
  ];
  const name = lang === 'he' ? table.route.name_he : table.route.name_en;
  return (
    <section className="rounded-2xl border border-border" data-testid="operators-table">
      <div className="flex flex-wrap items-center gap-3 px-5 pt-5">
        <h2 className="text-lg font-semibold tracking-tight">{name}</h2>
        <SampleBadge fake={fake} s={s} />
      </div>
      {table.rows.length === 0 ? <p className="px-5 py-4 text-sm text-muted-foreground">{s.operators.empty}</p> : (
        <div className="overflow-x-auto px-5 pb-4">
          <table className="mt-3 w-full min-w-[860px] text-sm">
            <thead>
              <tr className="text-muted-foreground">
                <th scope="col" className="py-2 pe-4 text-start font-medium">{s.common.network}</th>
                <th scope="col" className="py-2 pe-4 text-start font-medium capitalize">{s.common.rides}</th>
                {cols.map((c) => <th key={c.key} scope="col" className="py-2 pe-4 text-start font-medium">{c.label}</th>)}
              </tr>
            </thead>
            <tbody>
              {table.rows.map((r) => (
                <tr key={r.network_group} className="border-t border-border">
                  <th scope="row" className="py-2.5 pe-4 text-start font-medium">{s.groups[r.network_group]}</th>
                  <td className="py-2.5 pe-4 tabular-nums">{r.rides}</td>
                  {cols.map((c) => {
                    // Each value stands on the rides that measured it, not on the row's ride count.
                    const cell = routeCell(r, c.key);
                    return cell.value !== null
                      ? <td key={c.key} className="py-2.5 pe-4" data-metric={c.key}><Num>{c.render(cell.value)}</Num></td>
                      : <td key={c.key} className="py-2.5 pe-4 text-subtle-foreground" data-metric={c.key} data-not-enough
                          title={s.common.notEnoughHint}>{s.common.notEnough}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          {table.rows.some((r) => cols.some((c) => !routeCell(r, c.key).enough))
            ? <p className="mt-3 text-sm text-muted-foreground">{s.common.notEnough}: {s.common.notEnoughHint}</p> : null}
        </div>
      )}
    </section>
  );
}
