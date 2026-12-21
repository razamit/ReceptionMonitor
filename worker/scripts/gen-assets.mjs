// Writes the random download test files into public/. Run before dev, test and
// deploy (wrangler runs it through the "build" command). Random bytes so that no
// proxy on the way can compress them. Sizes are binary megabytes.
import { randomBytes } from "node:crypto";
import { mkdirSync, statSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const MIB = 1024 * 1024;
const FILES = [
  { name: "down-1m.bin", size: 1 * MIB },
  { name: "down-4m.bin", size: 4 * MIB },
];

const publicDir = join(dirname(fileURLToPath(import.meta.url)), "..", "public");
mkdirSync(publicDir, { recursive: true });

for (const { name, size } of FILES) {
  const path = join(publicDir, name);
  let current = -1;
  try {
    current = statSync(path).size;
  } catch {
    // File does not exist yet.
  }
  if (current === size) continue;
  writeFileSync(path, randomBytes(size));
}
