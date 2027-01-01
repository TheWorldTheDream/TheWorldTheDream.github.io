import { readFileSync } from 'node:fs';
import { performance } from 'node:perf_hooks';
import assert from 'node:assert/strict';
import * as T from '../vendor/three/three.webgpu.js';
import { LandmarkIndex, distanceMeters, transformMesh, matchWallEdges } from '../sdk/theworld-spatial.mjs';

const { instance: { exports: kernel } } = await WebAssembly.instantiate(readFileSync('sdk/wasm/spatial.wasm'));
const city = process.argv[2] || 'asia/china/guangdong/shenzhen';
const json = f => JSON.parse(readFileSync(f));
const regions = json('catalog.json').regions.filter(r => r.status === 'ready' && r.id.startsWith(city + '/'));
const list = regions.flatMap(r => json(r.path + '/landmarks/registry.json').landmarks);
assert.ok(list.length > 0, 'Check out the selected city first');
const points = Array.from({length:80}, (_, i) => list[(i * 53) % list.length]);
const js = new LandmarkIndex(list);
const wasm = new LandmarkIndex(list, kernel);
const fullSort = point => list.map(lm => ({ lm, distance: distanceMeters(lm, point) }))
  .sort((a,b) => a.distance - b.distance).slice(0,24).map(r => r.lm);
for (const p of points) {
  assert.deepEqual(wasm.nearest(p), js.nearest(p));
  assert.deepEqual(wasm.nearest(p), fullSort(p));
}
function time(label, count, fn) {
  const times = [];
  for (let run = 0; run < 6; run++) {
    const start = performance.now();
    for (let i=0; i<count; i++) fn(i);
    if (run) times.push(performance.now() - start);
  }
  console.log(label, (times.sort((a,b)=>a-b)[2] / count).toFixed(4), 'ms/op');
}
console.log(city, list.length, 'landmarks');
for (const [label, query] of [['Original full sort', fullSort], ['JS top 24', p => js.nearest(p)], ['Rust top 24', p => wasm.nearest(p)]]) {
  time(label, points.length, i => query(points[i]));
}
const count = 100000;
const positions = new T.BufferAttribute(Float32Array.from({length: count * 3}, (_,i) => Math.sin(i) * 30), 3);
const normals = new T.BufferAttribute(Float32Array.from({length: count * 3}, (_,i) => Math.cos(i)), 3);
const m = new T.Matrix4().makeRotationY(0.3).scale(new T.Vector3(1, 3, 1.2)).setPosition(-120, 7, 1600);
const nm = new T.Matrix3().getNormalMatrix(m);
const [a,b,c,d] = Array.from({length:4}, () => new Float32Array(count * 3));
const v = new T.Vector3();
time('JS three.js / 100k vertices', 30, () => {
  for (let i = 0; i < count; i++) {
    v.fromBufferAttribute(positions, i).applyMatrix4(m).toArray(a, i * 3);
    v.fromBufferAttribute(normals, i).applyMatrix3(nm).normalize().toArray(b, i * 3);
  }
});
time('Rust incl. copies / 100k vertices', 30, () => transformMesh(kernel, positions, normals, m, nm, c, d, 0));
assert.deepEqual(a, c);
assert.deepEqual(b, d);

// Read only the real district's index, position and normal attributes. No
// texture fetches, DOM or GPU are involved in this CPU benchmark.
function geometry(file) {
  const data = readFileSync(file);
  const size = data.readUInt32LE(12);
  const gltf = JSON.parse(data.subarray(20,20+size));
  const attribute = (i, items) => {
    const a = gltf.accessors[i], v = gltf.bufferViews[a.bufferView];
    const Type = {5123:Uint16Array,5125:Uint32Array,5126:Float32Array}[a.componentType];
    return new T.BufferAttribute(new Type(data.buffer,
      data.byteOffset + 28 + size + (v.byteOffset || 0) + (a.byteOffset || 0), a.count * items), items);
  };
  const group = new T.Group();
  for (const mesh of gltf.meshes) for (const p of mesh.primitives) {
    const g = new T.BufferGeometry();
    g.setIndex(attribute(p.indices, 1));
    g.setAttribute('position',attribute(p.attributes.POSITION, 3));
    g.setAttribute('normal',attribute(p.attributes.NORMAL, 3));
    group.add(new T.Mesh(g));
  }
  return group;
}
const district = regions.find(r => r.district === 'futian') || regions[0];
const {buildings} = json(district.path+'/manifest.json').layers;
const g = geometry(district.path+'/'+buildings.low).children[0].geometry;
const low = {geometry:g, ids:g.index.array};
const mid = geometry(district.path+'/'+buildings.mid);
const reference = matchWallEdges(null,low,mid);
assert.deepEqual(matchWallEdges(kernel, low, mid), reference);
console.log(district.id, reference.length,'low triangles,',reference.reduce((s,x)=>s+x,0),'matching edges');
time('JS wall matching', 1, () => matchWallEdges(null,low,mid));
time('Rust incl. copies / wall matching', 4, () => matchWallEdges(kernel,low,mid));
