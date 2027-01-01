import { readFile } from 'node:fs/promises';
import assert from 'node:assert/strict';
import test from 'node:test';
import {resolvePlugin, PLUGIN_ABI, pluginUrl, fetchBytes} from '../sdk/theworld-plugin-manifest.mjs';
import {validateModel, LIMIT} from '../sdk/theworld-plugin-model.mjs';
import {Vector3} from '../vendor/three/three.webgpu.js';
import {createModelPool,createWasmPlugin} from '../sdk/theworld-wasm-plugin.mjs';
import {fileSize,progressRows} from '../assets/plugin-loads.js';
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
  assert.ok(car.byteLength<768*1024);
  assert.equal(json.images.length,3);
  assert.deepEqual(json.extensionsRequired,['EXT_texture_webp']);
  for (const [i,texture] of json.textures.entries()) {
    assert.equal(texture.extensions.EXT_texture_webp.source,i);
    assert.equal(json.images[i].mimeType,'image/webp');
  }
  const missing=Buffer.from(car.slice(0));
  const ref=missing.indexOf('"EXT_texture_webp":{"source":0');
  assert.ok(ref>0);
  missing.write('"EXT_texture_webp":{"source":9',ref);
  assert.throws(()=>validateModel(missing.buffer),/Missing embedded WebP/);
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

test('failed transfers identify the host and received bytes without disclosing query strings or retrying',async t=>{
  const url=root+'?private=value';
  const request=t.mock.method(globalThis,'fetch',async()=>{throw new TypeError('Failed to fetch');});
  const first={code:'plugin-transfer',host:'viewer.example.com',limit:64,loaded:0};
  await assert.rejects(fetchBytes(url,64),first);
  request.mock.mockImplementation(async()=>new Response('Missing',{status:404}));
  await assert.rejects(fetchBytes(url,64),{...first,status:404});
  request.mock.mockImplementation(async()=>new Response(new ReadableStream({
    start(c){c.enqueue(new Uint8Array(7));},
    pull(c){c.error(new TypeError('Connection closed'));},
  })));
  await assert.rejects(fetchBytes(url,64),error=>{
    assert.equal(error.code,'plugin-transfer');
    assert.equal(error.loaded,7);
    assert.equal(error.host,first.host);
    assert.ok(!error.message.includes('private'));
    return true;
  });
  assert.equal(request.mock.callCount(),3);
});

test('download progress measures the actual stream and does not guess a compressed or missing length',async t=>{
  let headers;
  t.mock.method(globalThis,'fetch',async()=>new Response(new ReadableStream({
    start(c) { c.enqueue(Uint8Array.of(1,2));c.enqueue(Uint8Array.of(3,4));c.close(); }
  }),{headers}));
  for (const [h, totals] of [
    [{'Content-Length':'4'},[null,4,4,4]],
    [{},[null,null,null]],
    [{'Content-Length':'2','Content-Encoding':'gzip'},[null,null,null]],
    [{'Content-Length':'3'},[null,3,3,null]],
  ]) {
    headers=h;
    const events=[];
    const file=await fetchBytes(root,4,undefined,event=>events.push(event));
    assert.deepEqual([...new Uint8Array(file)],[1,2,3,4]);
    assert.deepEqual(events.map(e=>e.total),totals);
    assert.deepEqual(events.slice(-2).map(e=>e.loaded),[2,4]);
  }
  headers={'Content-Length':'5'};
  await assert.rejects(fetchBytes(root,4),/too large/);
});

test('model progress follows unique sources and stays independent from WASM compilation',async()=>{
  const events=new Map();
  const update=e=>events.set(e.model,e);
  update({stage:'wasm',loaded:6,total:12});
  update({model:'one',stage:'model',loaded:100,total:400});
  update({model:'one',stage:'model',loaded:200,total:400});
  update({model:'two',stage:'model',loaded:50,total:null});
  assert.deepEqual(progressRows(events),[{stage:'wasm',loaded:6,total:12},
    {stage:'model',loaded:250,total:null,count:2,finished:0}]);
  update({model:'two',stage:'modelReady',loaded:100,total:100});
  update({stage:'compile'});
  assert.deepEqual(progressRows(events),[{stage:'compile'},{stage:'model',loaded:300,total:500,count:2,finished:1}]);
  update({stage:'running'});
  update({model:'one',stage:'decode',loaded:400,total:400});
  assert.deepEqual(progressRows(events),[{stage:'decode',loaded:500,total:null,count:2,finished:1}]);
  assert.equal(fileSize(512),'512 B');
  assert.equal(fileSize(1536),'1.5 KiB');
  assert.equal(fileSize(1048576),'1.00 MiB');
});

test('a concurrent or late model consumer observes the shared download without another GET',async t=>{
  const data=new Uint8Array(await bytes('examples/flight/trainer.glb'));
  let body;
  const fetcher=t.mock.method(globalThis,'fetch',async()=>new Response(new ReadableStream({
    start(controller) { body=controller; controller.enqueue(data.slice(0,1024)); },
  }),{headers:{'Content-Length':String(data.byteLength)}}));
  const acquire=createModelPool(), a=[], b=[], c=[];
  const first=acquire(flight,e=>a.push(e));
  await new Promise(resolve=>setImmediate(resolve));
  const second=acquire(flight,e=>b.push(e));
  assert.equal(b[0].loaded,1024);
  first.release();
  body.enqueue(data.slice(1024));
  body.close();
  await Promise.all([first.scene,second.scene]);
  const last=acquire(flight,e=>c.push(e));
  await last.scene;
  assert.equal(fetcher.mock.callCount(),1);
  assert.equal(a.at(-1).loaded,1024);
  assert.equal(b.at(-1).stage,'modelReady');
  assert.equal(c.length,1);
  assert.equal(c[0].stage,'modelReady');
  last.release();
  second.release();
});

test('the bundled worker can start after the download and releases its URL on success or cancellation',async t=>{
  const saved=globalThis.Worker;
  const data=await bytes('examples/wingman/wingman.wasm');
  const events=[];
  let worker;
  t.mock.method(globalThis,'fetch',async()=>new Response(data));
  const revoke=t.mock.method(URL,'revokeObjectURL');
  globalThis.__THEWORLD_WORKER_SOURCE__=await readFile(new URL('../sdk/theworld-plugin-worker.mjs',import.meta.url),'utf8');
  globalThis.Worker=class {
    constructor(url) { worker=this; this.url=url; }
    postMessage(input) {
      if (input.bytes) {
        assert.equal(input.bytes.byteLength,data.byteLength);
        this.onmessage({data:{compiled:true}});
        this.onmessage({data:{ready:true}});
      } else this.onmessage({data:{poses:[]}});
    }
    terminate() { this.closed=true; }
  };
  t.after(()=>{
    delete globalThis.__THEWORLD_WORKER_SOURCE__;
    if (saved===undefined) delete globalThis.Worker;
    else globalThis.Worker=saved;
  });
  const point=new Vector3();
  const ctx={camera:{rotation:point}, region:{localToWgs84:()=>({})},keys:new Set(),
    currentFocus:()=>point,surfaceVersion:()=>0,sampleElevation:()=>null,onProgress:e=>events.push(e)};
  const spec={id:'test-wing',kind:'overlay',wasm:flight,models:[]};
  const start=signal=>createWasmPlugin(spec,ctx,null,signal);
  const loading=start(new AbortController().signal);
  await new Promise(resolve=>setImmediate(resolve));
  assert.match(worker.url,/^blob:/);
  assert.deepEqual(events.at(-1),{stage:'worker',loaded:data.byteLength});
  worker.onmessage({data:{loaded:true}});
  const plugin=await loading;
  assert.equal(plugin.wasmBytes,data.byteLength);
  assert.equal(revoke.mock.calls[0].arguments[0],worker.url);
  plugin.dispose();
  assert.ok(worker.closed);
  assert.equal(revoke.mock.callCount(),1);

  const stop=new AbortController();
  const pending=start(stop.signal);
  stop.abort();
  await assert.rejects(pending,{name:'AbortError'});
  assert.ok(worker.closed);
  assert.equal(revoke.mock.calls[1].arguments[0],worker.url);
});

test('worker runs the shipped Rust plugins and enforces overlay camera isolation',async t=>{
  const messages=[];
  const saved=globalThis.self;
  globalThis.self={postMessage:m=>messages.push(m)};
  t.after(()=>{if(saved===undefined) delete globalThis.self;else globalThis.self=saved;});
  await import('../sdk/theworld-plugin-worker.mjs');
  assert.deepEqual(messages.shift(),{loaded:true});
  const send=async data=>{
    await self.onmessage({data});
    if (data.bytes) assert.deepEqual(messages.shift(),{compiled:true});
    return messages.shift();
  };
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
