import assert from 'node:assert/strict';
import test from 'node:test';
import * as T from '../vendor/three/three.webgpu.js';
import { TheWorldClient } from '../sdk/theworld-three.mjs';

test('independent luminaire colours survive material pooling and day/night changes', async t => {
  const client = new TheWorldClient({baseUrl:'https://example.org/', useNodeShaders:false});
  client.waterNormal = new T.Texture();
  const manifest = {id:'test', origin:{lon:0,lat:0,altM:0}, layers:{landmarks:'registry.json'}};
  const landmark = {id:'tower',file:'tower.glb',lon:0,lat:0};
  t.mock.method(globalThis,'fetch',async url => {
    assert.equal(new URL(url).pathname,'/registry.json');
    return Response.json({landmarks:[landmark]});
  });
  const amber = [1,.432,.069];
  const cold = [.56,.71,1];
  const lamps = [];
  client._loadGlb = async () => {
    const scene = new T.Group();
    for (const rgb of [amber, cold, amber, undefined, '1,0.432,0.069', [2,0,1], [1,1]]) {
      const mat = new T.MeshStandardMaterial({
        name:'mat_metal_champagne_bronze', map:new T.Texture(), emissive:0xffffff
      });
      mat.userData = {finish:'sand', nightGain:.225, nightColor:rgb};
      const lamp = new T.Mesh(new T.BoxGeometry(),mat);
      lamps.push(lamp);
      scene.add(lamp);
    }
    return scene;
  };
  const region = await client.loadRegion('test',{
    theme:'night', lightMode:'daily', streamed:true,
    source:{regionBase:'https://example.org/',manifest},
  });
  t.after(() => region.dispose());
  await region.setLod('high');
  assert.equal(lamps.length,7);
  const materials = lamps.map(lamp=>lamp.material);
  assert.equal(materials[0], materials[2]);
  assert.notEqual(materials[0], materials[1]);
  assert.deepEqual(materials[0].emissive.toArray(),amber);
  assert.deepEqual(materials[1].emissive.toArray(),cold);
  for (const m of materials.slice(3)) assert.deepEqual(m.emissive.toArray(),[1,.80,.46]);
  region.applyTheme('day');
  for (const m of materials) assert.equal(m.emissiveIntensity,0);
  region.applyTheme('night');
  region.setLightMode('cyber_pulse');
  assert.deepEqual(materials[0].emissive.toArray(),[.45,.94,1]);
  region.setLightMode('daily');
  assert.ok(materials[1].emissiveIntensity>0);
  assert.deepEqual(materials[1].emissive.toArray(),cold);
});
