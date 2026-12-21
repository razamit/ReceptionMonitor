// A small chart along the ride: a line or dots over the x axis, dropout bands shaded.
// Labels are HTML so they never drop under 14px; the x axis runs right to left in Hebrew.
import { formatNumber } from '../../lib/data/format.ts';
import type { Lang } from '../../lib/data/types.ts';

export interface ChartPoint {
  x: number;
  y: number | null;
}

interface Props {
  title: string;
  points: ChartPoint[];
  xMax: number;
  xLabel: string;
  kind: 'line' | 'dots';
  bands: [number, number][];
  lang: Lang;
  format: (v: number) => string;
  /** Fixed y range; otherwise the data range with some room. */
  yRange?: [number, number];
}

const W = 1000;
const H = 160;

export function RideChart({ title, points, xMax, xLabel, kind, bands, lang, format, yRange }: Props) {
  const ys = points.map((p) => p.y).filter((v): v is number => v !== null);
  if (ys.length === 0) return null;
  const [lo, hi] = yRange ?? [Math.min(...ys), Math.max(...ys)];
  const pad = (hi - lo) * 0.1 || 1;
  const y0 = lo - pad;
  const y1 = hi + pad;
  const rtl = lang === 'he';
  const px = (x: number) => (rtl ? W - (x / xMax) * W : (x / xMax) * W);
  const py = (y: number) => H - ((y - y0) / (y1 - y0)) * H;
  // Break the line where values are missing.
  const paths: string[] = [];
  let cur = '';
  for (const p of points) {
    if (p.y === null) {
      if (cur) paths.push(cur);
      cur = '';
      continue;
    }
    cur += `${cur ? 'L' : 'M'}${px(p.x).toFixed(1)},${py(p.y).toFixed(1)}`;
  }
  if (cur) paths.push(cur);
  const step = xMax > 150 ? 25 : xMax > 60 ? 20 : xMax > 20 ? 10 : 5;
  const ticks = Array.from({ length: Math.floor(xMax / step) + 1 }, (_, i) => i * step);
  return (
    <figure className="space-y-2" data-testid="ride-chart">
      <figcaption className="text-sm font-medium">{title}</figcaption>
      <div className="grid grid-cols-[auto_1fr] gap-x-3">
        <div className="flex flex-col justify-between py-0.5 text-end text-sm text-subtle-foreground tabular-nums" style={{ height: H }}>
          <bdi>{format(hi)}</bdi>
          <bdi>{format(lo)}</bdi>
        </div>
        <div className="relative rounded-lg border border-border bg-surface" style={{ height: H }}>
          <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="absolute inset-0 size-full" aria-hidden>
            {bands.map(([a, b], i) => (
              <rect key={i} x={Math.min(px(a), px(b))} width={Math.max(2, Math.abs(px(b) - px(a)))} y={0} height={H} fill="var(--color-data-none)" opacity={0.25} />
            ))}
            {kind === 'line'
              ? paths.map((d, i) => <path key={i} d={d} fill="none" stroke="var(--color-accent)" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />)
              : points.filter((p) => p.y !== null).map((p, i) => (
                <line key={i} x1={px(p.x)} x2={px(p.x)} y1={py(p.y!)} y2={py(p.y!) + 0.01} stroke="var(--color-accent)" strokeWidth={7} strokeLinecap="round" vectorEffect="non-scaling-stroke" />
              ))}
          </svg>
        </div>
        <div />
        <div className="relative mt-1 h-6" aria-hidden>
          {ticks.map((t) => (
            <div key={t} className="absolute flex w-0 justify-center" style={{ insetInlineStart: `${(t / xMax) * 100}%` }}>
              <span className="text-sm text-subtle-foreground tabular-nums">{formatNumber(t, lang)}</span>
            </div>
          ))}
        </div>
        <div />
        <p className="text-sm text-subtle-foreground">{xLabel}</p>
      </div>
    </figure>
  );
}
