-- ReceptionMonitor W06: responses, counters, admission of a new ride, housekeeping and
-- the nightly size row (plan section 5; tools/ingest_ref/ingest_ref/admission.py).
--
-- Admission runs inside ingest_chunk, after the hard checks of chunk 0, for a new ride
-- only (INTERFACE.md section 1). A refusal is an answer, not an error: the RPC returns it
-- and the transaction commits, so the refusal counter is kept (W30 re-check item 1).
-- One advisory lock serialises admissions, so two new rides cannot both take the last
-- place in a budget. Lock order everywhere: the ride's lock, then the admission lock.
--
-- The address key p_addr_key is the 32 byte HMAC of the address key that the ingest
-- function computes (IPv4 address, IPv6 /64) with its daily key. The model keys by the
-- address key text; the tests pass sha256 of that text. app.rate_limits stores the
-- bytes only (W30 re-check item 2).

create function app.resp(p_status text, p_extra jsonb default '{}') returns jsonb
language sql immutable set search_path = ''
as $$
  select jsonb_build_object(
    'http', case p_status
      when 'stored' then 200 when 'duplicate' then 200 when 'accepted' then 200
      when 'quarantined' then 200 when 'deleted' then 200 when 'wrong_secret' then 403
      when 'unknown_ride' then 404 when 'conflict' then 409 when 'gone' then 410
      when 'too_large' then 413 when 'invalid' then 422 when 'upgrade_required' then 426
      when 'rate_limited' then 429 when 'unavailable' then 503 end,
    'body', jsonb_build_object('status', p_status) || p_extra)
$$;

create function app.limited(p_status text, p_retry_after bigint) returns jsonb
language sql immutable set search_path = ''
as $$ select app.resp(p_status, jsonb_build_object('retry_after_s', greatest(1, least(604800, p_retry_after)))) $$;

create function app.add_counter(p_now bigint, p_counter text, p_class text, p_n bigint default 1)
returns void
language sql set search_path = ''
as $$
  insert into app.ingest_counters as c (day, counter, trust_class, value)
  values (app.israel_date(p_now), p_counter, p_class, p_n)
  on conflict (day, counter, trust_class) do update set value = c.value + excluded.value
$$;

create function app.counter_value(p_now bigint, p_counter text, p_class text) returns bigint
language sql stable set search_path = ''
as $$
  select coalesce((select c.value from app.ingest_counters c
                   where c.day = app.israel_date(p_now) and c.counter = p_counter
                     and c.trust_class = p_class), 0)
$$;

-- Breaker level from the last nightly measurement: open, attested_only or closed.
create function app.breaker_level() returns text
language sql stable set search_path = ''
as $$
  select case
    when m.db_bytes >= (b.value->>'db_closed_bytes')::bigint
      or m.storage_bytes >= (b.value->>'storage_closed_bytes')::bigint then 'closed'
    when m.db_bytes >= (b.value->>'db_attested_only_bytes')::bigint
      or m.storage_bytes >= (b.value->>'storage_attested_only_bytes')::bigint then 'attested_only'
    else 'open' end
  from app.config b
  left join app.size_measurements m on true
  where b.key = 'breaker'
$$;

-- Pressure mode for a trust class (model decision 9): attested rides look at the use of
-- both classes against the whole budget, unattested rides at their own use against
-- their share.
create function app.pressure(p_now bigint, p_class text) returns boolean
language sql stable set search_path = ''
as $$
  select coalesce(bool_or(case
    when p_class = 'attested' then
      app.counter_value(p_now, r.res, 'attested') + app.counter_value(p_now, r.res, 'unattested')
        >= (b.value->>'pressure_at')::numeric * (b.value->>r.res)::numeric
    else
      app.counter_value(p_now, r.res, 'unattested')
        >= (b.value->>'pressure_at')::numeric
           * floor((b.value->>r.res)::numeric * (b.value->>'unattested_share')::numeric)
    end), false)
  from app.config b, (values ('rides'), ('sample_rows'), ('archive_bytes')) r(res)
  where b.key = 'daily_budget'
$$;

-- Admission of a new ride. Returns null when the ride may open (and charges it), else
-- the refusal with its counter written.
create function app.admit(p_addr_key bytea, p_class text, p_sample_count int, p_gzip_bytes bigint,
  p_now bigint) returns jsonb
language plpgsql set search_path = ''
as $$
declare
  today date := app.israel_date(p_now);
  to_midnight bigint := app.israel_midnight(app.israel_date(p_now) + 1) - p_now;
  pa jsonb := (select c.value from app.config c where c.key = 'per_address');
  b jsonb := (select c.value from app.config c where c.key = 'daily_budget');
  lvl text;
  lim int;
  pressure boolean;
  opened int;
  r record;
  whole numeric;
  share numeric;
  mine numeric;
  other numeric;
begin
  perform pg_catalog.pg_advisory_xact_lock(6062, 0);
  lvl := app.breaker_level();
  if lvl = 'closed' or (lvl = 'attested_only' and p_class = 'unattested') then
    perform app.add_counter(p_now, 'breaker_refused', p_class);
    return app.limited('unavailable', to_midnight);
  end if;
  pressure := app.pressure(p_now, p_class);
  lim := case when pressure then (pa->>'rides_per_day_pressure')::int
              when p_class = 'attested' then (pa->>'rides_per_day_attested')::int
              else (pa->>'rides_per_day_unattested')::int end;
  select coalesce(max(l.count), 0) into opened from app.rate_limits l
  where l.scope = 'rides_day' and l.key_hash = p_addr_key
    and l.window_start = pg_catalog.to_timestamp(app.israel_midnight(today));
  if opened >= lim then
    perform app.add_counter(p_now, 'limit_refused', p_class);
    return app.limited('rate_limited', to_midnight);
  end if;
  for r in select * from (values ('rides', 1::numeric), ('sample_rows', p_sample_count::numeric),
                                 ('archive_bytes', p_gzip_bytes::numeric)) v(res, need) loop
    whole := (b->>r.res)::numeric;
    share := floor(whole * (b->>'unattested_share')::numeric);
    mine := app.counter_value(p_now, r.res, p_class);
    other := app.counter_value(p_now, r.res, case when p_class = 'attested' then 'unattested' else 'attested' end);
    if mine + other + r.need > whole or (p_class = 'unattested' and mine + r.need > share) then
      perform app.add_counter(p_now, 'budget_refused', p_class);
      return app.limited('rate_limited', to_midnight);
    end if;
  end loop;
  perform app.add_counter(p_now, 'rides', p_class);
  perform app.add_counter(p_now, 'sample_rows', p_class, p_sample_count);
  insert into app.rate_limits as l (scope, key_hash, window_start, count)
  values ('rides_day', p_addr_key, pg_catalog.to_timestamp(app.israel_midnight(today)), 1)
  on conflict (scope, key_hash, window_start) do update set count = l.count + 1;
  return null;
end;
$$;

-- Nightly: open rides and stubs whose time is up are removed, without a tombstone, so
-- the phone can start the ride again; rides_day windows of earlier days go too (W30
-- re-check item 4). Runs as postgres (pg_cron or the nightly job), granted to nobody.
create function app.housekeeping() returns jsonb
language plpgsql set search_path = ''
as $$
declare
  now_e bigint := app.clock_now();
  n_rides int;
  n_stubs int;
  n_windows int;
begin
  delete from app.rides r
  where r.status = 'open' and r.open_until <= pg_catalog.to_timestamp(now_e);
  get diagnostics n_rides = row_count;
  delete from app.ride_stubs s where s.expires_at <= pg_catalog.to_timestamp(now_e);
  get diagnostics n_stubs = row_count;
  delete from app.rate_limits l
  where l.scope = 'rides_day'
    and l.window_start < pg_catalog.to_timestamp(app.israel_midnight(app.israel_date(now_e)));
  get diagnostics n_windows = row_count;
  return jsonb_build_object('open_rides', n_rides, 'stubs', n_stubs, 'rides_day_windows', n_windows);
end;
$$;

-- Nightly: the measured database and Storage size, read by the breaker (W30 re-check
-- item 3). Granted to nobody; the nightly job runs it as postgres.
create function app.record_sizes(p_db_bytes bigint, p_storage_bytes bigint) returns void
language sql set search_path = ''
as $$
  insert into app.size_measurements (id, measured_on, db_bytes, storage_bytes)
  values (true, app.israel_date(app.clock_now()), p_db_bytes, p_storage_bytes)
  on conflict (id) do update set measured_on = excluded.measured_on,
    db_bytes = excluded.db_bytes, storage_bytes = excluded.storage_bytes
$$;
