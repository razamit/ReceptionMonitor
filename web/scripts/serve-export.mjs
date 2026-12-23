// Serves a local export of tools/export on its own origin with CORS, as the public bucket
// will. Local use only: node scripts/serve-export.mjs <export public dir> [port]
import { createServer } from 'node:http';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { extname, join, normalize, resolve, sep } from 'node:path';

const ROOT = resolve(process.argv[2] ?? '');
const PORT = Number(process.argv[3] ?? 4331);
if (!process.argv[2] || !existsSync(ROOT)) {
  console.error('serve-export: give the public directory of an export');
  process.exit(1);
}

createServer((req, res) => {
  const file = join(ROOT, normalize(decodeURIComponent((req.url ?? '/').split('?')[0])));
  const ok = file.startsWith(ROOT + sep) && existsSync(file) && statSync(file).isFile();
  const type = extname(file).endsWith('json') ? 'application/json' : 'text/plain; charset=utf-8';
  res.writeHead(ok ? 200 : 404, { 'access-control-allow-origin': '*', 'content-type': type });
  res.end(ok ? readFileSync(file) : 'not found');
}).listen(PORT, 'localhost', () => console.log(`serving ${ROOT} on http://localhost:${PORT}`));
