// Which data the site is built on, decided once from the environment. Plain JS so
// astro.config.mjs, make-fixtures.mjs and the browser code can all share it.
//
// Fake sample data is an explicit opt-in (PUBLIC_FAKE_DATA=1), never a fallback:
// - PUBLIC_FAKE_DATA=1: the bundled fixtures under /data/v1/, the sample banner and
//   noindex. The deletion form may point at the local Supabase stack. Never allowed in
//   a Netlify production build (CONTEXT=production).
// - Otherwise PUBLIC_DATA_BASE and PUBLIC_INGEST_BASE must both be set. In a Netlify
//   production build both must be https.
// Anything else throws, which fails the build.

export const FIXTURE_BASE = '/data/v1/';
export const LOCAL_INGEST_BASE = 'http://127.0.0.1:54321/functions/v1';

export class SiteEnvError extends Error {}

const isHttps = (url) => /^https:\/\/[^/]/i.test(url);

/** Resolves the site settings, or throws SiteEnvError with what to set. */
export function resolveSiteEnv(env) {
  const flag = (env.PUBLIC_FAKE_DATA ?? '').trim();
  if (flag !== '' && flag !== '1') {
    throw new SiteEnvError(`PUBLIC_FAKE_DATA must be 1 or unset, not "${flag}".`);
  }
  const fake = flag === '1';
  const production = env.CONTEXT === 'production';
  const dataBase = (env.PUBLIC_DATA_BASE ?? '').trim();
  const ingestBase = (env.PUBLIC_INGEST_BASE ?? '').trim();

  if (fake) {
    if (production) throw new SiteEnvError('PUBLIC_FAKE_DATA=1 is not allowed in a production build.');
    if (dataBase) throw new SiteEnvError('Set PUBLIC_FAKE_DATA=1 or PUBLIC_DATA_BASE, not both.');
    return { fake: true, dataBase: FIXTURE_BASE, ingestBase: ingestBase || LOCAL_INGEST_BASE };
  }
  if (!dataBase) {
    throw new SiteEnvError('PUBLIC_DATA_BASE is not set. Set it to the released data, or set PUBLIC_FAKE_DATA=1 for a local build on sample data.');
  }
  if (!ingestBase) {
    throw new SiteEnvError('PUBLIC_INGEST_BASE is not set. The deletion form needs the ingest service address.');
  }
  if (production && (!isHttps(dataBase) || !isHttps(ingestBase))) {
    throw new SiteEnvError('In production PUBLIC_DATA_BASE and PUBLIC_INGEST_BASE must be https addresses.');
  }
  return { fake: false, dataBase, ingestBase };
}
