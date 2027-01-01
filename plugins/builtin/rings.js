import * as T from '../../vendor/three/three.webgpu.js';
import {createCourse, ringRadius} from './swing-motion.js';
import {createRagdoll} from './ragdoll.js';
import {createCable} from './cable.js';
import {traveler} from './pilot.js';
import {part, pivot, bake, paint, light} from './model-kit.js';
import {HANGZHOU_METRO} from './tours.js';

export function create(ctx) {
  const {camera, keys, region, collision, hooks} = ctx;
  const root = new T.Group();
  const start = ctx.currentFocus().clone();
  const direction = new T.Vector3(0,0,-1).applyQuaternion(camera.quaternion);
  // Start beside the main avenue when the city's overview looks out over water.
  if (region.id === HANGZHOU_METRO && start.distanceTo(ctx.overview.target) < 80) {
    start.copy(region.wgs84ToLocal(120.2387,30.2217,0));
    direction.set(-0.58,0,-0.815);
  }
  if (Math.hypot(direction.x,direction.z)<0.01) direction.set(0,0,-1);
  start.y = (ctx.sampleElevation(start.x,start.z) ?? 0)+115;
  // The trial judges one swept sphere. Its animated body uses the same
  // solver as free swing without a second set of course collisions.
  const body=createRagdoll();
  const course=createCourse(start,direction,collision,body);
  const yaw=Math.atan2(-course.forward.x,-course.forward.z);
  const suit=traveler(true);
  root.add(suit);
  const amber=new T.MeshBasicMaterial({color:0xffb438,toneMapped:false});
  const white=new T.MeshBasicMaterial({color:0xffffe8,toneMapped:false});
  const green=new T.MeshBasicMaterial({color:0x28ffcc,toneMapped:false});
  const pale=new T.MeshBasicMaterial({color:0xd0f9fd,transparent:true,opacity:0.48,depthWrite:false});
  const carbon=paint(0x142c36,0.45,0.27);
  const led=light(0x5effdc,1.6);
  const cable=createCable(root,white,0.021);
  const pad=pivot(root);

  part(pad,new T.CylinderGeometry(2.8,2.3,0.39,8),carbon);
  part(pad,new T.TorusGeometry(2.46,0.055,8,48),green,0,0.235).rotation.x=Math.PI/2;
  const targets=course.rings.map((center,i) => {
    const g=pivot(root);
    g.position.copy(center);
    g.rotation.y=yaw;
    const halo=part(g,new T.TorusGeometry(ringRadius,0.36,8,72),amber);
    const inner=part(g,new T.TorusGeometry(ringRadius-0.69,0.058,4,64),white);
    const marks=pivot(g);
    for (let j=0;j<8;j++) {
      const angle=j*Math.PI/4;
      const marker=part(marks,new T.ConeGeometry(0.52,1.2,4),white,
        Math.sin(angle)*(ringRadius+0.85),Math.cos(angle)*(ringRadius+0.85));
      marker.rotation.z=Math.PI-angle;
    }
    bake(marks);
    const beacon=pivot(root);
    beacon.position.copy(course.anchors[i]);
    part(beacon,new T.OctahedronGeometry(1.06),carbon);
    part(beacon,new T.TorusGeometry(1.38,0.128,6,24),led).rotation.x=Math.PI/2;
    return {g,halo,inner,marks,beacon};
  });
  let pressed=false, steer=0, boost=0, lastStatus='', manual=false;
  const look=new T.Vector3();
  const down=(...codes)=>codes.some(k=>keys.has(k));
  function state() {
    return {mode:'rings', phase:course.state, score:course.score, total:targets.length,
      time:+course.time.toFixed(2), best:course.best && +course.best.toFixed(2), attached:course.attached,
      collision:collision.enabled, axes:'ENU metres: +X east, +Y up, -Z north',
      position:course.pos.toArray(),velocity:course.velocity.toArray(),
      nextRing:course.rings[course.score]?.toArray() || null, radius:ringRadius, anchor:course.target?.toArray() || null};
  }
  function draw() {
    pad.position.copy(course.state === 'finish' ? course.pos : start);
    pad.position.y-=1.2;
    const active=course.state==='running';
    body.pose(suit);
    cable(suit.joints.arms[1].elbow,course.attached ? course.target : null,course.slack);
    for (const [i,{g,halo,inner,marks,beacon}] of targets.entries()) {
      const current = i === course.score;
      g.visible = i>=course.score && i<=course.score+2;
      halo.material=current ? amber : pale;
      inner.visible=marks.visible=current;
      beacon.visible=current;
      if (current && !ctx.reducedMotion()) marks.rotation.z=course.time*0.25;
    }
    const zoom = camera.aspect<1 ? 1.38 : 1;
    // Follow the bottom of the arc without losing the next ring under
    // the top controls. Steady framing is available for reduced motion.
    const descent=ctx.reducedMotion() ? 0 : T.MathUtils.clamp(start.y-course.pos.y,-2,11);
    camera.position.copy(course.pos).addScaledVector(course.forward,-7.4*zoom).addScaledVector(course.right,1.26);
    camera.position.y+=(2.15 - descent*0.126)*zoom;
    look.copy(course.pos).addScaledVector(course.forward,17);
    look.y=camera.position.y + (-0.1+descent*0.022)*(17+7.4*zoom);
    camera.lookAt(look);
    const status=course.state+'/'+course.score+'/'+Number(course.attached)+'/'+Math.floor(course.time*10);
    if (status!==lastStatus) {
      lastStatus=status;
      hooks?.onGame?.({mode:'rings',phase:course.state,score:course.score,total:targets.length,time:course.time,best:course.best,
        attached:course.attached,active});
    }
  }
  function update(dt) {
    course.advance(dt,{
      held:pressed || down('Space','KeyE'),
      turn:steer || Number(down('KeyD','ArrowRight'))-Number(down('KeyA','ArrowLeft')),
      throttle:boost||Number(down('KeyW','ArrowUp'))-Number(down('KeyS','ArrowDown')),
    });
    draw();
  }
  function reset() { pressed=false; steer=boost=0; course.reset(); draw(); }
  const controller = {
    root, fixedStep:true, focus:course.pos, shadowSpan:335, fov:60, state, reset,
    get speed(){return course.velocity.length();},
    key(code) {
      if (code==='KeyR') reset();
      if (code==='KeyP') { course.pause(); draw(); }
    },
    steer(value){ steer=value; },
    reel(value){ boost=value; },
    pointer(value){ pressed=value; },
    step(dt){ if (!manual) update(dt); },
    advanceTime(ms){ manual=true; update(Math.min(60000,Math.max(0,ms))/1000); },
    dispose(){ hooks?.onGame?.(null); },
  };
  return controller;
}
