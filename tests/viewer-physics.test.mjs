import test from 'node:test';
import assert from 'node:assert/strict';
import { Vector3, Group, Mesh, BoxGeometry } from '../vendor/three/three.webgpu.js';
import { ballistic, createSwingMotion, createLine, stepSeconds } from '../plugins/builtin/swing-physics.js';
import { createRagdoll } from '../plugins/builtin/ragdoll.js';
import { createCourse } from '../plugins/builtin/swing-motion.js';
import { findLaunch } from '../plugins/builtin/swing-sites.js';
import { createBuildingCollision } from '../sdk/theworld-collision.mjs';

const close=(actual,expected,tolerance=1e-8)=>assert.ok(Math.abs(actual-expected)<tolerance, actual+' vs '+expected);
const start=new Vector3(0,103,0), forward=new Vector3(0,0,-1);

test('9.81 m/s² free fall and the launch arc agree at different display rates',()=>{
  for (const fps of [12,15,30,60,90,120,144]) {
    const p=start.clone(), v=new Vector3(3,0,-4);
    const motion=createSwingMotion({start,forward});
    for (let second=1;second<=2;second++) {
      for (let i=0;i<fps;i++) {
        ballistic(p,v,1/fps);
        motion.advance(1/fps,{jump:true,turn:1});
      }
      close(start.y-p.y,4.905*second**2);
      close(p.x,3*second);
      close(p.z,-4*second);
      close(motion.position.y,start.y+3.7*second-4.905*second**2);
      close(motion.velocity.y,3.7-9.81*second);
      close(motion.position.z,-11*second);
      close(motion.position.x,0);
    }
  }
});

test('a taut cable resists outward velocity, release preserves momentum, pause is stable',()=>{
  const p=new Vector3(0,0,0), v=new Vector3(2,-8,0), line=createLine();
  line.catch(new Vector3(0,10,0),p);
  line.integrate(p,v,stepSeconds);
  close(p.distanceTo(line.target),10);
  assert.ok(line.load>0);
  close(v.dot(p.clone().sub(line.target)),0);
  const motion=createSwingMotion({start,forward,pick:()=>new Vector3(60,170,-50)});
  motion.advance(2.6,{hook:true});
  assert.ok(motion.line.target);
  const before=motion.position.clone(), speed=motion.velocity.clone();
  motion.pause();
  motion.advance(2,{});
  assert.deepEqual(motion.position,before);
  motion.pause();
  motion.advance(0.5,{});
  ballistic(before,speed,0.5);
  close(before.distanceTo(motion.position),0);
  close(speed.distanceTo(motion.velocity),0);
  assert.equal(motion.line.target,null);
  motion.reset();
  assert.equal(motion.phase,'start');
  assert.deepEqual(motion.position,start);
});

test('the 15-point body preserves flight centre, resolves impact and comes to rest',()=>{
  const body=createRagdoll();
  const motion=createSwingMotion({start,forward,body,ground:()=>0});
  assert.equal(body.nodes.length,15);
  let worst=0;
  for (let i=0;i<1440 && !body.sleeping;i++) {
    motion.advance(stepSeconds,{jump:true});
    if (motion.phase==='running') close(body.center.distanceTo(motion.position),0,1e-6);
    worst=Math.max(worst,body.maxError);
  }
  assert.equal(motion.phase,'landed');
  assert.equal(body.sleeping,true);
  assert.ok(body.contact);
  assert.ok(worst<0.015,'joint error '+worst);
  assert.ok(body.nodes.every(n=>n.p.y>=n.radius-1e-6));
  assert.equal(body.speed.lengthSq(),0);
  motion.reset();
  assert.equal(body.contact,null);
});

test('global building response can be disabled independently of roof and hook picking',()=>{
  const shell=new Group(), group=new Group();
  group.add(shell);
  for (const [x,y,z] of [[0,90,0],[0,135,-84]]) {
    const tower=new Mesh(new BoxGeometry(20,y,18));
    tower.position.set(x,y/2,z);
    shell.add(tower);
  }
  const collision=createBuildingCollision({group,layers:{buildingsLow:shell}});
  const a=new Vector3(0,45,15), b=new Vector3(3,45,4);
  assert.equal(collision.resolve(a,b,0.6),false);
  close(collision.trace(a,b).z,9);
  const launch=findLaunch(collision,new Vector3(),forward);
  assert.ok(launch.start && launch.point);
  close(launch.start.y,91.01);
  assert.ok(launch.point.y>launch.start.y);
  collision.enabled=true;
  assert.equal(collision.resolve(a,b,0.6),true);
  assert.ok(b.z>9.59 && b.x>2.9);
  assert.equal(collision.hits,1);
  group.visible=false;
  assert.equal(collision.trace(a,new Vector3()),null);
});

test('six-ring trial covers release, pause, miss, replay, completion and collision',()=>{
  const trial=createCourse(start,forward,{resolve:()=>false},createRagdoll());
  trial.advance(1.36,{held:true});
  trial.pause();
  const before=trial.time;
  trial.advance(1.5,{held:false});
  close(trial.time,before);
  trial.pause();
  trial.advance(3.1,{held:false});
  assert.equal(trial.state,'miss');
  trial.reset();
  trial.advance(40,{held:true,throttle:1});
  assert.equal(trial.state,'finish');
  assert.equal(trial.score,6);
  close(trial.best,31.17,0.01);
  trial.reset();
  assert.equal(trial.score,0);
  assert.ok(trial.best);
  const impact=createCourse(start,forward,{resolve:()=>true});
  impact.advance(1/60,{held:true});
  assert.equal(impact.state,'impact');
  assert.equal(impact.attached,false);
});
