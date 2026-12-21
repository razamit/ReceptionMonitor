// Minimal static server for dist/, used by the smoke tests. Local use only.
// It applies the headers and redirects of netlify.toml, so the tests run under the
// production CSP and redirect rules.
import { createServer } from 'node:http';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';
import { headersFor, loadNetlify, redirectFor } from './netlifyRules.mjs';

const ROOT = fileURLToPath(new URL('../dist/', import.meta.url));
const NETLIFY = loadNetlify(fileURLToPath(new URL('../netlify.toml', import.meta.url)));
const PORT = Number(process.argv[2] ?? 4329);
const TYPES = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
  '.geojson': 'application/geo+json', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.md': 'text/plain; charset=utf-8',
};

function resolve(urlPath) {
  const clean = normalize(decodeURIComponent(urlPath)).replace(/^(\.\.[/\\])+/, '');
  const base = join(ROOT, clean);
  if (!base.startsWith(ROOT)) return null;
  for (const p of [base, join(base, 'index.html'), `${base}.html`]) {
    if (existsSync(p) && statSync(p).isFile()) return p;
  }
  return null;
}

function send(res, status, file, path) {
  res.writeHead(status, { ...headersFor(NETLIFY, path), 'content-type': TYPES[extname(file)] ?? 'application/octet-stream' });
  res.end(readFileSync(file));
}

createServer((req, res) => {
  const path = (req.url ?? '/').split('?')[0];
  const file = resolve(path);
  const rule = redirectFor(NETLIFY, path, Boolean(file));
  if (rule && rule.status >= 300 && rule.status < 400) {
    res.writeHead(rule.status, { ...headersFor(NETLIFY, path), location: rule.to });
    res.end();
    return;
  }
  if (rule) {
    const target = resolve(rule.to);
    if (target) return send(res, rule.status, target, path);
  }
  if (file) return send(res, 200, file, path);
  const nf = join(ROOT, '404.html');
  if (existsSync(nf)) return send(res, 404, nf, path);
  res.writeHead(404, { 'content-type': TYPES['.html'] });
  res.end('not found');
}).listen(PORT, '127.0.0.1', () => console.log(`serving dist on http://localhost:${PORT}`));
