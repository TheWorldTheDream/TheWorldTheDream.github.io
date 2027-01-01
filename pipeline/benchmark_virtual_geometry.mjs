// Offline, opt-in comparison against an independent ThreeRT checkout. No
// ThreeRT imports enter the viewer, its vendor tree, or Pages assets.
import { readGeometry } from './virtual-geometry/geometry.mjs';
import { readFileSync } from 'node:fs';
import { basename, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import assert from 'node:assert/strict';

const [root, ...paths] = process.argv.slice(2);
if (!root) throw new Error('Usage: node pipeline/benchmark_virtual_geometry.mjs <ThreeRT checkout> [file.glb ...]');
const src = file => pathToFileURL(resolve(root, 'packages/three/src/virtual', file)).href;
const { ready, buildVirtualMesh } = await import(src('build.ts'));
const { createDecoded, decodeStep, cut, UV_RANGE } = await import(src('format.ts'));
await ready;

const files = paths.length ? paths : [
  'asia/china/zhejiang/hangzhou/xiaoshan/landmarks/hangzhou-gate.glb',
  'asia/china/guangdong/shenzhen/futian/landmarks/ping-an-finance-centre.glb',
  'asia/china/guangdong/shenzhen/futian/landmarks/shenzhen-civic-center.glb',
  'asia/china/guangdong/shenzhen/futian/landmarks/futian-lm-1431909352.glb',
];

function compare(file) {
  const {parts, bytes} = readGeometry(readFileSync(file));
  const result = {model: basename(file), parts: parts.length, inputTriangles: 0, inputBytes: bytes,
    uvOutsideRange: 0, firstBytes: 0, at1000mBytes: 0, fullBytes: 0, fullTriangles: 0, clusters: 0};
  // Nominal 2-pixel threshold, 1080px high viewport, 60° vertical FOV.
  // This is a fixed-distance estimate, not a visibility or GPU benchmark.
  const tolerance = 1000 * 2 * 2 * Math.tan(Math.PI / 6) / 1080;
  for (const mesh of parts) {
    result.inputTriangles += mesh.index.length / 3;
    for (let i = 0; i < mesh.uv.length; i += 2) {
      if (Math.max(Math.abs(mesh.uv[i]), Math.abs(mesh.uv[i+1])) > UV_RANGE) result.uvOutsideRange++;
    }
    const { record, bytes: packed } = buildVirtualMesh(mesh);
    const {steps} = record;
    const level = steps.find(s => s.error <= tolerance) ?? steps.at(-1);
    result.firstBytes += steps[0].bytes;
    result.at1000mBytes += level.offset + level.bytes;
    result.fullBytes += packed.byteLength;
    result.clusters += steps.at(-1).clusters;
    // Decode exactly the prefix for each step. Check both the first usable
    // surface and the final cut without fetching any trailing data early.
    const decoded = createDecoded(record, steps.length);
    for (const [i, step] of steps.entries()) {
      decodeStep(record, i, packed.subarray(step.offset, step.offset + step.bytes), decoded);
      if (i && i !== steps.length - 1 && step !== level) continue;
      const meshCut = cut({...decoded, clusters: step.clusters}, step.error);
      assert.equal(meshCut.index.length, step.triangles * 3);
      assert.ok(meshCut.vertices.every(v => v < step.vertices));
    }
    result.fullTriangles += steps.at(-1).triangles;
  }
  assert.ok(result.firstBytes <= result.at1000mBytes && result.at1000mBytes <= result.fullBytes);
  return result;
}
console.table(files.map(compare));
