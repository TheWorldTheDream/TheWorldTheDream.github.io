import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from '../vendor/three/three.webgpu.js';
import {createBuildingDetail} from '../sdk/theworld-building-detail.mjs';

const prefix = 'landmark_proxy__';
const ids = ['station', 'station-platforms', 'tower-a', 'tower-b'];
function scene() {
  const low = new THREE.Group(), mid = new THREE.Group();
  for (const id of ids) {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshBasicMaterial({name: prefix + id}));
    mesh.name = id;
    low.add(mesh);
  }
  const detail = createBuildingDetail({THREE}, {
    id: 'asia/china/zhejiang/hangzhou/yuhang',
    stats: {landmarkCutouts: 2, silhouetteSourceCount: 2, landmarksCount: ids.length},
  }, new THREE.Group(), {progressive: true, buildingsOnly: true});
  const visible = () => mid.children.filter(m => m.visible).map(m => m.name);
  return {low, mid, detail, visible};
}

test('a shared site retains every missing part during out-of-order high-detail loads', async () => {
  const {low, mid, detail, visible} = scene();
  assert.equal(detail.hasSilhouettes, true);
  await detail.prepareLow(low);
  detail.fillMid(mid);
  detail.fillMid(mid);
  assert.equal(mid.children.length, ids.length);
  assert.equal(mid.children[0].geometry, low.children[0].geometry);
  detail.show('mid');
  assert.deepEqual(visible(), ids);
  detail.show('high', new Set(['tower-b', 'station']));
  assert.deepEqual(visible(), ['station-platforms', 'tower-a']);
  detail.show('high', new Set(ids));
  assert.deepEqual(visible(), []);
  detail.show('high', new Set(['tower-a']));
  assert.deepEqual(visible(), ['station', 'station-platforms', 'tower-b']);
  detail.show('high', null);
  assert.deepEqual(visible(), []);
  detail.show('low');
  assert.deepEqual(visible(), []);
  assert.ok(low.children.every(m => m.visible));
  detail.reset();
  const fresh = new THREE.Group();
  detail.fillMid(fresh);
  assert.equal(fresh.children.length, 0);
});

test('an entry preview cannot replace the full silhouette layer', async () => {
  const {detail, low, mid, visible} = scene();
  await detail.prepareLow(low, true);
  detail.fillMid(mid);
  detail.show('mid');
  assert.deepEqual(visible(), []);
});

test('city overlays retire individual mall wings even without replacement footprints', async () => {
  const low = new THREE.Group(), mid = new THREE.Group();
  const names = ['inlong-tower-a', 'inlong-tower-b', 'wangjiaocheng-gold'];
  const detail = createBuildingDetail({THREE}, {
    id: 'asia/china/zhejiang/hangzhou/xiaoshan', stats: {},
  }, new THREE.Group(), {
    progressive: true, buildingsOnly: true,
    districtLayers: {stats: {silhouetteSourceCount: 8, landmarkSilhouettes: 10}},
  });
  assert.ok(detail.hasSilhouettes);
  for (const name of names) {
    low.add(new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshBasicMaterial({name: prefix + name})));
  }
  await detail.prepareLow(low);
  detail.fillMid(mid);
  const visible = () => mid.children.filter(m => m.visible).map(m => m.material.name.slice(prefix.length));
  detail.show('high', new Set([names[1]]));
  assert.deepEqual(visible(), [names[0], names[2]]);
  detail.show('high', new Set(names));
  assert.deepEqual(visible(), []);
  detail.show('mid');
  assert.deepEqual(visible(), names);
});
