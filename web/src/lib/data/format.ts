// Number formatting for metric values, per language.
import type { Lang, MetricId } from './types.ts';

const locale = (lang: Lang) => (lang === 'he' ? 'he-IL' : 'en-GB');

export function formatNumber(value: number, lang: Lang, digits = 0): string {
  return new Intl.NumberFormat(locale(lang), { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(value);
}

/** Value with its unit, for example "-97 dBm", "84 ms", "12.5 Mbit/s", "96%". */
export function formatMetric(metric: MetricId, value: number | null | undefined, lang: Lang): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '-';
  switch (metric) {
    case 'rsrp':
      return `${formatNumber(value, lang)} dBm`;
    case 'latency_ms':
      return `${formatNumber(value, lang)} ms`;
    case 'down_kbps':
    case 'up_kbps':
      return value >= 1000 ? `${formatNumber(value / 1000, lang, 1)} Mbit/s` : `${formatNumber(value, lang)} kbit/s`;
    case 'connected_share':
      return `${formatNumber(value * 100, lang)}%`;
  }
}

export function formatKm(km: number, lang: Lang): string {
  return `${formatNumber(km, lang, km < 10 ? 1 : 0)} km`;
}

export function formatDuration(seconds: number, lang: Lang): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.round((seconds % 3600) / 60);
  if (lang === 'he') return h > 0 ? `${h} ש׳ ${m} ד׳` : `${m} ד׳`;
  return h > 0 ? `${h} h ${m} min` : `${m} min`;
}
