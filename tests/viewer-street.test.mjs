import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../vendor/three/three.webgpu.js';
import { createBuildingCollision } from '../sdk/theworld-collision.mjs';
import { createStreetInstances, streetBatch } from '../sdk/theworld-street-instances.mjs';
import { createPluginHost } from '../sdk/theworld-plugins.mjs';
import { createSurfaceSampler } from '../sdk/theworld-ground.mjs';
import { createStreetSites } from '../plugins/builtin/street-sites.js';
import { createStreetSim, towers, infected, limits } from '../plugins/builtin/street-sim.js';

const v=(...xyz)=>new T.Vector3(...xyz);
const land=(x=0,z=0)=>({base:v(x,0,z),normal:v(0,1,0),surface:'ground'});
const wall={base:v(0,9,-1.35),normal:v(0,0,1),surface:'wall'};
const flat={floor:()=>0,exact:()=>0,clear:()=>true,detour:()=>[]};
function make(sites=flat) {
  let seed=78;
  return createStreetSim(sites,()=>((seed=Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
}
const prefs={enabled:true,people:true,plants:true,cars:true};
function move(e,x,y,z) {
  e.p.set(x,y,z);
  e.center.set(x,y+e.height,z);
}
test('a pick hits the real ground, facade or roof, and rejects water, voids and hidden walls',()=>{
  const camera=new T.PerspectiveCamera(55,1,0.2,500);
  const shell=new T.Mesh(new T.BoxGeometry(8,12,8),new T.MeshBasicMaterial());
  shell.position.y=6;
  const terrain=new T.Mesh(new T.PlaneGeometry(120,120),new T.MeshBasicMaterial());
  terrain.rotation.x=-Math.PI/2;
  const group=new T.Group();
  group.add(terrain,shell);
  group.updateMatrixWorld(true);
  const region={group,layers:{buildingsLow:shell,terrainLow:terrain},sampleWaterHeight:x=>x>13?2:null};
  const collision=createBuildingCollision(region);
  const sites=createStreetSites({region,camera,collision,sampleElevation:()=>0});
  camera.position.set(0,6,20);
  camera.lookAt(0,6,0);
  const wallHit=sites.pick({x:0,y:0});
  assert.equal(wallHit.surface,'wall');
  assert.equal(wallHit.normal.z,1);
  assert.equal(wallHit.base.z,4);
  assert.equal(sites.floor(0,2),null);
  assert.equal(sites.floor(20,0),null);
  assert.equal(sites.floor(10,0),0);
  assert.equal(sites.clear(v(0,2,10),v(0,2,-10)),false);
  const path=sites.detour(v(0,0,7),v(0,0,-7));
  assert.ok(path.length>0 && path.every(p=>sites.floor(p.x,p.z)===0));
  shell.visible=false;
  assert.equal(sites.pick({x:0,y:0}),null);
  shell.visible=true;
  camera.position.set(0,30,1);
  camera.lookAt(0,0,0);
  assert.equal(sites.pick({x:0,y:0}).surface,'roof');
  camera.lookAt(10,0,0);
  assert.equal(sites.pick({x:0,y:0}).surface,'ground');
  camera.lookAt(24,0,0);
  assert.equal(sites.pick({x:0,y:0}),null);
});

test('all six mounts have working fire, upgrade limits and line-of-sight checks',()=>{
  for (const type of Object.keys(towers)) {
    let visible=false;
    const game=make({...flat,clear:()=>visible});
    const t=game.place(type,land());
    assert.equal(game.place(type,land(0.5)),undefined);
    const first={...t};
    assert.equal(game.upgrade(t),true);
    assert.ok(t.hp>first.hp && t.power>first.power && t.range>first.range && t.delay<first.delay);
    assert.equal(game.upgrade(t),true);
    assert.equal(game.upgrade(t),false);
    game.spawn(v(),3,'brute');
    game.zombies.forEach((z,i)=>move(z,1,0,7+i));
    const [one,two,three]=game.zombies;
    game.advance(0.2);
    assert.equal(one.hp,one.maxHp);
    visible=true;
    game.advance(0.2);
    assert.ok(one.hp<one.maxHp,type);
    if (type!=='gun') assert.ok(two.hp<two.maxHp,type);
    if (type==='arc' || type==='cannon') assert.ok(three.hp<three.maxHp);
    if (type==='ice') assert.ok(two.slow>2);
    if (type==='fire') assert.ok(two.burn>2);
    game.remove(t);
    assert.equal(game.defenses.length,0);
  }
});

test('the wave limit is enforced and no target is required for a standalone horde',()=>{
  const game=make();
  assert.equal(game.spawn(v(),0),0);
  assert.equal(game.spawn(v(),1.5),0);
  assert.equal(game.spawn(v(),101),0);
  assert.equal(game.spawn(v(),20,'unknown'),0);
  assert.equal(game.spawn(v(),13),13);
  assert.deepEqual(new Set(game.zombies.map(z=>z.type)),new Set(Object.keys(infected)));
  const p=game.zombies[0].p.clone();
  game.advance(1);
  assert.ok(p.distanceTo(game.zombies[0].p)>0);
  assert.equal(game.spawn(v(),100),100);
  assert.equal(game.spawn(v(),100),limits.zombies-113);
  assert.equal(game.spawn(v(),2),0);
  game.clearHorde();
  assert.equal(game.zombies.length,0);
  assert.equal(make({...flat,floor:()=>null}).spawn(v(),10),0);
});

test('melee, climbing and ranged zombies damage nearby targets but cannot harm buildings',()=>{
  for (const type of Object.keys(infected)) {
    const game=make();
    const t=game.place('gun',type==='climber'?wall:land());
    t.cooldown=100;
    game.spawn(v(),1,type);
    const z=game.zombies[0];
    move(z,0,0,type==='spitter'?11:4);
    game.advance(4.8);
    assert.ok(t.hp<t.maxHp,type);
    if (type==='climber') assert.ok(z.p.y>5);
    if (type==='spitter') assert.ok(z.p.z>9);
    game.paused=true;
    const hp=t.hp;
    game.advance(5);
    assert.equal(t.hp,hp);
    game.paused=false;
    game.advance(55);
    assert.equal(game.defenses.length,0);
    assert.equal(game.stats.lost,1);
  }
});

test('independent population switches, mixed targets and surviving defenses after wave reset',()=>{
  for (const kind of ['people','cars','plants']) {
    const game=make();
    game.populate(v(),{enabled:true,[kind]:true});
    assert.ok(game.residents.length>0 && game.residents.every(r=>r.type===kind));
    game.spawn(v(),25);
    game.advance(10);
    assert.ok(game.stats.lost>0,kind);
    game.populate(v(),prefs);
    assert.equal(new Set(game.residents.map(r=>r.type)).size,3);
    game.populate(v(),{...prefs,enabled:false});
    assert.equal(game.residents.length,0);
    game.place('arc',land());
    game.clearHorde();
    assert.equal(game.defenses.length,1);
  }
});

test('a fatal bite turns one walker in place, then the new runner can turn another',()=>{
  const game=make();
  game.populate(v(),{enabled:true,people:true});
  const [one,two]=game.residents;
  game.residents.length=2;
  move(one,1,0,0);
  move(two,1,0,2);
  one.hp=two.hp=1;
  game.spawn(v(),3,'runner');
  for (const z of game.zombies) {
    move(z,0,0,0);
    z.target=one;
    z.check=1;
  }
  game.advance(1/30);
  const turned=game.zombies.find(z=>z.id===one.id);
  assert.ok(turned?.converted && turned.rising>0);
  assert.equal(turned.type,'runner');
  assert.deepEqual(turned.p,one.p);
  assert.equal(one.hp,0);
  assert.equal(game.stats.turned,1);
  assert.equal(game.zombies.length,4);
  assert.equal(game.residents.length,1);
  assert.equal(game.stats.kills,0);
  for (const z of game.zombies) if (z!==turned) move(z,85,0,0);
  game.paused=true;
  game.advance(4);
  assert.equal(turned.rising,1);
  game.paused=false;
  game.advance(0.6);
  assert.deepEqual(turned.p,one.p);
  assert.equal(game.stats.turned,1);
  game.advance(4);
  assert.equal(game.stats.turned,2);
  assert.equal(game.zombies.length,5);
  assert.equal(game.residents.length,0);
  assert.equal(game.stats.waves,1);
});

test('a full wave defers turns until space opens and reset cancels the queue',()=>{
  const game=make();
  game.populate(v(),{enabled:true,people:true});
  game.residents.length=2;
  game.spawn(v(),100,'brute');
  game.spawn(v(),100,'runner');
  for (const [i,person] of game.residents.entries()) {
    const z=game.zombies[i];
    move(person,i*4,0,0);
    move(z,i*4,0,1);
    person.hp=1;
    z.target=person;
    z.check=2;
  }
  game.advance(1/30);
  assert.equal(game.zombies.length,limits.zombies);
  assert.equal(game.pendingTurns.length,2);
  assert.equal(game.stats.turned,0);
  const first=game.pendingTurns[0];
  game.zombies[0].hp=0;
  game.advance(1/30);
  assert.equal(game.zombies.length,limits.zombies);
  assert.equal(game.zombies.at(-1).id,first.id);
  assert.equal(game.stats.turned,1);
  game.clearHorde();
  game.advance(1);
  assert.equal(game.zombies.length,0);
  assert.equal(game.pendingTurns.length,0);
  assert.equal(game.stats.turned,0);
});

test('removing walkers via settings or destroying props never infects them',()=>{
  const game=make();
  game.populate(v(),prefs);
  game.spawn(v(),24,'spitter');
  game.populate(v(),{...prefs,people:false});
  game.advance(15);
  assert.ok(game.stats.lost>0);
  assert.equal(game.stats.turned,0);
  assert.equal(game.zombies.length,24);
});

test('street batches respect the WebGL2 matrix limit without changing the draw count',()=>{
  for (const count of [1,256,257,424,1000,1001,1680]) {
    for (const bytes of [16384,32768,65536]) {
      const mesh=streetBatch(T,new T.BoxGeometry(),new T.MeshBasicMaterial(),count,bytes);
      assert.equal(mesh.count,count);
      const capacity=mesh.instanceMatrix.count;
      assert.ok(capacity>=count && (capacity>1000 || capacity*64<=bytes));
      if (count*64<=bytes) assert.equal(capacity,count);
    }
  }
});

test('ambient damage hides a whole entity and reset restores each original matrix',()=>{
  const population={...prefs};
  const instances=createStreetInstances(T,population);
  const group=new T.Group(), parts=[1,2].map(()=>new T.InstancedMesh(new T.BoxGeometry(),new T.MeshBasicMaterial(),3));
  group.add(...parts);
  group.position.x=4;
  group.updateMatrixWorld(true);
  const orig=new T.Matrix4().makeTranslation(3,0,0);
  for(const m of parts) m.setMatrixAt(1,orig);
  const trees=instances.register('plants',...parts);
  const game=make();
  game.syncInstances(visit=>instances.visit(v(7,0,0),1,visit));
  assert.equal(game.borrowed.size,1);
  game.spawn(v(),6,'brute');
  game.advance(20);
  assert.ok(trees.saved.has(1));
  for(const m of parts) assert.ok(m.instanceMatrix.array[29]<-300);
  game.clearHorde();
  for(const m of parts) {
    const restored=new T.Matrix4();
    m.getMatrixAt(1,restored);
    assert.deepEqual(restored,orig);
  }
  population.plants=false;
  instances.sync();
  assert.ok(parts.every(m=>!m.visible));
  population.plants=true;
  instances.sync();
  assert.ok(parts.every(m=>m.visible));
});

function streetScene() {
  const camera=new T.PerspectiveCamera(46,1,0.1,500);
  const group=new T.Group(),terrain=new T.Mesh(new T.PlaneGeometry(200,200));
  terrain.rotation.x=-Math.PI/2;
  group.add(terrain);
  group.updateMatrixWorld(true);
  const region={id:'test',manifest:{},group,layers:{terrainLow:terrain}};
  const overview={target:v(),distance:50,yaw:0,pitch:0.7};
  return {scene:new T.Scene(),camera,region,keys:new Set(),overview,orbit:{...overview,target:v()},
    population:{...prefs},reducedMotion:()=>true,sampleElevation:createSurfaceSampler(T,region)};
}

test('a bridge above a road does not pull the street crowd up to the overpass',()=>{
  const ctx=streetScene();
  const bridge=new T.Mesh(new T.PlaneGeometry(12,60));
  bridge.rotation.x=-Math.PI/2;
  bridge.position.y=4.4;
  ctx.region.layers.roads=bridge;
  ctx.region.group.add(bridge);
  ctx.region.group.updateMatrixWorld(true);
  const sites=createStreetSites({...ctx,collision:createBuildingCollision(ctx.region)});
  sites.setLevel(0);
  assert.ok(Math.abs(sites.floor(0,0))<1e-6);
  assert.equal(sites.exact(0,0,4.4),4.4);
  sites.setLevel(4.4);
  assert.equal(sites.floor(0,0),4.4);
  sites.setLevel(0.4);
  assert.ok(Math.abs(sites.floor(0,0))<1e-6);
});

function streetWithWall(height=24) {
  const ctx=streetScene();
  const wallMesh=new T.Mesh(new T.BoxGeometry(40,height,12));
  wallMesh.position.set(0,height/2,-4);
  ctx.region.group.add(wallMesh);
  ctx.region.layers.buildingsLow=wallMesh;
  return createStreetSites({...ctx,collision:createBuildingCollision(ctx.region)});
}

test('standalone climbers spread along real walls, reverse and return to dry ground',()=>{
  const sites=streetWithWall();
  const game=make(sites);
  game.spawn(v(0,0,9),3,'climber');
  game.zombies.forEach((z,i)=>move(z,(i-1)*4,0,7));
  game.advance(2.5);
  assert.equal(new Set(game.zombies.map(z=>z.p.x)).size,3);
  for (const z of game.zombies) {
    assert.ok(z.climbing && z.p.y>2 && z.p.y<10);
    assert.ok(Math.abs(z.p.z-2.5)<0.01);
    assert.ok(!z.target);
  }
  const positions=game.zombies.map(z=>z.p.clone());
  game.paused=true;
  game.advance(4);
  assert.deepEqual(game.zombies.map(z=>z.p),positions);
  game.paused=false;
  game.advance(4);
  assert.ok(game.zombies.every(z=>!z.climbing && Math.abs(z.p.y)<0.01));
  assert.equal(game.stats.lost,0);
  assert.equal(game.stats.kills,0);
});

test('the horde never climbs empty space or a hidden unloaded layer',()=>{
  const ctx=streetScene();
  const wallMesh=new T.Mesh(new T.BoxGeometry(40,24,12));
  wallMesh.position.set(0,12,-4);
  ctx.region.group.add(wallMesh);
  ctx.region.layers.buildingsLow=wallMesh;
  ctx.region.lod='surface';
  const sites=createStreetSites({...ctx,collision:createBuildingCollision(ctx.region)});
  const game=make(sites);
  game.spawn(v(0,0,9),1,'climber');
  const z=game.zombies[0];
  game.advance(4);
  assert.ok(!z.climbing && Math.abs(z.p.y)<0.01 && !z.ascent);
  ctx.region.lod='low';
  sites.invalidate();
  move(z,0,0,9);
  game.advance(4);
  assert.ok(z.climbing && z.p.y>0);
});

test('on an uphill street the base of a real wall can be above a pedestrian eye ray',()=>{
  const ctx=streetScene();
  const wallMesh=new T.Mesh(new T.BoxGeometry(40,20,8));
  wallMesh.position.set(0,12.8,-4);
  ctx.region.group.add(wallMesh);
  ctx.region.layers.buildingsLow=wallMesh;
  const elevation=(_x,z)=>Math.max(0,3-z*0.15);
  const sites=createStreetSites({...ctx,collision:createBuildingCollision(ctx.region),sampleElevation:elevation});
  assert.ok(sites.clear(v(0,1.6,20),v(0,1.6,-5)));
  const game=make(sites);
  game.spawn(v(0,0,20),1,'climber');
  const z=game.zombies[0];
  move(z,0,elevation(0,8),8);
  game.advance(3);
  assert.ok(z.climbing && z.p.y>5 && z.p.z>0);
  game.advance(5);
  assert.ok(!z.climbing && Math.abs(z.p.y-elevation(z.p.x,z.p.z))<0.3);
});

test('a spray kill turns the pedestrian just once and a surviving tower can hit that runner',()=>{
  const game=make();
  game.populate(v(),{enabled:true,people:true});
  const person=game.residents[0];
  game.residents.length=1;
  move(person,0,0,0);
  person.hp=1;
  game.spawn(v(),1,'spitter');
  const spitter=game.zombies[0];
  move(spitter,0,0,13);
  game.advance(1/30);
  const runner=game.zombies.find(z=>z.id===person.id);
  assert.ok(runner?.converted);
  assert.equal(game.stats.turned,1);
  const tower=game.place('arrow',land(2,0));
  game.advance(1/30);
  assert.equal(game.stats.kills,1);
  assert.equal(tower.kills,1);
  assert.equal(game.stats.turned,1);
  assert.equal(game.zombies[0],spitter);
});

test('a climber reaches a recessed wall tower from the outside of the podium',()=>{
  const sites=streetWithWall();
  const game=make(sites);
  const t=game.place('arrow',{...wall,base:v(0,12,0)});
  t.cooldown=100;
  assert.ok(t.center.z>2 && t.p.z<2);
  assert.equal(game.spawn(v(0,0,8),1,'climber'),1);
  const z=game.zombies[0];
  move(z,0,0,7);
  game.advance(1.6);
  assert.ok(z.climbing && z.p.z>2);
  assert.equal(t.hp,t.maxHp);
  game.advance(6);
  assert.ok(t.hp<t.maxHp && z.p.y>8);
  game.remove(t);
  game.advance(2);
  assert.ok(!z.climbing && Math.abs(z.p.y)<0.2);
});

test('climbers prioritise high defenses over ground props and descend if removed midway',()=>{
  const game=make(streetWithWall(115));
  game.populate(v(0,0,9),{enabled:true,people:true});
  const tower=game.place('ice',{...wall,base:v(0,90,2)});
  tower.cooldown=100;
  game.spawn(v(0,0,8),1,'climber');
  const z=game.zombies[0];
  move(z,0,0,7);
  game.advance(12);
  assert.ok(z.climbing && z.p.y>32 && z.p.y<45 && z.p.z>2);
  assert.equal(z.target,tower);
  assert.equal(tower.hp,tower.maxHp);
  game.clearTowers();
  const y=z.p.y;
  game.advance(0.1);
  assert.ok(z.p.y<y && z.p.y>y-1);
  game.advance(6);
  assert.ok(!z.climbing && Math.abs(z.p.y)<0.1 && z.p.z>2);
});

test('a roof assault goes round the lip, crosses the roof and retraces its route',()=>{
  const sites=streetWithWall(15);
  const game=make(sites);
  const t=game.place('arrow',{...land(),base:v(0,15,-5),surface:'roof'});
  t.cooldown=100;
  game.spawn(v(0,0,10),1,'climber');
  const z=game.zombies[0];
  move(z,0,0,8);
  const phases=new Set();
  for (let i=0;i<300;i++) {
    game.advance(1/30);
    if (z.climbing) phases.add(z.onRoof?'roof':'wall');
    if (z.p.z<2) assert.ok(z.p.y>=14.99);
    if (t.hp<t.maxHp) {
      assert.ok(z.onRoof && z.p.y>=14.99 && z.p.z<0);
      break;
    }
  }
  assert.deepEqual([...phases],['wall','roof']);
  assert.ok(t.hp<t.maxHp);
  game.remove(t);
  for (let i=0;i<150;i++) {
    game.advance(1/30);
    if (z.p.y<14.99) assert.ok(z.p.z>2);
  }
  assert.ok(!z.climbing && Math.abs(z.p.y)<0.1 && z.p.z>2);
});

test('two overlay switches share one clock, survive independent toggling and dispose with their scene',async()=>{
  const ctx=streetScene();
  const faults=[];
  let street;
  ctx.hooks={onStreetChange:s=>{street=s;},onPluginError:(_,error)=>faults.push(error)};
  const host=createPluginHost(ctx);
  try {
    assert.ok(await host.enable('map'));
    assert.ok(await host.enable('horde'));
    host.step(1/30,0);
    const first=street, root=ctx.scene.getObjectByName('street-life');
    assert.ok(root);
    assert.equal(street.sim.residents.length,20);
    assert.equal(street.enabled.turrets,false);
    street.spawn(1,'runner');
    const runner=street.sim.zombies[0];
    move(runner,0,0,28);
    assert.ok(await host.enable('turrets'));
    assert.equal(street,first);
    assert.equal(ctx.scene.children.length,1);
    const t=street.sim.place('gun',land());
    t.cooldown=5;
    host.step(1/60,16);
    host.step(1/60,33);
    assert.ok(Math.abs(t.cooldown-(5-1/30))<1e-8);
    assert.equal(ctx.orbit.tactical,true);
    await host.disable('turrets');
    assert.equal(street.sim.defenses.length,0);
    assert.equal(street.sim.zombies.length,1);
    await host.enable('turrets');
    street.sim.place('ice',land(5));
    await host.disable('horde');
    assert.equal(street.sim.defenses.length,1);
    assert.equal(street.sim.zombies.length,0);
    await host.disable('turrets');
    assert.equal(street,null);
    assert.equal(ctx.orbit.tactical,false);
    host.active.wheel(1);
    assert.ok(ctx.orbit.distance<60);
    ctx.population.enabled=false;
    host.step(1/30,67);
    assert.equal(root.visible,false);
    assert.deepEqual(faults,[]);
  } finally {
    host.dispose();
  }
  assert.equal(ctx.scene.children.length,0);
});

test('wave motion and damage are invariant to frame rate',()=>{
  function simulate(rate) {
    const game=make();
    game.populate(v(),prefs);
    game.place('arc',land());
    game.place('cannon',land(4,4));
    game.spawn(v(),36);
    for (let i=0;i<5*rate;i++) game.advance(1/rate);
    const all=[...game.zombies,...game.defenses,...game.residents];
    return [game.stats,all.map(e=>[e.id,e.type,e.hp,e.p.toArray(),e.target?.id])];
  }
  assert.deepEqual(simulate(24),simulate(144));
});

test('placing a ground tower clears local props while a wall mount leaves them alone',()=>{
  const game=make();
  game.populate(v(),{enabled:true,cars:true});
  const car=game.residents[0], p=car.p.clone();
  game.place('ice',{...wall,base:v(p.x,9,p.z)});
  assert.deepEqual(car.p,p);
  game.place('gun',land(p.x,p.z));
  assert.ok(car.p.distanceTo(p)>3.4);
  assert.equal(car.hp,car.maxHp);
  assert.equal(game.stats.lost,0);
});

test('pedestrian obstacles prompt attackers to choose an accessible non-building target',()=>{
  const game=make();
  game.populate(v(),{enabled:true,cars:true});
  const car=game.residents[0];
  move(car,0,0,0);
  const t=game.place('gun',land(0,7));
  t.cooldown=10;
  game.spawn(v(),1,'runner');
  const z=game.zombies[0];
  move(z,0,0,-3);
  z.target=t;
  z.check=2;
  game.advance(0.5);
  assert.ok(z.p.z<-1.5 && car.hp<car.maxHp);
  assert.equal(t.hp,t.maxHp);
});
