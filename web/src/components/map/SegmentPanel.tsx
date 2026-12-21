// All networks side by side on the tapped segment.
import { X } from 'lucide-react';
import { formatMetric } from '../../lib/data/format.ts';
import { Num } from '../Legend.tsx';
import { MAP_METRICS } from '../../lib/data/metrics.ts';
import type { MapViewModel } from './useMapViewModel.ts';
import type { Strings } from '../../i18n/index.ts';
import type { Lang } from '../../lib/data/types.ts';

export function SegmentPanel({ vm, s, lang }: { vm: MapViewModel; s: Strings; lang: Lang }) {
  const sel = vm.selection;
  if (!sel) return <p className="text-sm text-muted-foreground">{s.map.tapHint}</p>;
  const lineName = sel.line ? (lang === 'he' ? sel.line.name_he : sel.line.name_en) : sel.segment.line_id;
  return (
    <section aria-live="polite" data-testid="segment-panel" className="space-y-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold">{s.map.compareTitle}</h2>
          <p className="text-sm text-muted-foreground">
            {lineName}, {s.line.stretch(String(sel.segment.km_start), String(sel.segment.km_end))}
          </p>
        </div>
        <button type="button" onClick={() => vm.select(null)} aria-label={s.common.close}
          className="rounded-md p-1 text-subtle-foreground transition-colors hover:bg-muted hover:text-foreground">
          <X aria-hidden className="size-4" />
        </button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-start text-muted-foreground">
              <th scope="col" className="py-1.5 pe-3 text-start font-medium">{s.common.network}</th>
              {MAP_METRICS.map((m) => <th key={m} scope="col" className="py-1.5 pe-3 text-start font-medium">{s.metrics[m]}</th>)}
            </tr>
          </thead>
          <tbody>
            {sel.rows.map((r) => (
              <tr key={r.network_group} className="border-t border-border">
                <th scope="row" className="py-2 pe-3 text-start font-medium">
                  {s.groups[r.network_group]}
                  <span className="block font-normal text-subtle-foreground">{s.common.ridesCount(r.rides)}</span>
                </th>
                {MAP_METRICS.map((m) => {
                  const c = r.cells[m];
                  return (
                    <td key={m} className="py-2 pe-3 align-top tabular-nums">
                      {c.enough ? (
                        <span className="flex items-center gap-1.5">
                          <span aria-hidden className="size-2.5 rounded-sm" style={{ background: `var(--color-data-${c.bin})` }} />
                          <Num>{formatMetric(m, c.value, lang)}</Num>
                        </span>
                      ) : <span className="text-subtle-foreground">{s.common.notEnough}</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
