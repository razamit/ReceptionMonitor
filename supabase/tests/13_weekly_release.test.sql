-- W24 S1/S2: app.weekly_release (plan section 4, ticket 0020) and field_stats thresholds
-- (plan section 4, ticket 0015) with the production publication config: a batch needs
-- 20 releasable rides, a pair cell under 5 rides is held for the month.
begin;
create extension if not exists pgtap with schema extensions;
select plan(29);

create function pg_temp.at(t timestamptz) returns void language sql as $f$
  delete from app.test_clock;
  insert into app.test_clock values (true, extract(epoch from t)::bigint) $f$;
create function pg_temp.rid(n int) returns uuid language sql immutable as $f$
  select (lpad(to_hex(n), 8, '0') || '-0000-4000-8000-000000000000')::uuid $f$;
-- A processed, staged ride received on day rcv, started at started.
create function pg_temp.ride(n int, rcv date, fr text, t text, fv int default 1,
                             staged boolean default true, started timestamptz default null,
                             maker text default 'samsung', model text default 'SM-A',
                             appv text default '1.0.0', st text default 'processed',
                             batch text default null, lat real default null)
returns void language plpgsql as $f$
begin
  insert into app.rides (ride_id, secret_hash, status, trust, received_date, schema_version,
    geom_version, platform, app_version, os_version, filter_version, budget_profile,
    consent_version, device_maker, device_model, operator_mccmnc, operator_source,
    network_group, sim_mccmnc, roaming, multi_sim, started_hour, duration_s, sample_count,
    test_bytes_down, test_bytes_up, from_station, to_station, line_ids, staged_on,
    publish_batch, published_on, period, period_rule, day_part)
  values (pg_temp.rid(n), sha256(n::text::bytea), st, 1, rcv, 1, '2026-12-20.2', 'android',
    appv, '16', fv, 'light', 1, maker, model, '42502', 'api', 'cellcom', '42502', false, false,
    coalesce(started, (rcv::timestamp + interval '7 hours') at time zone 'Asia/Jerusalem'),
    3600, 100, 0, 0, fr, t, array['coast'], case when staged then rcv + 1 end,
    batch, case when st = 'published' then rcv + 14 end,
    case when st = 'published' then batch end, case when st = 'published' then 'week' end,
    case when st = 'published' then 'morning' end);
  insert into app.ride_summaries (ride_id, sample_count, seconds, track_km, latency_med, dropouts)
  values (pg_temp.rid(n), 100, 3600, 50, lat, 0);
end $f$;
create function pg_temp.rule_of(n int) returns text language sql as $f$
  select coalesce(period_rule, '-') || '/' || status || '/' || coalesce(period, '-')
  from app.rides where ride_id = pg_temp.rid(n) $f$;

-- ---- labels ----------------------------------------------------------------------------
select is(app.week_label('2027-01-04'), '2027-W01', 'ISO week label');
select is(app.week_label('2027-01-03'), '2026-W53', 'ISO week of a Sunday belongs to the week before');
select is(app.month_label(app.batch_month('2027-03-29')), '2027-M04', 'the month of a batch is the month of its Thursday');
select is(app.month_label(app.batch_month('2027-04-04')), '2027-M04', 'every day of that week gives the same month');
select is(array[app.day_part(4), app.day_part(5), app.day_part(9), app.day_part(10), app.day_part(15), app.day_part(20)],
          array['night', 'morning', 'morning', 'midday', 'evening', 'night'], 'day parts');

-- ---- a run under the minimum decides nothing (ticket 0020, W30 re-check) ---------------
-- Rides 1-5: batch 2027-W01 on akko-nahariya. Ride 6: same batch, filter 2. Ride 7: not
-- staged. Rides 101-122: batch 2027-W02 on Haifa - Tel Aviv. Rides 201-220: 2027-W03.
select pg_temp.ride(n, '2027-01-05', 'akko', 'nahariya') from generate_series(1, 5) n;
select pg_temp.ride(6, '2027-01-05', 'nahariya', 'akko', fv => 2);
select pg_temp.ride(7, '2027-01-06', 'haifa-hof-hacarmel', 'tel-aviv-hahagana', staged => false);
select pg_temp.ride(n, '2027-01-12', 'haifa-hof-hacarmel', 'tel-aviv-hahagana') from generate_series(101, 122) n;
select pg_temp.ride(n, '2027-01-19', 'tel-aviv-hahagana', 'haifa-hof-hacarmel') from generate_series(201, 220) n;

select pg_temp.at('2027-01-17 04:00+02');
select is(app.weekly_release(), '{"released": 0}'::jsonb, '13 days after the batch Monday nothing is due');
select pg_temp.at('2027-01-18 04:00+02');
select is(app.weekly_release(), '{"released": 0}'::jsonb, 'Monday + 14: 5 rides due, under the 20 ride minimum, nothing released');
select is((select count(*)::int from app.rides where period_rule is not null), 0, 'and nothing decided');

delete from app.rides where ride_id in (pg_temp.rid(1), pg_temp.rid(2), pg_temp.rid(3));
select pg_temp.at('2027-01-25 04:00+02');
select is(app.weekly_release(), '{"released": 22, "batch": "2027-W02"}'::jsonb,
  'the next run releases batch W02 (22 rides); publish_batch is the run date minus 14 days');
select is(pg_temp.rule_of(4) || ' ' || pg_temp.rule_of(5), 'month/processed/- month/processed/-',
  'the 2 rides left of the small pair are counted after the deletion and held for the month');
select is(pg_temp.rule_of(101), 'week/published/2027-W02', 'a busy pair goes out with the ISO week of its start');
select is((select concat_ws('|', publish_batch, day_part, route_id, published_on) from app.rides where ride_id = pg_temp.rid(101)),
  '2027-W02|morning|haifa-jerusalem|2027-01-25', 'release columns: batch, day part, route, date');
select is(pg_temp.rule_of(6), '-/processed/-', 'a ride whose filter version is off the allowlist is not due');
select is(pg_temp.rule_of(7), '-/processed/-', 'an unstaged ride is not due');
select is(pg_temp.rule_of(201), '-/processed/-', 'a later batch is not due yet');

select pg_temp.at('2027-02-01 04:00+02');
select is(app.weekly_release(), '{"released": 22, "batch": "2027-W03"}'::jsonb,
  'after the month ends the held rides go out with batch W03');
select is(pg_temp.rule_of(4), 'month/published/2027-M01', 'a held ride carries the month of its batch');
select is(pg_temp.rule_of(6), '-/processed/-', 'still not due while its filter version is off the list');

update app.config set value = '[1, 2]' where key = 'publish_filter_versions';
select pg_temp.ride(n, '2027-01-26', 'akko', 'haifa-center') from generate_series(301, 320) n;
select pg_temp.at('2027-02-08 04:00+02');
select is(app.weekly_release(), '{"released": 21, "batch": "2027-W04"}'::jsonb,
  'allowing filter 2 makes ride 6 due; it is counted alone in its batch');
select is(pg_temp.rule_of(6), 'month/published/2027-M01', 'and goes out held, as a month (its month has ended)');
select is((select array_agg(batch || ':' || released_on || ':' || rides order by batch) from app.releases),
  array['2027-W02:2027-01-25:22', '2027-W03:2027-02-01:22', '2027-W04:2027-02-08:21'],
  'one release row per releasing run');
select is(app.weekly_release(), '{"released": 0}'::jsonb, 'a second run on the same day finds nothing due');

-- ---- field_stats thresholds (production config: 20 rides, 5 pairs, 4 batches, round 5) --
delete from app.rides;
delete from app.releases;
create temp table pairs (k int, fr text, t text) on commit drop;
insert into pairs values (0, 'akko', 'nahariya'), (1, 'haifa-hof-hacarmel', 'tel-aviv-hahagana'),
  (2, 'tel-aviv-savidor', 'ben-gurion-airport'), (3, 'lod', 'ashkelon'), (4, 'beer-sheva-north', 'dimona');
-- 25 SM-A over 5 pairs and 4 batches; 21 single models SM-C<n> and 6 SM-B the same way
-- (they fold into 'samsung (other models)', 27 rides); 22 Pixel 9 on one pair (not
-- named, its fold neither: 'other'); 7 rides of app 1.0.1 on one pair ('other' under 20).
select pg_temp.ride(n, '2027-01-05', p.fr, p.t, st => 'published', batch => '2027-W0' || (1 + n % 4),
                    lat => (100 + n)::real)
from generate_series(1, 25) n join pairs p on p.k = n % 5;
select pg_temp.ride(n, '2027-01-05', p.fr, p.t, st => 'published', batch => '2027-W0' || (1 + n % 4),
                    model => 'SM-C' || n)
from generate_series(26, 46) n join pairs p on p.k = n % 5;
select pg_temp.ride(n, '2027-01-05', p.fr, p.t, st => 'published', batch => '2027-W0' || (1 + n % 4),
                    model => 'SM-B')
from generate_series(47, 52) n join pairs p on p.k = n % 5;
select pg_temp.ride(n, '2027-01-05', 'akko', 'nahariya', st => 'published', batch => '2027-W01',
                    maker => 'google', model => 'Pixel 9', appv => case when n <= 66 then '1.0.1' else '1.0.0' end)
from generate_series(60, 81) n;
select lives_ok($$ select app.refresh_public_stats() $$, 'refresh_public_stats with the production thresholds');

create function pg_temp.fs(p_field text) returns text[] language sql as $f$
  select array_agg(value || ':' || kind || ':' || ride_count order by value collate "C") from app.field_stats
  where field = p_field $f$;
select is(pg_temp.fs('device_model'), array['SM-A:named:25', 'other:other:20', 'samsung (other models):fold:25'],
  'device_model: SM-A named, small models fold into their maker (27 -> 25), Pixel 9 on one pair goes to other');
select is(pg_temp.fs('device_maker'), array['other:other:20', 'samsung:named:50'],
  'device_maker: samsung named (52 -> 50); google, one pair, is other');
select is(pg_temp.fs('app_version'), array['android 1.0.0:named:65', 'other:other:5'],
  'app_version: 7 rides of one pair fold into other and round down to 5');
select is((select latency_med from app.field_stats where field = 'device_model' and value = 'SM-A'), 110::real,
  'medians are coarse: SM-A latency median 113 is published as 110');
select is((select latency_med is null and down_kbps_med is null from app.field_stats
           where field = 'app_version' and value = 'other'), true,
  'a row under 20 rides before rounding has no medians');
select is_empty($$ select 1 from app.field_stats where ride_count % 5 <> 0 or ride_count = 0 $$,
  'every count is a positive multiple of 5');

select * from finish();
rollback;
