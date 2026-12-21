# ReceptionMonitor website

Static Astro site (React islands, Tailwind v4, MapLibre GL). It reads only the public
files of a release (format in `../schema/public/`), fetched in the browser from
`PUBLIC_DATA_BASE`. Without that variable the build ships FAKE fixtures and shows a
"sample data" banner on every page.

```
npm ci
npm run fixtures      # writes fake public files to public/data/v1/ (also runs before dev, build, test)
npm run dev           # http://localhost:4321
npm test              # unit tests of the data layer, fixtures checked against the public schemas
npm run build         # static site in dist/
npm run test:smoke    # Playwright: every page in Hebrew and English, no console errors (needs a build)
npm run check         # astro check (types)
```

Environment (build time):

- `PUBLIC_DATA_BASE`: base URL of the public files, for example the R2 bucket. Unset means fixtures.
- `PUBLIC_BASEMAP_STYLE`: MapLibre style URL. Default: OpenFreeMap Positron (OSM data, no key).

Layout: `src/lib/data/` is the data layer (no UI), `src/lib/map/` map helpers,
`src/components/<page>/` one island per page with a `use<Page>ViewModel` hook and plain
views, `src/views/` page bodies shared by both languages, `src/pages/` thin routes
(`/` Hebrew, `/en/` English), `src/i18n/` strings, `src/styles/tokens.css` every design token.
