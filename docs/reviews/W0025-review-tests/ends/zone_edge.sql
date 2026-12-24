-- W0025 review, ends half, finding 1: a stand at the edge of a station zone.
-- Rule C calls a step "in one station" on the zone grown by e (3 m), rule D counts a stay on the
-- zone shrunk by e, and rule G leaves out every sample inside the zone as it is. A gps sample from
-- the zone's edge to 3 m inside it is in the station for C and G and outside it for D.
-- Run: psql -f zone_edge.sql (helpers.sql beside it), on a database with the W0025 migrations.
-- Everything is rolled back. Geometry 2026-12-20.3, coast line: Binyamina's zone ends at 71175 m,
-- Caesarea's is 73532 to 74378 m, Hadera West's starts at 81236 m.
begin;
\ir helpers.sql
create function pg_temp.jitter(line text, m double precision, by_m double precision, seconds int, v double precision)
returns jsonb language sql as $$
  select jsonb_agg(jsonb_build_object('line', line, 'm', m + case when k % 2 = 0 then 0 else by_m end, 'v', v, 'src', 'gps', 'dt', 5) order by k)
  from generate_series(1, seconds / 5) k $$;
create function pg_temp.through(p jsonb) returns jsonb language sql as $$
  select pg_temp.train(71300, 73400) || p || pg_temp.train(73560, 81200) $$;

\echo '--- the rules, on a ride as uploaded: a stand at a station on the way, a fix every 5 s, speed 0'
select 'stand of 3000 s, 5 m inside the zone      ' as ride, pg_temp.rules(pg_temp.through(pg_temp.stand('coast', 73537, 3000, 0))) as answer
union all select 'stand of 3000 s, 1 m inside the zone      ', pg_temp.rules(pg_temp.through(pg_temp.stand('coast', 73533, 3000, 0)))
union all select 'the same without a speed                  ', pg_temp.rules(pg_temp.through(pg_temp.stand('coast', 73533, 3000, null)))
union all select 'stand of 3000 s, 2 m before the zone      ', pg_temp.rules(pg_temp.through(pg_temp.stand('coast', 73530, 3000, 0)))
union all select 'stand of 3000 s, 5 m before the zone      ', pg_temp.rules(pg_temp.through(pg_temp.stand('coast', 73527, 3000, 0)))
union all select '3000 s, to and fro 73530.3 and 73533.7    ', pg_temp.rules(pg_temp.through(pg_temp.jitter('coast', 73530.3, 3.4, 3000, 0)));

\echo '--- through rpc.ingest_chunk and rpc.finish_ride'
select 'stand of 1150 s, 1 m inside the zone      ' as ride, pg_temp.finish(1, pg_temp.wire(pg_temp.through(pg_temp.stand('coast', 73533, 1150, 0)))) as answer
union all select 'stand of 3000 s, 1 m inside the zone      ', pg_temp.finish(2, pg_temp.wire(pg_temp.through(pg_temp.stand('coast', 73533, 3000, 0))))
union all select '3000 s, to and fro 73530.3 and 73533.7    ', pg_temp.finish(3, pg_temp.wire(pg_temp.through(pg_temp.jitter('coast', 73530.3, 3.4, 3000, 0))))
union all select 'stand of 185 s, 5 m inside (refused, D)   ', pg_temp.finish(4, pg_temp.wire(pg_temp.through(pg_temp.stand('coast', 73537, 185, 0))))
union all select 'end of the ride: 1150 s of gps samples 1 m inside the zone of Hadera West',
                 pg_temp.finish(5, pg_temp.wire(pg_temp.train(71300, 81200) || pg_temp.stand('coast', 81237, 1150, 0)))
union all select 'start of the ride: the same in the zone of Binyamina',
                 pg_temp.finish(6, pg_temp.wire(pg_temp.stand('coast', 71174, 1150, 0) || pg_temp.train(71300, 81200)))
union all select 'end of the ride: 175 s of gps samples 8 m inside the zone of Hadera West',
                 pg_temp.finish(7, pg_temp.wire(pg_temp.train(71300, 81200) || pg_temp.stand('coast', 81244, 175, 0)));
select ride_id, status, quarantine_reasons, from_station, to_station, duration_s from app.rides order by ride_id;
rollback;
