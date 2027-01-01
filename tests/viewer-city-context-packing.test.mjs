import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { GLTFLoader } from '../vendor/three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder as reference } from '../vendor/meshoptimizer/meshopt_decoder_reference.mjs';
import { cityMeshopt } from '../sdk/theworld-meshopt.mjs';
import { MESHOPT, packCityContext } from '../pipeline/pack_city_context.mjs';
import { planCityPages } from '../pipeline/stage_city_pages.mjs';

function fixture(Index, extras = {}) {
  const positions = Float32Array.from({length: 3600}, (_, i) => i % 3 === 0 ? i / 3 : i % 3 - 1);
  const indices = Index.from({length: 1200}, (_, i) => 1199 - i);
  const data = Buffer.concat([Buffer.from(positions.buffer), Buffer.from(indices.buffer)]);
  const doc = {
    asset:{version:'2.0'}, scene:0, scenes:[{nodes:[0]}], nodes:[{mesh:0}],
    buffers:[{byteLength:data.length}],
    bufferViews:[
      {buffer:0, byteOffset:0, byteLength:positions.byteLength, target:34962},
      {buffer:0, byteOffset:positions.byteLength, byteLength:indices.byteLength, target:34963},
    ],
    accessors:[
      {bufferView:0, componentType:5126, count:1200, type:'VEC3', min:[0,0,1], max:[1199,0,1]},
      {bufferView:1, componentType:Index === Uint32Array ? 5125 : 5123, count:1200, type:'SCALAR'},
    ],
    meshes:[{primitives:[{attributes:{POSITION:0},indices:1}]}], ...extras,
  };
  const json = Buffer.from(JSON.stringify(doc));
  const n = Math.ceil(json.length / 4) * 4;
  const glb = Buffer.alloc(28+n+data.length,32);
  glb.write('glTF');
  glb.writeUInt32LE(2,4);
  glb.writeUInt32LE(glb.length,8);
  glb.writeUInt32LE(n,12);
  glb.write('JSON',16);
  json.copy(glb,20);
  glb.writeUInt32LE(data.length,n+20);
  glb.write('BIN\0',n+24);
  data.copy(glb,n+28);
  return {glb, positions, indices};
}

for (const Index of [Uint16Array, Uint32Array]) {
  test('context GLB decodes exactly with both Three.js paths, '+Index.name, async () => {
    const {glb, positions, indices} = fixture(Index);
    const original = Buffer.from(glb);
    const packed = packCityContext(glb);
    assert.deepEqual(glb,original);
    assert.ok(packed.length < glb.length);
    assert.equal(packCityContext(packed),packed);
    const model = JSON.parse(packed.toString('utf8',20,20+packed.readUInt32LE(12)));
    assert.deepEqual(model.extensionsRequired,[MESHOPT]);
    assert.equal(model.buffers[1].extensions[MESHOPT].fallback,true);
    for (const decoder of [cityMeshopt, reference]) {
      const loader = new GLTFLoader().setMeshoptDecoder(decoder);
      const result = await loader.parseAsync(Uint8Array.from(packed).buffer,'');
      const {geometry} = result.scene.children[0];
      assert.deepEqual(geometry.attributes.position.array,positions);
      assert.deepEqual(geometry.index.array,indices);
    }
  });
}

test('skip foreign extensions, embedded payloads and non-GLBs', () => {
  for (const extras of [{extensionsUsed:['KHR_mesh_quantization']}, {images:[{bufferView:1}]}, {skins:[{}]}]) {
    const {glb} = fixture(Uint32Array, extras);
    assert.equal(packCityContext(glb),glb);
  }
  const invalid = Buffer.alloc(60);
  assert.equal(packCityContext(invalid),invalid);
});

test('context compression leaves landmarks and airfield files intact', t => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(),'theworld-context-'));
  t.after(() => fs.rmSync(dir,{recursive:true,force:true}));
  const {glb} = fixture(Uint32Array);
  fs.mkdirSync(path.join(dir,'metro'));
  for (const file of ['tile','airfield','hero']) fs.writeFileSync(path.join(dir,'metro',file+'.glb'),glb);
  const id = 'test/a/b/c';
  fs.writeFileSync(path.join(dir,'metro.json'),JSON.stringify({id,layers:{
    buildings:{low:'metro/tile.glb'},airfield:'metro/airfield.glb',
  },districts:[id+'/one']}));
  fs.mkdirSync(path.join(dir,'one'));
  fs.writeFileSync(path.join(dir,'one/manifest.json'),JSON.stringify({id:id+'/one',layers:{landmarks:'registry.json'}}));
  fs.writeFileSync(path.join(dir,'one/registry.json'),JSON.stringify({landmarks:[{file:'../metro/hero.glb'}]}));
  const source = planCityPages(dir,'abc');
  assert.equal(source.release.contextCompression,undefined);
  const {files,release} = planCityPages(dir,'abc',{compressContext:true});
  assert.equal(release.contextCompression.files,1);
  assert.equal(release.contextCompression.savedBytes,source.release.assetBytes-release.assetBytes);
  assert.equal(files.get('metro/hero.glb').data,undefined);
  assert.equal(files.get('metro/airfield.glb').data,undefined);
  assert.deepEqual(fs.readFileSync(path.join(dir,'metro/tile.glb')),glb);
});
