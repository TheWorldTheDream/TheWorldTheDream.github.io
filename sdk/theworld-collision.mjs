// Camera-independent building collisions. Index a loaded massing mesh only
// on first use. The weak key lets streamed-out regions release their grid.
import { Box3, Vector3, Triangle, Ray } from '../vendor/three/three.webgpu.js';

const cell = 32;
const key = (x,z) => x + z * 1048576;
function makeGrid(layer) {
  const cells = new Map(), large = [];
  layer.updateWorldMatrix(true,true);
  layer.traverse(mesh => {
    if (!mesh.isMesh || !mesh.geometry.index) return;
    const ids = mesh.geometry.index.array, p = mesh.geometry.attributes.position;
    const points = new Float32Array(p.count * 3);
    const pt = new Vector3();
    for (let i = 0; i < p.count; i++) pt.fromBufferAttribute(p,i).applyMatrix4(mesh.matrixWorld).toArray(points, i*3);
    const data = {ids, points};
    for (let i = 0; i < ids.length; i += 3) {
      const a = 3*ids[i], b = 3*ids[i+1], c = 3*ids[i+2];
      const x0 = Math.floor(Math.min(points[a],points[b],points[c])/cell);
      const x1 = Math.floor(Math.max(points[a],points[b],points[c])/cell);
      const z0 = Math.floor(Math.min(points[a+2],points[b+2],points[c+2])/cell);
      const z1 = Math.floor(Math.max(points[a+2],points[b+2],points[c+2])/cell);
      if ((x1-x0+1)*(z1-z0+1)>64) { large.push(data,i); continue; }
      for (let x=x0;x<=x1;x++) for (let z=z0;z<=z1;z++) {
        const k=key(x,z);
        if (!cells.has(k)) cells.set(k,[]);
        cells.get(k).push(data,i);
      }
    }
  });
  return {cells,large};
}

export function createBuildingCollision(region) {
  const grids = new WeakMap(), bounds = new WeakMap();
  const candidate = new Vector3(), previous = new Vector3(), step = new Vector3(), nearest = new Vector3();
  const tri = new Triangle(), diff = new Vector3();
  const lists = [];
  const ray = new Ray(), intersection = new Vector3();
  const state = { enabled:false, hits:0, resolve, nearby, trace };
  function addLayer(layer, start, margin) {
    if (!layer) return;
    if (!bounds.has(layer)) {
      layer.updateWorldMatrix(true,false);
      bounds.set(layer,new Box3().setFromObject(layer));
    }
    if (bounds.get(layer).distanceToPoint(start) > margin) return;
    if (!grids.has(layer)) grids.set(layer,makeGrid(layer));
    const {cells,large} = grids.get(layer);
    if (large.length) lists.push(large);
    for (let x=Math.floor((start.x-margin)/cell);x<=Math.floor((start.x+margin)/cell);x++) {
      for (let z=Math.floor((start.z-margin)/cell);z<=Math.floor((start.z+margin)/cell);z++) {
        const list = cells.get(key(x,z));
        if (list) lists.push(list);
      }
    }
  }
  function collect(point, radius) {
    lists.length = 0;
    const add = sr => {
      if (!sr.group.visible) return;
      addLayer(sr.layers.siteSurface, point, radius);
      if (sr.lod === 'surface') return;
      // Use the coherent, static shell even when its detailed facade is
      // being swapped. Changing detail must not move a player mid-swing.
      addLayer(sr.layers.buildingsLow || sr.layers.buildingsMid, point, radius);
    };
    for (const sr of region.subRegions || [region]) add(sr);
    for (const sr of region.contextTiles || []) add(sr);
  }
  // Callback receives a borrowed triangle. This query is also used for
  // picking surfaces when the player's collision response is disabled.
  function nearby(point, radius, visit) {
    collect(point,radius);
    for (const list of lists) for (let n=0;n<list.length;n+=2) {
      const {ids,points} = list[n], i = list[n+1];
      tri.a.fromArray(points,ids[i]*3);
      tri.b.fromArray(points,ids[i+1]*3);
      tri.c.fromArray(points,ids[i+2]*3);
      visit(tri);
    }
    lists.length = 0;
  }
  // Optional normal faces the approach side, including double-sided shells.
  function trace(from, to, result = new Vector3(), normal) {
    ray.origin.copy(from);
    ray.direction.subVectors(to,from);
    let best = ray.direction.lengthSq()+1e-4, found = false;
    ray.direction.normalize();
    const mid = nearest.lerpVectors(from,to,0.5);
    nearby(mid,Math.sqrt(best)*0.5 + 0.01, face => {
      if (!ray.intersectTriangle(face.a,face.b,face.c,false,intersection)) return;
      const d = intersection.distanceToSquared(from);
      if (d <= 1e-8 || d > best) return;
      best = d;
      result.copy(intersection);
      if (normal) {
        face.getNormal(normal);
        if (normal.dot(ray.direction)>0) normal.negate();
      }
      found = true;
    });
    return found ? result : null;
  }
  // Integrate a short swept sphere in metre-scale substeps. Remove only the
  // inward displacement so the player can slide along a wall or leave it.
  function resolve(start, end, radius, offset=0) {
    if (!state.enabled) return false;
    const length = start.distanceTo(end);
    if (length < 1e-6 || length > 80 || !(radius > 0)) return false;
    previous.copy(start);
    previous.y += offset;
    collect(previous, length + radius);
    if (!lists.length) return false;
    const count = Math.min(180, Math.ceil(length / (radius * 0.65)));
    step.subVectors(end, start).multiplyScalar(1/count);
    let contact = false;
    for (let k=0;k<count;k++) {
      candidate.copy(previous).add(step);
      for (const list of lists) for (let n=0;n<list.length;n+=2) {
        const {ids,points} = list[n], i = list[n+1];
        tri.a.fromArray(points,ids[i]*3);
        tri.b.fromArray(points,ids[i+1]*3);
        tri.c.fromArray(points,ids[i+2]*3);
        tri.closestPointToPoint(candidate,nearest);
        diff.subVectors(candidate,nearest);
        const distance = diff.length();
        if (distance >= radius) continue;
        if (distance < 1e-7) diff.subVectors(previous,nearest);
        if (diff.dot(step) >= 0) continue;
        candidate.addScaledVector(diff.normalize(),radius - distance + 0.001);
        contact = true;
      }
      previous.copy(candidate);
    }
    if (contact) {
      end.copy(previous);
      end.y -= offset;
      state.hits++;
    }
    lists.length = 0;
    return contact;
  }
  return state;
}
