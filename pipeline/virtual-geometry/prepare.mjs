// Build host only. Pinned, integrity-checked sources are never copied to Pages.
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const dir = dirname(fileURLToPath(import.meta.url));
const commit = '71e8ef7f751287d87e21aea7bfa46349435034be';
const files = {
  'LICENSE': '073c6c7012ec8ab3d859d2b9d1ef9fba58ee5b6064518c7a24372f60e2f10b13',
  'build.ts': 'e84cbdfab78c7f619fe68018db3462ec6ed2d77e7227683249575707f99a0b94',
  'buckets.ts': 'f4d280d7122ff9e94335f2ab574466874d24c77a193f472a4801cbd49fbed08c',
  'format.ts': 'ccc78a6dce10672a09f46363cd869d80fdfc6a27982eb56e081059c962f41d92',
  'joints.ts': '2949a81b491a4869a80658a5fce4a0f3c2e3751831eaf2319c0e90f8d252b8c5',
};
const sha = data => createHash('sha256').update(data).digest('hex');
for (const [file, digest] of Object.entries(files)) {
  const path = file === 'LICENSE' ? file : 'packages/three/src/virtual/' + file;
  const dest = join(dir, '.cache', path);
  try { if (sha(readFileSync(dest)) === digest) continue; } catch {}
  const url = 'https://raw.githubusercontent.com/meshy-dev/ThreeRT/' + commit + '/' + path;
  const source = process.argv[2] ? readFileSync(join(process.argv[2], path))
    : execFileSync('curl', ['-fsS', url]);
  if (sha(source) !== digest) throw Error('Unexpected SHA-256 for ' + file);
  mkdirSync(dirname(dest), {recursive:true});
  writeFileSync(dest, source);
}
execFileSync('npm', ['ci','--ignore-scripts','--no-audit','--no-fund'], {cwd:dir, stdio:'inherit'});
