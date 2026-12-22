// Static Astro site. Data is fetched at runtime from PUBLIC_DATA_BASE (R2 in
// production). Fake fixtures in public/data/ only with PUBLIC_FAKE_DATA=1; with neither
// set the build fails (src/lib/site/buildEnv.mjs).
import { defineConfig } from 'astro/config';
import { loadEnv } from 'vite';
import react from '@astrojs/react';
import tailwindcss from '@tailwindcss/vite';
import { astroCsp } from './src/lib/site/csp.mjs';
import { resolveSiteEnv } from './src/lib/site/buildEnv.mjs';
import stripComments from './src/lib/site/stripComments.mjs';

const env = { ...loadEnv(process.env.NODE_ENV ?? 'production', process.cwd(), 'PUBLIC_'), ...process.env };
// Throws, and so fails the build, when the data source or the ingest address is missing.
resolveSiteEnv(env);

export default defineConfig({
  output: 'static',
  trailingSlash: 'ignore',
  integrations: [react()],
  markdown: { syntaxHighlight: false },
  // A <meta> CSP with hashes of every inline script and style; netlify.toml adds headers.
  security: { csp: astroCsp(env) },
  // MapLibre is one lazy chunk of about 1 MB; it loads only on the map page.
  // The privacy policy is read from ../docs/store/privacy/ at build time.
  vite: { plugins: [stripComments(), tailwindcss()], build: { chunkSizeWarningLimit: 1200 }, server: { fs: { allow: ['..'] } } },
});
