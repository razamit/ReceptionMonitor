# Store pack drafts (W29 S1)

Text only. No account was touched and nothing was submitted. Everything marked TO CONFIRM waits on a decision or a value that does not exist yet (hostnames, contact email, final package ID).

| File | What it is |
|---|---|
| `listing/en.md`, `listing/he.md` | Play and App Store listing text, English and Hebrew |
| `listing/check-limits.py` | Checks each field against the limits below, and for em dashes |
| `data-safety.md` | Play Data safety answers, each traced to `schema/disclosure.json` |
| `apple-privacy-label.md` | App Store privacy nutrition label answers, same method |
| `gen-label-tables.py` | Generates the per-field tables of the two files above from `disclosure.json` |
| `play-foreground-service.md` | Foreground service declaration text and the shot list for its video |
| `play-location-declaration.md` | Fine location declaration, category Network diagnostics |
| `app-review-notes.md` | App Review notes on background location |
| `console-checklist.md` | What the owner does in each console |

## Limits used

These are the store limits as known when the drafts were written. They were not re-fetched from the consoles during this work, so the owner checks each against the console field when pasting; the checker's numbers are the only guard until then.

| Field | Limit | Store |
|---|---|---|
| App name | 30 characters | Google Play, App Store |
| Short description | 80 characters | Google Play |
| Full description | 4000 characters | Google Play |
| What's new | 500 characters | Google Play |
| Subtitle | 30 characters | App Store |
| Promotional text | 170 characters | App Store |
| Description | 4000 characters | App Store |
| Keywords | 100 characters including commas | App Store |
| What's New | 4000 characters | App Store |
| App Review notes | 4000 characters | App Store |

Play source: Play Console help, "Create and set up your app" and "Add preview assets". App Store source: App Store Connect help, "Platform version information". Run `python3 -I docs/store/listing/check-limits.py docs/store/listing`.

## Regenerating the traced tables

`python3 -I docs/store/gen-label-tables.py <repo root> play` and `... apple`. The summary rows above each table were compared to the generated output field by field in W29a; no field was missing or extra.
