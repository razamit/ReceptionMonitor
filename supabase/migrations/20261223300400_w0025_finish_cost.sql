-- ReceptionMonitor W0025 S6b: a finish whose cost does not hang on the table statistics
-- (docs/plans/2026-12-23-server-recheck.md, section 3 "Cost"; docs/reports/W0025.md, S6b).
--
-- app.samples holds few rides at a time, for their samples go when they are processed. So the
-- statistics know the rides that were there and expect one row for a new ride. The finish joined the
-- samples of a ride with themselves twice, once for idx and once to snap them, and on one expected row
-- Postgres takes a nested loop: 3,600 times 3,600 rows. The W06 review saw 14.4 s once, and 1.9 s when the
-- table had been analyzed. Neither statement needs the join. No check and no answer changes here.
--
-- - app.track_nearest projects its point once, not three times per line.
-- - app.snap_ride updates each sample from its own position.
-- - rpc.finish_ride counts idx from the sizes of the chunks before. The rest of it is as in
--   20261222100900.

create or replace function app.track_nearest(p_geom_version text, p_lat double precision, p_lon double precision,
  out line_id text, out m double precision, out d double precision)
language sql stable set search_path = ''
as $$
  with p as materialized (select app.point_2039(p_lat, p_lon) as g)
  select t.line_id,
         extensions.st_interpolatepoint(t.geom, p.g),
         extensions.st_distance(t.geom, p.g)
  from app.track t, p
  where t.geom_version = p_geom_version
  order by t.geom operator(extensions.<->) p.g, extensions.st_distance(t.geom, p.g), t.line_id
  limit 1
$$;

create or replace function app.snap_ride(p_ride_id uuid) returns text
language plpgsql set search_path = ''
as $$
declare
  gv text := coalesce((select c.value #>> '{}' from app.config c where c.key = 'current_geom_version'),
                      (select r.geom_version from app.rides r where r.ride_id = p_ride_id));
begin
  update app.samples s
  set (line_id, track_km, segment_id) = (
    select n.line_id, round((n.m / 1000)::numeric, 4)::double precision,
           (select g.segment_id from app.segments g
            where g.geom_version = gv and g.line_id = n.line_id
              and g.km_start <= n.m / 1000
            order by g.km_start desc limit 1)
    from app.track_nearest(gv, s.lat, s.lon) n)
  where s.ride_id = p_ride_id;

  update app.rides r
  set line_ids = (select array_agg(x.line_id order by x.first_idx)
                  from (select s.line_id, min(s.idx) as first_idx from app.samples s
                        where s.ride_id = p_ride_id and s.line_id is not null
                        group by s.line_id) x)
  where r.ride_id = p_ride_id;
  return gv;
end;
$$;

create or replace function rpc.finish_ride(body jsonb) returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  now_e bigint;
  rid uuid;
  ride app.rides;
  chk text;
  n int;
  stored int;
  cls text;
  fin record;
  reasons text[] := '{}';
  ch bytea;
  counts record;
  cap jsonb := (select c.value from app.config c where c.key = 'summary_cap');
  answer jsonb;
begin
  perform app.require_config();
  if not coalesce(app.contract_valid('finish', body), false) then
    return app.resp('invalid', '{"check": "schema"}');
  end if;
  body := app.body_norm(body);
  rid := (body->>'ride_id')::uuid;
  perform app.ride_lock(rid::text);
  now_e := app.clock_now();
  if exists (select 1 from app.deletions d where d.ride_id = rid) then
    return app.resp('gone');
  end if;
  select s.check_name into chk from app.ride_stubs s where s.ride_id = rid;
  if found then
    return app.resp('invalid', jsonb_build_object('check', chk));
  end if;
  select * into ride from app.rides r where r.ride_id = rid for update;
  if not found then
    return app.resp('unknown_ride');
  end if;
  if not app.secret_matches(ride.secret_hash, body->>'ride_secret') then
    return app.resp('wrong_secret');
  end if;
  if ride.finish_answer is not null then
    return ride.finish_answer;
  end if;
  n := (body->>'chunk_count')::int;
  if exists (select 1 from generate_series(0, n - 1) g(s)
             where not exists (select 1 from app.ride_chunks c where c.ride_id = rid and c.seq = g.s)) then
    return app.resp('conflict', '{"conflict": "missing_chunk"}');
  end if;
  select coalesce(sum(c.sample_count), 0) into stored from app.ride_chunks c where c.ride_id = rid;
  if exists (select 1 from app.ride_chunks c where c.ride_id = rid and c.seq >= n)
     or (body->>'sample_count')::int is distinct from stored or stored is distinct from ride.sample_count then
    return app.resp('conflict', '{"conflict": "count_mismatch"}');
  end if;
  cls := case when ride.trust = 2 then 'attested' else 'unattested' end;

  select * into fin from app.finish_check(rid);
  if fin.check_name is not null then
    return app.reject_ride(rid, fin.check_name, cls, now_e);
  end if;

  -- The place in the ride: the samples of the chunks before, and pos, which counts from 0.
  update app.samples s
  set idx = s.pos + (select coalesce(sum(c.sample_count), 0) from app.ride_chunks c where c.ride_id = rid and c.seq < s.seq)
  where s.ride_id = rid;

  -- Replay (model decision 2): a ride with the same content hash makes this one a
  -- quarantined copy that keeps no hash. A concurrent finish of a copy hits the unique
  -- index; that is a replay too.
  ch := app.content_hash(rid);
  if exists (select 1 from app.rides r where r.content_hash = ch and r.ride_id <> rid) then
    reasons := reasons || 'replay'::text;
  else
    begin
      update app.rides r set content_hash = ch where r.ride_id = rid;
    exception when unique_violation then
      reasons := reasons || 'replay'::text;
    end;
  end if;
  reasons := reasons || app.soft_checks(rid);
  select * into counts from app.process_ride(rid);
  if counts.segment_rows > (cap->>'ride_segments')::int or counts.event_rows > (cap->>'ride_events')::int then
    reasons := reasons || 'summary_cap'::text;
  end if;

  if cardinality(reasons) > 0 then
    delete from app.ride_segments x where x.ride_id = rid;
    delete from app.ride_events x where x.ride_id = rid;
    perform app.add_counter(now_e, 'quarantined', cls);
    answer := app.resp('quarantined');
  else
    answer := app.resp('accepted', jsonb_build_object('release_not_before',
                                                      app.release_not_before(ride.received_date)::text));
  end if;
  -- Ticket 0016: the attestation token goes in the same statement that ends the ride.
  update app.rides r
  set status = case when cardinality(reasons) > 0 then 'quarantined' else 'processed' end,
      open_until = null, attestation_token = null, chunk_count = n,
      from_station = fin.from_station, to_station = fin.to_station,
      quarantine_reasons = reasons, finish_answer = answer
  where r.ride_id = rid;
  return answer || '{"files": {"write": ["archive"]}}';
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
