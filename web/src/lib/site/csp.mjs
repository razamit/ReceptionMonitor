// Content Security Policy for the static site. Astro writes it as a <meta> tag on every
// page with hashes of its inline scripts and styles; netlify.toml adds the directives a
// meta tag cannot carry (frame-ancestors). Plain JS so astro.config.mjs can import it.

import { LOCAL_INGEST_BASE, resolveSiteEnv } from './buildEnv.mjs';

export const DEFAULT_BASEMAP = 'https://tiles.openfreemap.org/styles/positron';
/** Only a PUBLIC_FAKE_DATA=1 build may fall back to the local stack. */
export const DEFAULT_INGEST_BASE = LOCAL_INGEST_BASE;

/** Origin of an absolute http(s) URL, or null for a relative or invalid one. */
export function originOf(url) {
  if (!url || !/^https?:\/\//i.test(url)) return null;
  try {
    return new URL(url).origin;
  } catch {
    return null;
  }
}

/** Build-time settings from the environment. Throws when the data source is not set. */
export function siteEnv(env) {
  const r = resolveSiteEnv(env);
  return { dataBase: r.dataBase, basemap: env.PUBLIC_BASEMAP_STYLE || DEFAULT_BASEMAP, ingestBase: r.ingestBase };
}

/** The non-script, non-style directives. Every remote origin the site talks to is listed. */
export function cspDirectives(env) {
  const s = siteEnv(env);
  const remote = [...new Set([originOf(s.dataBase), originOf(s.basemap), originOf(s.ingestBase)].filter(Boolean))];
  const map = [...new Set([originOf(s.dataBase), originOf(s.basemap)].filter(Boolean))];
  return [
    "default-src 'self'",
    `connect-src 'self' ${remote.join(' ')}`.trim(),
    `img-src 'self' data: blob: ${map.join(' ')}`.trim(),
    "font-src 'self'",
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "manifest-src 'self'",
  ];
}

/** The `security.csp` block of the Astro config. */
export function astroCsp(env) {
  return {
    algorithm: 'SHA-256',
    directives: cspDirectives(env),
    scriptDirective: { resources: ["'self'"] },
    // React islands render style attributes (data colour swatches); MapLibre sets styles from JS.
    styleDirective: { resources: ["'self'", { resource: "'unsafe-inline'", kind: 'attribute' }] },
  };
}
