-- ReceptionMonitor W0025 S5: the rules of the server re-check at the two ends of a ride
-- (docs/plans/2026-12-23-server-recheck.md, section 1: A, B, E and H).
--
-- - A: a run of extrapolated samples is one that filter F7 can make to an underground station.
-- - B: the gps samples behind the run are the chain of F7, back to a moving group.
-- - E: no gps sample lies in a station from which the run's station is within reach of F7.
-- - H: the ride starts near one station and ends near another, with no sample inside either and
--   no stand in one of them (ticket 0050).
-- A failure of any of them is C3. The rules along the ride (C, D, F) and C7 come with the next
-- migration; until then app.finish_check asks C2 and the ends only.
--
-- Written for all of them:
-- - A sample keeps every line it may lie on (app.track_candidates), and a rule refuses only
--   when it fails for every kept line. `e` is position_tol_m, the slack of one position.
-- - No path along the track, a missing value or a missing config refuses the ride; nothing
--   here raises for it.
-- - A tie between two station pairs goes to the lower station id, byte by byte. The filter and
--   the model take the order of the phone bundle, which is this order in every version.

-- ---- A and E -----------------------------------------------------------------------------
-- The conditions that keep a place from being the one that the run at one end of the ride goes
-- to (p_end: the trailing run, else the leading one): A1, span, E, and A2 to A5 of the pair of
-- F's kept position and the place's track point that fails the fewest. Empty: the run passes,
-- or there is none. The 300 m of A1 are rule H's. The ride has passed A0.
drop function app.filter_recheck_f7(text, jsonb, boolean, text);
create function app.filter_recheck_f7(p_geom_version text, p_positions app.ride_position[], p_end boolean,
  p_place_id text) returns text[]
language plpgsql stable set search_path = ''
as $$
declare
  hold_mps constant double precision := 60;  -- the fastest mean speed of a run that `hold` covers
  sc jsonb := (select c.value from app.config c where c.key = 'server_checks');
  fr jsonb := (select c.value from app.config c where c.key = 'filter_recheck');
  e double precision := (sc->>'position_tol_m')::double precision;
  n int := coalesce(cardinality(p_positions), 0);
  inward int := case when p_end then -1 else 1 end;
  outer_i int := case when p_end then n else 1 end;
  fi int := outer_i;
  f app.ride_position;
  s app.ride_position;
  found text[] := '{}';
  pair_found text[];
  best text[];
  target record;
  i int;
  len double precision;
  open_m double precision;
  path_m double precision;
  hold double precision;
  near_m double precision;   -- the sample's least and greatest distance to the target
  far_m double precision;
  prev_far_m double precision;
  seconds int[];
  metres double precision[];
begin
  while fi between 1 and n and p_positions[fi].source = 'extrapolated' loop
    fi := fi + inward;
  end loop;
  if fi = outer_i then
    return found;
  end if;
  if e is null then
    return array['A1'];
  end if;
  f := p_positions[fi];
  if not coalesce((select bool_or(z.underground) from app.place_lines(p_geom_version) z
                   where z.place_id = p_place_id), false) then
    found := found || 'A1'::text;
  end if;
  if not coalesce(abs((p_positions[outer_i]).t - f.t) <= (fr->>'f7_max_extension_s')::int + 1, false) then
    found := found || 'span'::text;
  end if;
  if coalesce(app.in_station_zone(p_geom_version, p_positions, array(
       select p.place_id
       from app.station_near x
       join app.station_places(p_geom_version) t on t.station_id = x.target_id and t.place_id = p_place_id
       join app.station_places(p_geom_version) p on p.station_id = x.station_id and p.place_id <> p_place_id
       where x.geom_version = p_geom_version), e, true), true) then
    found := found || 'E'::text;
  end if;

  for target in
    select k.line_id as f_line, k.m as f_m, z.line_id, z.m
    from unnest(f.line_ids, f.ms) with ordinality k(line_id, m, o)
    cross join app.place_lines(p_geom_version) z
    where z.place_id = p_place_id
    order by k.o, z.line_id, z.m
  loop
    pair_found := '{}';
    len := app.track_step(p_geom_version, target.f_line, target.f_m, target.line_id, target.m);
    select coalesce(sum(p.open_m), 0) into open_m
    from app.track_path(p_geom_version, target.f_line, target.f_m, target.line_id, target.m) p;
    if not coalesce(len <= (fr->>'f7_max_track_m')::double precision + 2 * e
                    and open_m <= (fr->>'f7_max_open_m')::double precision + 2 * e, false) then
      pair_found := pair_found || 'A2'::text;
    end if;
    if len is null or exists (
        select 1
        from (select p.line_id, p.m_from, p.m_to
              from app.track_path(p_geom_version, target.f_line, target.f_m, target.line_id, target.m) p
              union all select target.f_line, target.f_m, target.f_m) p
        join app.place_lines(p_geom_version) z on z.line_id = p.line_id and z.place_id <> p_place_id
        where greatest(least(p.m_from, p.m_to), z.zone_from + e)
              <= least(greatest(p.m_from, p.m_to), z.zone_to - e)) then
      pair_found := pair_found || 'A3'::text;
    end if;

    -- From F outward. A step counts by how much nearer the target it comes, so the whole run
    -- is one stretch: one line and one direction for app.steps_slow.
    seconds := '{}';
    metres := '{}';
    prev_far_m := null;
    i := fi;
    loop
      s := p_positions[i];
      select min(x.d), max(x.d) into near_m, far_m
      from (select app.track_step(p_geom_version, k.line_id, k.m, target.line_id, target.m) as d
            from unnest(s.line_ids, s.ms) k(line_id, m)) x;
      if i <> fi then
        if not coalesce(near_m <= prev_far_m + 2 * e, false) and not 'A4' = any(pair_found) then
          pair_found := pair_found || 'A4'::text;
        end if;
        seconds := seconds || abs(s.t - (p_positions[i + inward]).t);
        metres := metres || (prev_far_m - near_m);
      end if;
      prev_far_m := far_m;
      exit when i = outer_i;
      i := i - inward;
    end loop;
    path_m := len - 2 * e;
    hold := case when path_m < hold_mps ^ 2
                 then (sqrt(greatest(path_m, 0) / hold_mps) - sqrt(hold_mps)) ^ 2
                 when path_m is not null then 0 end;
    if coalesce(app.steps_slow(seconds, metres, array_fill('run'::text, array[cardinality(seconds)]),
                               array_fill(1, array[cardinality(seconds)]),
                               (fr->>'f4_min_speed_mps')::double precision, 2 * e, hold), true) then
      pair_found := pair_found || 'A5'::text;
    end if;
    if best is null or cardinality(pair_found) < cardinality(best) then
      best := pair_found;
    end if;
  end loop;
  return found || coalesce(best, array['A2']);
end;
$$;

-- ---- B -----------------------------------------------------------------------------------
-- The chain behind the run at one end: from F inward to a moving group. True when the end has
-- no run or the chain passes. The ride has passed A0.
create function app.filter_recheck_chain(p_geom_version text, p_positions app.ride_position[], p_end boolean)
returns boolean
language plpgsql stable set search_path = ''
as $$
declare
  sc jsonb := (select c.value from app.config c where c.key = 'server_checks');
  fr jsonb := (select c.value from app.config c where c.key = 'filter_recheck');
  slack double precision := 2 * (sc->>'position_tol_m')::double precision;
  vmin double precision := (fr->>'f4_min_speed_mps')::double precision;
  max_gap int := (fr->>'f4_max_fix_gap_s')::int;
  min_fixes int := (fr->>'f4_min_fixes')::int;
  min_advance double precision := (fr->>'f4_min_advance_m')::double precision;
  n int := coalesce(cardinality(p_positions), 0);
  inward int := case when p_end then -1 else 1 end;
  i int := case when p_end then n else 1 end;
  j int;
  st record;
  -- The fast samples in a row up to i: how many, their metres and stretches, and the line and
  -- direction of the last stretch.
  fast_n int := 0;
  fast_m double precision := 0;
  fast_k int := 0;
  fast_line text;
  fast_dir int := 0;
  -- The row of steps whose outer sample has no speed.
  seconds int[] := '{}';
  metres double precision[] := '{}';
  lines text[] := '{}';
  dirs int[] := '{}';
begin
  if slack is null or vmin is null or max_gap is null or min_fixes is null or min_advance is null then
    return false;
  end if;
  while i between 1 and n and p_positions[i].source = 'extrapolated' loop
    i := i + inward;
  end loop;
  if i = (case when p_end then n else 1 end) then
    return true;
  end if;
  loop
    if (p_positions[i]).speed < vmin then
      return false;
    end if;
    if (p_positions[i]).speed is null then
      fast_n := 0;
    else
      if app.steps_slow(seconds, metres, lines, dirs, vmin, slack, 0) then
        return false;
      end if;
      seconds := '{}';
      metres := '{}';
      lines := '{}';
      dirs := '{}';
      fast_n := fast_n + 1;
      if fast_n = 1 then
        fast_m := 0;
        fast_k := 0;
        fast_line := null;
        fast_dir := 0;
      else  -- st is the step from the sample before, which was fast too
        fast_m := fast_m + st.metres;
        if st.line_id is null or st.line_id is distinct from fast_line or st.direction * fast_dir = -1 then
          fast_k := fast_k + 1;
          fast_dir := 0;
        end if;
        fast_line := st.line_id;
        fast_dir := case when st.direction <> 0 then st.direction else fast_dir end;
      end if;
      if fast_n >= min_fixes and fast_m + slack * fast_k >= min_advance then
        return true;
      end if;
    end if;

    j := i + inward;
    while j between 1 and n and p_positions[j].source is distinct from 'gps' loop
      j := j + inward;
    end loop;
    if j not between 1 and n then
      -- The filter cut the group off: the ride's other end is close.
      return not app.steps_slow(seconds, metres, lines, dirs, vmin, slack, 0)
             and coalesce(abs((p_positions[i]).t - (p_positions[case when p_end then 1 else n end]).t) <= max_gap, false);
    end if;
    if not coalesce(abs((p_positions[i]).t - (p_positions[j]).t) <= max_gap, false) then
      return false;
    end if;
    select x.metres, x.line_id, x.direction into st
    from app.position_step(p_geom_version, p_positions[least(i, j)], p_positions[greatest(i, j)]) x;
    if st.metres is null then
      return false;
    end if;
    if (p_positions[i]).speed is null then
      seconds := seconds || abs((p_positions[i]).t - (p_positions[j]).t);
      metres := metres || st.metres;
      lines := lines || st.line_id;
      dirs := dirs || st.direction;
    end if;
    i := j;
  end loop;
end;
$$;

-- ---- C3 at finish: A0, B, then the pair of rule H ------------------------------------------
-- p_stood: the places in which the gps samples of the ride stood, none of which is an end of it
-- (rule H.2; app.leg_recheck finds them). Null, or a null in it, refuses the ride.
drop function app.filter_recheck_ends(text, jsonb);
create function app.filter_recheck_ends(p_geom_version text, p_positions app.ride_position[], p_stood text[],
  out from_station text, out to_station text)
language plpgsql stable set search_path = ''
as $$
declare
  sc jsonb := (select c.value from app.config c where c.key = 'server_checks');
  lim double precision := (sc->>'c3_max_overshoot_m')::double precision
                          + 2 * (sc->>'position_tol_m')::double precision;
  tol double precision := (sc->>'position_tol_m')::double precision;
  n int := coalesce(cardinality(p_positions), 0);
  first_i int;
  last_i int;
  others int;
begin
  -- A0: extrapolated samples only in one row at the start and one at the end, each beside a
  -- gps sample.
  select min(s.o), max(s.o), count(*) into first_i, last_i, others
  from unnest(p_positions) with ordinality s(t, source, speed, line_ids, ms, o)
  where s.source is distinct from 'extrapolated';
  if others = 0 or others <> last_i - first_i + 1
     or (first_i > 1 and p_positions[first_i].source is distinct from 'gps')
     or (last_i < n and p_positions[last_i].source is distinct from 'gps')
     or exists (select 1 from unnest(p_positions) s where s.t is null or s.line_ids is null) then
    return;
  end if;
  if not coalesce(app.filter_recheck_chain(p_geom_version, p_positions, true)
                  and app.filter_recheck_chain(p_geom_version, p_positions, false), false) then
    return;
  end if;
  -- Materialized: rule A walks the whole run for a station, and must not do it once for each
  -- station at the other end.
  with a as materialized (
    select x.station_id, x.d
    from app.near_stations(p_geom_version, (p_positions[1]).line_ids, (p_positions[1]).ms, lim) x
    where x.station_id <> all(p_stood)
      and not coalesce(app.in_station_zone(p_geom_version, p_positions, array[x.station_id], tol, false), true)
      and app.filter_recheck_f7(p_geom_version, p_positions, false, x.station_id) = '{}'
  ), b as materialized (
    select x.station_id, x.d
    from app.near_stations(p_geom_version, (p_positions[n]).line_ids, (p_positions[n]).ms, lim) x
    where x.station_id <> all(p_stood)
      and not coalesce(app.in_station_zone(p_geom_version, p_positions, array[x.station_id], tol, false), true)
      and app.filter_recheck_f7(p_geom_version, p_positions, true, x.station_id) = '{}'
  )
  select a.station_id, b.station_id into from_station, to_station
  from a, b
  where a.station_id <> b.station_id
  order by a.d + b.d, a.station_id collate "C", b.station_id collate "C"
  limit 1;
end;
$$;

-- Rule A3 looks at the whole path and every other zone.
drop function app.in_other_zone(text, jsonb, text, double precision);

-- C2 across chunks (offsets rise, last equals duration_s) and C3 at both ends. Returns the
-- failing check, or null with the station pair.
create or replace function app.finish_check(p_ride_id uuid, out check_name text, out from_station text,
  out to_station text)
language plpgsql stable set search_path = ''
as $$
declare
  r record;
  bad boolean;
  last_t int;
  positions app.ride_position[];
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
  positions := app.ride_positions(r.geom_version, app.ride_samples_json(p_ride_id));
  select e.from_station, e.to_station into from_station, to_station
  from app.filter_recheck_ends(r.geom_version, positions, '{}') e;
  if from_station is null then
    check_name := 'C3';
  end if;
end;
$$;

-- C1 on every point of a chunk, and C3 at chunk 0: the first sample is near a station, with the
-- same limit and lines as at finish.
create or replace function app.filter_recheck_points(p_geom_version text, p_samples jsonb, p_first_is_start boolean)
returns text
language plpgsql stable set search_path = ''
as $$
declare
  sc jsonb := (select c.value from app.config c where c.key = 'server_checks');
  first_s app.ride_position;
begin
  if exists (
    select 1
    from jsonb_array_elements(p_samples) e(v),
         lateral app.track_nearest(p_geom_version, (e.v->>'lat')::double precision,
                                   (e.v->>'lon')::double precision) n
    where n.d is null or n.d > (sc->>'c1_max_track_distance_m')::double precision) then
    return 'C1';
  end if;
  if p_first_is_start then
    first_s := (app.ride_positions(p_geom_version, jsonb_build_array(p_samples->0)))[1];
    if not exists (
      select 1 from app.near_stations(p_geom_version, first_s.line_ids, first_s.ms,
        (sc->>'c3_max_overshoot_m')::double precision + 2 * (sc->>'position_tol_m')::double precision)) then
      return 'C3';
    end if;
  end if;
  return null;
end;
$$;

-- ---- the route of a ride (W24) -------------------------------------------------------------
-- from_station and to_station hold the id of the place now, and a route may stop at another
-- station of it: beit-shean-atlit has HaMifratz on the Emek line only. A route with the two
-- stations themselves goes first, as before.
create or replace function app.ride_route(p_from text, p_to text) returns text
language sql stable set search_path = ''
as $$
  with gv as (
    select c.value #>> '{}' as v from app.config c where c.key = 'current_geom_version'
  ), pl as materialized (
    select x.station_id, x.place_id from gv, app.station_places(gv.v) x
  )
  select ro.route_id
  from gv
  join app.routes ro on ro.geom_version = gv.v
  cross join lateral (
    select bool_and(x.own) as own, bool_and(x.place) as place
    from (select coalesce(bool_or(sl.station_id = st), false) as own, count(sl.station_id) > 0 as place
          from unnest(array[p_from, p_to]) with ordinality q(st, o)
          left join (pl a join pl b on b.place_id = a.place_id
                     join app.station_lines sl on sl.station_id = b.station_id
                     join app.route_parts p on p.line_id = sl.line_id
                      and sl.km between least(p.km_from, p.km_to) - 0.5 and greatest(p.km_from, p.km_to) + 0.5)
            on a.station_id = st and sl.geom_version = ro.geom_version
           and p.geom_version = ro.geom_version and p.route_id = ro.route_id
          group by q.o) x) m
  where m.place
  order by m.own desc, ro.length_km, ro.route_id
  limit 1
$$;

-- ---- closed ----------------------------------------------------------------------------
do $$
declare
  r record;
begin
  for r in select p.oid::regprocedure as fn from pg_proc p where p.pronamespace = 'app'::regnamespace loop
    execute format('revoke all on function %s from public, anon, authenticated, service_role, exporter', r.fn);
  end loop;
end
$$;
