// Usage: node scripts/validate.mjs <schema-name> <file.json> [more files]
// Exits 1 when any file fails. Prints errors without payload values.
import { makeAjv, readJson, validator } from './lib.mjs';

const [name, ...files] = process.argv.slice(2);
if (!name || files.length === 0) {
  console.error('usage: validate.mjs <ride|sample|chunk|finish|delete|response> <file.json>...');
  process.exit(2);
}
const validate = validator(makeAjv(), name);
let failed = 0;
for (const file of files) {
  if (validate(readJson(file))) {
    console.log(`ok   ${file}`);
  } else {
    failed += 1;
    console.log(`FAIL ${file}`);
    for (const e of validate.errors) console.log(`     ${e.instancePath || '/'} ${e.keyword} ${e.message}`);
  }
}
process.exit(failed ? 1 : 0);
