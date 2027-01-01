import test from 'node:test';
import assert from 'node:assert/strict';
import { Group, PerspectiveCamera, Vector3 } from '../vendor/three/three.webgpu.js';
import { createJourney } from '../plugins/builtin/journey.js';
import { create as createDrone } from '../plugins/builtin/drone.js';
import { create as createCruise } from '../plugins/builtin/cruise.js';
import { create as createMap } from '../plugins/builtin/map.js';
import { tours, HANGZHOU_METRO } from '../plugins/builtin/tours.js';
import { withFollowCamera } from '../sdk/theworld-follow-camera.mjs';
import { resolvePlugin, PLUGIN_ABI } from '../sdk/theworld-plugin-manifest.mjs';

const close = (a,b) => assert.ok(Math.abs(a-b) < 1e-7, a+' vs '+b);

test('portrait landmark views fit both towers and the station without locking manual zoom', () => {
  const spans = tours[HANGZHOU_METRO].landmarkSpansM;
  const camera = new PerspectiveCamera(88, 390/844);
  const orbit = {target:new Vector3(), yaw:0, pitch:0, distance:600};
  const map = createMap({camera, orbit, reducedMotion:()=>true});
  for (const [id,distance] of [['yunmen-centre-tower-a',705], ['yunmen-centre-tower-b',704],
    ['hangzhou-west-station',698], ['efc-uk-centre-t2',431], ['efc-live-galleries',170]]) {
    const goal = {target:new Vector3(0,90,0), distance, yaw:.22, pitch:.29, spanM:spans[id]};
    camera.aspect = 390/844;
    map.activate(goal);
    map.step(0);
    const fitted = orbit.distance;
    assert.ok(fitted > distance);
    close(2 * fitted * camera.aspect * Math.tan(map.fov*Math.PI/360), spans[id]);
    map.wheel(-10);
    assert.ok(orbit.distance < fitted);
    camera.aspect = 16/9;
    map.flyTo(goal);
    close(orbit.goalDist, distance);
  }
  camera.aspect = 390/844;
  map.flyTo({target:new Vector3(), distance:280, yaw:0, pitch:.2});
  close(orbit.goalDist, 280);
});
test('a framed facade stays visible through long streaming, manual inspection and reset', () => {
  const spans = tours[HANGZHOU_METRO].landmarkSpansM;
  const camera = new PerspectiveCamera(46, 390/844);
  const overview = {target:new Vector3(), distance:3150, yaw:-2.05, pitch:.24};
  const orbit = {...overview, target:overview.target.clone()};
  const map = createMap({camera, orbit, overview, reducedMotion:()=>false});
  const advance = seconds => {
    for (let i=0; i<60*seconds; i++) map.step(1/60);
  };
  for (const [id,distance,angle] of [['efc-wecan-t1',224,32],['efc-wecan-t3',202,64]]) {
    const yaw = angle * Math.PI/180;
    map.activate({target:new Vector3(-16000,55,-5100),distance,yaw,pitch:.3,spanM:spans[id]});
    advance(4);
    assert.equal(map.destination, null);
    assert.ok(Math.abs(orbit.yaw-yaw)<.002);
    const settled = orbit.yaw;
    advance(90);
    close(orbit.yaw,settled);
    map.pointer(true);
    map.drag(80,0,false);
    map.pointer(false);
    map.wheel(-1);
    advance(2);
    close(orbit.yaw,settled-80*.0055);
    assert.ok(orbit.distance < distance);
  }
  map.reset();
  advance(4);
  const afterReset = orbit.yaw;
  advance(2);
  close(orbit.yaw,afterReset+2*.018);
});
function setup() {
  const changes=[];
  return {
    camera: new PerspectiveCamera(), keys:new Set(), changes, onAuto: active=>changes.push(active),
    reducedMotion:()=>false, surfaceVersion:()=>1, collision:{resolve:()=>false}, sampleElevation:()=>0,
    region:{id:'asia/china/zhejiang/hangzhou',manifest:{origin:{lon:120.21,lat:30.23,altM:0}},sampleWaterHeight:()=>4,
      wgs84ToLocal:(lon,lat,h)=>new Vector3((lon-120.21)*96100,h,(30.23-lat)*111300)},
  };
}
function chase(ctx) {
  return createJourney(ctx,{
    id:'drive', fov:48, model:()=>new Group(), speed:8, followStreet:true, cameraPivot:0.78,
    move(p){p.ground();}, camera(p) {p.camera.position.addScaledVector(p.back,8);p.camera.position.y+=2.5;p.camera.lookAt(p.pos);},
  });
}

for (const [mode,create] of [['drive',chase],['drone',createDrone],['cruise',createCruise]]) {
  test(mode+' tour and heading survive right-drag, zoom, reset and model upgrades',async()=>{
    const a=setup(), b=setup(), tour=await create(a), baseline=await create(b);
    const tick=()=>{for(const item of [tour,baseline]) item.step(1/60,1000);};
    tick();
    const start=tour.focus.clone(), matrix=a.camera.projectionMatrix.clone();
    tour.drag(240,-95,true);
    tour.wheel(-150);
    for (let i=0;i<45;i++) tick();
    assert.equal(tour.auto,true);
    assert.equal(tour.speed,baseline.speed);
    close(tour.heading,baseline.heading);
    assert.ok(!a.camera.projectionMatrix.equals(matrix));
    assert.ok(a.camera.fov<tour.fov);
    assert.ok(a.camera.quaternion.angleTo(b.camera.quaternion)>0.5);
    assert.ok(tour.focus.distanceTo(start)>1);
    if (mode==='drone') assert.ok(Math.abs(tour.focus.distanceTo(start)-24)<0.1);
    for(const item of [tour,baseline]) item.onSurfacesChanged();
    for (let i=0;i<90;i++) tick();
    close(tour.focus.distanceTo(baseline.focus),0);
    if (mode==='cruise') close(a.camera.position.distanceTo(b.camera.position),0);
    tour.resetLens();
    for (let i=0;i<45;i++) tick();
    close(tour.focus.distanceTo(baseline.focus),0);
    close(a.camera.position.distanceTo(b.camera.position),0);
    close(a.camera.quaternion.angleTo(b.camera.quaternion),0);
    close(a.camera.fov,tour.fov);
    assert.deepEqual(a.changes,[]);
    tour.key('KeyW');
    assert.equal(tour.auto,false);
    assert.deepEqual(a.changes,[false]);
  });
}

test('manual drone altitude uses Q and E only when zooming',()=>{
  const ctx=setup();
  ctx.reducedMotion=()=>true;
  const drone=createDrone(ctx);
  drone.step(1/60,0);
  const before=drone.focus.clone();
  for(const sign of [1,-1]) {
    for(let i=0;i<40;i++) drone.wheel(sign*250);
    drone.step(1/60,0);
    assert.equal(ctx.camera.fov,sign===1?88:24);
    close(drone.focus.distanceTo(before),0);
  }
  for (const key of ['KeyE','KeyQ']) {
    ctx.keys.add(key);
    drone.key(key);
    drone.step(1/60,0);
    ctx.keys.clear();
    close(drone.focus.y,before.y+(key==='KeyE'?1.4:0));
  }
});

test('follow camera has no angular drift on missed worker frames and respects source heading',()=>{
  const ctx=setup(), camera=ctx.camera, focus=new Vector3(18,60,2);
  camera.position.copy(focus).add(new Vector3(0,6.5,24));
  camera.rotation.set(-0.14,0,0.1,'YXZ');
  let dx=0;
  const controller=withFollowCamera({step(){}, fov:58,focus,drag:n=>{dx+=n;}},ctx,{airborne:true});
  controller.drag(216,126,true);
  controller.step(1/60);
  const pos=camera.position.clone(), rot=camera.quaternion.clone();
  for(let i=0;i<180;i++) controller.step(1/60);
  close(pos.distanceTo(camera.position),0);
  close(rot.angleTo(camera.quaternion),0);
  assert.equal(controller.heading,0);
  assert.equal(dx,0);
  controller.drag(14,3,false);
  assert.equal(dx,14);
});

test('only a controller manifest can opt into follow controls',async()=>{
  for(const kind of ['controller','overlay','library']) {
    const read=async()=>({id:'test',kind,schemaVersion:PLUGIN_ABI,wasm:'./demo.wasm',cameraControls:'follow'});
    const result=resolvePlugin('https://example.org/plugin.json',{read});
    if (kind==='controller') assert.equal((await result).cameraControls,'follow');
    else await assert.rejects(result,/camera controls/);
  }
});
