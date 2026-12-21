"""A single static HTML map of one geometry version, for the owner to look at once.
Leaflet and the OSM tiles load from the web; the geometry is inside the file."""

from __future__ import annotations

import json
from pathlib import Path

from shapely.geometry import mapping
import numpy as np
import shapely
from shapely.ops import unary_union

from .projection import _TO_WGS, coords_to_wgs, to_wgs
from .writers import ATTRIBUTION, simplify_indices, station_records

CORRIDOR_M = 100.0
PALETTE = ["#2563EB", "#0F766E", "#B45309", "#7C3AED", "#BE123C", "#4D7C0F",
           "#0369A1", "#A21CAF", "#C2410C", "#15803D", "#1D4ED8", "#9F1239",
           "#047857", "#6D28D9", "#B91C1C", "#0E7490"]


def _ll(coords, digits=5):
    return [[round(lat, digits), round(lon, digits)] for lon, lat in coords_to_wgs(coords)]


def _piece(ref, a, b):
    return _ll(list(ref.piece(a, b).simplify(2).coords))


def preview_data(s1, s2, version: str) -> dict:
    lines, tunnels, bridges, zones = [], [], [], []
    for i, ln in enumerate(s2.lines):
        ref = s2.refs[ln["id"]]
        idx = simplify_indices(ref)
        lines.append({"id": ln["id"], "he": ln["name_he"], "en": ln["name_en"],
                      "km": round(ref.length_m / 1000, 2), "color": PALETTE[i % len(PALETTE)],
                      "pts": _ll([ref.coords[j] for j in idx])})
        for a, b in s2.tunnels[ln["id"]]:
            tunnels.append({"line": ln["id"], "from": round(a / 1000, 3), "to": round(b / 1000, 3),
                            "len": round(b - a), "pts": _piece(ref, a, b),
                            "portals": [list(reversed(to_wgs(*ref.point_at(m)))) for m in (a, b)]})
        for a, b in s2.bridges[ln["id"]]:
            if b - a >= 100:
                bridges.append({"line": ln["id"], "len": round(b - a), "pts": _piece(ref, a, b)})
    for rec in s2.stations_on_lines:
        ref = s2.refs[rec["line_id"]]
        zones.append({"station": rec["station_id"], "line": rec["line_id"],
                      "clipped": rec["zone_clipped"],
                      "zone": _piece(ref, *rec["zone_m"]),
                      "platform": _piece(ref, *rec["platform_m"])})
    corridor = unary_union([r.geom.buffer(CORRIDOR_M, quad_segs=4) for r in s2.refs.values()])
    corridor = corridor.simplify(5)
    def _to_latlon(xy):
        lon, lat = _TO_WGS.transform(xy[:, 0], xy[:, 1])
        return np.column_stack([lat, lon])

    corridor_wgs = shapely.transform(corridor, _to_latlon)
    stations = [{"id": st["station_id"], "he": st["name_he"], "en": st["name_en"],
                 "underground": st["underground"], "at": [st["lonlat"][1], st["lonlat"][0]],
                 "lines": [f"{r['line_id']} km {r['km']}" for r in st["lines"]]}
                for st in station_records(s1, s2)]
    segticks = []
    for seg in s2.segments:
        x, y = seg["geom_itm"][0]
        lon, lat = to_wgs(x, y)
        segticks.append([round(lat, 5), round(lon, 5), seg["segment_id"]])
    return {"version": version, "source": s1.osm["source"], "lines": lines,
            "tunnels": tunnels, "bridges": bridges, "zones": zones, "stations": stations,
            "segments": segticks, "corridor": mapping(corridor_wgs),
            "routes": [{"id": r["id"], "he": r["name_he"], "km": r["length_km"],
                        "parts": r["parts"]} for r in s2.routes]}


TEMPLATE = """<!doctype html>
<html lang="he" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ReceptionMonitor: גאומטריית מסילות __VERSION__</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Heebo:wght@400;600&family=Inter:wght@400;600&display=swap">
<style>
  html, body { margin: 0; height: 100%; font-family: Heebo, Inter, system-ui, sans-serif; font-size: 15px; color: #111827; }
  #map { position: absolute; inset: 0 360px 0 0; }
  #side { position: absolute; top: 0; right: 0; bottom: 0; width: 360px; overflow-y: auto;
          background: #fff; border-left: 1px solid #E5E7EB; padding: 20px; box-sizing: border-box; }
  h1 { font-size: 19px; margin: 0 0 4px; font-weight: 600; }
  h2 { font-size: 15px; margin: 20px 0 8px; font-weight: 600; }
  .muted { color: #6B7280; font-size: 14px; }
  .ltr { direction: ltr; unicode-bidi: embed; }
  label { display: block; margin: 6px 0; cursor: pointer; }
  table { border-collapse: collapse; width: 100%; font-size: 14px; }
  td { padding: 3px 4px; border-bottom: 1px solid #F3F4F6; }
  .sw { display: inline-block; width: 12px; height: 4px; border-radius: 2px; vertical-align: middle; }
  @media (max-width: 800px) { #map { inset: 0 0 45% 0; } #side { top: 55%; width: 100%; border-left: 0; border-top: 1px solid #E5E7EB; } }
</style>
</head>
<body>
<div id="map"></div>
<div id="side">
  <h1>גאומטריית מסילות, גרסה <span class="ltr">__VERSION__</span></h1>
  <div class="muted">מקור: OpenStreetMap, נכון ל־<span class="ltr" id="ts"></span>. © OpenStreetMap contributors, ODbL.</div>
  <h2>שכבות</h2>
  <label><input type="checkbox" id="l-corridor" checked> רצועה של 100 מ' סביב קו המרכז (F2). כבישים בתוכה נראים במפה</label>
  <label><input type="checkbox" id="l-tunnels" checked> מנהרות ופורטלים</label>
  <label><input type="checkbox" id="l-bridges" checked> גשרים מעל 100 מ'</label>
  <label><input type="checkbox" id="l-zones" checked> אזורי תחנה (רציף ועוד 300 מ' לכל צד)</label>
  <label><input type="checkbox" id="l-stations" checked> תחנות</label>
  <label><input type="checkbox" id="l-segments"> גבולות מקטעים של 1 ק"מ</label>
  <h2>קווים</h2>
  <table id="lines"></table>
  <h2>מסלולים</h2>
  <table id="routes"></table>
  <h2>מנהרות מעל 500 מ'</h2>
  <table id="tunnels"></table>
</div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const D = __DATA__;
document.getElementById('ts').textContent = D.source.replication_timestamp;
const map = L.map('map', { preferCanvas: true }).setView([32.0, 34.95], 9);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' }).addTo(map);
const groups = {};
function group(name) { return groups[name] = groups[name] || L.layerGroup().addTo(map); }
const corridor = L.geoJSON(D.corridor, { coordsToLatLng: c => L.latLng(c[0], c[1]),
  style: { color: '#2563EB', weight: 0.5, fillColor: '#2563EB', fillOpacity: 0.08 } });
group('corridor').addLayer(corridor);
const byLine = {};
for (const ln of D.lines) {
  byLine[ln.id] = ln;
  L.polyline(ln.pts, { color: ln.color, weight: 3 }).bindTooltip(ln.id + ' · ' + ln.he + ' · ' + ln.km + ' km').addTo(map);
}
for (const t of D.tunnels) {
  L.polyline(t.pts, { color: '#111827', weight: 6, opacity: 0.55, dashArray: '6 4' })
    .bindTooltip('tunnel ' + t.line + ' km ' + t.from + ' to ' + t.to + ' (' + t.len + ' m)').addTo(group('tunnels'));
  for (const p of t.portals) L.circleMarker(p, { radius: 3, color: '#111827', weight: 1, fillOpacity: 1 }).addTo(group('tunnels'));
}
for (const b of D.bridges) {
  L.polyline(b.pts, { color: '#D97706', weight: 6, opacity: 0.7 }).bindTooltip('bridge ' + b.line + ' (' + b.len + ' m)').addTo(group('bridges'));
}
for (const z of D.zones) {
  L.polyline(z.zone, { color: z.clipped ? '#DC2626' : '#2563EB', weight: 12, opacity: 0.25 })
    .bindTooltip('zone ' + z.station + ' on ' + z.line + (z.clipped ? ' (clipped)' : '')).addTo(group('zones'));
  L.polyline(z.platform, { color: '#2563EB', weight: 12, opacity: 0.45 }).addTo(group('zones'));
}
for (const s of D.stations) {
  L.circleMarker(s.at, { radius: 5, color: '#111827', weight: 1.5, fillColor: s.underground ? '#111827' : '#fff', fillOpacity: 1 })
    .bindPopup('<b>' + s.he + '</b><br><span class="ltr">' + (s.en || '') + '<br>' + s.id + (s.underground ? '<br>underground' : '') + '<br>' + s.lines.join('<br>') + '</span>')
    .addTo(group('stations'));
}
const seg = L.layerGroup();
for (const t of D.segments) L.circleMarker([t[0], t[1]], { radius: 2, color: '#6B7280', weight: 1 }).bindTooltip(t[2]).addTo(seg);
groups.segments = seg;
for (const [name, id] of [['corridor','l-corridor'],['tunnels','l-tunnels'],['bridges','l-bridges'],['zones','l-zones'],['stations','l-stations'],['segments','l-segments']]) {
  document.getElementById(id).addEventListener('change', e => e.target.checked ? groups[name].addTo(map) : map.removeLayer(groups[name]));
}
const lt = document.getElementById('lines');
for (const ln of D.lines) lt.insertAdjacentHTML('beforeend', '<tr><td><span class="sw" style="background:' + ln.color + '"></span></td><td class="ltr">' + ln.id + '</td><td>' + ln.he + '</td><td class="ltr">' + ln.km + ' km</td></tr>');
const rt = document.getElementById('routes');
for (const r of D.routes) rt.insertAdjacentHTML('beforeend', '<tr><td>' + r.he + '</td><td class="ltr">' + r.km + ' km</td><td class="ltr">' + r.parts.map(p => p.line_id).join(' > ') + '</td></tr>');
const tt = document.getElementById('tunnels');
for (const t of D.tunnels.filter(t => t.len >= 500)) tt.insertAdjacentHTML('beforeend', '<tr><td class="ltr">' + t.line + '</td><td class="ltr">km ' + t.from + ' to ' + t.to + '</td><td class="ltr">' + t.len + ' m</td></tr>');
</script>
</body>
</html>
"""


def write_preview(s1, s2, out: Path, version: str) -> int:
    data = json.dumps(preview_data(s1, s2, version), ensure_ascii=False, separators=(",", ":"))
    html = TEMPLATE.replace("__VERSION__", version).replace("__DATA__", data)
    out.write_text(html)
    return len(html.encode())
