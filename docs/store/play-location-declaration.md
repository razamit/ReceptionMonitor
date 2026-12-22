# Play fine location declaration (category Network diagnostics)

Draft for W29 S1 (plan section 9, decision 2). Due from 2027-01-27 for apps targeting Android 17 (API 37). The plan says to draft it now.

## Does the app fit the category

The plan, section 9: "Category "Network diagnostics"; reason: the cell APIs need fine location (RR 2)." The research behind it, `docs/research/routes-report.md` line 42: the new declaration is required for every app that requests `ACCESS_FINE_LOCATION`, "explaining why coarse location or the location button is not enough"; the categories include "Network diagnostics" and "Live tracking"; "Our technical reason is solid: the cell info APIs themselves require fine location."

Fit check: the app measures cellular signal quality, network type, latency and throughput and ties each result to a position on the rail line. That is network diagnostics. Live tracking does not fit, since the app does not share a live position with anyone.

Not verified: the current wording of the category in Play Console. The research quotes the category names from Play's preview page. The owner reads the live form in W29 S3 and, if "Network diagnostics" is not offered or reads differently, W29 stops and reports, since the plan has no second category.

## Declaration text (paste into the "why do you need fine location" field)

ReceptionMonitor measures mobile network quality on train rides: signal strength and quality, network type, serving cell, band and channel, latency and speed. Android's cell information and signal strength APIs return results only to an app that holds the precise location permission. Coarse location is not enough to read them, so the app cannot do its main task without ACCESS_FINE_LOCATION. Precise position is also what lets each measurement be placed on a rail segment. The app requests the permission only after the rider reads the in-app disclosure and agrees, and it uses location only while a ride is being recorded, from a Start ride tap to Stop. It never requests background location. Points away from the rail line, and points inside the stations where the rider boards and leaves, are deleted on the phone before upload. The raw GPS trace never leaves the phone. Only the position along the rail line is uploaded and published.

## Related answers

- Prominent disclosure and consent before any collection: the W31 consent screen; text in `docs/store/consent/`.
- Location use is foreground only through the `location` foreground service: see `play-foreground-service.md`.
- Permission used with the Data safety answers: `data-safety.md` (Location, precise and approximate).
- Policy on location access: the app does not use location for ads, and does not sell it.
