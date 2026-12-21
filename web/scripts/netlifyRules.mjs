// Reads netlify.toml and applies its headers and redirects the way Netlify does for the
// cases this site uses: `*` splats, `:splat`, shadowing (an existing file wins unless
// `force`), and 404 rewrites. Used by the local server of the smoke tests and the unit
// tests, so both run against the real file. Local use only.
import { readFileSync } from 'node:fs';
import { parse } from 'smol-toml';

/** @returns {any} */
export function loadNetlify(path) {
  return parse(readFileSync(path, 'utf8'));
}

function globToRegex(glob) {
  const esc = glob.replace(/[.+?^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '(.*)');
  return new RegExp(`^${esc}$`);
}

/** All headers for a path; later blocks win on the same name, like Netlify. */
/** @returns {Record<string, string>} */
export function headersFor(config, path) {
  /** @type {Record<string, string>} */
  const out = {};
  for (const h of config.headers ?? []) {
    if (globToRegex(h.for).test(path)) Object.assign(out, h.values);
  }
  return out;
}

/** The first redirect that matches, or null. `exists` says whether a file serves the path. */
export function redirectFor(config, path, exists) {
  for (const r of config.redirects ?? []) {
    const m = globToRegex(r.from).exec(path);
    if (!m) continue;
    const status = r.status ?? 301;
    if (exists && !r.force) continue;
    const to = r.to.replace(':splat', m[1] ?? '');
    return { to, status };
  }
  return null;
}
