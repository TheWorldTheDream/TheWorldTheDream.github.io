import { ballistic, stepSeconds as dt } from './swing-physics.js';
import { Vector3 } from '../../vendor/three/three.webgpu.js';

export const ringRadius = 10;
const interval = 78, rise = 64;
const ropeLength = Math.hypot(interval/2, rise);
const gates = [0, 5, -5, 6, -6, 0];
const up = new Vector3(0,1,0);

// Guided line transfer. A taut cable only pulls, so a release midway through
// the arc carries the same velocity until another line is caught.
export function createCourse(start, direction, collision, body) {
  const forward = direction.clone().setY(0).normalize();
  const right = new Vector3().crossVectors(forward,up);
  const at = (s,x,y) => start.clone().addScaledVector(forward,s).addScaledVector(right,x).addScaledVector(up,y);
  const rings = gates.map((x,i) => at((i+1)*interval,x,0));
  const anchors = gates.map((x,i) => at((i+0.5)*interval,(x+(gates[i-1] || 0))/2,rise));
  const pos = start.clone(), velocity = new Vector3(), previous = new Vector3(), diff = new Vector3();
  const line={target:null,load:0};
  let state, score, time, progress, attached, length, accumulator, best = null;
  function reset() {
    state='start';
    score=time=progress=accumulator=0;
    attached=false;
    length=ropeLength;
    pos.copy(start);
    velocity.set(0,0,0);
    body?.reset(pos,forward);
  }
  function pause() {
    if (state === 'running') state='paused';
    else if (state === 'paused') state='running';
  }
  function step({held,turn=0,throttle=0}) {
    if (state==='start' && held) {
      state='running';
      velocity.copy(forward).multiplyScalar(23);
      velocity.y=-13.5;
    }
    if (state!=='running') return;
    const anchor = anchors[score];
    previous.copy(pos);
    time+=dt;
    if (held) {
      velocity.addScaledVector(right, turn * 7 * dt);
      velocity.addScaledVector(forward, throttle * 0.55 * dt);
    }
    if (held && !attached) length = Math.max(ropeLength,pos.distanceTo(anchor));
    attached = held;
    ballistic(pos,velocity,dt);
    line.target=attached ? anchor : null;
    line.load=0;
    if (attached) {
      length = Math.max(ropeLength,length-24*dt);
      const d = diff.subVectors(pos,anchor).length();
      if (d >= length) {
        diff.multiplyScalar(1/d);
        pos.addScaledVector(diff,length-d);
        line.load=Math.max(0,velocity.dot(diff))/dt;
        velocity.addScaledVector(diff,-line.load*dt);
      }
    }
    body?.fly(dt,pos,velocity,forward,line,-Infinity,turn);
    if (collision.resolve(previous,pos,0.72)) { state='impact'; attached=false; return; }
    progress = diff.subVectors(pos,start).dot(forward);
    if (progress >= (score+1)*interval) {
      const gate = rings[score];
      if (pos.distanceTo(gate) > ringRadius) { state='miss'; attached=false; return; }
      score++;
      attached=false;
      if (score === rings.length) {
        state='finish';
        body?.reset(pos,forward);
        best=Math.min(best ?? Infinity,time);
        return;
      }
    }
    if (pos.y < start.y-60 || time>45 || progress < -20) { state='fallen'; attached=false; }
  }
  function advance(delta,input) {
    if (state==='paused') return;
    accumulator+=delta;
    while (accumulator + 1e-10 >= dt) { accumulator-=dt; step(input); }
  }
  reset();
  return {
    start, forward, right, rings, anchors, pos, velocity, reset, pause, advance,
    get score(){return score;}, get best(){return best;}, get time(){return time;},
    get state(){return state;}, get attached(){return attached;}, get progress(){return progress;},
    get target(){return anchors[score];},
    get slack(){return attached ? Math.max(0,length-pos.distanceTo(anchors[score])) : 0;},
  };
}
