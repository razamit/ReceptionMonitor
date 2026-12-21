-- ReceptionMonitor W05: import of one W02 geometry version (plan section 6).
--
-- Called only from generated migrations (supabase/scripts/gen_data_migrations.py), which
-- pass the W02 files as JSON after checking their SHA-256 against manifest.json.
-- The function checks the result against the manifest counts and the W02 chainage and
-- raises when anything differs, so a bad import never commits.
-- EXECUTE is revoked from everyone; only the migration owner calls it.

create function app.import_geometry(
  p_manifest jsonb,
  p_lines jsonb,
  p_segments jsonb,
  p_stations jsonb,
  p_junctions jsonb,
  p_routes jsonb,
  p_underground jsonb
) returns void
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_version text := p_manifest->>'geom_version';
  v_count bigint;
  v_bad bigint;
begin
  if v_version is null then
    raise exception 'manifest has no geom_version';
  end if;

  insert into app.geom_versions (geom_version, source_url, replication_timestamp, license,
    attribution, counts, params, file_sha256, notes)
  values (
    v_version,
    p_manifest->'source'->>'url',
    (p_manifest->'source'->>'replication_timestamp')::timestamptz,
    p_manifest->>'license',
    p_manifest->>'attribution',
    p_manifest->'counts',
    p_manifest->'params',
    p_manifest->'sha256',
    coalesce(array(select jsonb_array_elements_text(p_manifest->'notes')), '{}')
  );

  -- Lines and their full resolution centerlines.
  insert into app.lines (geom_version, line_id, name_en, name_he, length_km)
  select v_version, f->'properties'->>'line_id', f->'properties'->>'name_en',
         f->'properties'->>'name_he', (f->'properties'->>'length_km')::double precision
  from jsonb_array_elements(p_lines->'features') f;

  insert into app.track (geom_version, line_id, geom, geom_4326, bridges_km)
  select v_version, f->'properties'->>'line_id',
    (select extensions.st_setsrid(extensions.st_makeline(array_agg(
              extensions.st_makepointm(
                extensions.st_x(extensions.st_transform(extensions.st_setsrid(extensions.st_makepoint(
                  (c.pt->>0)::double precision, (c.pt->>1)::double precision), 4326), 2039)),
                extensions.st_y(extensions.st_transform(extensions.st_setsrid(extensions.st_makepoint(
                  (c.pt->>0)::double precision, (c.pt->>1)::double precision), 4326), 2039)),
                (f->'properties'->'chainage_m'->>(c.ord::int - 1))::double precision)
              order by c.ord)), 2039)
       from jsonb_array_elements(f->'geometry'->'coordinates') with ordinality c(pt, ord)),
    extensions.st_setsrid(extensions.st_geomfromgeojson(f->'geometry'), 4326),
    coalesce(f->'properties'->'bridges_km', '[]'::jsonb)
  from jsonb_array_elements(p_lines->'features') f;

  insert into app.tunnels (geom_version, tunnel_id, line_id, km_start, km_end, length_m, portals)
  select v_version, t->>'id', f->'properties'->>'line_id', (t->>'km_start')::double precision,
         (t->>'km_end')::double precision, (t->>'length_m')::double precision, t->'portals'
  from jsonb_array_elements(p_lines->'features') f,
       jsonb_array_elements(f->'properties'->'tunnels') t;

  insert into app.segments (geom_version, segment_id, line_id, km_start, km_end, length_m,
    tunnel_share, geom_4326)
  select v_version, f->'properties'->>'segment_id', f->'properties'->>'line_id',
         (f->'properties'->>'km_start')::double precision,
         (f->'properties'->>'km_end')::double precision,
         (f->'properties'->>'length_m')::double precision,
         (f->'properties'->>'tunnel_share')::double precision,
         extensions.st_setsrid(extensions.st_geomfromgeojson(f->'geometry'), 4326)
  from jsonb_array_elements(p_segments->'features') f;

  insert into app.stations (geom_version, station_id, name_he, name_en, name_ar, osm,
    underground, geom_4326)
  select v_version, f->'properties'->>'station_id', f->'properties'->>'name_he',
         f->'properties'->>'name_en', f->'properties'->>'name_ar', f->'properties'->>'osm',
         (f->'properties'->>'underground')::boolean,
         extensions.st_setsrid(extensions.st_geomfromgeojson(f->'geometry'), 4326)
  from jsonb_array_elements(p_stations->'features') f;

  insert into app.station_lines (geom_version, station_id, line_id, km, offset_m,
    platform_km_start, platform_km_end, platform_source, zone_km_start, zone_km_end,
    zone_clipped, osm_tunnel_at_station)
  select v_version, f->'properties'->>'station_id', l->>'line_id',
         (l->>'km')::double precision, (l->>'offset_m')::double precision,
         (l->'platform_km'->>0)::double precision, (l->'platform_km'->>1)::double precision,
         l->>'platform_source',
         (l->'zone_km'->>0)::double precision, (l->'zone_km'->>1)::double precision,
         (l->>'zone_clipped')::boolean, (l->>'osm_tunnel_at_station')::boolean
  from jsonb_array_elements(p_stations->'features') f,
       jsonb_array_elements(f->'properties'->'lines') l;

  insert into app.junctions (geom_version, line_id, km, other_line_id, other_km, gap_m)
  select v_version, j->>'line_id', (j->>'km')::double precision, j->>'other_line_id',
         (j->>'other_km')::double precision, (j->>'gap_m')::double precision
  from jsonb_array_elements(p_junctions) j;

  insert into app.routes (geom_version, route_id, name_en, name_he, stops, length_km,
    nodes_off_lines)
  select v_version, r->>'id', r->>'name_en', r->>'name_he',
         array(select jsonb_array_elements_text(r->'stops')),
         (r->>'length_km')::double precision, (r->>'nodes_off_lines')::integer
  from jsonb_array_elements(p_routes) r;

  insert into app.route_parts (geom_version, route_id, part_idx, line_id, km_from, km_to)
  select v_version, r->>'id', (p.ord - 1)::smallint, p.part->>'line_id',
         (p.part->>'km_from')::double precision, (p.part->>'km_to')::double precision
  from jsonb_array_elements(p_routes) r,
       jsonb_array_elements(r->'parts') with ordinality p(part, ord);

  insert into app.underground_reach (geom_version, station_id, line_id, direction,
    first_portal_m, reach_m, open_m_within_reach, available_m)
  select v_version, u->>'station_id', u->>'line_id', d->>'direction',
         (d->>'first_portal_m')::double precision, (d->>'reach_m')::double precision,
         (d->>'open_m_within_reach')::double precision, (d->>'available_m')::double precision
  from jsonb_array_elements(p_underground) u,
       jsonb_array_elements(u->'directions') d;

  -- Counts must equal the manifest.
  select count(*) into v_count from app.lines where geom_version = v_version;
  if v_count <> (p_manifest->'counts'->>'lines')::bigint then
    raise exception 'line count % differs from manifest', v_count;
  end if;
  select count(*) into v_count from app.segments where geom_version = v_version;
  if v_count <> (p_manifest->'counts'->>'segments')::bigint then
    raise exception 'segment count % differs from manifest', v_count;
  end if;
  select count(*) into v_count from app.stations where geom_version = v_version;
  if v_count <> (p_manifest->'counts'->>'stations')::bigint then
    raise exception 'station count % differs from manifest', v_count;
  end if;
  select count(*) into v_count from app.tunnels where geom_version = v_version;
  if v_count <> (p_manifest->'counts'->>'tunnels')::bigint then
    raise exception 'tunnel count % differs from manifest', v_count;
  end if;
  select count(*) into v_count from app.routes where geom_version = v_version;
  if v_count <> (p_manifest->'counts'->>'routes')::bigint then
    raise exception 'route count % differs from manifest', v_count;
  end if;

  -- The chainage of each line must match its EPSG:2039 length here and the stated
  -- length_km: W02 measured in the same grid, so they agree to well under a metre.
  select count(*) into v_bad
  from app.track t join app.lines l using (geom_version, line_id)
  where t.geom_version = v_version
    and (abs(extensions.st_m(extensions.st_endpoint(t.geom)) - extensions.st_length(t.geom)) > 1.0
      or abs(extensions.st_m(extensions.st_endpoint(t.geom)) - l.length_km * 1000) > 1.0
      or extensions.st_m(extensions.st_startpoint(t.geom)) is distinct from 0);
  if v_bad > 0 then
    raise exception '% lines have chainage that does not match their length', v_bad;
  end if;

  -- Station positions lie on their lines.
  select count(*) into v_bad
  from app.station_lines s join app.lines l using (geom_version, line_id)
  where s.geom_version = v_version and (s.km < 0 or s.km > l.length_km + 0.001);
  if v_bad > 0 then
    raise exception '% station positions lie outside their line', v_bad;
  end if;
end;
$$;

revoke all on function app.import_geometry(jsonb, jsonb, jsonb, jsonb, jsonb, jsonb, jsonb)
  from public, anon, authenticated, service_role;
comment on function app.import_geometry(jsonb, jsonb, jsonb, jsonb, jsonb, jsonb, jsonb) is
  'Imports one W02 geometry version and checks it. Migration owner only.';
