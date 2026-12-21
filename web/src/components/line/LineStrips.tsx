// One strip per network along the route km axis, with station ticks and tunnel shading.
// Positions use inset-inline-start, so the axis runs right to left on Hebrew pages.
import type { CSSProperties } from 'react';
import { formatMetric, formatNumber } from '../../lib/data/format.ts';
import type { RouteRange, RouteStation, AxisSlot } from '../../lib/data/routeAxis.ts';
import type { Lang, MetricId } from '../../lib/data/types.ts';
import type { Strings } from '../../i18n/index.ts';
import type { GroupStrip } from './useLineViewModel.ts';

interface Props {
  lang: Lang;
  s: Strings;
  metric: MetricId;
  length: number;
  slots: AxisSlot[];
  strips: GroupStrip[];
  stations: RouteStation[];
  tunnels: RouteRange[];
}

const pct = (km: number, length: number) => `${(km / length) * 100}%`;
const at = (km: number, length: number): CSSProperties => ({ insetInlineStart: pct(km, length) });
const span = (a: number, b: number, length: number): CSSProperties => ({ insetInlineStart: pct(a, length), width: pct(b - a, length) });

function tickStep(length: number) {
  return length > 150 ? 25 : length > 60 ? 20 : 10;
}

export function LineStrips({ lang, s, metric, length, slots, strips, stations, tunnels }: Props) {
  const stops = stations.filter((st) => st.is_stop);
  const step = tickStep(length);
  const ticks = Array.from({ length: Math.floor(length / step) + 1 }, (_, i) => i * step);
  const name = (st: RouteStation) => (lang === 'he' ? st.name_he : st.name_en);
  // Station ticks across the strips; stops are darker.
  const ticksOverlay = stations.map((st) => (
    <div key={st.station_id} className={st.is_stop ? 'pointer-events-none absolute inset-y-0 w-px bg-background' : 'pointer-events-none absolute inset-y-0 w-px bg-background/50'} style={at(st.route_km, length)} />
  ));
  const rows = stops.length > 4 ? 3 : 2;
  return (
    <div className="overflow-x-auto" data-testid="line-strips">
      <div className="grid min-w-[760px] grid-cols-[150px_1fr] gap-x-4 pe-6">
        <div />
        <div className="relative" style={{ height: rows * 24 + 8 }} aria-hidden>
          {stops.map((st, i) => {
            // Labels start at their tick; the last one ends at the route end so it stays inside.
            const last = i === stops.length - 1;
            return (
              <div key={st.station_id} className="absolute" style={{ ...(last ? { insetInlineEnd: 0 } : at(st.route_km, length)), top: (i % rows) * 24 }}>
                <span className={`${last ? 'border-e pe-1.5' : 'border-s ps-1.5'} border-foreground/40 text-sm whitespace-nowrap text-muted-foreground`}>{name(st)}</span>
              </div>
            );
          })}
        </div>

        {strips.map((strip) => (
          <div key={strip.group} className="contents">
            <div className="flex h-9 items-center text-sm font-medium">{s.groups[strip.group]}</div>
            <div className="relative my-1 h-7 overflow-hidden rounded-md bg-muted" role="img"
              aria-label={`${s.groups[strip.group]}: ${s.metrics[metric]}`}>
              {slots.map((slot, i) => {
                const c = strip.cells[i];
                const label = `${s.line.stretch(formatNumber(slot.route_km_start, lang), formatNumber(slot.route_km_end, lang))}: `
                  + (c.enough ? `${formatMetric(metric, c.value, lang)}, ${s.common.ridesCount(c.n)}` : s.common.notEnough);
                return (
                  <div key={slot.segment_id + i} title={label}
                    className={c.enough ? 'absolute inset-y-0' : 'hatch absolute inset-y-0'}
                    style={{ ...span(slot.route_km_start, slot.route_km_end, length), background: c.enough ? `var(--color-data-${c.bin})` : undefined }} />
                );
              })}
              {ticksOverlay}
            </div>
          </div>
        ))}

        <div className="flex h-9 items-center text-sm text-muted-foreground">{s.line.tunnel}</div>
        <div className="relative my-1 h-7 rounded-md border border-border">
          {tunnels.map((tn) => <div key={tn.id} className="absolute inset-y-0 bg-foreground/25" style={span(tn.start_km, tn.end_km, length)} />)}
        </div>

        <div />
        <div className="relative mt-2 h-6" aria-hidden>
          {ticks.map((km) => (
            <div key={km} className="absolute flex w-0 justify-center" style={at(km, length)}>
              <span className="text-sm text-subtle-foreground tabular-nums">{formatNumber(km, lang)}</span>
            </div>
          ))}
        </div>
        <div />
        <p className="mt-1 text-sm text-subtle-foreground">{s.line.km}</p>
      </div>
    </div>
  );
}
