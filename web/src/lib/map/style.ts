// Base map style: OpenFreeMap (OpenMapTiles schema, OSM data, free, no key), with labels
// switched to the page language. Any style URL can replace it through PUBLIC_BASEMAP_STYLE.
import type { Lang } from '../data/types.ts';

export const DEFAULT_BASEMAP = 'https://tiles.openfreemap.org/styles/positron';

export function basemapUrl(): string {
  const env = (import.meta as { env?: Record<string, string | undefined> }).env;
  return env?.PUBLIC_BASEMAP_STYLE || DEFAULT_BASEMAP;
}

type Json = Record<string, unknown>;

/** The label expression for a language: the localized name, else the local name. */
export function labelExpression(lang: Lang): unknown[] {
  return lang === 'he'
    ? ['coalesce', ['get', 'name:he'], ['get', 'name']]
    : ['coalesce', ['get', 'name:en'], ['get', 'name_en'], ['get', 'name']];
}

/** Returns a copy of the style whose name labels use the page language. */
export function localizeStyle<T extends Json>(style: T, lang: Lang): T {
  const copy = structuredClone(style) as Json;
  const layers = (copy.layers as Json[] | undefined) ?? [];
  for (const layer of layers) {
    const layout = layer.layout as Json | undefined;
    if (layer.type !== 'symbol' || !layout || !('text-field' in layout)) continue;
    const field = JSON.stringify(layout['text-field']);
    // Only labels that show a place name; route numbers and house numbers stay.
    if (field.includes('"name')) layout['text-field'] = labelExpression(lang);
  }
  return copy as T;
}

/** A style with no tiles, used when the base map cannot be loaded. */
export const BLANK_STYLE = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#fafafa' } }],
};
