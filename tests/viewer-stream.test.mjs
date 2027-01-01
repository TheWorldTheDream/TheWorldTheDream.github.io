import assert from 'node:assert/strict';
import test from 'node:test';
import {PerspectiveCamera} from '../vendor/three/three.webgpu.js';
import {createLandmarkQueue} from '../sdk/theworld-landmark-queue.mjs';
import {createViewSampler,loadPreviewIndex} from '../sdk/theworld-view.mjs';
import {createCityStream, mapLimited} from '../sdk/theworld-stream.mjs';
import {createPreview, readGeometry} from '../pipeline/virtual-geometry/geometry.mjs';

const origin={lon:0,lat:0};
const enu={wgs84ToLocal:(x,z,y=0)=>({x,z,y}),localToWgs84:(lon,_,lat)=>({lon,lat})};
const focus={x:0,z:0};
const sha='a'.repeat(64);

test('view priorities favour the visible approach, cap lookahead, ignore teleports',()=>{
  const camera=new PerspectiveCamera(60,1.5,0.2,30000);
  const sample=createViewSampler(enu);
  const front={lon:0,lat:-800,heightM:40}, rear={...front,lat:800};
  const still=sample(focus,camera,0,900);
  assert.ok(still(front).inFrame);
  assert.ok(!still(rear).inFrame);
  assert.ok(still(front).priority>still(rear).priority);
  assert.equal(sample(focus,camera,120,900),undefined);
  camera.position.z=-49;
  const ahead=sample({x:0,z:-49},camera,200,900);
  assert.ok(ahead(front).pixelsPerMeter>still(front).pixelsPerMeter);
  assert.ok(ahead(front).priority<=860);
  camera.position.z=-500;
  const jumped=sample({x:0,z:-500},camera,500,900);
  const reference=createViewSampler(enu)(focus,camera,500,900);
  assert.deepEqual(jumped(front),reference(front));
  const flying=sample(focus,camera,800,900,true);
  assert.equal(flying(front).priority,0);
});

test('preview index admits only digest-addressed optional resources',async t=>{
  const url=new URL('https://example.com/assets/geometry/index.json');
  const item={maxErrorM:2,digest:'b'.repeat(64),bytes:890};
  const index={version:1,entries:{[sha]:item,['c'.repeat(64)]:{...item,bytes:-1},['d'.repeat(64)]:{...item,digest:'../x'}}};
  const mock=t.mock.method(globalThis,'fetch',async()=>Response.json(index));
  const map=await loadPreviewIndex(url);
  assert.equal(map.size,1);
  assert.equal(map.get(sha).url,new URL(item.digest+'.glb',url).href);
  mock.mock.mockImplementation(async()=>new Response('',{status:404}));
  assert.equal((await loadPreviewIndex(url)).size,0);
});

test('a preview can upgrade without an empty frame and stays detailed until eviction',()=>{
  const lm={...origin,id:'A',stats:{sha256:sha,bytes:5e6}};
  const preview={bytes:1000,maxErrorM:2};
  const queue=createLandmarkQueue([lm],1), index=new Map([[sha,preview]]);
  const far=()=>({pixelsPerMeter:0.9});
  queue.plan(origin,null,far,index);
  assert.equal(queue.previews.get('A'),preview);
  const {batch}=queue.take();
  queue.retain('small',batch,true);
  queue.complete(batch,new Set());
  assert.equal(queue.progress.done,1);
  queue.plan(origin,'A',far,index);
  assert.equal(queue.previews.size,0);
  assert.ok(queue.loaded.has('A'));
  assert.equal(queue.progress.done,0);
  const upgrade=queue.take().batch;
  assert.deepEqual(upgrade,[lm]);
  let removed;
  queue.replacePreview('A',(obj,ids,replacing)=>{removed=[obj,ids,replacing];});
  assert.deepEqual(removed,['small',['A'],true]);
  queue.retain('full',upgrade);
  queue.complete(upgrade,new Set());
  queue.plan(origin,null,far,index);
  assert.deepEqual(queue.take().batch,[]);
});

test('streaming batches, cancellation, failed items and resident cache stay bounded',()=>{
  const items=Array.from({length:120},(_,i)=>({lon:i*0.00001,lat:0,id:String(i),bytes:200000}));
  const q=createLandmarkQueue(items,96);
  q.plan(origin,'40');
  assert.equal(q.progress.total,96);
  const first=q.take().batch;
  assert.equal(first[0].id,'40');
  assert.equal(first.length,4);
  q.complete(first,new Set([first[1].id]),new Set(['40']));
  assert.equal(q.progress.done,3);
  q.plan(origin,'40');
  assert.equal(q.progress.failed,1);
  assert.equal(q.take().batch[0].id,'40');
  assert.equal(q.take().batch.length,20);
  const a={...origin,id:'one',bytes:31e6},b={lon:1,lat:0,id:'two',bytes:20e6};
  const cache=createLandmarkQueue([a,b],1);
  for (const item of [a,b]) {
    cache.plan(item,null);
    const {batch}=cache.take();
    cache.retain(item.id,batch);
    cache.complete(batch,new Set());
  }
  const removed=[];
  cache.trim(id=>removed.push(id));
  assert.deepEqual(removed,['one']);
  assert.deepEqual([...cache.loaded],['two']);
});

function fakeRegion(id,events) {
  return {id,manifest:{origin},landmarks:[{id:'test'}],landmarkProgress:{done:0,total:1,failed:0},
    async prepareLod(lod){return ()=>{this.lod=lod;events.push(id+' '+lod);};},
    async ensureLandmarkRegistry(){events.push(id+' index');},
    planLandmarks(){events.push(id+' plan');},
    async loadLandmarkBatch(){this.landmarkProgress.done++;events.push(id+' model');},
    releaseDetail(){events.push(id+' release');}};
}
function openStream(region,events,overrides={}) {
  return createCityStream({enu,tiles:[],districts:[region],initialFocus:focus,initialLod:'high',
    async discover(){events.push('discover');return 0;},
    select:(_,lod)=>new Map([[region,lod]]),onChange(){},onFocus(){},isDisposed:()=>false,
    onStatus:status=>events.push(status.stage),...overrides});
}

test('street controllers keep the route road in a low district without upgrading buildings',async()=>{
  const events=[], home=fakeRegion('home',events), nearer=fakeRegion('nearer',events);
  for (const sr of [home,nearer]) {
    sr.hasRoads=true;
    sr.manifest.bounds=[-500,-500,500,500];
    sr.layers={roads:{visible:false}};
    sr.prepareLod=async (lod,{includeRoads})=>()=> {
      sr.lod=lod;
      sr.layers.roads.visible=lod==='mid' || lod==='high' || !!includeRoads;
      events.push(sr.id+' '+lod);
    };
  }
  home.manifest.origin={lon:350,lat:0};
  const stream=openStream(home,events,{
    districts:[home,nearer],initialLod:'low',
    select:(_,lod)=>new Map([[nearer,lod],[home,'low']]),
  });
  await stream.bootstrap();
  await stream.beginStreaming();
  assert.equal(home.layers.roads.visible,false);
  await stream.setStreetView(true);
  assert.equal(home.layers.roads.visible,true);
  assert.equal(nearer.layers.roads.visible,false);
  const n=events.length;
  await stream.setStreetView(true);
  assert.equal(events.length,n);
  await stream.setLod('mid');
  assert.equal(home.lod,'low');
  assert.equal(home.layers.roads.visible,true);
  assert.equal(nearer.layers.roads.visible,true);
  await stream.setStreetView(false);
  assert.equal(home.layers.roads.visible,false);
  assert.equal(nearer.layers.roads.visible,true);
  await stream.setLod('low');
  assert.equal(nearer.layers.roads.visible,false);
});

test('first frame is base-only, discovery starts once, high detail arrives progressively',async()=>{
  const events=[], city=fakeRegion('first',events);
  const stream=openStream(city,events);
  await stream.bootstrap();
  assert.deepEqual(events,['first low']);
  assert.equal(stream.pendingLod,'high');
  await Promise.all([stream.beginStreaming(),stream.beginStreaming()]);
  assert.equal(events.filter(x=>x==='discover').length,1);
  assert.ok(events.indexOf('first mid')<events.indexOf('first model'));
  assert.ok(events.indexOf('first model')<events.indexOf('first high'));
  assert.equal(stream.lod,'high');
  assert.equal(stream.pendingLod,null);
  assert.equal(events.at(-1),'ready');
  await stream.setLod('low');
  assert.equal(city.lod,'low');
});

test('a quality downgrade interrupts an in-flight model, never commits stale high LOD',async()=>{
  const events=[], city=fakeRegion('first',events);
  const started=Promise.withResolvers();
  city.loadLandmarkBatch=async signal=>{
    started.resolve();
    await new Promise(resolve=>signal.addEventListener('abort',resolve,{once:true}));
    events.push('cancelled');
  };
  const stream=openStream(city,events);
  await stream.bootstrap();
  const request=stream.beginStreaming();
  await started.promise;
  await stream.setLod('low');
  await request;
  assert.ok(events.includes('cancelled'));
  assert.ok(!events.includes('first high'));
  assert.equal(stream.lod,'low');
  assert.equal(city.lod,'low');
});

test('a slow river does not block first render, other levels or the next camera selection',async()=>{
  const events=[], city=fakeRegion('first',events);
  const river=Promise.withResolvers(), loaded=Promise.withResolvers();
  const requests=[];
  let transfer;
  city.ensureWater=update=>{events.push('river');transfer=update;return river.promise;};
  const prepare=city.prepareLod.bind(city);
  city.prepareLod=(lod,options)=>{requests.push([lod,options.deferWater]);return prepare(lod);};
  const stream=openStream(city,events,{initialLod:'mid',onStatus:s=>{
    events.push(s.stage);
    if (s.stage==='water') loaded.resolve();
  }});
  await stream.bootstrap();
  assert.deepEqual(events,['first low']);
  const streaming=stream.beginStreaming();
  transfer({loaded:80,total:500});
  const readings=[], trip=new AbortController();
  const cruise=stream.ensureBaseWater(event=>readings.push(event),trip.signal);
  transfer({loaded:160,total:500});
  trip.abort();
  transfer({loaded:300,total:500});
  assert.deepEqual(readings,[{stage:'water',loaded:80,total:500},{stage:'water',loaded:160,total:500}]);
  await loaded.promise;
  assert.equal(stream.lod,'mid');
  assert.ok(!events.includes('ready'));
  await stream.setLod('low');
  assert.equal(stream.lod,'low');
  river.resolve();
  await streaming;
  assert.equal(await cruise,true);
  assert.equal(events.filter(s=>s==='river').length,1);
  assert.equal(events.at(-1),'ready');
  assert.deepEqual(requests,[['low',true],['mid',true],['low',true]]);
});

test('water errors keep available geometry and do not retry when changing LOD',async t=>{
  const events=[], city=fakeRegion('first',events);
  t.mock.method(console,'warn',()=>{});
  let calls=0,status;
  city.ensureWater=async()=>{calls++;throw Error('Missing water');};
  const stream=openStream(city,events,{onStatus:s=>{status=s;}});
  await stream.bootstrap();
  await stream.beginStreaming();
  assert.equal(stream.lod,'high');
  assert.equal(await stream.ensureBaseWater(),false);
  await stream.setLod('mid');
  assert.equal(status.failed,1);
  assert.equal(calls,1);
  assert.equal(stream.lod,'mid');
});

test('a missing tile never commits a partial parent and child swap',async t=>{
  const events=[], tile=fakeRegion('base',events), city=fakeRegion('street',events);
  t.mock.method(console,'warn',()=>{});
  const prepare=tile.prepareLod.bind(tile);
  tile.prepareLod=async lod=>{if(lod==='low')return prepare(lod);throw Error('Missing tile');};
  let status;
  const stream=openStream(city,events,{tiles:[tile],city:{},select:(_,lod)=>new Map([[tile,lod],[city,lod]]),
    onStatus:s=>{status=s;}});
  await stream.bootstrap();
  await stream.beginStreaming();
  assert.equal(tile.lod,'low');
  assert.equal(city.lod,undefined);
  assert.equal(status.failed,1);
  assert.ok(!events.includes('street high'));
});

test('bounded loaders preserve order, including empty inputs',async()=>{
  let count=0, peak=0;
  const run=async i=>{peak=Math.max(peak,++count);await Promise.resolve();count--;return 2*i;};
  assert.deepEqual(await mapLimited([3,4,5,6,7],2,run),[6,8,10,12,14]);
  assert.equal(peak,2);
  assert.deepEqual(await mapLimited([],2,run),[]);
});

test('offline DAG cut preserves material and unbounded repeated UVs',()=>{
  const p=Float32Array.of(0,0,0,1,0,0,0,1,0);
  const n=Float32Array.of(0,0,1,0,0,1,0,0,1);
  const uv=Float32Array.of(-19,0,1,0,0,42);
  const indices=Uint32Array.from({length:195},(_,i)=>i%3);
  const parts=[p,n,uv,indices];
  let byteLength=0;
  const bufferViews=parts.map(x=>{
    const byteOffset=byteLength;
    byteLength+=x.byteLength;
    return {buffer:0,byteLength:x.byteLength,byteOffset};
  });
  const doc={asset:{version:'2.0'},buffers:[{byteLength}],bufferViews,
    accessors:parts.map((_,i)=>({bufferView:i,type:['VEC3','VEC3','VEC2','SCALAR'][i],
      count:i===3?195:3,componentType:i===3?5125:5126})),
    nodes:[{mesh:0}],materials:[{name:'mat_glass_clear_structural'}],
    meshes:[{primitives:[{material:0,attributes:{POSITION:0,NORMAL:1,TEXCOORD_0:2},indices:3}]}]};
  const json=Buffer.from(JSON.stringify(doc));
  const padded=Math.ceil(json.length/4)*4;
  const header=Buffer.alloc(28+padded,32);
  header.write('glTF');header.writeUInt32LE(2,4);header.writeUInt32LE(header.length+byteLength,8);
  header.writeUInt32LE(padded,12);header.write('JSON',16);json.copy(header,20);
  header.writeUInt32LE(byteLength,20+padded);header.write('BIN\0',24+padded);
  const source=Buffer.concat([header,...parts.map(a=>Buffer.from(a.buffer))]);
  const build=mesh=>({...mesh,source:[0,1,2],clusters:[
    {triangles:[0,1,2],error:1,parentError:4},{triangles:[2,1,0],error:3,parentError:5}]});
  const {data,triangles}=createPreview(source,build,2);
  assert.equal(triangles,1);
  const result=readGeometry(data);
  assert.equal(result.gltf.materials[0].name,doc.materials[0].name);
  assert.deepEqual(result.parts[0].uv,uv);
  assert.deepEqual([...result.parts[0].index],[0,1,2]);
});

test('airfields follow the first frame, including low LOD and a cached registry',async()=>{
  const events=[], city=fakeRegion('airport',events);
  city.ensureLandmarkRegistry=()=>undefined;
  city.ensureAirfield=async()=>{events.push('runway');};
  const stream=openStream(city,events,{initialLod:'low',onIndex:sr=>{if (sr) events.push('index');}});
  await stream.bootstrap();
  assert.deepEqual(events,['airport low']);
  await stream.beginStreaming();
  assert.ok(events.indexOf('runway')>0);
  assert.ok(events.indexOf('index')>events.indexOf('runway'));
  assert.equal(stream.lod,'low');
  await stream.setLod('mid');
  assert.equal(events.filter(e=>e==='runway').length,1);
});
