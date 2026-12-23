-- W24 S1/S2: app.weekly_release (plan section 4, ticket 0020) with the production
-- publication config: a batch needs 20 releasable rides, a pair cell under 5 rides is held
-- until every week of its month is due.
begin;
create extension if not exists pgtap with schema extensions;
select plan(33);

create function pg_temp.at(t timestamptz) returns void language sql as $f$
  delete from app.test_clock;
  insert into app.test_clock values (true, extract(epoch from t)::bigint) $f$;
create function pg_temp.rid(n int) returns uuid language sql immutable as $f$
  select (lpad(to_hex(n), 8, '0') || '-0000-4000-8000-000000000000')::uuid $f$;
-- A processed, staged ride received on day rcv which it started at 07:00.
create function pg_temp.ride(n int, rcv date, fr text, t text, fv int default 1,
                             staged boolean default true)
returns void language plpgsql as $f$
begin
  insert into app.rides (ride_id, secret_hash, status, trust, received_date, schema_version,
    geom_version, platform, app_version, os_version, filter_version, budget_profile,
    consent_version, device_maker, device_model, operator_mccmnc, operator_source,
    network_group, sim_mccmnc, roaming, multi_sim, started_hour, duration_s, sample_count,
    test_bytes_down, test_bytes_up, from_station, to_station, line_ids, staged_on)
  values (pg_temp.rid(n), sha256(n::text::bytea), 'processed', 1, rcv, 1, '2026-12-20.2', 'android',
    '1.0.0', '16', fv, 'light', 1, 'samsung', 'SM-A', '42502', 'api', 'cellcom', '42502', false, false,
    (rcv::timestamp + interval '7 hours') at time zone 'Asia/Jerusalem',
    3600, 100, 0, 0, fr, t, array['coast'], case when staged then rcv + 1 end);
  insert into app.ride_summaries (ride_id, sample_count, seconds, track_km, dropouts)
  values (pg_temp.rid(n), 100, 3600, 50, 0);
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

-- Rides 8-10: batch 2027-W01 on the pair of rides 4 and 5, staged late. With the 2 decided
-- rides they would make 5. Ride 330: a rare pair in the last week of January.
select pg_temp.ride(n, '2027-01-05', 'nahariya', 'akko') from generate_series(8, 10) n;
select pg_temp.ride(n, '2027-01-26', 'akko', 'haifa-center') from generate_series(301, 320) n;
select pg_temp.ride(330, '2027-01-28', 'nahariya', 'haifa-center');
select pg_temp.at('2027-02-01 04:00+02');
select is(app.weekly_release(), '{"released": 20, "batch": "2027-W03"}'::jsonb,
  'January has ended but its last week is not due: the held rides wait (ticket 0029)');
select is(pg_temp.rule_of(4), 'month/processed/-', 'a held ride is still held on 1 February');
select is((select array_agg(distinct pg_temp.rule_of(n)) from generate_series(8, 10) n), array['month/processed/-'],
  'rides staged late are counted without the decided rides of their cell: 3, so held');
select is(pg_temp.rule_of(6), '-/processed/-', 'still not due while its filter version is off the list');

update app.config set value = '[1, 2]' where key = 'publish_filter_versions';
select pg_temp.at('2027-02-08 04:00+02');
select is(app.weekly_release(), '{"released": 27, "batch": "2027-W04"}'::jsonb,
  'the last week of January is due: its 20 week rides and all 7 held rides of the month go out');
select is(pg_temp.rule_of(6), 'month/published/2027-M01',
  'allowing filter 2 made ride 6 due; it is counted alone in its batch and goes out as a month');
select is((select array_agg(distinct pg_temp.rule_of(n) || '/' || (select r.published_on from app.rides r where r.ride_id = pg_temp.rid(n)))
           from unnest(array[4, 5, 8, 9, 10, 330]) n), array['month/published/2027-M01/2027-02-08'],
  'held rides of the first and of the last week of a month leave in the same run with the same month');
select is((select array_agg(batch || ':' || released_on || ':' || rides order by batch) from app.releases),
  array['2027-W02:2027-01-25:22', '2027-W03:2027-02-01:20', '2027-W04:2027-02-08:27'],
  'one release row per releasing run');
select is(app.weekly_release(), '{"released": 0}'::jsonb, 'a second run on the same day finds nothing due');

-- ---- the end of a year, and a run that is late (ticket 0029) ------------------------------
-- Batch of 20 December 2027 and batch of 27 December (its Thursday is 30 December, its last
-- two days are in 2028): 20 rides on a busy pair and 1 on a rare one each.
select pg_temp.ride(n, '2027-12-21', 'akko', 'haifa-center') from generate_series(501, 520) n;
select pg_temp.ride(530, '2027-12-21', 'akko', 'nahariya');
select pg_temp.ride(n, '2027-12-28', 'akko', 'haifa-center') from generate_series(601, 620) n;
select pg_temp.ride(630, '2028-01-02', 'akko', 'nahariya');
select pg_temp.at('2028-01-03 04:00+02');
select is(app.weekly_release(), '{"released": 20, "batch": "2027-W51"}'::jsonb,
  'the first run of 2028: December has ended, its last week is not due');
select is(pg_temp.rule_of(530), 'month/processed/-', 'so its held ride waits');
select pg_temp.at('2028-01-13 04:00+02');
select is(app.weekly_release(), '{"released": 22, "batch": "2027-W52"}'::jsonb,
  'the next run comes three days late, on a Thursday');
select is(pg_temp.rule_of(530) || ' ' || pg_temp.rule_of(630), 'month/published/2027-M12 month/published/2027-M12',
  'both held rides leave in it, the one received on 2 January too, with the month 2027-M12');

-- ---- a missing threshold stops the run (W24 review, finding 3) --------------------------
select pg_temp.ride(n, '2028-01-11', 'akko', 'nahariya') from generate_series(401, 403) n;
select pg_temp.at('2028-01-31 04:00+02');
create function pg_temp.with_publication(v jsonb) returns text language plpgsql as $f$
declare
  answer text;
begin
  update app.config set value = v where key = 'publication';
  answer := app.weekly_release()::text;
  return answer;
exception when raise_exception then
  return sqlerrm;
end $f$;
select is(pg_temp.with_publication('{"small_pair_rides": 5}'), 'weekly_release: publication config missing',
  'without min_batch_rides the run stops');
select is(pg_temp.with_publication('{"min_batch_rides": 20}'), 'weekly_release: publication config missing',
  'without small_pair_rides the run stops');
select is(pg_temp.with_publication('{"min_batch_rides": 0, "small_pair_rides": 5}'),
  'weekly_release: publication config missing', 'a threshold of 0 stops the run too');
select is(pg_temp.rule_of(401), '-/processed/-', 'and nothing was released or decided');
delete from app.config where key = 'publish_filter_versions';
select throws_ok('select app.refresh_public_stats()', 'P0001', 'refresh_public_stats: config missing',
  'the statistics are not rebuilt without the filter allowlist');

select * from finish();
rollback;
