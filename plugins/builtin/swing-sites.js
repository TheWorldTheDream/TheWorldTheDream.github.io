import { Vector3 } from '../../vendor/three/three.webgpu.js';

const up = new Vector3(0,1,0);
const horizontal = (a,b) => Math.hypot(a.x-b.x,a.z-b.z);

// Use the roofs in the loaded massing, not a list of city-specific
// coordinates. Deduplicate faces which live in more than one grid cell.
export function collectRoofs(collision, focus, range) {
  const sites = new Map(), p = new Vector3();
  collision.nearby(focus,range,face=>{
    const {a,b,c} = face;
    if (Math.max(a.y,b.y,c.y)-Math.min(a.y,b.y,c.y)>0.45) return;
    if (Math.abs((b.x-a.x)*(c.z-a.z)-(c.x-a.x)*(b.z-a.z)) < 10) return;
    face.getMidpoint(p);
    if (p.y < focus.y+8 || horizontal(p,focus)>range) return;
    const key = [Math.round(p.x/9),Math.round(p.z/9),Math.round(p.y/4)].join('/');
    if (!sites.has(key)) sites.set(key,p.clone());
  });
  return [...sites.values()];
}

function rooftopEdge(collision, roof, direction) {
  const a = new Vector3(), b = new Vector3(), top = new Vector3();
  let last = 0;
  for (let i=1;i<64;i++) {
    a.copy(roof).addScaledVector(direction,i);
    a.y += 0.8;
    b.copy(a).y -= 1.6;
    if (!collision.trace(a,b,top)) break;
    last=i;
  }
  return roof.clone().addScaledVector(direction,Math.max(0,last-0.6)).addScaledVector(up,1.01);
}

// Aim across a gap. Take off diagonally to the line so that the player
// has tangential speed and a clear path alongside the first tower.
export function findLaunch(collision, focus, heading) {
  let roofs = collectRoofs(collision,focus,550);
  if (roofs.length<8 || !roofs.some(p=>p.y>focus.y+48)) roofs=collectRoofs(collision,focus,1600);
  const ranked = roofs.map(roof=>({roof, score:horizontal(roof,focus)*0.12 +
    Math.max(0,85+focus.y-roof.y)*1.1 + Math.max(0,roof.y-focus.y-190)*0.8}));
  ranked.sort((a,b)=>a.score-b.score);
  const options=[];
  for (const {roof,score} of ranked.slice(0,120)) {
    let best=Infinity, target;
    for (const other of roofs) {
      const rise=other.y-roof.y;
      if (rise<6 || rise>155) continue;
      const distance=horizontal(roof,other);
      if (distance<35 || distance>170) continue;
      const cost=Math.abs(distance-83)+Math.abs(rise-42)*1.3;
      if (cost<best) { best=cost; target=other; }
    }
    if (target) options.push({roof,target,score:score+best});
  }
  options.sort((a,b)=>a.score-b.score);
  for (const {roof,target} of options.slice(0,26)) {
    const toward = target.clone().sub(roof).setY(0).normalize();
    for (const sign of [1,-1]) {
      const forward=toward.clone().applyAxisAngle(up,sign*0.44);
      const start=rooftopEdge(collision,roof,forward);
      const point=collision.trace(start,target);
      if (!point || point.y-start.y<6 || horizontal(point,start)<25) continue;
      const path=start.clone().addScaledVector(forward,65);
      if (collision.trace(start,path)) continue;
      path.y-=20;
      if (collision.trace(start.clone().addScaledVector(forward,9),path)) continue;
      return {start,forward,point,roofs};
    }
  }
  const forward=heading.clone().setY(0).normalize();
  if (forward.lengthSq()<0.5) forward.set(0,0,-1);
  const roof=ranked[0]?.roof;
  return {start:roof ? rooftopEdge(collision,roof,forward) : null,forward,roofs};
}

export function findHook(collision, roofs, origin, forward, side=0, previous) {
  const aim=forward.clone().setY(0).normalize().applyAxisAngle(up,-side*0.65);
  const ranked=[];
  for (const roof of roofs) {
    const rise=roof.y-origin.y, distance=horizontal(roof,origin);
    if (rise<6 || rise>165 || distance<13 || distance>162) continue;
    const dot=((roof.x-origin.x)*aim.x+(roof.z-origin.z)*aim.z)/distance;
    if (dot<0.05) continue;
    const score=(1-dot)*145 + Math.abs(distance-78)*0.42 + Math.abs(rise-42)*0.62;
    ranked.push({roof,score});
  }
  ranked.sort((a,b)=>a.score-b.score);
  let fallback;
  for (const {roof} of ranked.slice(0,18)) {
    const hit=collision.trace(origin,roof);
    if (!hit || hit.y-origin.y<4 || horizontal(origin,hit)<9) continue;
    if (!previous || previous.distanceTo(hit)>10) return hit;
    fallback=hit;
  }
  return fallback;
}

// At street level a tower's roof may be too high to aim at or hidden
// behind a nearer wall. Try a few rising rays to actual visible facades.
export function findFacadeHook(collision, origin, forward, side=0) {
  const aim=forward.clone().setY(0).normalize(), tip=new Vector3();
  for (const offset of [0,0.65,-0.65,1.28,-1.28]) {
    const direction=aim.clone().applyAxisAngle(up,offset-side*0.35);
    for (const rise of [1.6,0.6,3.6]) {
      direction.y=rise;
      tip.copy(origin).addScaledVector(direction,170/Math.hypot(1,rise));
      const hit=collision.trace(origin,tip);
      if (hit && hit.y>origin.y+5 && horizontal(hit,origin)>2.5) return hit;
    }
  }
}
