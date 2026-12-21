// Static Astro site. Data is fetched at runtime from PUBLIC_DATA_BASE (R2 in
// production). Without it the build uses the fake fixtures in public/data/.
import { defineConfig } from 'astro/config';
import react from '@astrojs/react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  output: 'static',
  trailingSlash: 'ignore',
  integrations: [react()],
  // MapLibre is one lazy chunk of about 1 MB; it loads only on the map page.
  vite: { plugins: [tailwindcss()], build: { chunkSizeWarningLimit: 1200 } },
});
