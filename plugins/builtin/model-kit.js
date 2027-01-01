import * as T from '../../vendor/three/three.webgpu.js';
import { uv, smoothstep } from '../../vendor/three/three.tsl.js';
import { mergeGeometries } from '../../vendor/three/addons/utils/BufferGeometryUtils.js';

export const paint = (color, metalness = 0.05, roughness = 0.56) =>
  new T.MeshStandardMaterial({color,metalness,roughness});
export const light = (color, intensity=1.4) =>
  new T.MeshStandardMaterial({color,emissive:color,emissiveIntensity:intensity});
export function part(parent, geometry, material, x=0,y=0,z=0) {
  const obj = new T.Mesh(geometry,material);
  obj.position.set(x,y,z);
  obj.castShadow = obj.receiveShadow = true;
  parent.add(obj);
  return obj;
}
export function pivot(parent,x=0,y=0,z=0) {
  const g = new T.Group();
  g.position.set(x,y,z);
  parent.add(g);
  return g;
}
export function oval(g,mat,x,y,z,rx,ry,rz) {
  return part(g,new T.SphereGeometry(1,16,12).scale(rx,ry,rz),mat,x,y,z);
}
export function box(g,mat,x,y,z,w,h,d) {
  return part(g,new T.BoxGeometry(w,h,d),mat,x,y,z);
}
export function rod(g,mat,a,b,r1,r2=r1,segments=12) {
  const start = new T.Vector3(...a), end = new T.Vector3(...b);
  const length = start.distanceTo(end);
  const m = part(g,new T.CylinderGeometry(r2,r1,length,segments),mat);
  m.position.lerpVectors(start,end,0.5);
  m.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),end.sub(start).normalize());
  return m;
}

// Closed superelliptic sections along Z. Radius and belt line both vary
// along the length, allowing a continuous bonnet, canopy or tapered sleeve.
export function shell(g,mat,sections,power=0.72,n=24) {
  const positions=[], indices=[];
  const curve = v => Math.sign(v) * Math.abs(v)**power;
  for (const [i,[z,r,bottom,top]] of sections.entries()) {
    for (let k=0;k<n;k++) {
      const a = 2*Math.PI*k/n;
      positions.push(r*curve(Math.cos(a)),(top+bottom)/2 + (top-bottom)/2*curve(Math.sin(a)),z);
      if (!i) continue;
      const a0=(i-1)*n+k, a1=(i-1)*n+(k+1)%n;
      indices.push(a0,a1,a0+n, a1,a1+n,a0+n);
    }
  }
  const last = (sections.length-1)*n;
  for (let i=1;i<n-1;i++) indices.push(0,i+1,i, last,last+i,last+i+1);
  const geo = new T.BufferGeometry();
  geo.setAttribute('position',new T.Float32BufferAttribute(positions,3));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return part(g,geo,mat);
}

// Merge fixed parts within a joint. Only animated pivots stay independent.
export function bake(group) {
  const batches = new Map();
  for (const obj of [...group.children]) {
    if (!obj.isMesh) continue;
    obj.updateMatrix();
    const g = obj.geometry.index ? obj.geometry.toNonIndexed() : obj.geometry.clone();
    g.deleteAttribute('uv');
    g.applyMatrix4(obj.matrix);
    if (!batches.has(obj.material)) batches.set(obj.material, []);
    batches.get(obj.material).push(g);
    obj.removeFromParent();
    obj.geometry.dispose();
  }
  for (const [mat,parts] of batches) {
    part(group,mergeGeometries(parts),mat);
    for (const geometry of parts) geometry.dispose();
  }
  return group;
}
export function contactShadow(group,w,d) {
  const material = new T.MeshBasicNodeMaterial({
    color:0x080b10,transparent:true,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-1,
  });
  const delta = uv().sub(0.5).mul(2);
  material.opacityNode = smoothstep(0.06,1,delta.dot(delta)).oneMinus().mul(0.56);
  const shadow = part(group,new T.PlaneGeometry(2.72*w,2.54*d),material,0,0.008,0);
  shadow.rotation.x = -Math.PI/2;
  shadow.castShadow = shadow.receiveShadow = false;
}
