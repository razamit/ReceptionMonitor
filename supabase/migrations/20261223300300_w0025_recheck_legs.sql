-- ReceptionMonitor W0025 S6: the rules of the server re-check along the ride
-- (docs/plans/2026-12-23-server-recheck.md, section 1: C, D, F and G).
--
-- - C: between the moving groups there are train steps, or a track stop of the filter.
-- - D: no stay in the zone of a station on the way.
-- - F: interpolated samples lie evenly between their two neighbours.
-- - G: no slow stretch of more than c7_max_slow_stretch_s, by position only. Its check is C7,
--   a failure of the others is C3.
--
-- The ride has passed C2 and A0: offsets rise, every sample has a kept line, and extrapolated
-- samples lie only at the two ends, each row beside a gps sample. As in the migration before,
-- a rule refuses only when it fails for every kept line, `e` is position_tol_m, and a missing
-- path, value or config refuses the ride without raising.

-- ---- samples in station zones --------------------------------------------------------------
-- For each sample, in upload order: the places with a zone, grown by p_tol_m, that holds one of
-- its kept lines (`touched`), and those with a zone, shrunk by it, that holds all (`held`).
create function app.position_places(p_geom_version text, p_positions app.ride_position[], p_tol_m double precision)
returns table (o int, touched text[], held text[])
language sql stable set search_path = ''
as $$
  with z as materialized (
    select x.place_id, x.line_id, x.zone_from, x.zone_to from app.place_lines(p_geom_version) x
  )
  select s.o::int, p.touched, p.held
  from unnest(p_positions) with ordinality s(t, source, speed, line_ids, ms, o)
  cross join lateral (
    select array_agg(q.place_id) as touched,
           array_agg(q.place_id) filter (where q.lines_in = cardinality(s.line_ids)) as held
    from (select z.place_id,
                 count(distinct k.o) filter (where k.m >= z.zone_from + p_tol_m and k.m <= z.zone_to - p_tol_m) as lines_in
          from unnest(s.line_ids, s.ms) with ordinality k(line_id, m, o)
          join z on z.line_id = k.line_id and k.m >= z.zone_from - p_tol_m and k.m <= z.zone_to + p_tol_m
          group by z.place_id) q) p
$$;

-- ---- C and D -----------------------------------------------------------------------------
-- How many gps steps, counted from one end of the ride, are F7 chain: at most p_max_gap_s long,
-- the outer sample with a speed of p_vmin or more or without one, and no row of the steps
-- without a speed slow for certain. The arrays hold the steps from that end inward.
create function app.chain_length(p_seconds int[], p_metres double precision[], p_lines text[], p_dirs int[],
  p_outer_speeds double precision[], p_vmin double precision, p_slack_m double precision, p_max_gap_s int)
returns int
language plpgsql immutable set search_path = ''
as $$
declare
  n int := 0;
  row_from int;  -- the first step of the row without a speed that is open
  lo int;
  hi int;
  mid int;
begin
  loop
    if n < coalesce(cardinality(p_seconds), 0)
       and coalesce(p_seconds[n + 1] <= p_max_gap_s and coalesce(p_outer_speeds[n + 1] >= p_vmin, true), false) then
      if p_outer_speeds[n + 1] is null then
        row_from := coalesce(row_from, n + 1);
        n := n + 1;
        continue;
      end if;
    else
      hi := n;  -- the chain ends here, unless its last row is slow before
    end if;
    if row_from is not null and app.steps_slow(p_seconds[row_from:n], p_metres[row_from:n], p_lines[row_from:n],
                                               p_dirs[row_from:n], p_vmin, p_slack_m, 0) then
      -- The longest row that is not slow: a row that is slow stays so when it grows.
      lo := row_from - 1;
      hi := n;
      while hi - lo > 1 loop
        mid := (lo + hi) / 2;
        if app.steps_slow(p_seconds[row_from:mid], p_metres[row_from:mid], p_lines[row_from:mid],
                          p_dirs[row_from:mid], p_vmin, p_slack_m, 0) then
          hi := mid;
        else
          lo := mid;
        end if;
      end loop;
      return lo;
    end if;
    if hi is not null then
      return n;
    end if;
    row_from := null;
    n := n + 1;
  end loop;
end;
$$;

-- Rules C, D and F. Returns the names of those that fail, '{}' when the ride passes. (All three
-- answer C3; the names are for the tests and the comparison with the model.)
create function app.leg_recheck(p_geom_version text, p_positions app.ride_position[]) returns text[]
language plpgsql stable set search_path = ''
as $$
declare
  sc jsonb := (select c.value from app.config c where c.key = 'server_checks');
  fr jsonb := (select c.value from app.config c where c.key = 'filter_recheck');
  e double precision := (sc->>'position_tol_m')::double precision;
  slack double precision := 2 * e;
  vmin double precision := (fr->>'f4_min_speed_mps')::double precision;
  max_gap int := (fr->>'f4_max_fix_gap_s')::int;
  min_fixes int := (fr->>'f4_min_fixes')::int;
  min_advance double precision := (fr->>'f4_min_advance_m')::double precision;
  max_stay int := (fr->>'f5_station_stop_split_s')::int;
  max_stop int := (fr->>'f5_track_stop_max_s')::int;
  n int := coalesce(cardinality(p_positions), 0);
  bad_c boolean := false;
  bad_d boolean := false;
  bad_f boolean;
  st record;
  -- The gps samples 1..m: place in the ride, offset, speed, the last one so far that touches a
  -- grown zone. Step k goes from gps sample k to k + 1: seconds, the longest metres with their
  -- line and direction, both ends in one station.
  m int;
  idx int[];
  ts int[];
  speeds double precision[];
  last_touch int[];
  secs int[];
  metres double precision[];
  lines text[];
  dirs int[];
  in_station boolean[];
  -- The visible moving groups.
  row_from int;
  row_m double precision;
  row_k int;
  row_line text;
  row_dir int;
  prev_moving int;    -- the last moving sample of a group so far
  -- The parts: the part of each step, and the first and last gps sample of each part.
  step_part int[];
  part_from int[] := '{}';
  part_to int[] := '{}';
  between boolean[] := '{}';  -- the part lies between two moving samples
  chain_start int;    -- steps 1..chain_start are chain towards the start,
  chain_end int;      -- and steps chain_end..m - 1 towards the end
  -- The track stops since the last gps sample in a zone.
  stop_n int := 0;
  stop_s int := 0;
  stop_to int;
  part record;
begin
  if n = 0 or e is null or vmin is null or max_gap is null or min_fixes is null or min_advance is null
     or max_stay is null or max_stop is null then
    return array['C', 'D', 'F'];
  end if;

  select count(*), array_agg(x.o order by x.o), array_agg(x.t order by x.o), array_agg(x.speed order by x.o),
         array_agg(x.last_touch order by x.o),
         array_agg(x.next_t - x.t order by x.o) filter (where x.next_o is not null),
         array_agg(p.metres order by x.o) filter (where x.next_o is not null),
         array_agg(p.line_id order by x.o) filter (where x.next_o is not null),
         array_agg(p.direction order by x.o) filter (where x.next_o is not null),
         array_agg(coalesce(x.touched && x.next_touched, false) order by x.o) filter (where x.next_o is not null)
  into m, idx, ts, speeds, last_touch, secs, metres, lines, dirs, in_station
  from (select g.o, g.t, g.speed, g.touched, lead(g.o) over w as next_o, lead(g.t) over w as next_t,
               lead(g.touched) over w as next_touched,
               max(g.k) filter (where g.touched is not null) over (order by g.o) as last_touch
        from (select z.o, (p_positions[z.o]).t, (p_positions[z.o]).speed, z.touched,
                     (row_number() over (order by z.o))::int as k
              from app.position_places(p_geom_version, p_positions, e) z
              where (p_positions[z.o]).source = 'gps') g
        window w as (order by g.o)) x
  left join lateral app.position_step(p_geom_version, p_positions[x.o], p_positions[x.next_o]) p on x.next_o is not null;

  -- The gap rule, for each gps step and for the ride's outer samples as neighbours. A step
  -- without a path fails, however short.
  bad_c := coalesce((select bool_or(coalesce(k.d > max_gap and k.l + slack < vmin * (k.d - 1), true) or k.l is null)
                     from unnest(secs, metres) k(d, l)), false);
  for st in
    select q.a, q.b from (values (1, coalesce(idx[1], n)), (idx[m], n)) q(a, b)
    where q.a < q.b and (p_positions[q.a]).source is distinct from 'extrapolated'
      and (p_positions[q.b]).source is distinct from 'extrapolated'
  loop
    bad_c := bad_c or coalesce((
      select k.l is null or (k.d > max_gap and k.l + slack < vmin * (k.d - 1))
      from (select (p_positions[st.b]).t - (p_positions[st.a]).t as d, x.metres as l
            from app.position_step(p_geom_version, p_positions[st.a], p_positions[st.b]) x) k), true);
  end loop;

  if m >= 2 then
    -- The visible moving groups, and the parts between them. A row of moving samples ends at i
    -- when the next one is not moving or more than max_gap away.
    step_part := array_fill(null::int, array[m - 1]);
    for i in 1..m loop
      if coalesce(speeds[i] >= vmin, false) then
        if row_from is null then
          row_from := i;
          row_m := 0;
          row_k := 0;
          row_line := null;
          row_dir := 0;
        else
          row_m := row_m + metres[i - 1];
          if lines[i - 1] is null or lines[i - 1] is distinct from row_line or dirs[i - 1] * row_dir = -1 then
            row_k := row_k + 1;
            row_dir := 0;
          end if;
          row_line := lines[i - 1];
          row_dir := case when dirs[i - 1] <> 0 then dirs[i - 1] else row_dir end;
        end if;
        if i = m or secs[i] > max_gap or not coalesce(speeds[i + 1] >= vmin, false) then
          if row_from = 1 or i = m
             or coalesce(i - row_from + 1 >= min_fixes and row_m + slack * row_k >= min_advance, false) then
            if row_from > 1 then
              part_from := part_from || coalesce(prev_moving, 1);
              part_to := part_to || row_from;
              between := between || (prev_moving is not null);
            end if;
            prev_moving := i;
          end if;
          row_from := null;
        end if;
      end if;
    end loop;
    if prev_moving is distinct from m then
      part_from := part_from || coalesce(prev_moving, 1);
      part_to := part_to || m;
      between := between || false;
    end if;
    for p in 1..cardinality(part_from) loop
      for k in part_from[p]..part_to[p] - 1 loop
        step_part[k] := p;
      end loop;
    end loop;

    -- F7 chain from both ends. The outer sample of step k is k towards the start, k + 1 towards
    -- the end.
    chain_start := app.chain_length(secs, metres, lines, dirs, speeds, vmin, slack, max_gap);
    select m - app.chain_length(array_agg(k.d order by k.o desc), array_agg(k.l order by k.o desc),
                                array_agg(k.line_id order by k.o desc), array_agg(k.dir order by k.o desc),
                                array_agg(speeds[k.o + 1] order by k.o desc), vmin, slack, max_gap)
    into chain_end
    from unnest(secs, metres, lines, dirs) with ordinality k(d, l, line_id, dir, o);

    -- C. The steps of a part that are neither inside a station nor chain with a speed: no row of
    -- them is slow for certain, else the part has to be a track stop. For that: every step at
    -- most max_gap, one line kept by all samples, and no zone on the stretch between them.
    for part in
      with steps as materialized (
        select k.o, k.p, k.d, k.l, k.line_id, k.dir, max(k.d) over (partition by k.p) as longest,
               (k.inside and k.d <= max_gap)
               or (k.o <= chain_start and speeds[k.o] is not null)
               or (k.o >= chain_end and speeds[k.o + 1] is not null) as good
        from unnest(step_part, secs, metres, lines, dirs, in_station) with ordinality k(p, d, l, line_id, dir, inside, o)
        where k.p is not null
      ), zones as materialized (
        select z.line_id, z.zone_from + e as lo, z.zone_to - e as hi from app.place_lines(p_geom_version) z
      ), failed as materialized (
        select r.p, max(r.longest) as longest
        from (select s.p, max(s.longest) as longest, array_agg(s.d order by s.o) as d, array_agg(s.l order by s.o) as l,
                     array_agg(s.line_id order by s.o) as line_ids, array_agg(s.dir order by s.o) as dirs
              from (select x.*, x.o - row_number() over (partition by x.p order by x.o) as island
                    from steps x where not x.good) s
              group by s.p, s.island) r
        where app.steps_slow(r.d, r.l, r.line_ids, r.dirs, vmin, slack, 0)
        group by r.p
      )
      select f.p, part_from[f.p] as a, part_to[f.p] as b,
             between[f.p] and f.longest <= max_gap and coalesce(l.found, false) as stop
      from failed f
      left join lateral (
        select bool_or(not exists (
            select 1 from zones z
            where z.line_id = q.line_id and greatest(q.lo, z.lo) <= least(q.hi, z.hi))) as found
        from (select k.line_id, min(k.m) as lo, max(k.m) as hi
              from generate_series(part_from[f.p], part_to[f.p]) g(i)
              cross join lateral unnest((p_positions[idx[g.i]]).line_ids, (p_positions[idx[g.i]]).ms) k(line_id, m)
              group by k.line_id
              having count(distinct g.i) = part_to[f.p] - part_from[f.p] + 1) q) l on true
      order by f.p
    loop
      if stop_to is null or last_touch[part.b] >= stop_to then
        stop_n := 0;
        stop_s := 0;
      end if;
      stop_s := stop_s + ts[part.b] - ts[part.a];
      if not coalesce(part.stop and stop_s <= max_stop + stop_n, false) then
        bad_c := true;
        exit;
      end if;
      stop_n := stop_n + 1;
      stop_to := part.b;
    end loop;

    -- D. The time between the first and last gps sample of a part in one station. A part that
    -- is chain from end to end towards one end of the ride is left out.
    bad_d := coalesce((
      select bool_or(q.stay > max_stay)
      from (select max(ts[g.k]) - min(ts[g.k]) as stay
            from (select z.held, (row_number() over (order by z.o))::int as k
                  from app.position_places(p_geom_version, p_positions, e) z
                  where (p_positions[z.o]).source = 'gps') g
            cross join lateral unnest(g.held) h(place_id)
            cross join lateral unnest(array[step_part[g.k - 1], step_part[g.k]]) s(p)  -- a part holds both its ends
            where s.p is not null and part_to[s.p] - 1 > chain_start and part_from[s.p] < chain_end
            group by s.p, h.place_id) q), false);
  end if;

  -- F. For the samples between two gps neighbours x and y (at the ride's ends its outer sample):
  -- one pair of kept positions of x and y on which each of them has a kept position of its own
  -- at the share of the time, from x and from y.
  bad_f := exists (
    select 1
    from (select v.o as x, lead(v.o) over (order by v.o) as y
          from (select unnest(idx) as o union select 1 union select n) v) g
    where g.y > g.x + 1
      and (p_positions[g.x + 1]).source is distinct from 'extrapolated'
      and not exists (
        select 1
        from unnest((p_positions[g.x]).line_ids, (p_positions[g.x]).ms) a(line_id, m)
        cross join unnest((p_positions[g.y]).line_ids, (p_positions[g.y]).ms) b(line_id, m)
        cross join lateral (
          select w.l, w.d, w.l / nullif(w.d - 1, 0) + slack as tol
          from (select app.track_step(p_geom_version, a.line_id, a.m, b.line_id, b.m) as l,
                       (p_positions[g.y]).t - (p_positions[g.x]).t as d offset 0) w offset 0) w
        where w.tol is not null
          and not exists (
            select 1 from generate_series(g.x + 1, g.y - 1) s(o)
            where not exists (
              select 1 from unnest((p_positions[s.o]).line_ids, (p_positions[s.o]).ms) k(line_id, m)
              where abs(app.track_step(p_geom_version, a.line_id, a.m, k.line_id, k.m)
                        - w.l * ((p_positions[s.o]).t - (p_positions[g.x]).t) / w.d) <= w.tol
                and abs(app.track_step(p_geom_version, k.line_id, k.m, b.line_id, b.m)
                        - w.l * ((p_positions[g.y]).t - (p_positions[s.o]).t) / w.d) <= w.tol))));

  return array_remove(array[case when bad_c then 'C' end, case when bad_d then 'D' end, case when bad_f then 'F' end], null);
end;
$$;

-- ---- G -----------------------------------------------------------------------------------
-- The seconds of the longest slow stretch: steps in a row between samples of any source, each
-- shorter than f4_min_speed_mps for its time, both samples outside every zone. No slack here.
-- Null when a step has no path or a value is missing.
create function app.slow_stretch_s(p_geom_version text, p_positions app.ride_position[]) returns int
language plpgsql stable set search_path = ''
as $$
declare
  vmin double precision := (select (c.value->>'f4_min_speed_mps')::double precision
                            from app.config c where c.key = 'filter_recheck');
  longest int := 0;
  since int;
  s record;
begin
  for s in
    select x.t, x.next_t, x.outside, p.metres < vmin * (x.next_t - x.t) as slow
    from (select z.o, (p_positions[z.o]).t as t, lead(z.o) over w as next_o, lead((p_positions[z.o]).t) over w as next_t,
                 z.touched is null and lead(z.touched) over w is null as outside
          from app.position_places(p_geom_version, p_positions, 0) z
          window w as (order by z.o)) x
    cross join lateral app.position_step(p_geom_version, p_positions[x.o], p_positions[x.next_o]) p
    where x.next_o is not null
    order by x.o
  loop
    if s.slow is null then
      return null;
    end if;
    if s.slow and s.outside then
      since := coalesce(since, s.t);
      longest := greatest(longest, s.next_t - since);
    else
      since := null;
    end if;
  end loop;
  return longest;
end;
$$;

-- ---- the finish ----------------------------------------------------------------------------
-- C2 across chunks (offsets rise, last equals duration_s), C3 (the ends, then the legs), then
-- C7. Returns the failing check, or null with the station pair.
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
  from app.filter_recheck_ends(r.geom_version, positions) e;
  if from_station is null or not coalesce(app.leg_recheck(r.geom_version, positions) = '{}', false) then
    check_name := 'C3';
  elsif not coalesce(app.slow_stretch_s(r.geom_version, positions)
                     <= (select (c.value->>'c7_max_slow_stretch_s')::int from app.config c where c.key = 'server_checks'),
                     false) then
    check_name := 'C7';
  end if;
end;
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
