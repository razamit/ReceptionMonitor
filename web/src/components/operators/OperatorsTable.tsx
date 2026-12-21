// One route: a row per network group with the medians over rides.
import { formatMetric, formatNumber } from '../../lib/data/format.ts';
import { MIN_RIDES } from '../../lib/data/metrics.ts';
import { Num } from '../Legend.tsx';
import type { Lang, MetricId, RouteStat } from '../../lib/data/types.ts';
import type { Strings } from '../../i18n/index.ts';
import type { RouteTable } from './useOperatorsViewModel.ts';

type Col = { key: keyof RouteStat; label: string; render: (v: number) => string };

export function OperatorsTable({ table, lang, s }: { table: RouteTable; lang: Lang; s: Strings }) {
  const m = (metric: MetricId) => (v: number) => formatMetric(metric, v, lang);
  const pctFmt = (v: number) => `${formatNumber(v * 100, lang)}%`;
  const cols: Col[] = [
    { key: 'rsrp_p50', label: s.metrics.rsrp, render: m('rsrp') },
    { key: 'latency_ms_p50', label: s.metrics.latency_ms, render: m('latency_ms') },
    { key: 'down_kbps_p50', label: s.metrics.down_kbps, render: m('down_kbps') },
    { key: 'up_kbps_p50', label: s.metrics.up_kbps, render: m('up_kbps') },
    { key: 'connected_share_p50', label: s.metrics.connected_share, render: pctFmt },
    { key: 'nr_share_p50', label: s.operators.nrShare, render: pctFmt },
    { key: 'dropouts_per_100km_p50', label: s.operators.dropouts, render: (v) => formatNumber(v, lang, 1) },
  ];
  const name = lang === 'he' ? table.route.name_he : table.route.name_en;
  return (
    <section className="rounded-2xl border border-border" data-testid="operators-table">
      <h2 className="px-5 pt-5 text-lg font-semibold tracking-tight">{name}</h2>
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
              {table.rows.map((r) => {
                const enough = r.rides >= MIN_RIDES;
                return (
                  <tr key={r.network_group} className="border-t border-border">
                    <th scope="row" className="py-2.5 pe-4 text-start font-medium">{s.groups[r.network_group]}</th>
                    <td className="py-2.5 pe-4 tabular-nums">{r.rides}</td>
                    {enough ? cols.map((c) => {
                      const v = r[c.key];
                      return <td key={c.key} className="py-2.5 pe-4"><Num>{typeof v === 'number' ? c.render(v) : '-'}</Num></td>;
                    }) : <td colSpan={cols.length} className="py-2.5 pe-4 text-subtle-foreground">{s.common.notEnough} ({s.common.notEnoughHint})</td>}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
