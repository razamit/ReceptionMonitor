// Colour legend for one metric: five blue steps, best first, plus "not enough data".
import type { ReactNode } from 'react';
import { binRanges } from '../lib/data/metrics.ts';
import { formatMetric } from '../lib/data/format.ts';
import type { Lang, MetricId } from '../lib/data/types.ts';
import type { Strings } from '../i18n/index.ts';

/** A number with its unit, isolated so it reads correctly inside Hebrew text. */
export function Num({ children }: { children: ReactNode }) {
  return <bdi className="tabular-nums">{children}</bdi>;
}

function RangeLabel({ metric, lo, hi, lang }: { metric: MetricId; lo: number | null; hi: number | null; lang: Lang }) {
  const v = (x: number | null) => <Num>{formatMetric(metric, x, lang)}</Num>;
  if (lo === null) return lang === 'he' ? <>פחות מ־{v(hi)}</> : <>below {v(hi)}</>;
  if (hi === null) return lang === 'he' ? <>{v(lo)} ומעלה</> : <>{v(lo)} and up</>;
  return <>{v(lo)} {lang === 'he' ? 'עד' : 'to'} {v(hi)}</>;
}

export function Legend({ metric, lang, s }: { metric: MetricId; lang: Lang; s: Strings }) {
  const ranges = binRanges(metric);
  return (
    <div className="space-y-2" data-testid="legend">
      <p className="text-sm font-medium">{s.metrics[metric]}</p>
      <ul className="space-y-1.5">
        {[...ranges].reverse().map(([lo, hi], i) => (
          <li key={i} className="flex items-center gap-2 text-sm text-muted-foreground">
            <span className="h-3 w-6 shrink-0 rounded-sm" style={{ background: `var(--color-data-${4 - i})` }} aria-hidden />
            <span><RangeLabel metric={metric} lo={lo} hi={hi} lang={lang} /></span>
          </li>
        ))}
        <li className="flex items-center gap-2 text-sm text-muted-foreground">
          <span className="hatch h-3 w-6 shrink-0 rounded-sm border border-border-strong" aria-hidden />
          {s.common.notEnough}
        </li>
      </ul>
      <p className="text-sm text-subtle-foreground">{s.metricHelp[metric]}</p>
    </div>
  );
}
