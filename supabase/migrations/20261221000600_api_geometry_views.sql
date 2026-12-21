-- ReceptionMonitor W05: public geometry views in schema api (plan section 2).
--
-- The views run with their owner's rights (security_invoker off), so the role exporter
-- reads them without any privilege on schema app. The ride views (rides_public,
-- ride_segments_public, samples_public, segment_stats_public, field_stats_public,
-- deletions_public) are W24's, built with the section 4 public rules and their tests.
-- Geometry is ODbL: "© OpenStreetMap contributors".

create view api.geom_versions_public as
select geom_version, source_url, replication_timestamp, license, attribution, counts, notes
from app.geom_versions;

create view api.lines_public as
select l.geom_version, l.line_id, l.name_en, l.name_he, l.length_km, t.bridges_km,
       extensions.st_asgeojson(t.geom_4326, 7) as geojson
from app.lines l join app.track t using (geom_version, line_id);

create view api.tunnels_public as
select geom_version, tunnel_id, line_id, km_start, km_end, length_m, portals
from app.tunnels;

create view api.segments_public as
select geom_version, segment_id, line_id, km_start, km_end, length_m, tunnel_share,
       extensions.st_asgeojson(geom_4326, 7) as geojson
from app.segments;

create view api.stations_public as
select geom_version, station_id, name_he, name_en, name_ar, osm, underground,
       extensions.st_asgeojson(geom_4326, 7) as geojson
from app.stations;

create view api.station_lines_public as
select geom_version, station_id, line_id, km, platform_km_start, platform_km_end,
       zone_km_start, zone_km_end, zone_clipped
from app.station_lines;

create view api.routes_public as
select geom_version, route_id, name_en, name_he, stops, length_km
from app.routes;

create view api.route_parts_public as
select geom_version, route_id, part_idx, line_id, km_from, km_to
from app.route_parts;
