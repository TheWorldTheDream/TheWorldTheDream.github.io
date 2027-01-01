// Build one texture-free, one-primitive traffic proxy from the CC0 Prius.
// Requires npm ci --ignore-scripts --prefix pipeline/virtual-geometry.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {MeshoptSimplifier} from './virtual-geometry/node_modules/three/examples/jsm/libs/meshopt_simplifier.module.js';
import {BufferGeometry, Float32BufferAttribute, Color} from '../vendor/three/three.webgpu.js';

const input=readFileSync(new URL('../plugins/models/prius-hybrid.glb',import.meta.url));
const size=input.readUInt32LE(12);
const src=JSON.parse(input.toString('utf8',20,20+size));
function attribute(id) {
  const a=src.accessors[id], v=src.bufferViews[a.bufferView];
  const Type={5126:Float32Array,5123:Uint16Array,5125:Uint32Array}[a.componentType];
  assert.ok(!v.byteStride && !a.sparse && Type);
  return new Type(input.buffer,input.byteOffset+28+size+(v.byteOffset||0)+(a.byteOffset||0),a.count*(a.type==='SCALAR'?1:3));
}
await MeshoptSimplifier.ready;
const positions=[],colors=[],indices=[];
for (const [n,node] of src.nodes.entries()) {
  if (node.mesh==null) continue;
  const parent=src.nodes.find(p=>p.children?.includes(n));
  const shift=parent?.translation || [0,0,0];
  const part=src.meshes[node.mesh].primitives[0];
  const name=src.materials[part.material].name;
  if (name==='Hybrid_Interior') continue;
  const [budget,color]={Hybrid:[110,0xffffff],Windows:[38,0x405364],Wheels3:[20,0x262b2d]}[name];
  const p=attribute(part.attributes.POSITION), ids=attribute(part.indices);
  // With no UV seams in this derivative we can weld equal positions.
  const merged=[], vertices=new Map();
  const welded=Uint32Array.from(ids,i=>{
    const xyz=p.subarray(i*3,i*3+3);
    const key=Array.from(xyz,v=>Math.round(v*10000)).join(',');
    if (!vertices.has(key)) {
      vertices.set(key,merged.length/3);
      merged.push(...xyz);
    }
    return vertices.get(key);
  });
  const [cut]=MeshoptSimplifier.simplify(welded,Float32Array.from(merged),3,budget*3,0.08);
  const palette=new Color(color).toArray().map(c=>Math.round(c*255));
  const remap=new Map();
  for (const i of cut) {
    if (!remap.has(i)) {
      remap.set(i,positions.length/3);
      for (let k=0;k<3;k++) positions.push(merged[3*i+k]+shift[k]);
      colors.push(...palette,255);
    }
    indices.push(remap.get(i));
  }
  console.log(name,cut.length/3,'triangles');
}
const g=new BufferGeometry().setAttribute('position',new Float32BufferAttribute(positions,3)).setIndex(indices);
g.computeVertexNormals();
g.computeBoundingBox();
const {min,max}=g.boundingBox;
const doc={asset:{version:'2.0',copyright:src.asset.copyright,generator:'TheWorld traffic LOD'},
  scene:0,scenes:[{nodes:[0]}],nodes:[{mesh:0,name:'PriusTraffic'}],meshes:[{primitives:[]}],
  buffers:[],bufferViews:[],accessors:[]};
const chunks=[];
let offset=0;
function append(data,componentType,type,extras={}) {
  const bytes=Buffer.from(data.buffer,data.byteOffset,data.byteLength);
  const bufferView=doc.bufferViews.push({buffer:0,byteOffset:offset,byteLength:bytes.length})-1;
  const count=data.length/{SCALAR:1,VEC3:3,VEC4:4}[type];
  chunks.push(bytes);
  offset+=bytes.length;
  if (offset%4) { chunks.push(Buffer.alloc(4-offset%4)); offset+=4-offset%4; }
  return doc.accessors.push({bufferView,type,componentType,count,...extras})-1;
}
doc.meshes[0].primitives.push({
  attributes:{
    POSITION:append(g.attributes.position.array,5126,'VEC3',{min:min.toArray(),max:max.toArray()}),
    NORMAL:append(g.attributes.normal.array,5126,'VEC3'),
    COLOR_0:append(Uint8Array.from(colors),5121,'VEC4',{normalized:true}),
  },indices:append(Uint16Array.from(indices),5123,'SCALAR'),
});
doc.buffers.push({byteLength:offset});
const json=JSON.stringify(doc);
const block=Buffer.from(json.padEnd(Math.ceil(json.length/4)*4,' '));
const u32=(...a)=>Buffer.from(Uint32Array.from(a).buffer);
const output=Buffer.concat([u32(0x46546c67,2,28+block.length+offset,block.length,0x4e4f534a),block,u32(offset,0x004e4942),...chunks]);
assert.ok(output.byteLength<16000 && indices.length<=320*3);
writeFileSync(new URL('../plugins/models/prius-traffic.glb',import.meta.url),output);
console.log(output.length,'bytes',indices.length/3,'triangles',min.toArray(),max.toArray());
