# ReceptionMonitor website

Static Astro site (React islands, Tailwind v4, MapLibre GL). It reads only the public
files of a release (format in `../schema/public/`), fetched in the browser from
`PUBLIC_DATA_BASE`. FAKE fixtures are an explicit opt-in: `PUBLIC_FAKE_DATA=1` ships them
with a "sample data" banner on every page. With neither variable set the build fails, and a
Netlify production build (`CONTEXT=production`) refuses the fake flag
(`src/lib/site/buildEnv.mjs`). Any island that reads a file marked `"fake": true` shows a
sample notice in its cards, whatever the build flag says.

```
npm ci
npm run fixtures      # writes fake public files to public/data/v1/ (sets PUBLIC_FAKE_DATA=1)
npm run dev:fake      # http://localhost:4321 on the fake fixtures
npm test              # unit tests of the data layer, fixtures checked against the public schemas
npm run build:fake    # static site in dist/ on the fake fixtures
npm run build         # real build: needs PUBLIC_DATA_BASE and PUBLIC_INGEST_BASE
npm run test:smoke    # Playwright: every page in Hebrew and English, no console errors (needs a build)
npm run test:export   # Playwright on a real local export of ../tools/export (see playwright.export.config.ts)
npm run check         # astro check (types)
```

Environment (build time):

- `PUBLIC_FAKE_DATA`: `1` for a build on the fake fixtures. Not allowed with `PUBLIC_DATA_BASE` or in production.
- `PUBLIC_DATA_BASE`: base URL of the public files, for example the R2 bucket. Required unless fake.
- `PUBLIC_BASEMAP_STYLE`: MapLibre style URL. Default: OpenFreeMap Positron (OSM data, no key).
- `PUBLIC_INGEST_BASE`: base of the ingest function; the deletion form posts to
  `<base>/ingest/v1/delete`. Required unless fake; a fake build defaults to the local Supabase
  stack, `http://127.0.0.1:54321/functions/v1`. In production both bases must be https.

Before the first weekly release there is no `index.json`. The build does not read it, so it
works; the data pages show their "could not load" message until the first release.

The origins of these three go into the Content Security Policy that Astro writes on every
page (`src/lib/site/csp.mjs`). `netlify.toml` adds the header-only rules, caching and
redirects; the smoke test server (`scripts/serve-dist.mjs`) applies the same file.

Text pages (`/method`, `/data`, `/privacy`, `/about`, `/klita`, `/app`, and `/en/...`) are
markdown in `src/content/pages/<lang>/`. The privacy page renders the W31 policy draft from
`../docs/store/privacy/<lang>.md`; HTML comments (REVIEW notes) are stripped at build time.
`npm run test:smoke` also runs axe (WCAG 2.1 A and AA) on every page type in both languages.

Layout: `src/lib/data/` is the data layer (no UI), `src/lib/map/` map helpers,
`src/components/<page>/` one island per page with a `use<Page>ViewModel` hook and plain
views, `src/views/` page bodies shared by both languages, `src/pages/` thin routes
(`/` Hebrew, `/en/` English), `src/i18n/` strings, `src/styles/tokens.css` every design token.
