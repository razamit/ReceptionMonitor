-- Helpers for the review rides of W0025 (ends half). Copied from supabase/tests/17_recheck_legs.test.sql:
-- the ride makers, and the upload through rpc.ingest_chunk and rpc.finish_ride. Included by the other files here.
-- ---- making rides (as in test 16) ------------------------------------------------------------
-- Rows {line, m, v, src, dt}: dt is the time to the next row. go: from m0 up to, not at, m1.
create function pg_temp.go(line text, m0 double precision, m1 double precision, mps double precision,
  v double precision, src text default 'gps', dt int default 5) returns jsonb language sql as $$
  select jsonb_agg(jsonb_build_object('line', line, 'm', m0 + (m1 - m0) * k / n, 'v', v, 'src', src, 'dt', dt) order by k)
  from (select greatest(1, round(abs(m1 - m0) / (mps * dt)))::int as n) x, generate_series(0, x.n - 1) k $$;
create function pg_temp.stand(line text, m double precision, seconds int, v double precision,
  src text default 'gps', dt int default 5) returns jsonb language sql as $$
  select jsonb_agg(jsonb_build_object('line', line, 'm', m, 'v', v, 'src', src, 'dt', dt))
  from generate_series(1, seconds / dt) $$;
create function pg_temp.back(p jsonb) returns jsonb language sql as $$
  select jsonb_agg(e.v || jsonb_build_object('dt', (p->(e.o::int - 2))->'dt') order by e.o desc)
  from jsonb_array_elements(p) with ordinality e(v, o) $$;

create function pg_temp.timed(p jsonb) returns table (o bigint, t int, v jsonb) language sql as $$
  select e.o, (coalesce(sum((e.v->>'dt')::int) over (order by e.o rows between unbounded preceding and 1 preceding), 0))::int, e.v
  from jsonb_array_elements(p) with ordinality e(v, o) $$;
-- Exact positions, one line each ...
create function pg_temp.exact(p jsonb) returns app.ride_position[] language sql as $$
  select array_agg(row(x.t, x.v->>'src', (x.v->>'v')::double precision, array[x.v->>'line'],
                       array[(x.v->>'m')::double precision])::app.ride_position order by x.o) from pg_temp.timed(p) x $$;
-- ... and samples as a phone uploads them.
create function pg_temp.wire(p jsonb) returns jsonb language sql as $$
  select jsonb_agg(jsonb_strip_nulls(jsonb_build_object('t_offset_s', x.t, 'loc_source', x.v->>'src',
           'speed_mps', x.v->'v',
           'accuracy_m', case when x.v->>'src' = 'gps' then 8 end, 'lat', round(extensions.st_y(g.p)::numeric, 5),
           'lon', round(extensions.st_x(g.p)::numeric, 5))) order by x.o)
  from pg_temp.timed(p) x cross join lateral (select extensions.st_transform(extensions.st_setsrid(
    app.track_point('2026-12-20.3', x.v->>'line', (x.v->>'m')::double precision), 2039), 4326) as p) g $$;

create function pg_temp.at(m double precision, dt int default 5, v double precision default 30, src text default 'gps',
  line text default 'coast') returns jsonb language sql as $$
  select jsonb_build_array(jsonb_build_object('line', line, 'm', m, 'v', v, 'src', src, 'dt', dt)) $$;
create function pg_temp.train(m0 double precision, m1 double precision) returns jsonb language sql as $$
  select pg_temp.go('coast', m0, m1, 30, 30) $$;

-- The rules that refuse a ride, '' when it passes: `ends` for those of test 16.
create function pg_temp.refused(s app.ride_position[]) returns text language sql as $$
  select array_to_string(case when (app.filter_recheck_ends('2026-12-20.3', s)).from_station is null then '{ends}'::text[] else '{}' end
    || app.leg_recheck('2026-12-20.3', s)
    || case when app.slow_stretch_s('2026-12-20.3', s) <= 600 then '{}'::text[] else '{G}' end, ' ') $$;
create function pg_temp.limits(name text, rule text, p jsonb) returns setof text language plpgsql as $$
begin
  return next is(pg_temp.refused(pg_temp.exact(p)), rule, name);
  return next is(pg_temp.refused(pg_temp.exact(pg_temp.back(p))), rule, name || ', backwards');
end $$;

-- ---- C, train steps ----------------------------------------------------------------------------
-- Through the RPCs, in chunks of 500.
insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint);
create function pg_temp.finish(n int, s jsonb) returns text language plpgsql as $$
declare
  rid text := '00000000-0000-4000-8000-' || lpad(n::text, 12, '0');
  sec text := repeat('A', 43);
  total int := jsonb_array_length(s);
  body jsonb;
  r jsonb;
begin
  for q in 0..(total - 1) / 500 loop
    body := jsonb_build_object('ride_id', rid, 'ride_secret', sec, 'seq', q, 'samples',
      (select jsonb_agg(e.v || '{"rat": "LTE", "in_service": true, "data_state": "connected", "transport": "cellular"}' order by e.o)
       from jsonb_array_elements(s) with ordinality e(v, o) where (e.o - 1) / 500 = q));
    if q = 0 then
      body := body || jsonb_build_object('ride', jsonb_build_object('schema_version', 1, 'geom_version', '2026-12-20.3',
        'platform', 'android', 'app_version', '1.0.0', 'os_version', '16', 'filter_version', 1,
        'budget_profile', 'light', 'consent_version', 1, 'device_maker', 'samsung',
        'device_model', 'SM-S921B', 'operator_mccmnc', '42502', 'operator_source', 'api',
        'sim_mccmnc', '42502', 'roaming', false, 'multi_sim', false,
        'started_hour', '2027-01-05T06:00:00+02:00', 'duration_s', (s->-1->>'t_offset_s')::int,
        'sample_count', total, 'test_bytes_down', 0, 'test_bytes_up', 0));
    end if;
    r := rpc.ingest_chunk(body, pg_catalog.sha256(('addr-' || n)::bytea), false, 1000);
    if (r->>'http')::int <> 200 then
      return 'chunk ' || q || ': ' || r::text;
    end if;
  end loop;
  r := rpc.finish_ride(jsonb_build_object('ride_id', rid, 'ride_secret', sec, 'chunk_count', (total - 1) / 500 + 1, 'sample_count', total));
  return concat_ws(' ', r->>'http', r->'body'->>'status', r->'body'->>'check');
end $$;
-- The answer of every rule on a ride as a phone uploads it: ends, legs, C7 seconds.
create function pg_temp.rules(p jsonb) returns text language sql as $$
  select concat_ws(' ', 'ends=' || coalesce((e).from_station || '>' || (e).to_station, 'REFUSED'),
                   'legs=' || app.leg_recheck('2026-12-20.3', s.s)::text,
                   'c7=' || app.slow_stretch_s('2026-12-20.3', s.s))
  from (select app.ride_positions('2026-12-20.3', pg_temp.wire(p)) as s) s
  cross join lateral (select app.filter_recheck_ends('2026-12-20.3', s.s) as e) e $$;
