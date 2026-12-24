# 0044: with VoLTE or Wi-Fi calling, Android can say "in service" after the mobile network is gone

Status: open. Settle before dropout numbers are published. Owner: the Android radio work.
Source: docs/reviews/T0027-android-withdrawal-review.md, finding 12. Older than ticket 0027.

## Symptom
In a tunnel with no mobile network the app can record "not read" and not "no service", so the dropout is
missing or too short.

## Evidence
From the Android source, not seen on a phone. `getServiceState()` puts the registration for calls over
data on top of the modem's own:
- Android 10 to 12: a phone registered for VoLTE stays "in service" for as long as that registration lasts.
- Android 13 and 14 (15 and 16 not read): the same for a phone on Wi-Fi with Wi-Fi calling.
`PlatformTelephonyMapper.service` takes that answer, finds no network type, and the reading is left out.

## Why it matters
Tunnels are where riders lose the network, and dropouts per 100 km is a headline number. Too few
dropouts would make every operator look better.

## Scope to decide
- Device check: a long tunnel with VoLTE on, and one on train Wi-Fi with Wi-Fi calling on. The next field
  ride does this (docs/field/2026-12-24-android-field-test.md).
- If it shows, from Android 11: take service from the mobile registrations (transport WWAN) in
  `networkRegistrationInfoList`. Not tried. Android 10 gives apps no such list.
