import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../vendor/three/three.webgpu.js';
import {createSurfaceSampler} from '../sdk/theworld-ground.mjs';
import {createBuildingCollision} from '../sdk/theworld-collision.mjs';

function scene() {
  const geometry=new T.BufferGeometry();
  geometry.setAttribute('position',new T.Float32BufferAttribute([
    -10,8,-10, -10,8,10, 10,8,10, 10,8,-10,
  ],3));
  geometry.setIndex([0,1,2,0,2,3]);
  const mesh=new T.Mesh(geometry,new T.MeshBasicMaterial({side:T.DoubleSide}));
  const group=new T.Group();
  group.position.set(100,2,20);
  group.add(mesh);group.updateMatrixWorld(true);
  const overlay={group,layers:{siteSurface:mesh},lod:'surface'};
  const tile={group:new T.Group(),layers:{},lod:'low'};
  return {overlay,region:{contextTiles:[tile],subRegions:[overlay]}};
}

test('terrain-only probes include the persistent site mesh at all city LODs',()=>{
  const {region,overlay}=scene();
  const terrain=createSurfaceSampler(T,region,{terrainOnly:true});
  const streets=createSurfaceSampler(T,region,{roadsOnly:true});
  for (const lod of ['low','mid','high','surface']) {
    overlay.lod=lod;
    assert.equal(terrain(100,20,false),10);
    assert.equal(streets(100,20,false),null);
  }
  assert.equal(terrain(130,20,false),null);
});

test('collision rays retain archaeological ground while its building overlay is surface-only',()=>{
  const {region}=scene();
  const collision=createBuildingCollision(region);
  const point=collision.trace(new T.Vector3(100,15,20),new T.Vector3(100,0,20));
  assert.ok(point);
  assert.ok(Math.abs(point.y-10)<1e-9);
});
