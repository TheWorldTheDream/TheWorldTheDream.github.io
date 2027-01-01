import {Vector3} from '../../vendor/three/three.webgpu.js';

const up=new Vector3(0,1,0);
const flat=(a,b)=>Math.hypot(a.x-b.x,a.z-b.z);
const wallGap=0.5;

// Sample a few shared lanes per wall, never a ray fan per enemy per frame.
// The path is in foot coordinates. Its first point is on walkable ground
// and the same points in reverse are a safe exit if the defense disappears.
export function createClimbRoutes(sites) {
  const {trace}=sites;
  const a=new Vector3(),b=new Vector3(),hit=new Vector3(),normal=new Vector3();
  let version,assaults=new WeakMap();
  const streets=[];
  function refresh() {
    if (version===sites.revision) return;
    version=sites.revision;
    streets.length=0;
    assaults=new WeakMap();
  }

  function project(seed,n,y) {
    a.copy(seed).setY(y).addScaledVector(n,5);
    b.copy(seed).setY(y).addScaledVector(n,-2);
    if (!trace?.(a,b,hit,normal) || normal.dot(n)<0.72 || Math.abs(normal.y)>0.35) return null;
    return hit.clone();
  }
  function lane(seed,n,level,goal,kind,allowMount=false) {
    // The clicked detail may have no coarse shell (e.g. a hero model).
    // Only an explicit wall mount can supply that missing facade.
    const low=project(seed,n,level+3.5) || project(seed,n,level+1.3) ||
      project(seed,n,level+7) || (allowMount && seed);
    if (!low) return;
    const approach=low.clone().addScaledVector(n,1.55);
    const ground=sites.exact(approach.x,approach.z,level);
    if (ground==null || Math.abs(ground-level)>8 || sites.floor(approach.x,approach.z)==null) return;
    // A street can rise several metres from the spawn point to this wall.
    // Reject the underside of a high bridge, even if a high probe found it.
    if (!allowMount && !project(seed,n,ground+1.75)) return;
    approach.y=ground;
    const start=low.clone().addScaledVector(n,wallGap).setY(ground);
    const points=[approach,start];
    const top=kind==='patrol'?ground+goal:goal;
    if (top-ground<0.25) return;
    const steps=Math.min(96,Math.ceil((top-ground)/2.25));
    for (let i=1;i<=steps;i++) {
      const y=ground+(top-ground)*i/steps;
      const face=project(seed,n,kind==='roof'?Math.min(top-0.36,y+0.65):y+0.65) || (allowMount && seed.clone());
      if (!face) {
        if (kind==='patrol') break;
        return;
      }
      const next=face.addScaledVector(n,wallGap).setY(y);
      const prev=points.at(-1);
      // Step over a projecting podium before moving in toward a setback.
      if (flat(prev,next)>0.45) {
        const inward=a.subVectors(prev,next).dot(n)>0;
        points.push(inward?prev.clone().setY(y):next.clone().setY(prev.y));
      }
      points.push(next);
    }
    if (kind==='patrol' && points.at(-1).y-ground<3) return;
    for (let i=1;i<points.length;i++) {
      a.copy(points[i-1]).y+=0.42;
      b.copy(points[i]).y+=0.42;
      if (!sites.clear(a,b)) return;
    }
    return {points,normal:n,lip:points.length,kind};
  }

  function patrol(center) {
    refresh();
    if (!trace) return [];
    const cached=streets.find(entry=>entry.anchor.distanceToSquared(center)<16);
    if (cached) return cached.patrols;
    const patrols=[];
    if (streets.length>=8) streets.shift();
    streets.push({anchor:center.clone(),patrols});
    const eye=center.clone().addScaledVector(up,3.5);
    const tip=new Vector3(),at=new Vector3(),n=new Vector3();
    for (let i=0;i<24 && patrols.length<28;i++) {
      const angle=i*Math.PI/12;
      tip.set(eye.x+38*Math.sin(angle),eye.y,eye.z+38*Math.cos(angle));
      if (!trace(eye,tip,at,n) || Math.abs(n.y)>0.22) {
        eye.y=tip.y=center.y+7;
        const higher=trace(eye,tip,at,n);
        eye.y=center.y+3.5;
        if (!higher || Math.abs(n.y)>0.22) continue;
      }
      n.setY(0).normalize();
      for (const offset of [0,-2.1,2.1]) {
        const seed=at.clone();
        seed.x+=offset*n.z;
        seed.z-=offset*n.x;
        if (patrols.some(path=>flat(path.points[1],seed)<1.6)) continue;
        const path=lane(seed,n.clone(),center.y,5+patrols.length%5,'patrol');
        if (path) patrols.push(path);
      }
    }
    return patrols;
  }

  function roofPath(t,level,angle) {
    // Cast from inside the parapet outwards, then verify the entire walk
    // back to the gun on the roof. Do not bridge a gap between buildings.
    const roof=t.base;
    a.copy(roof).y-=0.36;
    b.set(a.x+55*Math.sin(angle),a.y,a.z+55*Math.cos(angle));
    if (!trace?.(a,b,hit,normal) || Math.abs(normal.y)>0.22) return;
    const n=normal.clone().setY(0).normalize().negate();
    const edge=hit.clone().setY(roof.y);
    const path=lane(edge,n,level,roof.y,'roof');
    if (!path) return;
    const start=path.points.at(-1);
    const distance=flat(start,roof);
    const steps=Math.max(1,Math.ceil(distance/1.5));
    for (let i=1;i<=steps;i++) {
      const next=start.clone().lerp(roof,i/steps);
      a.copy(next).y+=0.8;
      b.copy(next).y-=1;
      if (!trace(a,b,hit,normal) || normal.y<0.75) return;
      next.y=hit.y;
      a.copy(path.points.at(-1)).y+=0.55;
      b.copy(next).y+=0.55;
      if (Math.abs(a.y-b.y)>0.75 || !sites.clear(a,b)) return;
      path.points.push(next);
    }
    return path;
  }
  function attack(t,level,height) {
    refresh();
    if (assaults.has(t)) return assaults.get(t);
    const paths=[];
    if (t.surface==='wall') {
      const n=t.normal.clone().setY(0).normalize();
      for (const offset of [0,0.88,-0.88,1.76,-1.76]) {
        const seed=t.base.clone();
        seed.x+=n.z*offset;
        seed.z-=n.x*offset;
        const path=lane(seed,n,level,t.center.y-height,'wall',offset===0);
        if (path) paths.push(path);
      }
    } else if (t.surface==='roof') {
      for (let i=0;i<8;i++) {
        const path=roofPath(t,level,i*Math.PI/4);
        if (path) paths.push(path);
      }
    }
    assaults.set(t,paths);
    return paths;
  }
  return {attack,patrol};
}
