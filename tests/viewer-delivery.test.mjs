import assert from 'node:assert/strict';
import {createHash,randomFillSync} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {gzipSync} from 'node:zlib';
import test from 'node:test';
import {atlasCells} from '../sdk/theworld-material-atlas.mjs';
import {loadPreviewIndex, readEntryStream} from '../sdk/theworld-view.mjs';
import {entryPart} from '../pipeline/virtual-geometry/entry.mjs';
import {writeGeometry} from '../pipeline/virtual-geometry/geometry.mjs';

const indexUrl=new URL('https://portal.example.com/assets/atlases/index.json');
const digest=buffer=>createHash('sha256').update(buffer).digest('hex');

test('material sheets cover each source exactly once and are current',()=>{
  const catalog=JSON.parse(readFileSync('materials/catalog.json'));
  const expected=catalog.materials.flatMap(m=>Object.values(m.files)).map(s=>s.slice('materials/'.length));
  const index=JSON.parse(readFileSync('assets/atlases/index.json'));
  const cells=atlasCells(index,indexUrl);
  assert.deepEqual([...cells.keys()].sort(),expected.sort());
  for (const sheet of index.sheets) {
    const encoded=readFileSync('assets/atlases/'+sheet.file);
    assert.equal(encoded.toString('ascii',8,12),'WEBP');
    assert.ok(sheet.file.endsWith('-'+digest(encoded).slice(0,16)+'.webp'));
    const sources=Buffer.concat(sheet.tiles.map(k=>readFileSync('materials/'+k)));
    assert.equal(digest(sources),sheet.sourcesSha256,'Run npm run build:atlases after editing materials');
    for (const [i,key] of sheet.tiles.entries()) {
      const cell=cells.get(key);
      assert.equal(cell.sheet.url.href,new URL(sheet.file,indexUrl).href);
      assert.equal(cell.i,i);
    }
  }
});

test('invalid, repeated and out-of-bounds cells do not hijack a material',()=>{
  const key='mat_street/albedo.png';
  const sheet={file:'test-0123456789abcdef.webp',columns:1,cell:256,tiles:[key]};
  for (const invalid of [{file:'../test-0123456789abcdef.webp'},{tiles:['../materials/'+key]},
    {tiles:[key,key]},{columns:9},{cell:1024},{columns:0}]) {
    assert.equal(atlasCells({version:1,sheets:[{...sheet,...invalid}]},indexUrl).size,0);
  }
  const cells=atlasCells({version:1,sheets:[sheet,{...sheet,file:'other-0123456789abcdef.webp'}]},indexUrl);
  assert.equal(cells.get(key).sheet.url.href,new URL(sheet.file,indexUrl).href);
});

const triangle = {
  position:Float32Array.of(0,0,0,0,0,1,1,0,1), normal:Float32Array.of(0,1,0,0,1,0,0,1,0),
  uv:Float32Array.of(-3,0,0,55,1,55),index:Uint16Array.of(0,1,2),
};
const section=name=>writeGeometry({asset:{version:'2.0'}, scenes:[{nodes:[0]}],
  nodes:[{name,mesh:0}],meshes:[{primitives:[{}]}],buffers:[{}]},[triangle]).data;

test('compact views retain repeated road UVs, use source positions and omit remote triangles',()=>{
  const near=entryPart(triangle,'roads',[{x:0,z:0}],256,30);
  assert.deepEqual(near.position,triangle.position);
  assert.deepEqual(near.uv,triangle.uv);
  assert.deepEqual(near.index,triangle.index);
  assert.equal(entryPart(triangle,'roads',[{x:500,z:400}],256,30),undefined);
  assert.equal(entryPart(triangle,'roads',[{x:0,z:0}],12,30),undefined);
});

test('entry index rejects oversized sections, extra groups and URL injection',async t=>{
  const valid={buildId:'test',digest:'a'.repeat(64),bytes:512,parts:[700,500]};
  const starts=new Map();
  t.mock.method(globalThis,'fetch',async()=>Response.json({version:1,starts:{
    city:valid, old:{...valid,parts:null}, bad:{...valid,digest:'../foo'}, huge:{...valid,parts:[768*1024,64]},
    unaligned:{...valid,parts:[41]}, extra:{...valid,parts:[60,60,60]},
  }}));
  await loadPreviewIndex(indexUrl,starts);
  assert.deepEqual([...starts.keys()],['city']);
  assert.equal(starts.get('city').url,new URL(valid.digest+'.bin',indexUrl).href);
});

test('streaming GLBs survive arbitrary compressed transport boundaries and reject truncation',async()=>{
  const files=['terrainLow','roads'].map(section);
  const sizes=files.map(file=>file.length);
  const raw=Buffer.concat(files);
  const decode=async(buffer,parts=sizes)=>{
    const data=gzipSync(buffer);
    const stream=new ReadableStream({
      start(c) {
        for(let i=0;i<data.length;i+=7) c.enqueue(data.subarray(i,i+7));
        c.close();
      }
    });
    const result=[];
    for await (const bytes of readEntryStream(stream,parts)) result.push(Buffer.from(bytes));
    return result;
  };
  assert.deepEqual(await decode(raw),files);
  await assert.rejects(decode(raw,sizes.slice(0,1)),/Unlisted/);
  await assert.rejects(decode(raw.subarray(0,raw.length-8)),/Incomplete/);
  await assert.rejects(decode(raw,[Number.MAX_SAFE_INTEGER]),/sizes/);
  const invalid=Buffer.from(raw);
  invalid.writeUInt32LE(100,8);
  await assert.rejects(decode(invalid),/Invalid entry GLB/);
});

test('geometry arrives before the compressed road response finishes',async()=>{
  const base=section('buildingsLow');
  const tail=Buffer.alloc(128*1024);
  randomFillSync(tail);
  tail.write('glTF');
  tail.writeUInt32LE(2,4);
  tail.writeUInt32LE(tail.length,8);
  const zip=gzipSync(Buffer.concat([base,tail]));
  let server;
  const input=new ReadableStream({start(c){server=c;c.enqueue(zip.subarray(0,65536));}});
  const stream=readEntryStream(input,[base.length,tail.length]);
  assert.deepEqual(Buffer.from((await stream.next()).value),base);
  server.enqueue(zip.subarray(65536));
  server.close();
  assert.deepEqual(Buffer.from((await stream.next()).value),tail);
  assert.ok((await stream.next()).done);
});
