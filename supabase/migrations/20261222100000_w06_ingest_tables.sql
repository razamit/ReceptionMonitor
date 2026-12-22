-- ReceptionMonitor W06: tables and columns the ingest RPCs need (plan sections 4 and 5,
-- tools/ingest_ref/INTERFACE.md, tickets 0016 and 0020).
--
-- * pg_jsonschema validates request bodies against the bundled schema/v1 documents in
--   app.contract_schemas (generated migration contract_v1).
-- * ride_stubs gains the check that made the stub (model decision 3), so a retry gets the
--   same 422.
-- * rides gains the finish answer (a repeated finish gets the first answer again), the
--   soft check reasons, and the two publication columns W24 fills (ticket 0020 note 17:
--   period, and period_rule for the small pair decision).
-- * size_measurements holds the nightly size measurement the breaker reads (W30
--   re-check item 3).
-- * test_clock lets the pgTAP and random tests set the server's clock. It is honoured
--   only while a row exists in app.test_clock; no migration inserts one.

create extension if not exists pg_jsonschema with schema extensions;

create table app.contract_schemas (
  schema_version smallint not null check (schema_version >= 1),
  body text not null check (body in ('chunk', 'finish', 'delete')),
  doc jsonb not null,
  primary key (schema_version, body)
);
comment on table app.contract_schemas is 'Bundled request body schemas of schema/v1, generated. Read by app.contract_valid.';

alter table app.ride_stubs add column check_name text not null default 'schema'
  check (check_name in ('schema', 'limits', 'C1', 'C2', 'C3'));
alter table app.ride_stubs alter column check_name drop default;
comment on column app.ride_stubs.check_name is 'The hard check that made the stub; a retry gets 422 with this check.';

alter table app.rides add column finish_answer jsonb;
alter table app.rides add column quarantine_reasons text[];
alter table app.rides add column period text check (period ~ '^[0-9]{4}-(W[0-5][0-9]|M[01][0-9])$');
alter table app.rides add column period_rule text check (period_rule in ('week', 'month'));
alter table app.rides add constraint rides_finish_answer_when_finished
  check (status <> 'open' or finish_answer is null);
comment on column app.rides.finish_answer is 'The response of the first successful finish_ride; repeated finishes get it again.';
comment on column app.rides.period_rule is 'Small pair decision of W24, made once per ride: week or month.';

-- Samples arrive per chunk, in any chunk order, so a row is keyed by its chunk and its
-- position there. idx (the index in the whole ride) is set by finish_ride.
alter table app.samples add column seq smallint not null check (seq between 0 and 7);
alter table app.samples add column pos smallint not null check (pos between 0 and 499);
alter table app.samples drop constraint samples_pkey;
alter table app.samples add primary key (ride_id, seq, pos);
alter table app.samples alter column idx drop not null;
alter table app.samples add constraint samples_ride_idx unique (ride_id, idx);

create table app.size_measurements (
  id boolean primary key default true check (id),
  measured_on date not null,
  db_bytes bigint not null check (db_bytes >= 0),
  storage_bytes bigint not null check (storage_bytes >= 0)
);
comment on table app.size_measurements is 'The last nightly measurement of database and Storage size, read by the breaker.';

create table app.test_clock (
  id boolean primary key default true check (id),
  now_epoch bigint not null
);
comment on table app.test_clock is 'Tests only. Empty in production; while a row exists app.clock_now() returns it.';

-- Same lockdown as 20261221000700 for the new tables.
do $$
declare
  t text;
begin
  foreach t in array array['app.contract_schemas', 'app.size_measurements', 'app.test_clock'] loop
    execute format('alter table %s enable row level security', t);
    execute format('revoke all on %s from public, anon, authenticated, service_role, exporter', t);
  end loop;
end
$$;
