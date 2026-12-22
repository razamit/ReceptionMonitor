// Base map style: OpenFreeMap (OpenMapTiles schema, OSM data, free, no key), cut down to a
// neutral map (decision 25: no political or region labels, city names at most) with labels
// switched to the page language. Any style URL can replace it through PUBLIC_BASEMAP_STYLE;
// the same cut applies to it.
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

const CITY_FILTER = ['==', ['get', 'class'], 'city'];

/** True for a layer drawn from the OpenMapTiles boundary layer (borders of any kind). */
function isBoundary(layer: Json): boolean {
  return layer['source-layer'] === 'boundary' || /boundary|border|admin/i.test(String(layer.id));
}

/** True for a place label layer whose own filter asks for class city. */
function isCityLabel(layer: Json): boolean {
  if (layer['source-layer'] !== 'place') return false;
  return JSON.stringify(layer.filter ?? null).includes(JSON.stringify(CITY_FILTER));
}

/**
 * Returns a copy of the style with no borders and no labels except city names (decision 25).
 * Every symbol layer goes (country, state, region, disputed, road, water and POI labels),
 * except place labels for class city, whose filter is also pinned to class city so that a
 * changed upstream style cannot widen it. Sources stay, so the OSM attribution stays.
 */
export function neutralizeStyle<T extends Json>(style: T): T {
  const copy = structuredClone(style) as Json;
  const layers = (copy.layers as Json[] | undefined) ?? [];
  copy.layers = layers
    .filter((l) => !isBoundary(l))
    .filter((l) => l.type !== 'symbol' || isCityLabel(l))
    .map((l) => (l.type === 'symbol' ? { ...l, filter: ['all', CITY_FILTER, l.filter ?? true] } : l));
  return copy as T;
}

/** The style the site shows: neutral, with labels in the page language. */
export function prepareStyle<T extends Json>(style: T, lang: Lang): T {
  return localizeStyle(neutralizeStyle(style), lang);
}

/** A style with no tiles, used when the base map cannot be loaded. */
export const BLANK_STYLE = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#fafafa' } }],
};
