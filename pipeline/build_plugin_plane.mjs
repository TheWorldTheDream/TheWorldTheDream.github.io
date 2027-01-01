// Original low-poly aerobatic trainer, nose along -Z. Rebuild without Blender.
import { writeFileSync } from 'node:fs';
import * as T from '../vendor/three/three.webgpu.js';

const paint = [
  ['ivory', 0xf6f5e9], ['jade', 0x078d82], ['canopy', 0x193448],
  ['safety-orange', 0xff6630], ['charcoal', 0x223039],
];
const buffers = paint.map(() => []);
function triangle(material, a,b,c) { buffers[material].push(...a,...b,...c); }
function quad(m, a,b,c,d) { triangle(m,a,b,c); triangle(m,a,c,d); }
function solid(m, path, normal, center) {
  const points = path.map(p => p.map((v,i) => v + center[i]));
  const back = points.map(p => p.map((v,i) => v+normal[i]));
  for (let i=0; i<points.length; i++) {
    const j=(i+1)%points.length;
    quad(m,points[i],points[j],back[j],back[i]);
    if (i>0 && j!==0) {
      triangle(m,points[0],points[i],points[j]);
      triangle(m,back[0],back[j],back[i]);
    }
  }
}
function fuselage(sections, n, color) {
  const rings = sections.map(([z,rx,ry,y]) => Array.from({length:n}, (_,i) =>
    [rx*Math.sin(i*2*Math.PI/n), y+ry*Math.cos(i*2*Math.PI/n), z]));
  for (let r=1; r<rings.length; r++) for (let i=0; i<n; i++) {
    const j=(i+1)%n;
    quad(color(i,r), rings[r-1][i],rings[r][i],rings[r][j],rings[r-1][j]);
  }
}
fuselage([[-4.85,0,0,0],[-4.25,.48,.47,0],[-3.7,.61,.59,0],[-2,.71,.75,0],
  [0,.72,.79,0],[1.5,.56,.59,0],[4.3,.2,.25,.17],[5.15,0,0,.28]],16,
  (i,r) => r<=1 ? 3 : (i===4||i===11||i<2||i>13) ? 1 : 0);
fuselage([[-2.7,0,0,.5],[-1.72,.52,.6,.72],[-.65,.55,.77,.75],[.38,.5,.64,.65],[1.3,0,0,.5]],12,()=>2);
for (const s of [-1,1]) {
  const wing = (m,l,r,a,b,c,d,h) => solid(m, [[s*l,l*.05,a],[s*r,r*.05,b],[s*r,r*.05,c],[s*l,l*.05,d]], [0,h,0],[0,-.22,0]);
  wing(0,.32,4.55,-1.7,-.45,1.15,1.02,.17);
  wing(1,4.55,5.05,-.45,-.3,1.15,1.15,.15);
  wing(3,5.05,5.65,-.30,-.12,1.04,1.15,.14);
  wing(1,.1,2.22,2.9,3.75,4.66,4.5,.13);
  solid(3, [[0,0,0],[s*.15,1.28,.13],[s*.15,1.18,.8],[0,0,1.15]], [s*.07,0,0],[s*5.61,.12,-.10]);
}
solid(1, [[0,0,0],[0,1.88,1.24],[0,1.88,1.8],[0,-.02,2.28]], [.18,0,0],[-.09,.22,2.62]);
solid(3, [[0,0,0],[0,.32,.24],[0,.32,.74],[0,0,.56]], [.18,0,0],[-.09,2.10,3.86]);
for (const x of [-.35,.35]) {
  solid(4, [[0,0,0],[0,.18,0],[0,.18,.6],[0,0,.6]], [.18,0,0],[x,-.41,2.6]);
}
const doc = {asset:{version:'2.0',generator:'TheWorld original trainer'}, scene:0, scenes:[{nodes:[0]}],
  nodes:[{mesh:0}], meshes:[{primitives:[]}], materials:[],accessors:[],bufferViews:[],buffers:[]};
let size = 0;
const chunks = [];
function attribute(data, bounds) {
  const bytes = Buffer.from(data.buffer, data.byteOffset, data.byteLength);
  const view = doc.bufferViews.push({buffer:0, byteOffset:size, byteLength:bytes.length,target:34962})-1;
  chunks.push(bytes); size += bytes.length;
  return doc.accessors.push({componentType:5126,type:'VEC3',count:data.length/3,bufferView:view,...bounds})-1;
}
for (const [i,[name,color]] of paint.entries()) {
  doc.materials.push({name,doubleSided:true,pbrMetallicRoughness:{baseColorFactor:[...new T.Color(color).toArray(),1],
    metallicFactor:i===2?.75:.24,roughnessFactor:i===2?.14:.4}});
  const g = new T.BufferGeometry();
  g.setAttribute('position',new T.Float32BufferAttribute(buffers[i],3));
  g.computeVertexNormals(); g.computeBoundingBox();
  const {min,max} = g.boundingBox;
  doc.meshes[0].primitives.push({attributes:{POSITION:attribute(g.attributes.position.array,{min:min.toArray(),max:max.toArray()}),
    NORMAL:attribute(g.attributes.normal.array)}, material:i});
}
doc.buffers.push({byteLength:size});
const str = JSON.stringify(doc);
const json = Buffer.from(str.padEnd(Math.ceil(str.length/4)*4,' '));
const u32 = (...values) => Buffer.from(new Uint32Array(values).buffer);
writeFileSync('plugins/examples/flight/trainer.glb',Buffer.concat([
  u32(0x46546c67,2,28+json.length+size,json.length,0x4e4f534a),json,u32(size,0x004e4942),...chunks,
]));
