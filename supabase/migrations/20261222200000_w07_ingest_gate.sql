-- ReceptionMonitor W07: the ingest function's own database call and limiter cleanup
-- (plan section 5; tools/ingest_ref/ingest_ref/gate.py; INTERFACE.md section 1).
--
-- rpc.gate_request runs before every RPC call of the function. It counts the request in
-- the address key's hour window, or refuses it with 429 and retry_after_s to the next
-- hour and one limit_refused counter row when the window is full (model decision 9: the
-- counter counts admitted requests only). It also hands the function the payload caps
-- of app.config, which the function applies after this call (413, no counter).
--
-- p_addr_key is the 32 byte HMAC the function computes; the address itself never
-- reaches the database. Ticket 0016: the limiter key lives in the function's
-- environment, so app.limiter_keys is dropped.

drop table app.limiter_keys;

create function rpc.gate_request(p_addr_key bytea, p_attested boolean) returns jsonb
language plpgsql volatile security definer set search_path = ''
as $$
declare
  now_e bigint;
  hour_start bigint;
  lim int := (select (c.value->>'requests_per_hour')::int from app.config c where c.key = 'per_address');
  n int;
begin
  if p_addr_key is null or octet_length(p_addr_key) <> 32 then
    raise exception 'gate_request: p_addr_key must be 32 bytes';
  end if;
  now_e := app.clock_now();
  hour_start := now_e - (now_e % 3600);
  -- One statement: the window either grows by one below the limit or stays as it is.
  insert into app.rate_limits as l (scope, key_hash, window_start, count)
  values ('requests_hour', p_addr_key, pg_catalog.to_timestamp(hour_start), 1)
  on conflict (scope, key_hash, window_start) do update set count = l.count + 1
    where l.count < lim
  returning l.count into n;
  if n is null or n > lim then
    perform app.add_counter(now_e, 'limit_refused',
                            case when coalesce(p_attested, false) then 'attested' else 'unattested' end);
    return app.limited('rate_limited', hour_start + 3600 - now_e);
  end if;
  return jsonb_build_object('payload', (select c.value from app.config c where c.key = 'payload'));
end;
$$;
revoke all on function rpc.gate_request(bytea, boolean) from public, anon, authenticated;
grant execute on function rpc.gate_request(bytea, boolean) to service_role;

-- Nightly, with app.housekeeping(): hour windows that have ended go. Granted to nobody.
create function app.gate_housekeeping() returns jsonb
language plpgsql set search_path = ''
as $$
declare
  now_e bigint := app.clock_now();
  n int;
begin
  delete from app.rate_limits l
  where l.scope = 'requests_hour' and l.window_start + interval '1 hour' <= pg_catalog.to_timestamp(now_e);
  get diagnostics n = row_count;
  return jsonb_build_object('requests_hour_windows', n);
end;
$$;
revoke all on function app.gate_housekeeping() from public, anon, authenticated, service_role, exporter;
