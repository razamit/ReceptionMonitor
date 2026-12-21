-- ReceptionMonitor W05 fix round: table rules the review found missing
-- (docs/reviews/W05-review.md findings 4, 5 and 8). The tables are empty everywhere
-- this runs (no hosted project yet), so the new checks validate at once.

-- Finding 4. A Play Integrity or App Attest token carries its request time. The token is
-- needed only until finish_ride has checked it against the content hash, so a ride that
-- is no longer open keeps no token. attestation_kind stays as the record of how the
-- ride was attested (trust says the outcome).
alter table app.rides drop constraint rides_check1;
alter table app.rides add constraint rides_attestation_kind_with_token
  check (attestation_token is null or attestation_kind is not null);
alter table app.rides add constraint rides_attestation_token_open_only
  check (status = 'open' or attestation_token is null);

-- Finding 5 and plan T10. open_until and ride_stubs.expires_at sit beside a ride ID for
-- up to 24 hours. Stored on the hour (W06 rounds the expiry up), they no longer give the
-- upload time to the microsecond. The epoch is compared as numeric: the cast to bigint
-- in the old started_hour check rounded 07:00:00.4 down to the hour and let it pass.
alter table app.rides add constraint rides_open_until_on_hour
  check (extract(epoch from open_until) % 3600 = 0);
alter table app.ride_stubs add constraint ride_stubs_expires_at_on_hour
  check (extract(epoch from expires_at) % 3600 = 0);
alter table app.rides drop constraint rides_started_hour_check;
alter table app.rides add constraint rides_started_hour_check
  check (extract(epoch from started_hour) % 3600 = 0);

-- Finding 8. Positions are stored to 5 decimals (about 1 m), as the data contract sends
-- them. A float8 with 5 decimals survives the round trip through numeric unchanged.
alter table app.samples add constraint samples_lat_5_decimals
  check (lat = round(lat::numeric, 5)::double precision);
alter table app.samples add constraint samples_lon_5_decimals
  check (lon = round(lon::numeric, 5)::double precision);

-- Finding 8. Event values are a radio type or a cell ID, never free text.
alter table app.ride_events add constraint ride_events_from_value_short
  check (char_length(from_value) between 1 and 32);
alter table app.ride_events add constraint ride_events_to_value_short
  check (char_length(to_value) between 1 and 32);

-- Finding 8, plan section 4: a value is named in field_stats only with at least 20
-- rides; smaller values fold into their maker or into 'other', which may be smaller.
alter table app.field_stats add constraint field_stats_named_value_floor
  check (ride_count >= 20 or value = 'other');
