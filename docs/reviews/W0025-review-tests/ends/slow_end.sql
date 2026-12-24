-- W0025 review, ends half, S3: limit 2, the slow end (owner's decision 36).
-- The text: at each end of the ride, by itself, interpolated samples of at most 15 s, with no gps sample
-- among them, may be slower than a train. These rides look for more than that.
-- Run: psql -f slow_end.sql (helpers.sql beside it), on a database with the W0025 migrations and no
-- other run on it. Everything is rolled back. Geometry 2026-12-20.3, coast line: Binyamina's zone ends
-- at 71175 m, Caesarea's is 73532 to 74378 m, Hadera West's starts at 81236 m. pg_temp.train(71300, 81200)
-- is a gps sample every 5 s at 30 m/s, the last one at 81050 m.
begin;
\ir helpers.sql
-- Interpolated samples without a speed at the offsets `offs` after the sample before, evenly from m0 to m1.
create function pg_temp.tail(m0 double precision, m1 double precision, offs int[], line text default 'coast') returns jsonb language sql as $$
  select jsonb_agg(jsonb_build_object('line', line, 'm', m0 + (m1 - m0) * o.t / offs[cardinality(offs)], 'v', null, 'src', 'interpolated',
     'dt', coalesce(offs[o.k + 1] - o.t, 5)) order by o.k)
  from unnest(offs) with ordinality o(t, k) $$;
-- The same before the first gps sample: n samples, 5 s apart, the last one 5 s before m1.
create function pg_temp.lead(m0 double precision, m1 double precision, n int, line text default 'coast') returns jsonb language sql as $$
  select jsonb_agg(jsonb_build_object('line', line, 'm', m0 + (m1 - m0) * k / n, 'v', null, 'src', 'interpolated', 'dt', 5) order by k)
  from generate_series(0, n - 1) k $$;
create function pg_temp.lastdt(p jsonb, dt int) returns jsonb language sql as $$
  select jsonb_set(p, array[(jsonb_array_length(p) - 1)::text, 'dt'], to_jsonb(dt)) $$;
-- Refused by, on exact positions, forwards and backwards; then the rules on the ride as a phone uploads it.
create function pg_temp.r(p jsonb) returns text language sql as $$
  select 'exact: [' || pg_temp.refused(pg_temp.exact(p)) || '] backwards: [' || pg_temp.refused(pg_temp.exact(pg_temp.back(p))) || '] uploaded: ' || pg_temp.rules(p) $$;
create function pg_temp.t() returns jsonb language sql as $$ select pg_temp.train(71300, 81200) $$;

\echo '--- the limit as the text says it'
select 'tail of 15 s, standing' as ride, pg_temp.r(pg_temp.t() || pg_temp.tail(81050, 81050, '{5,10,15}')) as answer
union all select 'tail of 15 s, 49 m', pg_temp.r(pg_temp.t() || pg_temp.tail(81050, 81099, '{5,10,15}'))
union all select 'tail of 15 s, a sample every second', pg_temp.r(pg_temp.lastdt(pg_temp.t(), 1) || pg_temp.tail(81050, 81050, '{1,2,3,4,5,6,7,8,9,10,11,12,13,14,15}'))
union all select 'tail of 16 s, standing, one sample', pg_temp.r(pg_temp.lastdt(pg_temp.t(), 16) || pg_temp.tail(81050, 81050, '{16}'))
union all select 'tail of 16 s, 49 m', pg_temp.r(pg_temp.lastdt(pg_temp.t(), 6) || pg_temp.tail(81050, 81099, '{6,11,16}'))
union all select 'tail of 16 s, 113.9 m', pg_temp.r(pg_temp.lastdt(pg_temp.t(), 6) || pg_temp.tail(81050, 81163.9, '{6,11,16}'))
union all select 'tail of 16 s, 114.1 m', pg_temp.r(pg_temp.lastdt(pg_temp.t(), 6) || pg_temp.tail(81050, 81164.1, '{6,11,16}'))
union all select 'both ends 15 s, standing', pg_temp.r(pg_temp.lead(71300, 71300, 3) || pg_temp.t() || pg_temp.tail(81050, 81050, '{5,10,15}'))
union all select 'tail of 15 s that leads back 60 m', pg_temp.r(pg_temp.t() || pg_temp.tail(81050, 80990, '{5,10,15}'))
union all select 'tail of 15 s that leads back 300 m', pg_temp.r(pg_temp.t() || pg_temp.tail(81050, 80750, '{5,10,15}'))
union all select 'tail of 15 s, 20 m off the even places', pg_temp.r(pg_temp.t() || pg_temp.at(81070, 5, null, 'interpolated') || pg_temp.at(81050, 5, null, 'interpolated') || pg_temp.at(81050, 5, null, 'interpolated'))
union all select 'tail of 15 s that ends 9 m inside the zone', pg_temp.r(pg_temp.t() || pg_temp.tail(81050, 81245, '{5,10,15}'))
union all select 'tail of 15 s that ends 11 m inside the zone', pg_temp.r(pg_temp.t() || pg_temp.tail(81050, 81247, '{5,10,15}'))
union all select 'a run and then an interpolated sample', pg_temp.r(pg_temp.t() || pg_temp.at(81080, 5, null, 'extrapolated') || pg_temp.at(81110, 5, null, 'interpolated'))
union all select 'an interpolated sample and then a run', pg_temp.r(pg_temp.t() || pg_temp.at(81080, 5, null, 'interpolated') || pg_temp.at(81110, 5, null, 'extrapolated'));

\echo '--- a last gps sample that is not moving, then the tail'
select 'last gps sample without a speed, on pace, tail 15 s' as ride, pg_temp.r(pg_temp.train(71300, 81050) || pg_temp.at(81050, 5, null) || pg_temp.tail(81050, 81050, '{5,10,15}')) as answer
union all select 'last gps sample: speed 0, 5 s later, same place; tail 15 s', pg_temp.r(pg_temp.t() || pg_temp.at(81050, 5, 0) || pg_temp.tail(81050, 81050, '{5,10,15}'))
union all select 'last gps sample: speed 0, 15 s later, same place; tail 15 s', pg_temp.r(pg_temp.lastdt(pg_temp.t(), 15) || pg_temp.at(81050, 5, 0) || pg_temp.tail(81050, 81050, '{5,10,15}'))
union all select 'the same without a speed', pg_temp.r(pg_temp.lastdt(pg_temp.t(), 15) || pg_temp.at(81050, 5, null) || pg_temp.tail(81050, 81050, '{5,10,15}'))
union all select 'the same, 16 s later', pg_temp.r(pg_temp.lastdt(pg_temp.t(), 16) || pg_temp.at(81050, 5, 0) || pg_temp.tail(81050, 81050, '{5,10,15}'))
union all select 'two gps samples at rest, 15 s apart; tail 15 s', pg_temp.r(pg_temp.lastdt(pg_temp.t(), 15) || pg_temp.at(81050, 15, 0) || pg_temp.at(81050, 5, 0) || pg_temp.tail(81050, 81050, '{5,10,15}'))
union all select 'speed 0 and 15 s later, after a stop at Caesarea; tail 15 s', pg_temp.r(pg_temp.train(71300, 73500) || pg_temp.go('coast', 73500, 73950, 10, 10)
    || pg_temp.stand('coast', 73950, 60, 0) || pg_temp.go('coast', 73950, 74400, 10, 10) || pg_temp.lastdt(pg_temp.train(74400, 81200), 15) || pg_temp.at(81050, 5, 0) || pg_temp.tail(81050, 81050, '{5,10,15}'))
union all select 'that stop at Caesarea, no slow end', pg_temp.r(pg_temp.train(71300, 73500) || pg_temp.go('coast', 73500, 73950, 10, 10)
    || pg_temp.stand('coast', 73950, 60, 0) || pg_temp.go('coast', 73950, 74400, 10, 10) || pg_temp.train(74400, 81200))
union all select 'both ends: tail 15 s, gps at rest, 15 s, train, 15 s, gps at rest, tail 15 s', pg_temp.r(pg_temp.lead(71300, 71300, 3) || pg_temp.at(71300, 15, 0)
    || pg_temp.lastdt(pg_temp.t(), 15) || pg_temp.at(81050, 5, 0) || pg_temp.tail(81050, 81050, '{5,10,15}'));

\echo '--- few gps samples'
select 'one gps sample, 15 s each side, 79 m/s, Binyamina to Caesarea' as ride, pg_temp.r(pg_temp.lead(71170, 72355, 3) || pg_temp.at(72355, 5) || pg_temp.tail(72355, 73540, '{5,10,15}')) as answer
union all select 'one gps sample after 325 s at 30 m/s; tail 15 s standing', pg_temp.r(pg_temp.go('coast', 71300, 81050, 30, null, 'interpolated') || pg_temp.at(81050, 5) || pg_temp.tail(81050, 81050, '{5,10,15}'))
union all select 'no gps sample: interpolated only, 30 m/s', pg_temp.r(pg_temp.go('coast', 71300, 81200, 30, null, 'interpolated'))
union all select 'no gps sample: two interpolated samples, 330 s apart', pg_temp.r(pg_temp.at(71300, 330, null, 'interpolated') || pg_temp.at(81200, 5, null, 'interpolated'))
union all select 'no gps sample: interpolated only, 7 m/s', pg_temp.r(pg_temp.go('coast', 71300, 81200, 7, null, 'interpolated'));

\echo '--- through rpc.ingest_chunk and rpc.finish_ride'
select 'both ends 15 s, standing' as ride, pg_temp.finish(1, pg_temp.wire(pg_temp.lead(71300, 71300, 3) || pg_temp.t() || pg_temp.tail(81050, 81050, '{5,10,15}'))) as answer
union all select 'tail of 16 s, standing', pg_temp.finish(2, pg_temp.wire(pg_temp.lastdt(pg_temp.t(), 16) || pg_temp.tail(81050, 81050, '{16}')))
union all select 'start of 16 s, standing', pg_temp.finish(3, pg_temp.wire(pg_temp.back(pg_temp.lastdt(pg_temp.t(), 16) || pg_temp.tail(81050, 81050, '{16}'))))
union all select 'tail of 15 s that leads back 60 m', pg_temp.finish(4, pg_temp.wire(pg_temp.t() || pg_temp.tail(81050, 80990, '{5,10,15}')))
union all select 'last gps sample: speed 0, 15 s later, same place; tail 15 s', pg_temp.finish(5, pg_temp.wire(pg_temp.lastdt(pg_temp.t(), 15) || pg_temp.at(81050, 5, 0) || pg_temp.tail(81050, 81050, '{5,10,15}')))
union all select 'both ends: tail 15 s, gps at rest, 15 s, train, 15 s, gps at rest, tail 15 s', pg_temp.finish(6, pg_temp.wire(pg_temp.lead(71300, 71300, 3) || pg_temp.at(71300, 15, 0)
    || pg_temp.lastdt(pg_temp.t(), 15) || pg_temp.at(81050, 5, 0) || pg_temp.tail(81050, 81050, '{5,10,15}')))
union all select 'speed 0 and 15 s later, after a stop at Caesarea; tail 15 s', pg_temp.finish(7, pg_temp.wire(pg_temp.train(71300, 73500) || pg_temp.go('coast', 73500, 73950, 10, 10)
    || pg_temp.stand('coast', 73950, 60, 0) || pg_temp.go('coast', 73950, 74400, 10, 10) || pg_temp.lastdt(pg_temp.train(74400, 81200), 15) || pg_temp.at(81050, 5, 0) || pg_temp.tail(81050, 81050, '{5,10,15}')))
union all select 'one gps sample, 15 s each side, 79 m/s, Binyamina to Caesarea', pg_temp.finish(8, pg_temp.wire(pg_temp.lead(71170, 72355, 3) || pg_temp.at(72355, 5) || pg_temp.tail(72355, 73540, '{5,10,15}')))
union all select 'no gps sample: interpolated only, 30 m/s', pg_temp.finish(9, pg_temp.wire(pg_temp.go('coast', 71300, 81200, 30, null, 'interpolated')))
union all select 'no gps sample: two interpolated samples, 330 s apart', pg_temp.finish(10, pg_temp.wire(pg_temp.at(71300, 330, null, 'interpolated') || pg_temp.at(81200, 5, null, 'interpolated')))
union all select 'a slow start of 15 s at the airport and a run to Navon', pg_temp.finish(11, pg_temp.wire(pg_temp.lead(11500, 11500, 3, 'a1') || pg_temp.go('a1', 11500, 40150, 30, 30)
    || pg_temp.go('a1', 40150, 53400, 30, null, 'extrapolated')));
select ride_id, status, quarantine_reasons, from_station, to_station, duration_s, sample_count from app.rides order by ride_id;
rollback;
