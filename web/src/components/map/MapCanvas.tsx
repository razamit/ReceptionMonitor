// The MapLibre map. Draws segments by colour bin and reports taps; holds no data logic.
import { useEffect, useRef, useState } from 'react';
import 'maplibre-gl/dist/maplibre-gl.css';
// The worker is a self-contained module file; Vite copies it and gives its URL.
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';
import type { Map as MlMap, GeoJSONSource, MapLayerMouseEvent } from 'maplibre-gl';
import { BLANK_STYLE, basemapUrl, localizeStyle } from '../../lib/map/style.ts';
import { dataColors, token } from '../tokens.ts';
import type { MapSegmentProps } from '../../lib/map/features.ts';
import type { FeatureCollection, Lang } from '../../lib/data/types.ts';

interface Props {
  lang: Lang;
  segments: FeatureCollection<MapSegmentProps> | null;
  stations: FeatureCollection<{ station_id: string; label: string }> | null;
  selected: string | null;
  onSelect: (id: string | null) => void;
  railAttribution: string;
  noMapText: string;
}

const ISRAEL_RAIL: [[number, number], [number, number]] = [[34.45, 30.95], [35.6, 33.05]];
const SEG_LAYERS = ['seg-data', 'seg-none'];

async function loadStyle(lang: Lang): Promise<Record<string, unknown>> {
  try {
    const res = await fetch(basemapUrl());
    if (!res.ok) throw new Error(String(res.status));
    return localizeStyle(await res.json(), lang);
  } catch (e) {
    console.warn('base map style not loaded, using a blank map', e);
    return BLANK_STYLE;
  }
}

function addLayers(map: MlMap, glyphFont: string[] | null) {
  const colors = dataColors();
  map.addSource('segments', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
  map.addSource('stations', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
  const widthPlus = (d: number) => ['interpolate', ['linear'], ['zoom'], 7, 3 + d, 11, 6 + d, 14, 9 + d];
  const width = widthPlus(0);
  map.addLayer({ id: 'seg-selected', type: 'line', source: 'segments', filter: ['==', ['get', 'segment_id'], ''],
    layout: { 'line-cap': 'round' }, paint: { 'line-color': token('--color-foreground'), 'line-width': widthPlus(5) as never } });
  map.addLayer({ id: 'seg-casing', type: 'line', source: 'segments',
    layout: { 'line-cap': 'round' }, paint: { 'line-color': token('--color-background'), 'line-width': widthPlus(2) as never } });
  map.addLayer({ id: 'seg-none', type: 'line', source: 'segments', filter: ['<', ['get', 'bin'], 0],
    paint: { 'line-color': token('--color-data-none'), 'line-width': width as never, 'line-dasharray': [1, 1.2] } });
  map.addLayer({ id: 'seg-data', type: 'line', source: 'segments', filter: ['>=', ['get', 'bin'], 0],
    layout: { 'line-cap': 'butt' },
    paint: { 'line-color': ['match', ['get', 'bin'], 0, colors[0], 1, colors[1], 2, colors[2], 3, colors[3], colors[4]], 'line-width': width as never } });
  map.addLayer({ id: 'stations', type: 'circle', source: 'stations', minzoom: 8,
    paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 8, 2.5, 13, 5] as never, 'circle-color': token('--color-background'),
      'circle-stroke-color': token('--color-foreground'), 'circle-stroke-width': 1.5 } });
  if (glyphFont) {
    map.addLayer({ id: 'station-labels', type: 'symbol', source: 'stations', minzoom: 10,
      layout: { 'text-field': ['get', 'label'], 'text-font': glyphFont, 'text-size': 14, 'text-offset': [0, 1.1], 'text-anchor': 'top' },
      paint: { 'text-color': token('--color-foreground'), 'text-halo-color': token('--color-background'), 'text-halo-width': 1.5 } });
  }
}

function firstFont(style: Record<string, unknown>): string[] | null {
  if (!style.glyphs) return null;
  for (const l of (style.layers as { type: string; layout?: Record<string, unknown> }[]) ?? []) {
    const f = l.layout?.['text-font'];
    if (l.type === 'symbol' && Array.isArray(f) && f.every((x) => typeof x === 'string')) return f as string[];
  }
  return null;
}

export function MapCanvas({ lang, segments, stations, selected, onSelect, railAttribution, noMapText }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MlMap | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const selectRef = useRef(onSelect);
  selectRef.current = onSelect;

  useEffect(() => {
    let map: MlMap | null = null;
    let cancelled = false;
    (async () => {
      const [maplibregl, style] = await Promise.all([import('maplibre-gl'), loadStyle(lang)]);
      if (cancelled || !box.current) return;
      maplibregl.setWorkerUrl(workerUrl);
      try {
        map = new maplibregl.Map({
          container: box.current,
          style: style as never,
          bounds: ISRAEL_RAIL,
          fitBoundsOptions: { padding: 24 },
          // The base map style carries its own credits; the rail credit is ours.
          attributionControl: { compact: false, customAttribution: railAttribution },
          cooperativeGestures: false,
        });
      } catch (e) {
        console.warn('map could not start', e);
        setFailed(true);
        return;
      }
      mapRef.current = map;
      // Lets the smoke test find a segment on screen; not used by the page.
      (box.current as HTMLDivElement & { rmMap?: MlMap }).rmMap = map;
      map.addControl(new maplibregl.NavigationControl({ showCompass: false }), lang === 'he' ? 'top-left' : 'top-right');
      // Tile or style errors are logged quietly; the data layers keep working.
      map.on('error', (e) => console.warn('map error', e.error?.message ?? e));
      map.on('load', () => {
        if (!map) return;
        addLayers(map, firstFont(style));
        for (const id of SEG_LAYERS) {
          map.on('click', id, (e: MapLayerMouseEvent) => selectRef.current(String(e.features?.[0]?.properties?.segment_id ?? '') || null));
          map.on('mouseenter', id, () => { map!.getCanvas().style.cursor = 'pointer'; });
          map.on('mouseleave', id, () => { map!.getCanvas().style.cursor = ''; });
        }
        setLoaded(true);
      });
    })();
    return () => {
      cancelled = true;
      map?.remove();
      mapRef.current = null;
    };
  }, [lang, railAttribution]);

  useEffect(() => {
    const map = mapRef.current;
    if (!loaded || !map || !segments) return;
    (map.getSource('segments') as GeoJSONSource).setData(segments as never);
  }, [loaded, segments]);

  useEffect(() => {
    const map = mapRef.current;
    if (!loaded || !map || !stations) return;
    (map.getSource('stations') as GeoJSONSource).setData(stations as never);
  }, [loaded, stations]);

  useEffect(() => {
    const map = mapRef.current;
    if (!loaded || !map) return;
    map.setFilter('seg-selected', ['==', ['get', 'segment_id'], selected ?? '']);
  }, [loaded, selected]);

  return (
    <div className="relative h-[60vh] min-h-[420px] w-full overflow-hidden rounded-2xl border border-border bg-surface lg:h-[calc(100vh-220px)]">
      <div ref={box} className="h-full w-full" data-testid="map" data-loaded={loaded ? 'true' : 'false'} />
      {failed ? <p className="absolute inset-0 flex items-center justify-center p-6 text-sm text-muted-foreground">{noMapText}</p> : null}
    </div>
  );
}
