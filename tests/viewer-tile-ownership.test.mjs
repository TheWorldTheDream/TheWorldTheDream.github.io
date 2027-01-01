import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../vendor/three/three.webgpu.js';
import { TheWorldClient } from '../sdk/theworld-three.mjs';

async function tile(buildings,stats) {
  const client=new TheWorldClient({baseUrl:'https://example.org/',useNodeShaders:false});
  client.waterNormal=new T.Texture();
  const loads=[];
  client._loadGlb=async url=>{
    const scene=new T.Group();
    scene.userData.source=new URL(url).pathname.split('/').at(-1);
    loads.push(scene.userData.source);
    return scene;
  };
  const manifest={id:'tile',origin:{lon:0,lat:0,altM:0},stats,layers:{buildings}};
  const region=await client.loadRegion('tile',{
    streamed:true, progressive:true, contextCity:'continent/country/state/city',
    source:{regionBase:'https://example.org/metro/',manifest},
  });
  function visible() {
    const layers=[];
    region.group.traverseVisible(node=>{if(node.userData.source)layers.push(node.userData.source);});
    return layers;
  }
  return {region,loads,visible};
}

test('a fully replaced tile never restores the city massing on top of district buildings',async()=>{
  const {region,loads,visible}=await tile({low:'all.glb',mid:null},{buildingsCount:10,contextBuildingsCount:0});
  await region.setLod('high');
  assert.deepEqual(loads,[]);
  for (const lod of ['low','high','mid','low','surface','high']) {
    await region.setLod(lod);
    assert.deepEqual(visible(),lod==='low'?['all.glb']:[],lod);
  }
  assert.deepEqual(loads,['all.glb']);
  region.dispose();
});

test('incomplete metadata still permits the original single-LOD fallback',async()=>{
  for (const buildings of [{low:'shared.glb'},{low:'shared.glb',mid:null},{low:'shared.glb',mid:'shared.glb'}]) {
    const {region,visible,loads}=await tile(buildings,{buildingsCount:10});
    for (const lod of ['mid','low','high','surface','low','mid']) {
      await region.setLod(lod);
      assert.deepEqual(visible(),lod==='surface'?[]:['shared.glb'],lod);
    }
    assert.deepEqual(loads,['shared.glb']);
    region.dispose();
  }
});

test('a partially replaced tile commits its remaining context atomically',async()=>{
  const {region,visible}=await tile({low:'all.glb',mid:'outside.glb'},{buildingsCount:10,contextBuildingsCount:2});
  await region.setLod('low');
  const ready=await region.prepareLod('high');
  assert.deepEqual(visible(),['all.glb']);
  ready();
  assert.deepEqual(visible(),['outside.glb']);
  await region.setLod('low');
  assert.deepEqual(visible(),['all.glb']);
  region.dispose();
});
