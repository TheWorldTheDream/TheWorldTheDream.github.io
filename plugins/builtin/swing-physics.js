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

export function createSwingMotion({start,forward,pick,body,ground}) {
  const position = start.clone(), velocity = new Vector3();
  const heading = forward.clone().setY(0).normalize(), side = new Vector3(), line = createLine();
  let phase, elapsed, accumulator, held, landing, lastHook, previousPhase;
  function reset() {
    phase='start';
    accumulator=elapsed=0;
    lastHook=null;
    held=false;
    position.copy(start);
    velocity.set(0,0,0);
    heading.copy(forward).setY(0).normalize();
    line.drop();
    body?.reset(position,heading);
  }
  function pause() {
    if (phase==='paused') phase=previousPhase;
    else if (phase==='running' || phase==='tumbling') {previousPhase=phase; phase='paused';}
  }
  function step({hook=false,jump=false,turn=0,reel=0}) {
    if (phase==='start' && (hook || jump)) {
      phase='running';
      // One take-off impulse. No motor, lift or drag when the line is off.
      velocity.copy(heading).multiplyScalar(11);
      velocity.y=3.7;
    }
    if (phase!=='running' && phase!=='tumbling') return;
    const dt=stepSeconds;
    elapsed+=dt;
    if (phase==='tumbling') {
      const asleep=body.tumble(dt,ground(position));
      position.copy(body.center);
      velocity.copy(body.speed);
      if (asleep) phase=landing;
      return;
    }
    if (hook && !held) {
      const point=pick(position,heading,turn,lastHook);
      if (point) {
        line.catch(point,position);
        lastHook=point;
      }
    } else if (!hook && held) line.drop();
    held=hook;
    if (line.load && turn) {
      side.set(-heading.z,0,heading.x);
      velocity.addScaledVector(side,MathUtils.clamp(turn,-1,1)*5.5*dt);
    }
    line.integrate(position,velocity,dt,reel);
    if (Math.hypot(velocity.x,velocity.z)>0.2) heading.set(velocity.x,0,velocity.z).normalize();
    if (body) {
      const contact=body.fly(dt,position,velocity,heading,line,ground(position),turn);
      if (contact) {
        landing=contact;
        phase='tumbling';
        line.drop();
        held=false;
      }
    }
  }
  function advance(seconds,input) {
    if (phase==='paused') return;
    accumulator+=seconds;
    while (accumulator+1e-10>=stepSeconds) {
      accumulator-=stepSeconds;
      step(input);
    }
  }
  reset();
  return {
    position,velocity,heading,line,reset,pause,advance,
    get phase(){return phase;}, get elapsed(){return elapsed;},
    get lastHook(){return lastHook;}, get held(){return held;},
  };
}
