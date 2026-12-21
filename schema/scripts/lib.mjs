// Loads the v1 schemas into one Ajv instance and exposes validators by name.
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import Ajv2020 from 'ajv/dist/2020.js';
import addFormats from 'ajv-formats';

export const SCHEMA_DIR = join(dirname(fileURLToPath(import.meta.url)), '..');
export const V1_DIR = join(SCHEMA_DIR, 'v1');
export const FIXTURE_DIR = join(SCHEMA_DIR, 'fixtures', 'v1');

// Schemas whose properties are data the phone sends. The response schema is
// server output and common holds only shared definitions.
export const SENT_SCHEMAS = ['ride', 'sample', 'chunk', 'finish', 'delete'];
export const ALL_SCHEMAS = ['common', ...SENT_SCHEMAS, 'response'];

export function readJson(path) {
  return JSON.parse(readFileSync(path, 'utf8'));
}

export function loadSchemas(dir = V1_DIR) {
  const schemas = {};
  for (const file of readdirSync(dir).filter((f) => f.endsWith('.schema.json'))) {
    schemas[file.replace('.schema.json', '')] = readJson(join(dir, file));
  }
  return schemas;
}

export function makeAjv(schemas = loadSchemas()) {
  const ajv = new Ajv2020({ allErrors: true, strict: true, strictTypes: false, strictRequired: false });
  addFormats(ajv, ['date', 'date-time', 'uuid']);
  for (const schema of Object.values(schemas)) ajv.addSchema(schema);
  return ajv;
}

export function validator(ajv, name) {
  const fn = ajv.getSchema(`urn:receptionmonitor:v1:${name}`);
  if (!fn) throw new Error(`unknown schema ${name}`);
  return fn;
}
