// Fails when a field of a sent schema has no entry in disclosure.json, when an
// entry names a field no schema has, when an entry is malformed or contradicts
// itself, or when a sent schema is not closed (closedObjectProblems).
// Usage: node scripts/check-disclosure.mjs [schema-dir] [disclosure.json]
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import Ajv2020 from 'ajv/dist/2020.js';
import { SCHEMA_DIR, SENT_SCHEMAS, V1_DIR, loadSchemas, readJson } from './lib.mjs';

// Lists every property path of a schema, following local and cross-schema $refs.
// Container fields are listed too (for example "attestation" and "attestation.kind").
export function schemaFields(schemas, name) {
  const out = new Set();
  const byId = {};
  for (const s of Object.values(schemas)) byId[s.$id] = s;

  const resolve = (ref, root) => {
    const [base, pointer = ''] = ref.split('#');
    const doc = base ? byId[base] : root;
    if (!doc) throw new Error(`unresolved $ref ${ref}`);
    let node = doc;
    for (const part of pointer.split('/').filter(Boolean)) node = node[part];
    return { node, root: doc };
  };

  const walk = (node, root, prefix, stopAtSchemaRefs) => {
    if (!node || typeof node !== 'object') return;
    if (node.$ref) {
      const target = resolve(node.$ref, root);
      // A property that points to a whole other sent schema (chunk.ride,
      // chunk.samples) is a container; that schema's fields are checked under
      // its own name.
      if (stopAtSchemaRefs && !node.$ref.includes('#') && SENT_SCHEMAS.includes(target.root.$id.split(':').pop())) return;
      walk(target.node, target.root, prefix, true);
    }
    for (const [key, child] of Object.entries(node.properties || {})) {
      const path = prefix ? `${prefix}.${key}` : key;
      out.add(path);
      walk(child, root, path, true);
    }
    if (node.items) walk(node.items, root, prefix, true);
    for (const k of ['allOf', 'anyOf', 'oneOf']) for (const sub of node[k] || []) walk(sub, root, prefix, true);
    // An `if` only tests values: a property named there admits nothing, because
    // additionalProperties looks at sibling `properties` only. So it is not walked.
    for (const k of ['then', 'else']) if (node[k]) walk(node[k], root, prefix, true);
  };
  walk(schemas[name], schemas[name], '', true);
  return out;
}

// Keywords that would let a field through without a `properties` entry, so the
// field walk above would not see it.
export const OPEN_KEYWORDS = ['patternProperties', 'dependentSchemas', 'unevaluatedProperties', 'additionalItems', 'prefixItems', '$dynamicRef'];

// Fails when a sent schema could accept a field the field walk cannot list: an
// object at a data location (the root, a property, an array item) without
// `additionalProperties: false`, any `additionalProperties` other than false, or
// one of OPEN_KEYWORDS anywhere in the schema.
export function closedObjectProblems(schemas, name) {
  const problems = [];
  const scan = (node, path) => {
    if (Array.isArray(node)) return node.forEach((n, i) => scan(n, `${path}/${i}`));
    if (!node || typeof node !== 'object') return;
    for (const [k, v] of Object.entries(node)) {
      if (OPEN_KEYWORDS.includes(k)) problems.push(`${name}${path}: ${k} is not allowed in a sent schema`);
      if (k === 'additionalProperties' && v !== false) problems.push(`${name}${path}: additionalProperties must be false`);
      if (k !== 'const' && k !== 'enum') scan(v, `${path}/${k}`);
    }
  };
  scan(schemas[name], '');
  const byId = {};
  for (const s of Object.values(schemas)) byId[s.$id] = s;
  const atData = (node, root, path) => {
    if (!node || typeof node !== 'object') return;
    if (node.$ref) {
      const [base, pointer = ''] = node.$ref.split('#');
      const doc = base ? byId[base] : root;
      if (!doc) return;
      if (!node.$ref.includes('#') && SENT_SCHEMAS.includes(doc.$id.split(':').pop())) return;
      let target = doc;
      for (const part of pointer.split('/').filter(Boolean)) target = target[part];
      atData(target, doc, path);
    }
    const isObject = node.type === 'object' || node.properties !== undefined;
    if (isObject && node.additionalProperties !== false) {
      problems.push(`${name}${path || '/'}: object schema without additionalProperties: false`);
    }
    for (const [key, child] of Object.entries(node.properties || {})) atData(child, root, `${path}/${key}`);
    if (node.items) atData(node.items, root, `${path}/items`);
  };
  atData(schemas[name], schemas[name], '');
  return problems;
}

export function checkDisclosure(schemas, disclosure, disclosureSchema) {
  const problems = [];
  const ajv = new Ajv2020({ allErrors: true, strict: true, strictTypes: false, strictRequired: false });
  const validShape = ajv.validate(disclosureSchema, disclosure);
  if (!validShape) {
    for (const e of ajv.errors) problems.push(`disclosure.json ${e.instancePath} ${e.message}`);
    return problems;
  }
  const mapped = new Map();
  for (const entry of disclosure.fields) {
    if (!disclosure.consent_lines[entry.consent_line]) {
      problems.push(`${entry.field}: consent_line ${entry.consent_line} is not defined`);
    }
    for (const s of entry.schemas) {
      const key = `${s}.${entry.field}`;
      if (mapped.has(key)) problems.push(`${key}: mapped twice`);
      mapped.set(key, entry);
    }
  }
  const actual = new Set();
  for (const name of SENT_SCHEMAS) {
    if (!schemas[name]) {
      problems.push(`schema ${name} is missing`);
      continue;
    }
    for (const f of schemaFields(schemas, name)) actual.add(`${name}.${f}`);
  }
  for (const name of SENT_SCHEMAS) if (schemas[name]) problems.push(...closedObjectProblems(schemas, name));
  for (const entry of disclosure.fields) {
    if (['server', 'server_hashed', 'transport_only'].includes(entry.destination) && entry.public === 'yes') {
      problems.push(`${entry.field}: destination ${entry.destination} is never published, but public is yes`);
    }
  }
  for (const key of actual) if (!mapped.has(key)) problems.push(`${key}: field has no entry in disclosure.json`);
  for (const key of mapped.keys()) if (!actual.has(key)) problems.push(`${key}: disclosure entry names no schema field`);
  const used = new Set(disclosure.fields.map((e) => e.consent_line));
  for (const line of Object.keys(disclosure.consent_lines)) {
    if (!used.has(line)) problems.push(`consent line ${line} is used by no field`);
  }
  return problems;
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const schemaDir = process.argv[2] || V1_DIR;
  const disclosurePath = process.argv[3] || join(SCHEMA_DIR, 'disclosure.json');
  const problems = checkDisclosure(
    loadSchemas(schemaDir),
    readJson(disclosurePath),
    readJson(join(SCHEMA_DIR, 'disclosure.schema.json')),
  );
  if (problems.length) {
    for (const p of problems) console.error(`disclosure: ${p}`);
    process.exit(1);
  }
  console.log('disclosure: every sent schema field is mapped');
}
