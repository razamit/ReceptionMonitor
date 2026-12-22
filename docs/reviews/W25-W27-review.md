# W25 to W27 review: website

Reviewer: Claude (Fable 5.2), standard review, read only. Tree: `web/` and `schema/public/` on main at 22fe6c7 (merges 35075f2 and 4aa057b).

Ran: `npm ci`, `npm test` (8 files, 54 tests pass), `npm run build` (42 pages), and read the built CSP, banner and robots tag in `dist/index.html`. Not run: Playwright and axe.

Verdict: 2 blockers, 8 should-fix, 9 notes. No deploy before the blockers are fixed.

## What holds

- Segment values, map colours, the comparison panel and line strips all go through `cellValue` (`web/src/lib/data/stats.ts:76`), which hides value and bin under 5 rides per metric.
- Fonts are self-hosted (12 woff2 files in `dist/_astro`, no Google host in `dist`). The only third-party origin is the base map.
- The site fetches public files only. Ride IDs are checked as UUID v4 before a fetch. The deletion form sends the ID and code in the body only, with no credentials and no referrer.
- REVIEW and TO CONFIRM comments do not reach the built privacy page.
- With `PUBLIC_DATA_BASE` set, `make-fixtures.mjs` deletes the fixtures, so they are not shipped beside real data.

## Blockers

1. **Operators table shows signal from fewer than 5 rides.** `web/src/components/operators/OperatorsTable.tsx:39` tests `r.rides`, the count of all rides. `route_stats` has no count per metric (`schema/public/v1/route_stats.schema.json`, `web/scripts/fixtures/aggregate.mjs` `routeRows`). Failure: "all phones", 6 rides of which 1 is Android, and the table prints that one phone's RSRP as the network's median. The same holds for any metric that only some rides measured. Fix: add `<metric>_n` columns to `route_stats` as in `segment_stats`, and gate each cell on its own count. W24 must write them.

2. **Fake data can be shown as real, and a production build without env vars still deploys.** The only flag is the absence of `PUBLIC_DATA_BASE` at build time (`web/src/lib/data/client.ts:89`, `web/src/layouts/Layout.astro:22`).
   - Left unset in production: the public address serves made-up numbers under real operator names. The banner, `noindex` and `"fake": true` are there, but a screenshot of the map or table carries none of them. The deletion form then posts the ride ID and secret to `http://127.0.0.1:54321` on the visitor's machine (`web/src/lib/delete/DeleteRideManager.ts:82`), and the CSP allows it (`web/src/lib/site/csp.mjs:6`).
   - Set, but pointing at files with `"fake": true` (a bucket seeded with fixtures before W24 exists): no banner at all. Only the ride page reads `index.fake`. `types.ts:15` says "the site shows a banner when set", which map, line and operators do not do.
   
   Fix: fail the build when Netlify `CONTEXT` is `production` and either variable is missing; make every island show the sample notice when `index.fake` is true; mark sample data inside the map and table cards, not only at the page top.

## Should-fix

3. **Method page, server checks are wrong** (`web/src/content/pages/en/method.md:38`, same line in `he`). It says the server rejects "speeds no train reaches" and "rides from outside the Israeli networks". In the plan (section 4, C4 and C5) both are soft checks: the ride is kept and not published. "Israeli networks" is also wrong: MCC 425 includes Jawwal and Ooredoo, which the site lists as groups. Fix: list C1 to C3 as rejections, C4 and C5 as "kept, not published", and say "networks with the 425 country code".

4. **"One to two weeks after upload" overclaims** (`method.md:54`, `i18n/en.ts` and `he.ts` `ride.intro`, `ride.notFound`). Plan section 4: a batch under 20 rides waits for the next release, and a ride on a station pair with under 5 rides waits until the month ends. Early on most rides will wait longer. Fix: "at least one week, longer while there are few rides", and state the two rules on the method page.

5. **"Only the position along the line is sent"** (`en/method.md:14`, `he/method.md:14`). The upload carries snapped `lat`/`lon` (plan section 2). A reader takes this as "no coordinates leave the phone". Fix: "the point on the track is sent, not the raw GPS fix; the public files carry only line and kilometre".

6. **Data page describes the format wrongly** (`en/data.md:22`, `he/data.md:22`): "one array per column". The files hold a `columns` array and one array per row (`web/src/lib/data/table.ts`).

7. **Privacy policy omits who sees a site visitor.** The site loads style, tiles and glyphs from `tiles.openfreemap.org` and is hosted on Netlify; both see the visitor's IP. `docs/store/privacy/*.md` names Supabase, Cloudflare and GitHub only. Fix: add both, or move the base map to the plan's PMTiles on R2.

8. **No visible keyboard focus on the segmented controls** (`web/src/components/ui/Segmented.tsx:20`). The radio is `sr-only`, so the focus outline is clipped. axe does not catch this. Fix: `has-[:focus-visible]:outline` on the label.

9. **Line view and ride charts have no text alternative.** Strips are `role="img"` with only the network and metric as a label; per-kilometre values sit in `title` attributes (`web/src/components/line/LineStrips.tsx:58`). Ride charts are `aria-hidden` (`RideChart.tsx:60`). The W25 report's claim that the line view "carries the same data as text" is not true. Fix: a visually hidden table per strip, or a "show as table" toggle.

10. **Deletion form details.** A 404 (unknown ride) or 422 gets "check your connection" (`DeleteRideManager.ts:59`); give 404 its own text. `type="password"` (`DeleteIsland.tsx:49`) makes browsers offer to save the code; add `autoComplete="one-time-code"` or use a text field. Hebrew method page names the picker "נסיעות שנספרות" while the control is labelled "אילו נסיעות" (`he/method.md:50`, `he.ts` `common.trust`).

## Notes

11. **For the owner to approve.** `about.md` (both languages) tells the Haifa to Jerusalem origin story and names RZ AI Labs as operator and controller. Footer, about, data and klita pages link `github.com/razamit/...`, which shows the owner's account name. `privacy@rzailabs.com` is still a placeholder and appears on about, the policy and the form errors. The klita page describes a third party's site by name. The policy has had no lawyer (decision 15).
12. App page (`app.md:25`) says the ride stops under 10 percent battery; decision 18 adds "only when not charging".
13. Method page does not say that 5G includes NSA (decision 19), which matters for "time on 5G".
14. Hebrew: "דלג לתוכן" is singular while the site uses plural; "מקטעים" is used for both legs and segments on the method page; "התדר" for band should be "פס התדרים".
15. `rankStretches` (`stats.ts:137`): with few valid windows the same stretch is listed as both best and weakest.
16. `[data-reveal]` starts at opacity 0 (`global.css:28`); if the script does not run, page headings stay hidden. Gate on a `js` class.
17. `hreflang` links are relative (`Layout.astro:31`); they must be absolute. No canonical link.
18. Route pages are built from the repo geometry, the islands read the released one; a version gap gives "unknown route". Smoke tests answer the base map locally, so the CSP is untested against the live style. `npm ci` reports 4 moderate advisories. `.prose code` in tables is 12.6px, under the 14px rule.
19. Open from the W27 report and still true: W07 needs CORS for the form, and the R2 bucket needs CORS for the data.

## Re-check

Fix diff only: `git diff 6dec372^1 6dec372` ("Merge website fix round"). Ran `npm test` (10 files, 69 tests pass) and five builds: no variables (fails, as intended), `PUBLIC_FAKE_DATA=1` (passes, banner present), `CONTEXT=production` with the fake flag (fails), production with data base but no ingest base (fails), production with both as https (passes: no banner, no `dist/data`, no 127.0.0.1 in `dist`, CSP lists only the two given origins and the base map). Playwright not run.

| # | Finding | State |
|---|---|---|
| 1 | Operators table under 5 rides per metric | Fixed. `routeCell` gates each value on its own `<metric>_n`; a missing count is 0 and hides the value. Schema and fixtures carry the counts. W24 must write them (ticket 0019 item 1) |
| 2 | Fake data shown as real, production build without variables | Fixed. Fake data is opt-in (`PUBLIC_FAKE_DATA=1`), refused in production; without it both variables are required, https in production. Islands read `index.fake` and mark the map, panel, strips and tables |
| 3 | Method page server checks | Fixed, matches C1 to C5 |
| 4 | "One to two weeks" | Fixed in method page and ride strings |
| 5 | "Only the position along the line is sent" | Fixed |
| 6 | Data page format | Fixed |
| 7 | Policy omits Netlify and OpenFreeMap | Fixed in both policy languages |
| 8 | Segmented control focus | Fixed |
| 9 | Line strips and ride charts without text alternative | Not fixed, moved to ticket 0019 item 2 |
| 10 | Deletion form details | Fixed: 404 and other 4xx have their own text, the Hebrew picker name matches |

No new blocker. Two small notes on the fix:

- The deletion code field is now `type="text"`, so the code is readable on screen while typed. Acceptable for a code the rider pastes; `autoComplete="off"` stays.
- A Netlify deploy preview may still build on fake data with the local ingest address (ticket 0019 item 10). It carries the banner and `noindex`.
