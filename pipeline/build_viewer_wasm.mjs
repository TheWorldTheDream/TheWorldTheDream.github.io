import { execFileSync } from 'node:child_process';
import { mkdirSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
process.chdir(root);
const modules = { spatial: 'sdk/wasm', flight: 'plugins/examples/flight', wingman: 'plugins/examples/wingman' };
if (process.argv[2] && !Object.hasOwn(modules, process.argv[2])) throw Error('Unknown Viewer module');
for (const [name, dir] of Object.entries(modules)) {
  if (process.argv[2] && name !== process.argv[2]) continue;
  mkdirSync(dir, { recursive: true });
  const file = dir + '/' + name + '.wasm';
  execFileSync('rustc', [
    (name === 'spatial' ? 'pipeline/viewer-rust' : dir) + '/' + name + '.rs', '--edition=2021', '--crate-type=cdylib',
    '--target=wasm32-unknown-unknown', '-Copt-level=3', '-Cpanic=abort', '-Cstrip=symbols',
    '-Clink-arg=--max-memory=16777216', '-o', file,
  ], { stdio: 'inherit' });
  console.log(file, statSync(file).size, 'bytes');
}
