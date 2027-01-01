import { Vector3, MathUtils } from '../../vendor/three/three.webgpu.js';

export const gravity = 9.81;
export const stepSeconds = 1/120;

// ENU metres and seconds. The exact constant-acceleration displacement
// makes both free fall and the released arc independent of frame rate.
export function ballistic(position, velocity, seconds) {
  position.addScaledVector(velocity,seconds);
  position.y -= 0.5*gravity*seconds*seconds;
  velocity.y -= gravity*seconds;
}

// An inextensible rope can pull but cannot push. Take in slack as the
// climber approaches the hook. Reeling in/out is deliberate player work.
export function createLine() {
  const direction = new Vector3();
  let target = null, length = 0, load = 0;
  return {
    get target() {return target;},
    get length() {return length;},
    get load() {return load;},
    catch(point, position, initial = position.distanceTo(point)) {
      target = point.clone();
      length = initial;
      load = 0;
    },
    drop() {target=null; length=load=0;},
    integrate(position,velocity,dt,reel=0) {
      ballistic(position,velocity,dt);
      if (!target) return;
      const distance = direction.subVectors(position,target).length();
      const paid = Math.max(3,length-6*reel*dt);
      const radialSpeed = (paid-length)/dt;
      length = paid;
      load = 0;
      if (distance <= length) {
        if (reel>=0) length = Math.max(3,distance);
        return;
      }
      direction.multiplyScalar(1/distance);
      position.addScaledVector(direction,length-distance);
      const impulse = Math.max(0,velocity.dot(direction)-radialSpeed);
      velocity.addScaledVector(direction,-impulse);
      load = impulse/dt;
    },
  };
}

// The tracked point stays at standing chest/centre height during the roll.
// Only the skeleton turns over. Its rotation never propagates to the camera.
const up = new Vector3(0,1,0);
const {clamp} = MathUtils;
const standing = 0.98, clearance = 0.46, rollTime = 0.68;
export function createSwingMotion({start,forward,pick,body,ground,collision}) {
  const position = start.clone(), velocity = new Vector3();
  const heading = forward.clone().setY(0).normalize(), side = new Vector3(), line = createLine();
  const previous = new Vector3(), to = new Vector3(), hit = new Vector3(), normal = new Vector3();
  const wall = new Vector3(), direction = new Vector3();
  const dt=stepSeconds;
  let phase, elapsed, accumulator, held, jumping, queuedJump, lastHook, previousPhase;
  let roll, rollSpeed, stride, brace;
  function reset() {
    phase='start';
    accumulator=elapsed=roll=rollSpeed=stride=brace=0;
    lastHook=null;
    held=jumping=queuedJump=false;
    position.copy(start);
    velocity.set(0,0,0);
    heading.copy(forward).setY(0).normalize();
    wall.set(0,0,0);
    line.drop();
    body?.reset(position,heading);
  }
  function pause() {
    if (phase==='paused') phase=previousPhase;
    else if (phase!=='start') {previousPhase=phase; phase='paused';}
  }
  // A downward probe cannot land the player on the roof of a building
  // overhead. Probe through the full downward step even at terminal speed.
  function floorAt(p,depth) {
    const terrain=ground?.(p) ?? -Infinity;
    if (!collision?.enabled) return terrain;
    to.copy(p).y-=depth;
    if (collision.trace(p,to,hit,normal) && normal.y>0.65) return Math.max(terrain,hit.y);
    return terrain;
  }
  function plant() {
    body?.support(position,velocity,heading,phase,roll,stride,wall);
  }
  function land(y,hard) {
    line.drop();
    position.y=y+standing;
    roll=brace=stride=0;
    rollSpeed=hard ? clamp(Math.hypot(velocity.x,velocity.z),4,10) : 0;
    velocity.copy(heading).multiplyScalar(rollSpeed);
    phase=hard?'rolling':'grounded';
    plant();
  }
  function walk(turn,move,sprint) {
    previous.copy(position);
    if (phase==='rolling') {
      roll=Math.min(1,roll+dt/rollTime);
      velocity.copy(heading).multiplyScalar(rollSpeed*(1-roll**1.3));
    } else {
      heading.applyAxisAngle(up,-turn*2.6*dt);
      const speed=velocity.dot(heading);
      velocity.copy(heading).multiplyScalar(speed+(move*(sprint?6.8:3.5)-speed)*(1-Math.exp(-dt*13)));
    }
    position.addScaledVector(velocity,dt);
    collision?.resolve(previous,position,phase==='rolling'?0.55:0.36,-0.18);
    const floor=floorAt(position,standing+0.45);
    if (position.y-standing-floor>0.42) {
      phase='running'; // stepped off a roof
      body?.reset(position,heading);
      return;
    }
    if (floor>previous.y-standing+0.46) position.copy(previous);
    else position.y=floor+standing;
    velocity.subVectors(position,previous).setY(0).multiplyScalar(1/dt);
    stride+=velocity.dot(heading)*dt*2.65;
    if (phase==='rolling' && roll===1) phase='grounded';
    plant();
  }
  function touchesWall(p) {
    to.copy(p).addScaledVector(wall,-clearance-0.18);
    return collision?.enabled && collision.trace(p,to,hit,normal) && normal.dot(wall)>0.85;
  }
  function climb(turn,move) {
    if (!touchesWall(position)) {
      // The wall was streamed out or collisions were disabled.
      phase='running';
      body?.reset(position,heading);
      return;
    }
    previous.copy(position);
    side.set(wall.z,0,-wall.x);
    position.addScaledVector(side,turn*2.2*dt);
    position.y+=move*3.2*dt;
    if (touchesWall(position)) position.copy(hit).addScaledVector(wall,clearance);
    else position.copy(previous);
    const floor=floorAt(position,standing+0.04);
    if (position.y<=floor+standing) {land(floor,false);return;}
    velocity.subVectors(position,previous).multiplyScalar(1/dt);
    stride+=velocity.length()*dt*4;
    plant();
  }
  function grabWall() {
    if (!collision?.enabled) return false;
    direction.subVectors(position,previous).setY(0);
    if (direction.lengthSq()<1e-9) return false;
    const reach=clearance+Math.min(0.34,direction.length()*3);
    to.copy(position).addScaledVector(direction.normalize(),reach);
    if (!collision.trace(previous,to,hit,normal) || Math.abs(normal.y)>0.32) return false;
    wall.copy(normal).setY(0).normalize();
    if (wall.dot(direction)>-0.1) return false;
    position.copy(hit).addScaledVector(wall,clearance);
    // Face away for the next launch. The hands and feet face into the wall.
    heading.copy(wall);
    phase='wall';
    line.drop();
    velocity.set(0,0,0);
    brace=stride=0;
    plant();
    return true;
  }
  function launch(point) {
    if (phase==='start') {
      velocity.copy(heading).multiplyScalar(11);
      velocity.y=3.7;
    } else {
      // A new line pulls upwards once, at takeoff. No sustained thrust or
      // gravity changes. An unassisted jump always kicks away from the wall.
      if (point) {
        direction.subVectors(point,position).setY(0);
        if (direction.lengthSq()>0.1) heading.copy(direction).normalize();
      }
      velocity.copy(heading).multiplyScalar(point ? 12 : phase==='wall' ? 8 : 4);
      velocity.y=point ? clamp(Math.sqrt(gravity*(point.y-position.y)),10,25) : 7;
      body?.reset(position,heading);
    }
    phase='running';
    brace=roll=0;
  }
  function step({hook=false,jump=false,turn=0,reel=0,sprint=false}) {
    const fire=hook && !held, leap=jump && !jumping;
    held=hook;
    jumping=jump;
    if (phase==='start' && !fire && !leap && !reel && !turn) return;
    elapsed+=dt;
    if (phase==='rolling') {
      walk(0,0,false);
      // A short touch on Jump during recovery counts once feet are planted.
      queuedJump ||= leap;
      if (fire) held=false;
      return;
    }
    const takeoff=leap || (queuedJump && phase==='grounded');
    queuedJump=false;
    let point=fire && pick?.(position,heading,turn,lastHook);
    if (point && phase==='wall' && direction.subVectors(point,position).dot(wall)<0.1) point=null;
    if (phase!=='running') {
      if (takeoff || point || (phase==='start' && fire)) launch(point);
      else if (phase==='wall') {climb(turn,reel);return;}
      else {
        phase='grounded';
        walk(turn,reel,sprint);
        return;
      }
    }
    if (point) {
      line.catch(point,position);
      lastHook=point;
    } else if (!hook) line.drop();
    if (line.load && turn) {
      side.set(-heading.z,0,heading.x);
      velocity.addScaledVector(side,clamp(turn,-1,1)*5.5*dt);
    }
    previous.copy(position);
    line.integrate(position,velocity,dt,reel);
    if (Math.hypot(velocity.x,velocity.z)>0.2) heading.set(velocity.x,0,velocity.z).normalize();
    const reach=standing+Math.max(0,-velocity.y)*0.2;
    const floor=floorAt(position,reach);
    const gap=position.y-floor-standing;
    if (gap<=0 && velocity.y<=0) {
      land(floor,velocity.y< -6 || Math.hypot(velocity.x,velocity.z)>7);
      return;
    }
    if (grabWall()) return;
    brace=velocity.y< -6 ? clamp(1-gap/(-velocity.y*0.2),0,1) : 0;
    body?.fly(dt,position,velocity,heading,line,floor,turn,brace);
  }
  function advance(seconds,input={}) {
    if (phase==='paused') return;
    accumulator+=seconds;
    while (accumulator+1e-10>=dt) {
      accumulator-=dt;
      step(input);
    }
  }
  reset();
  return {
    position,velocity,heading,line,reset,pause,advance,
    get phase(){return phase;}, get stance(){return phase==='paused'?previousPhase:phase;},
    get elapsed(){return elapsed;}, get roll(){return roll;}, get brace(){return brace;},
    get wallNormal(){return this.stance==='wall'?wall:null;},
    get lastHook(){return lastHook;}, get held(){return held;},
  };
}
