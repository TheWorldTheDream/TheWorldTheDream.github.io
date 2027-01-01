// A small, disposable first view for cities without a metro tile grid.
// Copy actual source triangles in district ENU. No outline extrusion,
// guessed water, external textures or rewritten city assets.
import assert from 'node:assert/strict';
import {readGeometry, writeGeometry} from './geometry.mjs';

function ranges(mesh, kind, centers) {
  const {position:p, normal, index} = mesh;
  const groups = [];
  let start = 0, min = Infinity, bottom = Infinity, top = -Infinity;
  for (let i=0; i<index.length; i+=3) {
    for (let j=i; j<i+3; j++) {
      const offset = index[j]*3;
      const x=p[offset], y=p[offset+1], z=p[offset+2];
      for (const c of centers) min = Math.min(min, (x-c.x)**2+(z-c.z)**2);
      bottom = Math.min(bottom,y);
      top = Math.max(top,y);
    }
    if (kind==='buildingsLow') {
      // build_region writes a footprint as walls followed by roof faces.
      // Never split walls from the roof to reach the byte budget.
      if (Math.abs(normal[index[i]*3+1]) < 0.001) continue;
      if (i+3<index.length && Math.abs(normal[index[i+3]*3+1]) >= 0.001) continue;
    }
    const height = kind==='buildingsLow' ? top-bottom : 0;
    const score = Math.sqrt(min) / (1 + Math.min(3,height/95));
    groups.push({start, end:i+3, score});
    start = i+3;
    min = bottom = Infinity;
    top = -Infinity;
  }
  assert.equal(start,index.length);
  return groups.sort((a,b)=>a.score-b.score);
}

export function entryPart(mesh, kind, centers, budget, radius) {
  const {position:p, index, color} = mesh;
  const textured = (kind === 'buildingsLow' || kind === 'roads') && mesh.uv;
  const stride = 12 + (color ? 4 : 0) + (textured ? 8 : 0);
  const remap = new Map(), indices = [];
  const groups = ranges(mesh,kind,centers);
  for (const {start,end,score} of groups) {
    if (score > radius) break;
    if (stride*(remap.size+end-start) + 2*(indices.length+end-start) > budget) break;
    for (let j=start; j<end; j++) {
      const vertex = index[j];
      if (!remap.has(vertex)) remap.set(vertex,remap.size);
      indices.push(remap.get(vertex));
    }
  }
  if (!indices.length) return;
  assert.ok(remap.size < 65535);
  const position = new Float32Array(remap.size*3);
  const uv = textured ? new Float32Array(remap.size*2) : undefined;
  const rgba = color && new Uint8Array(remap.size*4);
  for (const [id,i] of remap) {
    position.set(p.subarray(id*3,id*3+3), i*3);
    if (uv) uv.set(mesh.uv.subarray(id*2,id*2+2), i*2);
    if (!rgba) continue;
    for (let n=0;n<3;n++) rgba[4*i+n] = color instanceof Uint8Array
      ? color[id*4+n] : Math.min(255,Math.max(0,Math.round(color[id*3+n]*255)));
    rgba[i*4+3] = 255;
  }
  return {position, uv, color:rgba, index:Uint16Array.from(indices)};
}

export function buildEntry(manifest, centers, read) {
  const {layers,id,buildId} = manifest;
  const document = () => ({asset:{version:'2.0', generator:'TheWorld | entry view', copyright:'© OpenStreetMap contributors'},
    scene:0, scenes:[{nodes:[]}], meshes:[], nodes:[], materials:[], buffers:[{}],
    extras:{id,buildId,attribution:manifest.attribution,license:manifest.license}});
  let gltf = document(), parts = [];
  function layer(name, file, bytes, radius) {
    if (!file) return;
    const data = readGeometry(read(file),{allowColor:true});
    const primitives = [];
    const source = data.gltf.meshes.flatMap(m=>m.primitives);
    const total = data.parts.reduce((n,p)=>n+p.index.length,0);
    for (const [i,mesh] of data.parts.entries()) {
      const part = entryPart(mesh,name,centers,bytes*mesh.index.length/total,radius);
      if (!part) continue;
      parts.push(part);
      const original = data.gltf.materials[source[i].material];
      const tint = original.pbrMetallicRoughness?.baseColorFactor || [1,1,1,1];
      const baseColorFactor = name==='water' ? [0.034,0.115,0.174,1] :
        name==='roads' ? [0.10,0.092,0.085,1] : tint;
      const material = gltf.materials.push({name:original.name, doubleSided:original.doubleSided,
        pbrMetallicRoughness:{baseColorFactor, metallicFactor:0, roughnessFactor:name==='water'?0.32:0.88}})-1;
      primitives.push({material,mode:4});
    }
    if (!primitives.length) return;
    const mesh = gltf.meshes.push({primitives})-1;
    gltf.scenes[0].nodes.push(gltf.nodes.push({name,mesh})-1);
  }
  layer('terrainLow', layers.terrain.low, 140000, 8500);
  layer('buildingsLow', layers.buildings.low, 382000, 2800);
  assert.equal(gltf.nodes.length,2);
  const sections = [writeGeometry(gltf,parts)];
  gltf = document();
  parts = [];
  layer('water', layers.water, 95000, 4400);
  layer('roads', layers.roads, 133000, 1100);
  if (parts.length) sections.push(writeGeometry(gltf,parts));
  return sections;
}
