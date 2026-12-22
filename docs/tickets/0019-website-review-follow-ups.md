# 0019: website review follow-ups (W25 to W27)

Status: open. Leftovers of docs/reviews/W25-W27-review.md after the fix round on branch
fix-web (blockers 1 and 2, should-fix 3 to 8 and 10, notes 12, 13 and part of 14 are fixed there;
see docs/reports/W27.md, "Fix round").

## Items
1. W24 must write the `<metric>_n` columns of `route_stats` (schema/public/v1,
   20 columns now). The site treats a missing count as 0 and hides that value.
2. Should-fix 9: the line strips and the ride charts have no text alternative. Strips are
   `role="img"` with only the network and metric as a label, values sit in `title`
   attributes (`web/src/components/line/LineStrips.tsx`); ride charts are `aria-hidden`
   (`RideChart.tsx`). Add a visually hidden table per strip or a "show as table" toggle.
   The W25 report's claim that the line view carries the same data as text is not true
   until then.
3. Should-fix 7, alternative: move the base map to the plan's PMTiles on R2, so no third
   party sees map visitors. The policy now names OpenFreeMap and Netlify instead.
4. Note 14, rest (Hebrew wording): "מקטעים" is used for both legs and segments on the
   method page; pick one word for each. (The skip link and "פס התדרים" are fixed.)
5. Note 15: `rankStretches` (`web/src/lib/data/stats.ts`) can list the same stretch as both
   best and weakest when few windows are valid.
6. Note 16: `[data-reveal]` starts at opacity 0 (`global.css`); without the script, page
   headings stay hidden. Gate it on a `js` class.
7. Note 17: `hreflang` links are relative (`Layout.astro`); they must be absolute. Add a
   canonical link. Needs the final site address.
8. Note 18: route pages are built from repo geometry while islands read the released one,
   so a version gap shows "unknown route". The smoke tests answer the base map locally, so
   the CSP is untested against the live style. `npm ci` reports moderate advisories.
   `.prose code` in tables is 12.6px, under the 14px rule.
9. Note 19: W07 needs CORS for the deletion form, and the R2 bucket needs CORS for the
   data.
10. Deploy previews: a `PUBLIC_FAKE_DATA=1` build is allowed outside production and its
    deletion form defaults to the local stack. Decide whether Netlify preview contexts
    should also need `PUBLIC_INGEST_BASE`.
