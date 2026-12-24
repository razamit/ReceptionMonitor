-- ReceptionMonitor W0025 S5: a ride on the track, for the rules of the server re-check
-- (docs/plans/2026-12-23-server-recheck.md, section 1 "Slacks", section 3).
--
-- - The stations of one place (f6_same_place) are one station, with the id listed first.
-- - A sample keeps every line it may lie on (app.track_candidates); each is projected once.
-- - app.position_step and app.steps_slow: the length of a step, and "slow for certain".
-- - app.near_stations and app.in_station_zone on places and kept lines.
-- The next migration has the rules that use them. No path along the track, a missing value or
-- a missing config refuses the ride there, and nothing here raises for it.

-- ---- stations of one place ---------------------------------------------------------------
-- The place of every station of a version: the first id of its group in f6_same_place that the
-- version has, or its own id.
create function app.station_places(p_geom_version text) returns table (station_id text, place_id text)
language sql stable set search_path = ''
as $$
  select s.station_id, coalesce((
    select f.station_id
    from app.config c
    cross join lateral jsonb_array_elements(c.value->'f6_same_place') with ordinality g(ids, o)
    cross join lateral jsonb_array_elements_text(g.ids) with ordinality x(id, o)
    join app.stations f on f.geom_version = p_geom_version and f.station_id = x.id
    where c.key = 'filter_recheck' and g.ids ? s.station_id
    order by g.o, x.o limit 1), s.station_id)
  from app.stations s where s.geom_version = p_geom_version
$$;

-- The track points and zones of the places, in metres. A place is underground when one of its
-- stations is. `point` is the station's own position, for a rough look at the distance.
create function app.place_lines(p_geom_version text)
returns table (place_id text, underground boolean, line_id text, m double precision,
               zone_from double precision, zone_to double precision, point extensions.geometry)
language sql stable set search_path = ''
as $$
  select p.place_id, p.underground, sl.line_id, sl.km * 1000, sl.zone_km_start * 1000, sl.zone_km_end * 1000,
         p.geom_4326
  from (select x.station_id, x.place_id, s.geom_4326, bool_or(s.underground) over (partition by x.place_id) as underground
        from app.station_places(p_geom_version) x
        join app.stations s on s.geom_version = p_geom_version and s.station_id = x.station_id) p
  join app.station_lines sl on sl.geom_version = p_geom_version and sl.station_id = p.station_id
$$;

-- ---- the ride on the track ---------------------------------------------------------------
create type app.ride_position as (
  t int,
  source text,
  speed double precision,
  line_ids text[],        -- the kept lines, nearest first
  ms double precision[]   -- the chainage on each
);
revoke all on type app.ride_position from public;

-- The samples of a ride (app.ride_samples_json) in upload order, each projected once. The rules
-- read this array only. A sample far from every track has null lines.
create function app.ride_positions(p_geom_version text, p_samples jsonb) returns app.ride_position[]
language sql stable set search_path = ''
as $$
  select array_agg(row((e.v->>'t_offset_s')::int, e.v->>'loc_source', (e.v->>'speed_mps')::double precision,
                       k.line_ids, k.ms)::app.ride_position order by e.o)
  from jsonb_array_elements(p_samples) with ordinality e(v, o)
  cross join lateral (
    select array_agg(c.line_id order by c.o) as line_ids, array_agg(c.m order by c.o) as ms
    from app.track_candidates(p_geom_version, (e.v->>'lat')::double precision, (e.v->>'lon')::double precision)
      with ordinality c(line_id, m, d, o)) k
$$;

-- The step between two samples: the longest track distance over the kept lines of both, on a
-- tie the pair nearest to the samples, with its line and direction (+1, -1, or 0 without
-- length). Over a junction the line is null. Null metres: no path.
--
-- a is the earlier sample. Between two gps samples a step keeps its line (rule J, ticket 0050): a
-- pair on two different lines counts only when b does not keep the line of a. The filter leaves a
-- fix on the line of the fix before it (F8a), and just after a switch the two kept positions of one
-- place lie up to 42 m apart by track, so a phone at rest looked fast. The callers give two gps
-- samples only when no other gps sample lies between them.
create function app.position_step(p_geom_version text, a app.ride_position, b app.ride_position,
  out metres double precision, out line_id text, out direction int)
language plpgsql stable set search_path = ''
as $$
declare
  len double precision;
begin
  direction := 0;
  for i in 1..coalesce(cardinality(a.line_ids), 0) loop
    for j in 1..coalesce(cardinality(b.line_ids), 0) loop
      continue when a.source = 'gps' and b.source = 'gps' and a.line_ids[i] <> b.line_ids[j]
                    and a.line_ids[i] = any(b.line_ids);
      len := app.track_step(p_geom_version, a.line_ids[i], a.ms[i], b.line_ids[j], b.ms[j]);
      if len > metres or (metres is null and len is not null) then
        metres := len;
        line_id := case when a.line_ids[i] = b.line_ids[j] then a.line_ids[i] end;
        direction := case when line_id is null then 0 else sign(b.ms[j] - a.ms[i])::int end;
      end if;
    end loop;
  end loop;
end;
$$;

-- "Slow for certain": true when some part of a row of steps, steps next to each other, has
-- sum(metres) + p_slack_m * stretches < p_vmin * (sum(seconds) - 1 - p_more_s). A stretch is
-- steps on one line in one direction. A step without length has no direction and belongs to
-- the stretch beside it; a step over a junction (null line) is a stretch of its own.
--
-- One pass. A part is slow when what it lacks, sum(p_vmin * seconds - metres) less p_slack_m
-- for each stretch, is above p_vmin * (1 + p_more_s). `back`, `still` and `ahead` hold the most
-- that a part ending at this step lacks, by the direction that its last stretch has so far.
create function app.steps_slow(p_seconds int[], p_metres double precision[], p_lines text[], p_dirs int[],
  p_vmin double precision, p_slack_m double precision, p_more_s double precision) returns boolean
language plpgsql immutable set search_path = ''
as $$
declare
  lim double precision := p_vmin * (1 + p_more_s);
  same boolean;
  lack double precision;
  fresh double precision;
  back double precision;
  still double precision;
  ahead double precision;
  b0 double precision;
  s0 double precision;
  a0 double precision;
begin
  if lim is null or p_slack_m is null then
    return true;
  end if;
  for i in 1..coalesce(cardinality(p_seconds), 0) loop
    lack := p_vmin * p_seconds[i] - p_metres[i];
    if lack is null or p_dirs[i] is null then
      return true;
    end if;
    fresh := lack - p_slack_m;
    b0 := back;
    s0 := still;
    a0 := ahead;
    -- greatest() leaves nulls out: a part that does not exist yet.
    same := i > 1 and coalesce(p_lines[i] = p_lines[i - 1], false);
    back := null;
    still := null;
    ahead := null;
    if not same then
      fresh := greatest(fresh, greatest(b0, s0, a0) + fresh);
    end if;
    if p_dirs[i] = 0 then
      if same then
        back := b0 + lack;
        ahead := a0 + lack;
        still := greatest(fresh, s0 + lack);
      else
        still := fresh;
      end if;
    elsif p_dirs[i] > 0 then
      ahead := case when same then greatest(fresh, a0 + lack, s0 + lack, b0 + fresh) else fresh end;
    else
      back := case when same then greatest(fresh, b0 + lack, s0 + lack, a0 + fresh) else fresh end;
    end if;
    if greatest(back, still, ahead) > lim then
      return true;
    end if;
  end loop;
  return false;
end;
$$;

-- ---- stations and samples ----------------------------------------------------------------
-- Places with a zone within p_limit_m by track of a sample, from the nearest of its kept
-- lines: 0 inside the zone, else to the nearer zone end. The rough look leaves out a station
-- that is too far in a straight line; its 1,000 m are for the distance from a station to its
-- track point (352 m at most) and the gaps at junctions (34 m). No path is not near.
drop function app.near_stations(text, double precision, double precision, double precision);
create function app.near_stations(p_geom_version text, p_line_ids text[], p_ms double precision[],
  p_limit_m double precision)
returns table (station_id text, d double precision)
language sql stable set search_path = ''
as $$
  select z.place_id, min(r.d)
  from (select k.line_id, k.m, app.track_point(p_geom_version, k.line_id, k.m) as g
        from unnest(p_line_ids, p_ms) k(line_id, m)) k
  join app.place_lines(p_geom_version) z
    on extensions.st_dwithin(extensions.st_transform(z.point, 2039), k.g, p_limit_m + z.zone_to - z.zone_from + 1000)
  cross join lateral (
    select case when z.line_id = k.line_id and k.m between z.zone_from and z.zone_to then 0::double precision
           else least(app.track_step(p_geom_version, k.line_id, k.m, z.line_id, z.zone_from),
                      app.track_step(p_geom_version, k.line_id, k.m, z.line_id, z.zone_to)) end as d) r
  where r.d <= p_limit_m
  group by z.place_id
$$;

-- True when a sample lies at least p_tol_m inside a zone of one of the places on every line it
-- keeps, the same place for all of them.
drop function app.in_station_zone(text, jsonb, text, double precision);
create function app.in_station_zone(p_geom_version text, p_positions app.ride_position[], p_place_ids text[],
  p_tol_m double precision, p_gps_only boolean) returns boolean
language sql stable set search_path = ''
as $$
  with z as materialized (
    select x.place_id, x.line_id, x.zone_from + p_tol_m as lo, x.zone_to - p_tol_m as hi
    from app.place_lines(p_geom_version) x where x.place_id = any(p_place_ids)
  )
  select exists (
    select 1
    from unnest(p_positions) s
    cross join (select distinct z.place_id from z) p
    where (s.source = 'gps' or not p_gps_only)
      and not exists (
        select 1 from unnest(s.line_ids, s.ms) k(line_id, m)
        where not exists (select 1 from z where z.place_id = p.place_id and z.line_id = k.line_id
                            and k.m >= z.lo and k.m <= z.hi)))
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
