import { readFile } from 'node:fs/promises';
import assert from 'node:assert/strict';
import test from 'node:test';
import {resolvePlugin, PLUGIN_ABI, pluginUrl, fetchBytes} from '../sdk/theworld-plugin-manifest.mjs';
import {validateModel, LIMIT} from '../sdk/theworld-plugin-model.mjs';
import {createModelPool} from '../sdk/theworld-wasm-plugin.mjs';
const root='https://viewer.example.com/game/plugin.json';
const hangar='https://hangar.example.com/assets/plugin.json';
const flight='https://travel.example.com/planes/plugin.json';
const manifest={schemaVersion:PLUGIN_ABI,id:'my-game',kind:'controller',category:'game',wasm:'./play.wasm'};
const bytes=async file=>Uint8Array.from(await readFile(new URL('../plugins/'+file,import.meta.url))).buffer;

test('provider URLs, nested model imports and built-ins resolve without running the providers',async()=>{
  const docs=new Map([
    [root,{...manifest,imports:{depot:hangar},models:['depot/jet','depot/jet','depot/car']}],
    [hangar,{schemaVersion:PLUGIN_ABI,kind:'library',id:'hangar',imports:{air:flight},
      assets:{jet:{ref:'air/plane'},car:'builtin:drive'}}],
    [flight,{...manifest,id:'flight',assets:{plane:'./art/trainer.glb'}}],
  ]);
  const seen=[];
  const p=await resolvePlugin(root,{read:async url=>{seen.push(url);return docs.get(url);}});
  assert.equal(p.category,'game');
  assert.deepEqual(seen,[root,hangar,flight]);
  assert.deepEqual(p.models,[...Array(2).fill('https://travel.example.com/planes/art/trainer.glb'),'builtin:drive']);
  assert.equal(p.wasm,'https://viewer.example.com/game/play.wasm');
  assert.deepEqual(p.origins,[root,hangar,flight].map(s=>new URL(s).origin));
});

test('invalid imports, aliases and frame ownership fail before execution',async()=>{
  for (const value of ['http://outside.example/game','file:///tmp/model','javascript:x','https://u:p@cdn.example/file']) {
    assert.throws(()=>pluginUrl(value));
  }
  for (const [patch,reason] of [
    [{imports:{self:root+'#v2'}},/Circular/],
    [{category:'invalid'},/category/],
    [{frame:'leader'},/frame/],
    [{kind:'library'},/Libraries/],
    [{models:['missing/asset']},/Unknown model/],
    [{assets:{a:{url:'a',ref:'b'}}},/URL or ref/],
    [{models:Array(17).fill('a')},/slots/],
  ]) await assert.rejects(resolvePlugin(root,{read:async()=>({...manifest,...patch})}),reason);
  const bare=await resolvePlugin('https://pilot.example/control.wasm?v=1',{kind:'overlay'});
  assert.equal(bare.kind,'overlay');
  assert.equal(bare.frame,'world');
  assert.deepEqual(bare.models,[]);
});

test('bundled GLBs are self-contained and the CC0 car has four correctly placed wheels',async()=>{
  const car=await bytes('models/prius-hybrid.glb');
  validateModel(car);
  const traffic=await bytes('models/prius-traffic.glb');
  validateModel(traffic);
  assert.ok(traffic.byteLength<16000);
  validateModel(await bytes('examples/flight/trainer.glb'));
  const json=JSON.parse(new TextDecoder().decode(new Uint8Array(car,20,new DataView(car).getUint32(12,true))));
  assert.match(json.asset.copyright,/Open Robotics.*CC0/);
  assert.equal(json.images.length,3);
  for (const id of ['fl','fr','rl','rr']) {
    const [x,y,z]=json.nodes.find(n=>n.name==='wheel_'+id).translation;
    assert.equal(Math.sign(x),id.endsWith('l')?-1:1);
    assert.equal(Math.sign(z),id.startsWith('f')?-1:1);
    assert.ok(Math.abs(y-0.304692)<1e-5);
  }
  assert.throws(()=>validateModel(car.slice(4)),/GLB/);
  assert.throws(()=>validateModel(new ArrayBuffer(LIMIT+1)),/too large/);
  const modified=Buffer.from(car.slice(0));
  const i=modified.indexOf('"bufferView"',modified.indexOf('"images"'));
  assert.ok(i>20);
  modified.write('"uri"       ',i,'utf8');
  assert.throws(()=>validateModel(modified.buffer));
});

test('model pool returns independent transforms, retaining GPU resources until final release',async()=>{
  const acquire=createModelPool();
  const a=acquire('builtin:drone'), b=acquire('builtin:drone');
  const [one,two]=await Promise.all([a.scene,b.scene]);
  assert.notEqual(one,two);
  const geometry=one.getObjectByProperty('isMesh',true).geometry;
  assert.equal(geometry,two.getObjectByProperty('isMesh',true).geometry);
  let disposed=0;
  geometry.addEventListener('dispose',()=>disposed++);
  a.release(); a.release();
  await Promise.resolve();
  assert.equal(disposed,0);
  b.release();
  await Promise.resolve();
  assert.equal(disposed,1);
});

test('streamed file limit applies when the server omits Content-Length',async t=>{
  t.mock.method(globalThis,'fetch',async(_,opts)=>{
    assert.equal(opts.credentials,'omit');
    assert.equal(opts.redirect,'error');
    return new Response(new Uint8Array([1,2,3,4]));
  });
  await assert.rejects(fetchBytes(root,3),/too large/);
  assert.equal((await fetchBytes(root,4)).byteLength,4);
});

test('worker runs the shipped Rust plugins and enforces overlay camera isolation',async t=>{
  const messages=[];
  const saved=globalThis.self;
  globalThis.self={postMessage:m=>messages.push(m)};
  t.after(()=>{if(saved===undefined) delete globalThis.self;else globalThis.self=saved;});
  await import('../sdk/theworld-plugin-worker.mjs');
  const send=async data=>{await self.onmessage({data});return messages.shift();};
  const flight=await bytes('examples/flight/flight.wasm');
  const wing=await bytes('examples/wingman/wingman.wasm');
  const frame=[0,0,11,80,18,0,0,0,0,0,0,8,4,120,30,80];
  assert.match((await send({bytes:flight,controller:false,slots:1})).error,/Unsupported WASM import/);
  assert.ok((await send({bytes:flight,controller:true,slots:1})).ready);
  const leader=await send(frame);
  assert.equal(leader.camera.at(-1),58);
  assert.deepEqual(leader.focus,[11,248,18,46]);
  assert.deepEqual(leader.poses[0].slice(0,3),leader.focus.slice(0,3));
  assert.ok((await send({bytes:wing,controller:false,slots:2})).ready);
  const formation=await send(frame);
  assert.equal(formation.camera,undefined);
  assert.deepEqual(formation.poses.map(p=>p.slice(0,3)),[[-17,1,-19],[17,1,-19]]);
  const next=frame.slice();
  next[2]=500; next[5]=Math.PI;
  assert.deepEqual((await send(next)).poses,formation.poses);
  await send({bytes:wing,controller:false,slots:1});
  assert.match((await send(frame)).error,/pose/);
});
