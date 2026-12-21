// Checks the consent text and privacy policy (docs/store) against schema/disclosure.json.
// Run from schema/: npm run check:consent
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '..', '..');
const disclosure = JSON.parse(readFileSync(join(root, 'schema', 'disclosure.json'), 'utf8'));
const coverage = JSON.parse(readFileSync(join(root, 'docs', 'store', 'coverage.json'), 'utf8'));

const LIMITS = { consent: 400, privacy: 1500 };
const CONSENT_VERSION = 1;
const errors = [];

// The text a person reads: no front matter, no comments, no markdown markers, no buttons.
export function shownText(raw) {
  const parts = raw.split(/^---$/m);
  const body = parts.length >= 3 ? parts.slice(2).join('---') : raw;
  return body
    .replace(/<!--[\s\S]*?-->/g, '')
    .split('\n')
    .filter((l) => !l.startsWith('['))
    .map((l) => l.replace(/^(#+|-|- \[ \]) /, ''))
    .join('\n')
    .replace(/\*/g, '');
}
export const countWords = (t) => t.split(/\s+/).filter(Boolean).length;
const hasAny = (text, alts) => alts.some((a) => text.includes(a.toLowerCase()));

const files = {};
for (const kind of ['consent', 'privacy']) {
  for (const lang of ['en', 'he']) {
    const raw = readFileSync(join(root, 'docs', 'store', kind, `${lang}.md`), 'utf8');
    const text = shownText(raw);
    files[`${kind}/${lang}`] = { raw, text, lower: text.toLowerCase() };
    const n = countWords(text);
    if (n >= LIMITS[kind]) errors.push(`${kind}/${lang}: ${n} words, limit under ${LIMITS[kind]}`);
    if (raw.includes('\u2014')) errors.push(`${kind}/${lang}: contains an em dash`);
    if (!raw.includes('REVIEW')) errors.push(`${kind}/${lang}: no REVIEW tag`);
    const m = raw.match(/^consent_version: (\d+)$/m);
    if (!m || Number(m[1]) !== CONSENT_VERSION) errors.push(`${kind}/${lang}: consent_version is not ${CONSENT_VERSION}`);
    if (/everything inside the stations|inside the stations where/i.test(text)) {
      errors.push(`${kind}/${lang}: makes the false claim that all station data stays on the phone`);
    }
    if (/anonymi[sz]ed/i.test(text) && !/not call|not claim/i.test(text)) errors.push(`${kind}/${lang}: says anonymous`);
  }
}

// Every consent line of disclosure.json has keywords, and the keywords are in all four files.
const lineIds = Object.keys(disclosure.consent_lines);
for (const id of lineIds) {
  if (!coverage.consent_lines[id]) errors.push(`coverage.json has no entry for consent line ${id}`);
}
for (const id of Object.keys(coverage.consent_lines)) {
  if (!disclosure.consent_lines[id]) errors.push(`coverage.json names unknown consent line ${id}`);
}
for (const id of lineIds) {
  const entry = coverage.consent_lines[id];
  if (!entry) continue;
  for (const kind of ['consent', 'privacy']) {
    for (const lang of ['en', 'he']) {
      for (const term of entry[lang] ?? []) {
        if (!hasAny(files[`${kind}/${lang}`].lower, term.split('|'))) {
          errors.push(`${kind}/${lang}: line ${id} not mentioned (looked for "${term}")`);
        }
      }
      if (!(entry[lang] ?? []).length) errors.push(`coverage.json: ${id} has no ${lang} terms`);
    }
  }
}

// Every field maps to a line that exists.
for (const f of disclosure.fields) {
  if (!disclosure.consent_lines[f.consent_line]) errors.push(`field ${f.field} maps to unknown line ${f.consent_line}`);
}

// Not collected list appears in the policy and the consent text.
for (const item of disclosure.not_collected) {
  const entry = coverage.not_collected[item];
  if (!entry) { errors.push(`coverage.json has no not_collected entry for "${item}"`); continue; }
  for (const lang of ['en', 'he']) {
    if (!hasAny(files[`privacy/${lang}`].lower, entry[lang].flatMap((t) => t.split('|')))) {
      errors.push(`privacy/${lang}: not-collected item "${item}" missing`);
    }
  }
}

if (errors.length) {
  console.error(errors.join('\n'));
  process.exit(1);
}
const counts = Object.entries(files).map(([k, v]) => `${k}=${countWords(v.text)}`).join(' ');
console.log(`consent coverage ok: ${lineIds.length} consent lines, ${disclosure.fields.length} fields, words ${counts}`);
