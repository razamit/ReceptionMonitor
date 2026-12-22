-- ReceptionMonitor W06: the server re-check follows the W04 fix round of the privacy
-- filter (schema/privacy/SPEC.md, "Changes in the W04 fix round"; docs/reports/W04.md,
-- "Changes the platform filters must follow").
--
-- What the server can see of each change, and what it now checks:
-- - F2 (a fix more than 100 m plus accuracy from every track is off, also above a
--   tunnel): off fixes never become samples, so nothing reaches the server. C1 (every
--   point within 10 m of the track) is unchanged.
-- - F6 with F7 (the 300 m rule also when F7 sets the end or start station): every ride
--   now meets C3, which already measures both ends with no F7 exception. Unchanged.
-- - F7 (extend only while the rider still moves at 8 m/s or more, and never through
--   another station's zone): new checks on the extrapolated samples, below. A failure is
--   C3, the check that a ride starts and ends at a station.
--
-- The F7 checks, for each end of a ride with a run of extrapolated samples:
-- 1. Extrapolated samples form only the leading and the trailing run (invariant 4: one
--    ride is one leg, and its F7 ticks lie before its first on fix or after its last).
-- 2. F, the gps sample next to the run, exists. Its speed_mps is at least
--    f4_min_speed_mps; when the phone sent none (missing speed), the speed derived from
--    the previous gps sample, going inward, may not be clearly below it: the server
--    rejects only when (track step + tolerance) / (offset difference - 1) is below
--    f4_min_speed_mps. The slack covers 5 decimal rounding (under 1 m per point), the
--    phone's simplified bundle and floored offsets (the true time is more than the
--    difference minus 1 s), so a ride the phone filter kept is not refused. At 5 s ticks
--    it still refuses anything under 22 m in 5 s (4.4 m/s), such as a walk.
-- 3. The run spans at most f7_max_extension_s + 1 s from F (D and tau are capped there).
-- 4. Neither F nor any sample of the run lies inside the zone of a station other than
--    the ride's end station (start station for the leading run), counting only points
--    more than the tolerance inside the zone.
-- The tolerance is c1_max_track_distance_m. The checks are necessary conditions of F7:
-- the server does not see the leg's moving groups, its off fixes or its last moving fix
-- G, so it cannot re-run F7 itself.

insert into app.config (key, value, note) values
  ('filter_recheck', $rm_json${"f4_min_speed_mps":8,"f7_max_extension_s":1200}$rm_json$::jsonb,
   'params.json filter values the server re-check uses (W06 F7 checks)')
on conflict (key) do update set value = excluded.value, note = excluded.note;

-- The samples of a ride as the re-check and the soft checks read them.
create or replace function app.ride_samples_json(p_ride_id uuid) returns jsonb
language sql stable set search_path = ''
as $$
  select coalesce(jsonb_agg(jsonb_strip_nulls(jsonb_build_object(
           't_offset_s', s.t_offset_s, 'lat', s.lat, 'lon', s.lon, 'asn_group', s.asn_group,
           'loc_source', s.loc_source, 'speed_mps', s.speed_mps)) order by s.seq, s.pos), '[]')
  from app.samples s where s.ride_id = p_ride_id
$$;

-- Points of a geometry version that lie more than p_tol_m inside a zone of a station
-- other than p_station_id. True when any does.
create function app.in_other_zone(p_geom_version text, p_points jsonb, p_station_id text,
  p_tol_m double precision) returns boolean
language sql stable set search_path = ''
as $$
  select exists (
    select 1
    from jsonb_array_elements(p_points) e(v),
         lateral app.track_nearest(p_geom_version, (e.v->>'lat')::double precision,
                                   (e.v->>'lon')::double precision) n,
         app.station_lines sl
    where sl.geom_version = p_geom_version
      and sl.station_id is distinct from p_station_id
      and sl.line_id = n.line_id
      and n.m >= sl.zone_km_start * 1000 + p_tol_m
      and n.m <= sl.zone_km_end * 1000 - p_tol_m)
$$;

-- F7 checks 2 to 4 at one end of a ride (p_end: the trailing run, else the leading one).
-- True when the end has no extrapolated run or the run passes.
create function app.filter_recheck_f7(p_geom_version text, p_samples jsonb, p_end boolean,
  p_station_id text) returns boolean
language plpgsql stable set search_path = ''
as $$
declare
  sc jsonb := (select c.value from app.config c where c.key = 'server_checks');
  fr jsonb := (select c.value from app.config c where c.key = 'filter_recheck');
  tol double precision := (sc->>'c1_max_track_distance_m')::double precision;
  vmin double precision := (fr->>'f4_min_speed_mps')::double precision;
  n int := jsonb_array_length(p_samples);
  inward int := case when p_end then -1 else 1 end;
  outer_i int := case when p_end then n - 1 else 0 end;
  fi int := outer_i;
  j int;
  f jsonb;
  p jsonb;
  a record;
  b record;
  step double precision;
  dt int;
  run jsonb;
begin
  while fi >= 0 and fi < n and p_samples->fi->>'loc_source' = 'extrapolated' loop
    fi := fi + inward;
  end loop;
  if fi = outer_i then
    return true;
  end if;
  if fi < 0 or fi >= n or p_samples->fi->>'loc_source' <> 'gps' then
    return false;
  end if;
  f := p_samples->fi;
  if f ? 'speed_mps' then
    if (f->>'speed_mps')::double precision < vmin then
      return false;
    end if;
  else
    j := fi + inward;
    while j >= 0 and j < n and p_samples->j->>'loc_source' <> 'gps' loop
      j := j + inward;
    end loop;
    if j >= 0 and j < n then
      p := p_samples->j;
      dt := abs((f->>'t_offset_s')::int - (p->>'t_offset_s')::int);
      select * into a from app.track_nearest(p_geom_version, (f->>'lat')::double precision,
                                             (f->>'lon')::double precision);
      select * into b from app.track_nearest(p_geom_version, (p->>'lat')::double precision,
                                             (p->>'lon')::double precision);
      step := app.track_step(p_geom_version, a.line_id, a.m, b.line_id, b.m);
      if dt > 1 and step is not null and (step + tol) / (dt - 1) < vmin then
        return false;
      end if;
    end if;
  end if;
  if abs((p_samples->outer_i->>'t_offset_s')::int - (f->>'t_offset_s')::int)
     > (fr->>'f7_max_extension_s')::int + 1 then
    return false;
  end if;
  select jsonb_agg(x.v order by x.o) into run
  from jsonb_array_elements(p_samples) with ordinality x(v, o)
  where (p_end and x.o - 1 >= fi) or (not p_end and x.o - 1 <= fi);
  return not app.in_other_zone(p_geom_version, run, p_station_id, tol);
end;
$$;

-- C3 over a whole ride, now with the F7 checks: the station pair with the least summed
-- distance, from the first sample's stations to the last sample's (checks.stations_pair),
-- or nulls when there is none or an F7 check fails. Replaces the two point version, so
-- the re-check keeps one entry point per scope.
drop function app.filter_recheck_ends(text, jsonb, jsonb);

create function app.filter_recheck_ends(p_geom_version text, p_samples jsonb,
  out from_station text, out to_station text)
language plpgsql stable set search_path = ''
as $$
declare
  lim double precision := (select (c.value->>'c3_max_overshoot_m')::double precision
                           from app.config c where c.key = 'server_checks');
  n int := jsonb_array_length(p_samples);
  lead_n int := 0;
  trail_n int := 0;
  ext_n int;
begin
  select a.station_id, b.station_id into from_station, to_station
  from app.near_stations(p_geom_version, (p_samples->0->>'lat')::double precision,
                         (p_samples->0->>'lon')::double precision, lim) a,
       app.near_stations(p_geom_version, (p_samples->-1->>'lat')::double precision,
                         (p_samples->-1->>'lon')::double precision, lim) b
  where a.station_id <> b.station_id
  order by a.d + b.d, a.station_id, b.station_id
  limit 1;
  if from_station is null then
    return;
  end if;
  -- Check 1: extrapolated samples only in the leading and trailing runs.
  while lead_n < n and p_samples->lead_n->>'loc_source' = 'extrapolated' loop
    lead_n := lead_n + 1;
  end loop;
  while trail_n < n - lead_n and p_samples->(n - 1 - trail_n)->>'loc_source' = 'extrapolated' loop
    trail_n := trail_n + 1;
  end loop;
  select count(*) into ext_n from jsonb_array_elements(p_samples) e(v)
  where e.v->>'loc_source' = 'extrapolated';
  if ext_n <> lead_n + trail_n
     or not app.filter_recheck_f7(p_geom_version, p_samples, true, to_station)
     or not app.filter_recheck_f7(p_geom_version, p_samples, false, from_station) then
    from_station := null;
    to_station := null;
  end if;
end;
$$;

-- C2 across chunks (offsets rise, last equals duration_s) and C3 with the F7 checks at
-- both ends. Returns the failing check, or null with the station pair.
create or replace function app.finish_check(p_ride_id uuid, out check_name text, out from_station text,
  out to_station text)
language plpgsql stable set search_path = ''
as $$
declare
  r record;
  bad boolean;
  last_t int;
begin
  select x.geom_version, x.duration_s into r from app.rides x where x.ride_id = p_ride_id;
  select bool_or(e.t <= e.prev), max(e.t) filter (where e.rn = e.n) into bad, last_t
  from (select s.t_offset_s as t, lag(s.t_offset_s) over (order by s.seq, s.pos) as prev,
               row_number() over (order by s.seq, s.pos) as rn, count(*) over () as n
        from app.samples s where s.ride_id = p_ride_id) e;
  if coalesce(bad, true) or last_t is distinct from r.duration_s then
    check_name := 'C2';
    return;
  end if;
  select e.from_station, e.to_station into from_station, to_station
  from app.filter_recheck_ends(r.geom_version, app.ride_samples_json(p_ride_id)) e;
  if from_station is null then
    check_name := 'C3';
  end if;
end;
$$;
