import { readFile } from 'node:fs/promises';
import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../vendor/three/three.webgpu.js';
import {LandmarkIndex, distanceMeters, transformMesh, matchWallEdges} from '../sdk/theworld-spatial.mjs';
import {createTerrainCoverage,createSurfaceSampler,createStreetContact} from '../sdk/theworld-ground.mjs';
import {roadLightsNear} from '../assets/viewer-street-lights.js';
import {createInfillMask} from '../sdk/theworld-infill.mjs';
import {createEnuProjection} from '../sdk/theworld-three.mjs';

const wasm=await WebAssembly.instantiate(await readFile(new URL('../sdk/wasm/spatial.wasm',import.meta.url)));
const kernel=wasm.instance.exports;
const close=(a,b,tol=1e-6)=>assert.ok(Math.abs(a-b)<tol,a+' vs '+b);
const geo=(p,ids)=>{
  const g=new T.BufferGeometry();
  g.setAttribute('position',new T.Float32BufferAttribute(p,3));
  g.setIndex(ids);
  return g;
};

test('WGS84 and city ENU round-trip and agree across origin latitudes',()=>{
  const a=createEnuProjection({lon:120.195,lat:30.228,altM:3});
  const b=createEnuProjection({lon:120.365,lat:30.1175,altM:0});
  const origin=a.wgs84ToLocal(b.origin.lon,b.origin.lat,0);
  const point=a.wgs84ToLocal(120.242105,30.2398912,11.22);
  const district=b.wgs84ToLocal(120.242105,30.2398912,11.22);
  close(point.x,origin.x+district.x*a.mPerLon/b.mPerLon);
  close(point.z,origin.z+district.z*a.mPerLat/b.mPerLat);
  close(point.y,origin.y+district.y);
  const gps=a.localToWgs84(point.x,point.y,point.z);
  close(gps.lon,120.242105); close(gps.lat,30.2398912); close(gps.altM,11.22);
});

test('Rust nearest 24 and JS fallback agree across the date line, ties and two viewers',()=>{
  const pts=Array.from({length:440},(_,i)=>({id:i,name:'N'+i,lat:i%32/100,lon:(i%2?1:-1)*(180-i%33/100),heightM:i%80}));
  const p={lon:179.999,lat:0.1};
  const js=new LandmarkIndex(pts), fast=new LandmarkIndex(pts,kernel);
  const other=new LandmarkIndex(pts.toReversed(),kernel);
  const expected=pts.slice().sort((a,b)=>distanceMeters(p,a)-distanceMeters(p,b)).slice(0,24);
  assert.deepEqual(js.nearest(p),expected);
  assert.deepEqual(fast.nearest(p),expected);
  assert.deepEqual(other.nearest(p),new LandmarkIndex(pts.toReversed()).nearest(p));
  assert.deepEqual(fast.nearest(p),expected);
  assert.equal(fast.select(p,'height','zh')[0].heightM,79);
  assert.deepEqual(new LandmarkIndex([],kernel).nearest(p),[]);
});

test('Rust mesh transformation respects normal matrix, output offset and block boundaries',()=>{
  const n=kernel.block_size()+17;
  const pos=new T.BufferAttribute(new Float32Array(n*3),3);
  const normal=pos.clone();
  for (let i=0;i<n;i++) {
    pos.setXYZ(i,1,i*0.002,2);
    normal.setXYZ(i,0,0.8,0.6);
  }
  const m=new T.Matrix4().makeRotationY(0.6).scale(new T.Vector3(1.2,0.8,3)).setPosition(12,-4,71);
  const norm=new T.Matrix3().getNormalMatrix(m);
  const outP=new Float32Array((n+5)*3), outN=new Float32Array(outP.length);
  assert.ok(transformMesh(kernel,pos,normal,m,norm,outP,outN,5));
  assert.equal(outP[14],0);
  for (const i of [0,1,n-18,n-1]) {
    const p=new T.Vector3().fromBufferAttribute(pos,i).applyMatrix4(m);
    const v=new T.Vector3().fromBufferAttribute(normal,i).applyNormalMatrix(norm);
    close(p.distanceTo(new T.Vector3().fromArray(outP,(5+i)*3)),0,1e-5);
    close(v.distanceTo(new T.Vector3().fromArray(outN,(5+i)*3)),0);
  }
  assert.equal(transformMesh(null,pos,normal,m,norm,outP,outN,5),false);
});

test('directed, elevation-sensitive edge matches agree with and without Rust',()=>{
  const positions=[0,0,0, 3,0,0, 3,8,0, 0,1,0, 3,1,0];
  const low=geo(positions,[0,1,2,1,0,2,3,4,2,1,2,0]);
  const mid=geo(positions,[0,1,2]);
  for (const g of [low,mid]) g.setAttribute('normal',new T.Float32BufferAttribute(Array(5).fill([0,0,1]).flat(),3));
  for (const k of [null,kernel]) assert.deepEqual([...matchWallEdges(k,{ids:low.index.array,geometry:low},new T.Mesh(mid))],[1,0,0,0]);
});

test('wheel probes respect grade, bridge clearance, LOD, transform and water',()=>{
  const ground=new T.Mesh(geo([-10,0,-10, -10,0,10, 10,2,-10, 10,2,10],[0,1,2, 1,3,2]));
  const road=ground.clone();
  road.position.y=7;
  const group=new T.Group();
  group.position.set(20,2,10);
  group.scale.set(1.4,1,1.1);
  group.add(ground,road);
  group.updateMatrixWorld(true);
  const region={group,layers:{terrainLow:ground,roads:road},sampleWaterHeight:()=>5};
  const sample=createSurfaceSampler(T,region);
  close(sample(20,10,false),10);
  close(sample(20,10,false,4,4),3);
  close(sample(20+7,10,false,4,4),3.5);
  close(sample(20,10,true,6,6),5);
  assert.equal(sample(20,10,false,6,1),null);
  road.visible=false;
  close(sample(20,10,false),3);
  assert.equal(sample(90,10,false),null);
  ground.geometry.setIndex([0,1,2]);
  assert.equal(sample(26,14,false),null);
});

test('terrain fringe is culled only within a live neighbouring core, and is reversible',()=>{
  const make=(id,bounds,g)=>{
    const group=new T.Group(), terrainLow=new T.Mesh(g);
    group.add(terrainLow);
    return {group,manifest:{id,bounds},layers:{terrainLow}};
  };
  const g=geo([0,0,0, 0,0,3, 3,0,0, 12,5,1, 12,5,5, 16,5,1, 21,5,2],[0,1,2, 3,4,5, 4,5,6]);
  const a=make('a',[0,-10,10,0],g);
  const b=make('b',[10,-10,20,0],geo([10,0,0,10,0,10,20,0,0,20,0,10],[0,1,2,1,3,2]));
  const update=createTerrainCoverage(T,{wgs84ToLocal:(x,lat)=>({x,z:-lat})});
  const index=g.index;
  const sample=createSurfaceSampler(T,{subRegions:[a,b]});
  assert.equal(sample(12.5,1.5,false),5);
  update([a,b]);
  assert.equal(g.index,index);
  assert.deepEqual([...g.index.array.slice(0,g.drawRange.count)],[0,1,2,4,5,6]);
  assert.equal(sample(12.5,1.5,false),0);
  b.group.visible=false;
  update([a,b]);
  assert.equal(g.index,index);
  assert.equal(g.drawRange.count,9);
  assert.equal(sample(12.5,1.5,false),5);
});

test('street contact removes local DEM clipping without lifting tunnels or lowering bridges',()=>{
  const plane=y=>new T.Mesh(geo([-10,y,-10,-10,y,10,10,y,-10,10,y,10],[0,1,2,1,3,2]));
  const group=new T.Group(), roads=new T.Group(), terrainLow=plane(10.14);
  const street=plane(9.99), bridge=plane(17), tunnel=plane(6), pier=plane(10);
  for (const mesh of [street,bridge,tunnel]) mesh.material.name='mat_asphalt_road_lanes';
  roads.add(street,bridge,tunnel,pier);
  group.position.set(500,2,-90);
  group.scale.set(1.1,1,0.9);
  group.add(terrainLow,roads);
  group.updateMatrixWorld(true);
  const region={subRegions:[{group,layers:{terrainLow,roads}}],sampleWaterHeight:()=>10.5};
  const focus={x:500,z:-90};
  const fit=createStreetContact(T,region), sample=createSurfaceSampler(T,region);
  const deck=()=>sample(focus.x,focus.z,false,13,2);
  close(deck(),12.14);
  assert.equal(fit(focus,1),true);
  close(deck(),12.26);
  for (const [mesh,y] of [[bridge,17],[tunnel,6],[pier,10]]) close(mesh.geometry.attributes.position.getY(0),y);
  const positions=street.geometry.attributes.position;
  const revision=positions.version;
  assert.equal(fit(focus,1),false);
  assert.equal(positions.version,revision);
  fit(focus,2);
  close(deck(),12.26);
  fit({x:1200,z:-90},2);
  close(deck(),12.14);
  fit(focus,2);
  assert.equal(fit(null,2),true);
  close(positions.getY(0),9.99);
  assert.equal(fit(null,2),false);
});

test('street lights follow real road edges, never runways or hidden meshes',()=>{
  const g=geo([5,0,0,-5,0,0,5,1,80,-5,1,80],[0,2,3,0,3,1]);
  g.setAttribute('uv',new T.Float32BufferAttribute([1,0,0,0,1,4,0,4],2));
  const roads=new T.Mesh(g);
  roads.material.name='mat_asphalt_road_lanes';
  const region={group:new T.Group(),layers:{roads}};
  const find=()=>roadLightsNear(region,new T.Vector3());
  assert.equal(find().length,4);
  assert.equal(find()[0].foot.x,5.25);
  close(find()[0].foot.y,0.15);
  roads.visible=false;
  assert.equal(find().length,0);
  roads.visible=true;
  g.scale(5,1,1);
  assert.equal(find().length,0);
});

test('infill masks hide only identified replacements and restore all geometry at mid LOD',()=>{
  const src=geo([0,0,0,0,0,1,1,0,0, 900,0,0,900,0,1,901,0,0],[0,1,2,3,4,5]);
  const group=new T.Group(), mesh=new T.Mesh(src.clone());
  group.add(mesh);
  const pieces=[0,3].map(start=>({start,end:start+3,from:[start],to:[start+3]}));
  const mask=createInfillMask(group,pieces,{geometry:src,ids:src.index.array},[mesh]);
  mask.match([{id:'a',lat:0,lon:0}],{wgs84ToLocal:(x,z)=>({x,z})});
  mask.show(true,new Set(['a']));
  assert.equal(mesh.geometry.drawRange.count,3);
  assert.deepEqual([...mesh.geometry.index.array.slice(0,3)],[3,4,5]);
  mask.show(false);
  assert.equal(mesh.geometry.drawRange.count,6);
  assert.deepEqual(mesh.geometry.index.array,src.index.array);
});

test('a tiled city samples district runways and access roads above the terrain',()=>{
  const mesh = y=>new T.Mesh(geo([-5,y,-5, -5,y,5, 5,y,-5],[0,1,2]));
  const group=new T.Group(), terrainLow=mesh(2), airfield=mesh(4), roads=mesh(8);
  group.add(terrainLow,airfield,roads);
  group.updateMatrixWorld(true);
  const district={group,layers:{airfield,roads}};
  const sample=createSurfaceSampler(T,{contextTiles:[{group,layers:{terrainLow}}],subRegions:[district]});
  close(sample(-2,-2,false),8);
  close(sample(-2,-2,false,6,5),4);
  roads.visible=false;
  close(sample(-2,-2,false),4);
  airfield.visible=false;
  close(sample(-2,-2,false),2);
  airfield.visible=true;
  close(createSurfaceSampler(T,district)(-2,-2,false),4);
});
