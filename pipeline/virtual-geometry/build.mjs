// Optional main-site build. Reads mounted city sources, writes exclusively to
// the supplied output directory. City repositories and their exports are inputs.
import { createHash } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync, renameSync } from 'node:fs';
import { join, resolve, sep } from 'node:path';
import assert from 'node:assert/strict';
import { createPreview, readGeometry } from './geometry.mjs';
import { buildDag, ready } from './.cache/packages/three/src/virtual/build.ts';

const [destination, ...ids] = process.argv.slice(2);
if (!destination) throw Error('Pass an output folder outside all city trees');
const out = resolve(destination);
const json = path => JSON.parse(readFileSync(path));
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const catalog = json('catalog.json');
const maxBytes = 32 * 1024 * 1024;
const maxErrorM = 2;
const cities = new Map();
const entries = {};
let total = 0, originals = 0, attempted = 0;
for (const region of catalog.regions.filter(r => r.status === 'ready')) {
  const city = resolve(region.path, '..');
  assert.ok(!out.startsWith(city + sep) && out !== city, 'Output must be outside city trees');
  if (!cities.has(city)) cities.set(city, []);
  if (!region.stats?.landmarksCount) continue;
  const file = join(region.path, 'landmarks/registry.json');
  for (const lm of json(file).landmarks) {
    if (ids.length ? !ids.includes(lm.id) : lm.stats?.bytes < 2_000_000) continue;
    if (!lm.stats?.sha256 || !/^landmarks\/[a-zA-Z0-9_.-]+\.glb$/.test(lm.file)) continue;
    cities.get(city).push({lm, path:join(region.path, lm.file)});
  }
}
for (const city of cities.values()) city.sort((a,b) => b.lm.stats.bytes - a.lm.stats.bytes);
mkdirSync(out, {recursive:true});
await ready;
// Round-robin across cities so a large inventory cannot exhaust the budget.
for (let i = 0; i < Math.max(...Array.from(cities.values(), c => c.length)); i++) {
  if (total >= maxBytes || attempted >= 96) break;
  for (const city of cities.values()) {
    if (!city[i]) continue;
    const {lm, path} = city[i];
    if (entries[lm.stats.sha256]) continue;
    attempted++;
    try {
      const input = readFileSync(path);
      assert.equal(sha(input), lm.stats.sha256, 'Model differs from registry');
      const {data, triangles} = createPreview(input, buildDag, maxErrorM);
      if (data.length > input.length * 0.65 || total + data.length > maxBytes) continue;
      const parsed = readGeometry(data);
      assert.equal(parsed.parts.reduce((sum, p) => sum + p.index.length / 3, 0), triangles);
      const digest = sha(data);
      writeFileSync(join(out, digest + '.glb'), data);
      entries[lm.stats.sha256] = {digest, bytes:data.length, maxErrorM, triangles};
      total += data.length;
      originals += input.length;
      console.log(lm.id, input.length, '->', data.length, 'bytes;', triangles, 'triangles');
    } catch (err) {
      // A different GLB layout is not a deployment failure.
      console.warn('Original only:', lm.id, err.message.split('\n')[0]);
    }
  }
}
if (ids.length && !Object.keys(entries).length) throw Error('No compatible previews for requested landmarks');
writeFileSync(join(out,'index.tmp'), JSON.stringify({version:1,entries}) + '\n');
renameSync(join(out,'index.tmp'),join(out,'index.json'));
console.log('Selected',Object.keys(entries).length,'of',attempted,'candidates:',originals,'->',total,'bytes');
