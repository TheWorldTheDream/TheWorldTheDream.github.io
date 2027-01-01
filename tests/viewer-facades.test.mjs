import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../vendor/three/three.webgpu.js';
import {createBuildingDetail} from '../sdk/theworld-building-detail.mjs';

// The low layer has private wall vertices followed by separately shaded caps.
function shell() {
  const g = new T.BufferGeometry();
  const attr = (name, size, values) => g.setAttribute(name, new T.Float32BufferAttribute(values, size));
  attr('position',3,[0,0,0, 12,0,0, 12,96,0, 0,96,0, 0,96,0, 12,96,0, 0,96,12]);
  attr('normal',3,[0,0,1, 0,0,1, 0,0,1, 0,0,1, 0,1,0, 0,1,0, 0,1,0]);
  attr('uv',2,[0,8, 1,8, 1,0, 0,0, 0,0, 1,0, 0,1]);
  attr('color',3,Array(7).fill([0.54,0.7,0.85]).flat());
  g.setIndex([0,1,2, 0,2,3, 4,5,6]);
  return new T.Mesh(g, new T.MeshStandardMaterial({name:'buildings_lod1_massing',vertexColors:true}));
}
const overlay = {buildingsOnly:true, coastalContext:true};
const district = {id:'oceania/australia/new-south-wales/sydney/martin-place',stats:{buildingsCount:1,landmarkCutouts:1}};

test('coastal district massing uses a single textured draw, including its mid-level cutouts',async()=>{
  const requests = [];
  const client = {THREE:T,baseUrl:'https://example.org/',useNodeShaders:true,
    materialAtlas:{async loadAsync(url){requests.push(url);return new T.Texture();}}};
  for (let i=0;i<2;i++) {
    const mesh=shell(), indices=mesh.geometry.index;
    const detail=createBuildingDetail(client,district,new T.Group(),overlay);
    await detail.prepareLow(mesh);
    assert.equal(mesh.geometry.index,indices);
    assert.equal(mesh.children.length,0);
    assert.ok(mesh.material.colorNode && mesh.material.emissiveNode);
    const {facadeClass,uv}=mesh.geometry.attributes;
    assert.deepEqual([...facadeClass.array],[2,2,2,2,0,0,0]);
    assert.equal(uv.getY(0),6);
    const mid=new T.Group();
    detail.fillMid(mid);
    detail.show('mid');
    const silhouette=mid.getObjectByName('mid-landmark-silhouettes');
    assert.equal(silhouette.visible,true);
    assert.equal(silhouette.children.length,1);
    assert.equal(silhouette.children[0].material,mesh.material);
    assert.equal(silhouette.children[0].geometry.attributes.facadeClass,facadeClass);
    detail.show('high');
    assert.equal(silhouette.visible,false);
  }
  assert.equal(requests.length,7);
  assert.equal(new Set(requests).size,7);
  assert.equal(requests.filter(url=>url.endsWith('emissive.png')).length,3);
});

test('a non-node client uses split PBR materials and leaves unknown mesh layouts untouched',async()=>{
  const client={THREE:T,baseUrl:'https://example.org/',materialAtlas:{async loadAsync(){return new T.Texture();}}};
  const mesh=shell(), detail=createBuildingDetail(client,district,new T.Group(),overlay);
  await detail.prepareLow(mesh);
  assert.equal(mesh.material.name,'mat_concrete_architectural');
  assert.equal(mesh.children[0].material.name,'mat_glass_curtain_sky');
  assert.ok(mesh.children[0].material.normalMap && mesh.children[0].material.emissiveMap);
  const unknown=shell();
  unknown.geometry.index.array[3]=1;
  await detail.prepareLow(unknown);
  assert.equal(unknown.material.name,'buildings_lod1_massing');
  assert.equal(unknown.children.length,0);
  assert.equal(createBuildingDetail(client,district,new T.Group(),{...overlay,buildingDetail:false}),null);
});
