import * as T from '../../vendor/three/three.webgpu.js';
import { traveler } from './pilot.js';
import { part } from './model-kit.js';
import { createSwingMotion, gravity } from './swing-physics.js';
import { collectRoofs, findLaunch, findHook, findFacadeHook } from './swing-sites.js';
import { createCable } from './cable.js';
import { createRagdoll } from './ragdoll.js';
import { HANGZHOU_METRO } from './tours.js';

const up=new T.Vector3(0,1,0), clamp=T.MathUtils.clamp;

export function create(ctx) {
  const {camera,keys,region,collision,hooks}=ctx;
  const root=new T.Group();
  const suit=traveler(true);
  root.add(suit);
  const body=createRagdoll(collision);
  const wrist=suit.joints.arms[1].elbow;
  const ivory=new T.MeshBasicMaterial({color:0xfffae2,toneMapped:false});
  const amber=new T.MeshBasicMaterial({color:0xffbe4a,toneMapped:false});
  const cable=createCable(root,ivory);
  const cue=part(root,new T.ConeGeometry(0.011,0.029,3),amber);
  cue.castShadow=cue.receiveShadow=false;
  const projected=new T.Vector3();
  const marker=part(root,new T.TorusGeometry(1,0.117,6,36),ivory);
  part(marker,new T.SphereGeometry(0.36,10,8),amber);
  const focus=ctx.currentFocus().clone();
  const direction=new T.Vector3(0,0,-1).applyQuaternion(camera.quaternion);
  if (region.id===HANGZHOU_METRO && focus.distanceTo(ctx.overview.target)<90) {
    focus.copy(region.wgs84ToLocal(120.24,30.235,0));
  }
  focus.y=ctx.sampleElevation(focus.x,focus.z) ?? 0;
  const groundProbe=new T.Vector3(Infinity,0,0);
  const siteProbe=new T.Vector3(), lastAim=new T.Vector3();
  const side=new T.Vector3(), view=new T.Vector3(), delta=new T.Vector3();
  const desired=new T.Vector3(), aim=new T.Vector3(), ray=new T.Raycaster();
  const cameraHeading=new T.Vector3();
  let height=focus.y, motion, roofs, launch, suggested, clicked;
  let manual=false, pressed=false, jump=false, steer=0, reel=0, status='', lastSide=0, aimAt=-1, needsUpdate=false;
  let lastStance;
  const down=(...codes)=>codes.some(k=>keys.has(k));

  function ground(p) {
    if (Math.hypot(groundProbe.x-p.x,groundProbe.z-p.z)>(p.y-height<4?0.18:2)) {
      height=ctx.sampleElevation(p.x,p.z,true,p.y+0.35) ?? ctx.sampleElevation(p.x,p.z) ?? height;
      groundProbe.copy(p);
    }
    return height;
  }
  function targetFor(position,heading,turn,previous) {
    const point=findHook(collision,roofs,position,heading,turn,previous);
    if (point && (!motion.wallNormal || delta.subVectors(point,position).dot(motion.wallNormal)>0.1)) return point;
    if (motion.stance==='grounded' || motion.stance==='wall') {
      return findFacadeHook(collision,position,heading,turn);
    }
  }
  function pick(position,heading,turn,previous) {
    const target=clicked || suggested || targetFor(position,heading,turn,previous);
    clicked=null;
    // A streamed surface can move between a reticle update and key-down.
    // Never catch an invisible helper or a point behind a nearer facade.
    if (!target) return;
    const hit=collision.trace(position,target);
    return hit && hit.y>position.y+1 ? hit : undefined;
  }
  function reset() {
    pressed=jump=false;
    clicked=null;
    steer=reel=0;
    aimAt=-1;
    status='';
    groundProbe.x=Infinity;
    launch=findLaunch(collision,focus,direction);
    roofs=launch.roofs;
    suggested=launch.point;
    siteProbe.copy(focus);
    const start=launch.start || focus;
    height=ground(start);
    view.copy(launch.forward);
    motion=createSwingMotion({start,forward:launch.forward,pick,body,ground,collision});
    refreshTarget(0);
    draw(0);
  }
  function refreshTarget(turn) {
    const {position,heading,phase,elapsed,line,lastHook}=motion;
    if (phase==='paused') return;
    if (lastStance!==phase) { lastStance=phase; aimAt=-1; }
    if (line.target || phase==='rolling') {
      suggested=null;
      aimAt=-1;
      return;
    }
    if (aimAt>=0 && turn===lastSide && position.distanceToSquared(lastAim)<6.25 &&
        (elapsed-aimAt<0.15 || (!turn && position.equals(lastAim)))) return;
    if (phase==='start' && !turn && launch.point) suggested=launch.point;
    else suggested=targetFor(position,heading,turn,lastHook);
    lastAim.copy(position);
    aimAt=elapsed;
    lastSide=turn;
  }
  function draw(dt) {
    const {phase,position,heading,velocity,line,elapsed}=motion;
    const attached=!!line.target;
    const wall=motion.stance==='wall';
    const walking=motion.stance==='grounded'||motion.stance==='rolling';
    body.pose(suit);
    cable(wrist,line.target,attached ? line.length-position.distanceTo(line.target) : 0);
    const hook=line.target||suggested;
    // Ease turns around the vertical axis. Do not inherit ragdoll roll.
    cameraHeading.copy(heading);
    if (wall) cameraHeading.negate().applyAxisAngle(up,0.58);
    const headingChange=Math.atan2(view.z*cameraHeading.x-view.x*cameraHeading.z,view.dot(cameraHeading));
    if (phase!=='paused') view.applyAxisAngle(up,headingChange*(1-Math.exp(-dt*(walking?9:5))));
    side.crossVectors(view,up);
    const zoom=camera.aspect<1 ? 1.34:1;
    const speed=velocity.length();
    const distance=(wall?3.5:4.32+clamp((speed-8)*0.034,0,1.15))*zoom;
    const dive=ctx.reducedMotion()||walking||wall?0:clamp(-velocity.y/32,0,1);
    desired.copy(position).addScaledVector(view,-distance).addScaledVector(side,0.87);
    desired.y+=(walking?1.04:0.65+2*dive)*zoom;
    const obstacle=collision.enabled && collision.trace(position,desired,delta);
    if (obstacle) desired.lerpVectors(position,obstacle,0.87);
    camera.position.copy(desired);
    camera.position.y=Math.max(camera.position.y,height+0.65);
    aim.copy(position).addScaledVector(view,wall?0.6:walking?3.2:7.8);
    aim.y+=wall?0.08:walking?0.19:1.25-6.7*dive;
    camera.lookAt(aim);
    marker.visible=!!hook;
    cue.visible=false;
    if (hook) {
      // A high hook can be outside a portrait or street-level view.
      // Show a direction cue without moving the physical attachment.
      camera.updateMatrixWorld();
      projected.copy(hook).project(camera);
      if (!attached && projected.z<1 && (Math.abs(projected.x)>0.92 || Math.abs(projected.y)>0.69)) {
        marker.visible=false;
        cue.visible=true;
        const a=Math.atan2(-projected.x*camera.aspect,projected.y);
        const factor=Math.max(Math.abs(projected.x)/0.89,Math.abs(projected.y)/(phase==='start' ? 0.37 : 0.56));
        cue.position.set(projected.x/factor,projected.y/factor,-0.5).unproject(camera);
        cue.quaternion.copy(camera.quaternion);
        cue.rotateZ(a);
        cue.scale.setScalar(cue.position.distanceTo(camera.position)*1.25);
      }
      marker.quaternion.copy(camera.quaternion);
      marker.position.copy(hook).addScaledVector(delta.subVectors(camera.position,hook).normalize(),0.24);
      marker.scale.setScalar(clamp(camera.position.distanceTo(hook)*0.012,0.14,2));
    }
    const next=[phase,attached,!!suggested,Math.floor(elapsed*10),!!launch.start].join('/');
    if (status!==next) {
      status=next;
      hooks?.onGame?.({mode:'swing',phase:launch.start?phase:'noRoof',time:elapsed,
        speed,height:Math.max(0,position.y-height),attached,canHook:!!suggested});
    }
  }
  function update(dt) {
    if (needsUpdate) {
      needsUpdate=false;
      groundProbe.x=Infinity;
      aimAt=-1;
      if (!launch.start) reset();
      else siteProbe.x=Infinity;
    }
    const {position}=motion;
    if (!launch.start) { draw(dt); return; }
    if ((siteProbe.x-position.x)**2+(siteProbe.z-position.z)**2>240**2) {
      siteProbe.copy(position).y=ground(position);
      roofs=collectRoofs(collision,siteProbe,510);
    }
    const turn=steer||Number(down('KeyD','ArrowRight'))-Number(down('KeyA','ArrowLeft'));
    if (turn!==lastSide) refreshTarget(turn);
    const before=motion.elapsed;
    motion.advance(dt,{
      hook:pressed||down('Space','KeyE'),jump:jump||down('KeyQ'),turn,
      sprint:down('ShiftLeft','ShiftRight'),
      reel:reel||Number(down('KeyW','ArrowUp'))-Number(down('KeyS','ArrowDown')),
    });
    if (motion.phase==='paused' || motion.elapsed!==before) jump=false;
    ground(motion.position);
    refreshTarget(turn);
    draw(dt);
  }
  reset();
  status='';
  return {
    root,fov:65,shadowSpan:235,fixedStep:true,followStreet:true,reset,
    get focus(){return motion.position;},
    get speed(){return motion.velocity.length();},
    key(code) {
      if (code==='KeyR') reset();
      if (code==='KeyQ' && motion.phase!=='paused') jump=true;
      if (code==='KeyP') {motion.pause(); draw(0);}
    },
    pointer(value,mouse) {
      pressed=value;
      if (!value) {clicked=null;return;}
      if (!mouse) return;
      camera.updateMatrixWorld();
      ray.setFromCamera(mouse,camera);
      const point=collision.trace(camera.position,ray.ray.at(180,new T.Vector3()));
      if (point && point.y>motion.position.y+3) clicked=point;
    },
    steer(value){steer=value;},
    reel(value){reel=value;},
    step(dt){if (!manual) update(dt);},
    advanceTime(ms){manual=true; update(clamp(ms,0,60000)/1000);},
    onSurfacesChanged(){needsUpdate=true;},
    state() {
      const {phase,elapsed,position,velocity,line}=motion;
      return {mode:'swing',phase:launch.start?phase:'noRoof',time:elapsed,gravity,
        axes:'ENU metres: +X east, +Y up, -Z north',position:position.toArray(),velocity:velocity.toArray(),
        heading:motion.heading.toArray(),wallNormal:motion.wallNormal?.toArray()||null,
        roll:motion.stance==='rolling'?motion.roll:null,brace:motion.brace,
        attached:!!line.target,anchor:line.target?.toArray()||null,hook:suggested?.toArray()||null,
        ropeLength:line.length,tensionPerKg:line.load,ground:height,collision:collision.enabled,
        body:{contact:body.contact,sleeping:body.sleeping,jointError:body.maxError,
          joints:Object.fromEntries(body.nodes.map(n=>[n.name,n.p.toArray()]))}};
    },
    dispose(){hooks?.onGame?.(null);},
  };
}
