import * as T from '../../vendor/three/three.webgpu.js';
import {createSurfacePicker,createSurfaceSampler} from '../../sdk/theworld-ground.mjs?v=16';
import { tours } from './tours.js';
const {Vector3,Ray,Raycaster}=T;

const up=new Vector3(0,1,0);
const tile=1.5;
const keyOf=(x,z)=>x+z*1048576;
const grid=n=>Math.round(n/tile);
const golden=Math.PI*(3-Math.sqrt(5));

// The game samples the *loaded* ENU street, not a flat floor under the city.
// Cache neighbouring samples for steering, but use the exact visible face
// when the player clicks. Discard the cache after a streaming or LOD change.
export function createStreetSites({region,collision,sampleElevation,camera,overview}) {
  const cells=new Map();
  let level,revision=0;
  function invalidate() {cells.clear();revision++;}
  function setLevel(y) {
    if (level!=null && Math.abs(y-level)<1.2) return;
    level=y;
    invalidate();
  }
  const a=new Vector3(), b=new Vector3(), hit=new Vector3();
  const column=new Ray(new Vector3(),up);
  const picker=new Raycaster(), faces=createSurfacePicker(T);
  const road=createSurfaceSampler(T,region,{roadsOnly:true});
  const dry=(x,y,z)=>{
    const water=region.sampleWaterHeight?.(x,z);
    return !Number.isFinite(water) || water+0.05 < y;
  };
  function exact(x,z,reference=level) {
    // A bridge and a street can occupy the same horizontal position. Keep
    // the current street if possible, but allow new higher terrain to load.
    const y=reference==null ? sampleElevation(x,z,false) :
      sampleElevation(x,z,false,reference+1.4) ?? sampleElevation(x,z,false);
    if (!Number.isFinite(y) || !dry(x,y,z)) return null;
    // A local vertical test uses only the nearby spatial buckets, even
    // underneath a skyscraper. Never put a pedestrian inside a solid shell.
    column.origin.set(x,y+0.55,z);
    let solid=false;
    collision.nearby(column.origin,1.3,tri=>{
      if (!solid && column.intersectTriangle(tri.a,tri.b,tri.c,false,hit)) solid=true;
    });
    return solid?null:y;
  }
  function floor(x,z) {
    const i=grid(x), k=grid(z), key=keyOf(i,k);
    if (!cells.has(key)) {
      if (cells.size>=16384) cells.clear();
      cells.set(key,exact(i*tile,k*tile));
    }
    return cells.get(key);
  }
  function clear(from,to) {
    return !collision.trace(from,to,hit);
  }
  // Find the outside of the facade at this height. A podium or awning may
  // project further than the wall above it, so a diagonal sight line from
  // the pavement to the tower is not a suitable test for starting a climb.
  function wallLane(tower,y,offset,out) {
    const n=tower.normal;
    b.set(tower.base.x+offset*n.z,y,tower.base.z-offset*n.x);
    a.copy(b).addScaledVector(n,4.2);
    b.addScaledVector(n,-0.6);
    if (!collision.trace(a,b,hit)) hit.copy(b).addScaledVector(n,0.6);
    return out.copy(hit).addScaledVector(n,0.56);
  }
  const onRoad=(x,z,y)=>road(x,z,false,y+1.2,2.4)!=null;
  function parkingYaw(p) {
    // Orient parked vehicles along the nearest curb, not across a lane.
    let dx=0,dz=0;
    for (let i=0;i<12;i++) {
      const x=Math.sin(i*Math.PI/6),z=Math.cos(i*Math.PI/6);
      if (onRoad(p.x+x*5,p.z+z*5,p.y)) {dx+=x;dz+=z;}
    }
    return dx*dx+dz*dz>0.2?Math.atan2(dz,-dx):0;
  }
  function nearest(origin, max=50, gap=1.5) {
    for (let i=0;i<128;i++) {
      const r=i===0 ? 0 : max*i/127;
      const x=origin.x+Math.sin(i*golden)*r, z=origin.z+Math.cos(i*golden)*r;
      const y=floor(x,z);
      if (y==null || floor(x-gap,z)==null || floor(x+gap,z)==null ||
          floor(x,z-gap)==null || floor(x,z+gap)==null) continue;
      const py=exact(x,z);
      if (py!=null) return new Vector3(x,py,z);
    }
    return null;
  }
  // Prefer a known street when the initial city view is over a river.
  function findCenter(focus) {
    const walk=tours[region.id]?.walk;
    const preset=walk?.path?.[0] ?? walk?.a;
    const spawn=region.manifest?.spawnPoints?.walk;
    const lane=preset ? region.wgs84ToLocal(...preset) :
      spawn && region.wgs84ToLocal(spawn.lon,spawn.lat,spawn.altM||0);
    const initial=overview && focus.distanceTo(overview.target)<5;
    for (const origin of initial ? [lane,focus] : [focus,lane]) {
      if (!origin) continue;
      setLevel(origin.y);
      const center=nearest(origin,85,5.5) || nearest(origin,240,2);
      if (center) return center;
    }
    setLevel(focus.y);
    return nearest(focus,1800,2);
  }
  // At city scale the overview may be a bay or a large park. Look outward
  // for an actual wall with a dry forecourt and space behind the camera.
  // An explicit close-up chosen by the user is never moved by this search.
  function streetByWall(origin) {
    if (!origin) return;
    const n=new Vector3(),at=new Vector3(),probe=new Vector3(),base=new Vector3();
    let best=null,cost=Infinity;
    for (const range of [70,260,1050]) {
      const count=range>260?32:16;
      for (let i=0;i<count;i++) {
        const theta=i*2*Math.PI/count, dx=Math.sin(theta),dz=Math.cos(theta);
        a.copy(origin).y+=range===70?3.5:14;
        b.set(a.x+range*dx,a.y,a.z+range*dz);
        if (!collision.trace(a,b,at,n) || Math.abs(n.y)>0.18) continue;
        for (const distance of [17,23]) {
          const x=at.x+n.x*distance+n.z*4, z=at.z+n.z*distance-n.x*4;
          const y=exact(x,z);
          if (y==null || Math.abs(y-origin.y)>22) continue;
          base.set(x,y,z);
          a.copy(base).y+=1.6;
          probe.copy(at).addScaledVector(n,0.8);
          if (!clear(a,probe)) continue;
          probe.copy(a).addScaledVector(n,36).y+=34;
          if (!clear(a,probe)) continue;
          let open=0,roads=0;
          for (let j=0;j<8;j++) {
            const u=x+Math.sin(j*Math.PI/4)*9, v=z+Math.cos(j*Math.PI/4)*9;
            const h=floor(u,v);
            if (h==null || Math.abs(h-y)>3.4) continue;
            open++;
            if (onRoad(u,v,h)) roads++;
          }
          if (open<5) continue;
          const score=base.distanceTo(origin)*0.28+distance-3*open-7*Math.min(roads,3);
          if (score<cost) {cost=score;best=base.clone();}
        }
      }
      if (best) return best;
    }
  }
  function cameraGoal(center) {
    const target=center.clone().addScaledVector(up,1.6);
    const distance=camera.aspect<0.83 ? 60 : 46;
    let yaw=0,pitch=1.3,best=-Infinity;
    for (let i=0;i<16;i++) {
      const angle=i*Math.PI/8, dx=Math.sin(angle), dz=Math.cos(angle);
      const p=0.75;
      a.set(dx*Math.cos(p),Math.sin(p),dz*Math.cos(p)).multiplyScalar(distance).add(target);
      if (!clear(target,a)) continue;
      // A facade beyond the open area makes wall placement discoverable.
      a.copy(target).y+=1.9;
      b.copy(a); b.x-=dx*39; b.z-=dz*39;
      const score=collision.trace(a,b,hit)?30-Math.abs(hit.distanceTo(a)-20):0;
      if (score>best) {best=score; yaw=angle; pitch=p;}
    }
    return {target,distance,yaw,pitch};
  }
  function pick(cursor) {
    camera.updateMatrixWorld();
    picker.setFromCamera(cursor,camera);
    faces.reset(picker.ray,650);
    let building=false;
    const seen=new Set();
    function check(layer,isBuilding) {
      if (!layer?.visible || seen.has(layer)) return;
      seen.add(layer);
      const previous=faces.object;
      layer.traverseVisible(faces.visit);
      if (faces.object!==previous) building=isBuilding;
    }
    for (const sr of [...(region.subRegions||[region]),...(region.contextTiles||[])]) {
      if (!sr.group.visible) continue;
      const l=sr.layers;
      check(l.buildingsMid,true);
      check(l.buildingsLow,true);
      check(l.landmarks,true);
      check(l.roads,false);
      check(l.airfield,false);
      check(l.terrainMid?.visible?l.terrainMid:l.terrainLow,false);
    }
    if (!faces.object) return null;
    const {x,y,z}=faces.point;
    if (!dry(x,y,z)) return null;
    const normal=faces.normal.clone();
    if (normal.y<0.62 && !(building && Math.abs(normal.y)<0.35)) return null;
    const surface=building?(normal.y<0.62?'wall':'roof'):'ground';
    return {base:faces.point.clone(),normal,surface};
  }
  // Bounded local search, requested only when a straight chase is blocked.
  // Limit work on dense city meshes and do not cut diagonally through corners.
  function detour(from,to) {
    const start={x:grid(from.x),z:grid(from.z),g:0};
    const tx=grid(to.x), tz=grid(to.z);
    const cost=n=>Math.abs(n.x-tx)+Math.abs(n.z-tz);
    const open=[start], seen=new Set([keyOf(start.x,start.z)]);
    let nearest=start;
    for (let n=0;n<96 && open.length;n++) {
      let i=0;
      for (let j=1;j<open.length;j++) if (open[j].rank<open[i].rank) i=j;
      const curr=open.splice(i,1)[0];
      if (cost(curr)<cost(nearest)) nearest=curr;
      if (cost(curr)<2) break;
      for (const [dx,dz] of [[1,0],[0,1],[-1,0],[0,-1]]) {
        const x=curr.x+dx,z=curr.z+dz,key=keyOf(x,z);
        if (seen.has(key)) continue;
        seen.add(key);
        const y=floor(x*tile,z*tile);
        if (y==null || Math.abs(y-(curr.y??from.y))>1.25) continue;
        const next={x,y,z,g:curr.g+1,parent:curr};
        next.rank=next.g+cost(next)*1.2;
        open.push(next);
      }
    }
    const path=[];
    for (let p=nearest;p.parent;p=p.parent) path.push(new Vector3(p.x*tile,p.y,p.z*tile));
    return path;
  }
  return {floor,exact,setLevel,onRoad,parkingYaw,nearest,findCenter,streetByWall,cameraGoal,pick,clear,wallLane,detour,
    trace:collision.trace,invalidate,get revision(){return revision;}};
}
