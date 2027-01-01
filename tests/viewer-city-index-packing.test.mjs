import test from 'node:test';
import assert from 'node:assert/strict';
import { packCityIndices } from '../pipeline/pack_city_indices.mjs';

function fixture(largest = 65534) {
  const indices = Uint32Array.from([0, 6, largest, 9, 10, 11, 12, 13, 14]);
  const view = (byteOffset, byteLength, target = 34962) => ({buffer:0, byteOffset, byteLength, target});
  const model = {
    asset:{version:'2.0'}, buffers:[{byteLength:60}],
    bufferViews:[view(0,12),view(12,36,34963),view(48,12)],
    accessors:[
      {bufferView:0, componentType:5126, count:1, type:'VEC3'},
      {bufferView:1, componentType:5125, count:9, type:'SCALAR'},
      {bufferView:2, componentType:5126, count:1, type:'VEC3'},
    ],
    meshes:[{primitives:[{attributes:{POSITION:0,NORMAL:2},indices:1}]}],
  };
  const json = Buffer.from(JSON.stringify(model,null,2));
  const n = (json.length+3)&~3;
  const glb = Buffer.alloc(28+n+60,32);
  glb.write('glTF');
  glb.writeUInt32LE(2,4);
  glb.writeUInt32LE(glb.length,8);
  glb.writeUInt32LE(n,12);
  glb.write('JSON',16);
  json.copy(glb,20);
  glb.writeUInt32LE(60,20+n);
  glb.write('BIN\0',24+n);
  Buffer.from('first-vertex').copy(glb,28+n);
  Buffer.from(indices.buffer).copy(glb,40+n);
  Buffer.from('final-normal').copy(glb,76+n);
  return {glb, indices};
}

test('ordinary city GLB keeps all vertex bytes, index order, winding and word alignment', () => {
  const {glb,indices} = fixture();
  const original = Buffer.from(glb);
  const result = packCityIndices(glb);
  assert.deepEqual(glb,original);
  assert.ok(result.length < glb.length);
  assert.equal(result.readUInt32LE(8),result.length);
  const n = result.readUInt32LE(12);
  const model = JSON.parse(result.toString('utf8',20,n+20));
  assert.equal(model.accessors[1].componentType,5123);
  assert.equal(model.bufferViews[1].byteLength,18);
  assert.equal(model.bufferViews[2].byteOffset,32);
  const bin = result.subarray(n+28);
  assert.equal(bin.length,model.buffers[0].byteLength);
  assert.equal(bin.length,result.readUInt32LE(n+20));
  assert.equal(bin.toString('ascii',0,12),'first-vertex');
  assert.equal(bin.toString('ascii',32),'final-normal');
  assert.deepEqual(Array.from(indices,(_,i)=>bin.readUInt16LE(12+2*i)),[...indices]);
  assert.equal(packCityIndices(result),result);
});

test('reserved primitive restart and wide indices keep 32 bits', () => {
  for (const index of [65535,65536,97000]) {
    const {glb} = fixture(index);
    assert.equal(packCityIndices(glb),glb);
  }
});
