// The site on a real local export of tools/export instead of the fake fixtures (W24 S3).
// Build first: PUBLIC_DATA_BASE=http://localhost:4331/ PUBLIC_INGEST_BASE=http://127.0.0.1:54321/functions/v1 npm run build
// Then: RM_EXPORT_DIR=/tmp/rm-export/public npm run test:export
import { defineConfig } from '@playwright/test';
import base from './playwright.config.ts';

const SITE = 4330;
const DATA = 4331;

export default defineConfig({
  ...base,
  testDir: 'tests/export',
  workers: 2,
  use: { ...base.use, baseURL: `http://localhost:${SITE}` },
  webServer: [
    { command: `node scripts/serve-dist.mjs ${SITE}`, url: `http://localhost:${SITE}/`, reuseExistingServer: false },
    {
      command: `node scripts/serve-export.mjs "${process.env.RM_EXPORT_DIR ?? ''}" ${DATA}`,
      url: `http://localhost:${DATA}/index.json`,
      reuseExistingServer: false,
    },
  ],
});
