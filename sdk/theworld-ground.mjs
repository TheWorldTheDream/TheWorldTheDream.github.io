// Older Hangzhou exports extend each DEM with a wide, lower-resolution
// surround. Its hills can cover another district's street mesh. Only remove
// a fringe triangle if a single loaded core covers the WHOLE triangle.
// Keep the original index so the same mesh works when neighbours unload.
export function createTerrainCoverage(THREE, enu) {
  const cache = new WeakMap();
  return districts => {
    const entries = [];
    for (const {layers, manifest, group} of districts) {
      const terrain = layers.terrainMid?.visible ? layers.terrainMid : layers.terrainLow;
      if (!group.visible || !terrain?.visible || terrain.userData?.entryView || !manifest.bounds) continue;
      const [w,s,e,n] = manifest.bounds;
      const a = enu.wgs84ToLocal(w,n), b = enu.wgs84ToLocal(e,s);
      entries.push({terrain, id:manifest.id, x0:a.x, z0:a.z, x1:b.x, z1:b.z});
    }
    const revision = entries.map(e=>e.id).join('|');
    // One flag per core. Legacy Hangzhou has four.
    if (entries.length > 31) return;
    for (const own of entries) {
      own.terrain.updateWorldMatrix(true,true);
      own.terrain.traverse(mesh => {
        if (!mesh.isMesh || !mesh.geometry.index || mesh.geometry.groups.length) return;
        const geometry = mesh.geometry;
        const record = cache.get(geometry) ?? {};
        if (record.revision === revision) return;
        cache.set(geometry,record);
        record.revision = revision;
        const p = geometry.attributes.position;
        const mask = new Uint32Array(p.count);
        const v = new THREE.Vector3();
        for (let i=0; i<p.count; i++) {
          const {x,z} = v.fromBufferAttribute(p,i).applyMatrix4(mesh.matrixWorld);
          if (x >= own.x0-0.01 && x <= own.x1+0.01 && z >= own.z0-0.01 && z <= own.z1+0.01) continue;
          for (let j=0; j<entries.length; j++) {
            const b = entries[j];
            if (x >= b.x0 && x <= b.x1 && z >= b.z0 && z <= b.z1) mask[i] |= 1 << j;
          }
        }
        // WebGPU caches the live index buffer. Keep the same attribute and
        // capacity across swaps, including when a second district arrives.
        const index = geometry.index;
        const ids = record.original ?? index.array;
        let count = 0;
        for (let k=0;k<ids.length;k+=3) {
          const a=ids[k], b=ids[k+1], c=ids[k+2];
          if (mask[a] & mask[b] & mask[c]) continue;
          if (record.original || k!==count) {
            record.original ??= ids.slice();
            index.array[count]=a; index.array[count+1]=b; index.array[count+2]=c;
          }
          count+=3;
        }
        if (count!==ids.length || record.original) {
          record.original ??= ids.slice();
          geometry.setDrawRange(0,count);
          index.needsUpdate=true;
        }
      });
    }
  };
}

// The terrain grid and roads are emitted in adjacent strips. Index short
// runs of faces without duplicating the positions or making a per-face
// object. A probe for a wheel then tests only the few runs under the car.
const stride = 3 * 48;
function indexStrips(geometry) {
  const p = geometry.attributes.position, ids = geometry.index?.array;
  const count = ids ? ids.length : p.count;
  const limits = new Float64Array(4 * Math.ceil(count / stride));
  for (let k=0, j=0; k<count; k+=stride, j+=4) {
    let x0=Infinity, z0=Infinity, x1=-Infinity, z1=-Infinity;
    const end = Math.min(k+stride,count);
    for (let l=k;l<end;l++) {
      const i = ids ? ids[l] : l;
      const x=p.getX(i), z=p.getZ(i);
      x0=Math.min(x0,x); x1=Math.max(x1,x);
      z0=Math.min(z0,z); z1=Math.max(z1,z);
    }
    limits[j]=x0; limits[j+1]=z0; limits[j+2]=x1; limits[j+3]=z1;
  }
  return {p,ids,count,limits,version:geometry.index?.version};
}

// Terrain, lane and cursor queries share the same immutable XZ intervals.
// Refresh on an index rewrite or new streamed geometry.
const strips = new WeakMap();
function getStrips(g) {
  let table=strips.get(g);
  if (!table || table.ids!==g.index?.array || table.p!==g.attributes.position || table.version!==g.index?.version) {
    table=indexStrips(g);
    strips.set(g,table);
  }
  return table;
}

// Nearest face on a static city mesh, including non-indexed and transformed
// landmarks. Cull strips against the local ray before testing any triangles.
export function createSurfacePicker(T) {
  const local=new T.Ray(),inv=new T.Matrix4(),normalMatrix=new T.Matrix3(),bounds=new T.Box3();
  const tri=new T.Triangle(), p=new T.Vector3(),normal=new T.Vector3(),point=new T.Vector3();
  let ray,distance,object;
  function reset(nextRay,far) {ray=nextRay;distance=far;object=null;}
  function visit(mesh) {
    if (!mesh.isMesh || mesh.isInstancedMesh || !mesh.geometry?.attributes.position) return;
    const g=mesh.geometry;
    if (!g.boundingBox) g.computeBoundingBox();
    local.copy(ray).applyMatrix4(inv.copy(mesh.matrixWorld).invert());
    const box=g.boundingBox;
    if (!local.intersectsBox(box)) return;
    const {p:positions,ids,limits:b,count}=getStrips(g);
    const end=Math.min(count,g.drawRange.start+g.drawRange.count);
    bounds.min.y=box.min.y;
    bounds.max.y=box.max.y;
    for (let j=0,k=0;k<end;k+=stride,j+=4) {
      bounds.min.x=b[j];bounds.min.z=b[j+1];
      bounds.max.x=b[j+2];bounds.max.z=b[j+3];
      if (!local.intersectsBox(bounds)) continue;
      const stop=Math.min(k+stride,end);
      for (let i=Math.max(g.drawRange.start,k);i+2<stop;i+=3) {
        tri.setFromAttributeAndIndices(positions,ids?ids[i]:i,ids?ids[i+1]:i+1,ids?ids[i+2]:i+2);
        if (!local.intersectTriangle(tri.a,tri.b,tri.c,false,p)) continue;
        p.applyMatrix4(mesh.matrixWorld);
        const d=p.distanceTo(ray.origin);
        if (d>=distance || d<0.01) continue;
        object=mesh;
        distance=d;
        point.copy(p);
        tri.getNormal(normal).applyNormalMatrix(normalMatrix.getNormalMatrix(mesh.matrixWorld));
        if (normal.dot(ray.direction)>0) normal.negate();
      }
    }
  }
  return {reset,visit,point,normal,get object(){return object;}};
}

export function createSurfaceSampler(THREE, region, {terrainOnly = false, roadsOnly = false} = {}) {
  const fallback = new THREE.Raycaster(new THREE.Vector3(), new THREE.Vector3(0,-1,0));
  fallback.layers.enableAll();
  const hits = [];
  let x,z,from,floor,height;
  function test(mesh) {
    if (!mesh.isMesh) return;
    const g = mesh.geometry, m = mesh.matrixWorld.elements;
    if (mesh.isInstancedMesh || m[0]<=0 || m[5]<=0 || m[10]<=0 || m[1] || m[2] || m[4] || m[6] || m[8] || m[9]) {
      fallback.ray.origin.set(x,from,z);
      fallback.far=from-floor;
      fallback.intersectObject(mesh,false,hits);
      if (hits.length) height=Math.max(height,hits[0].point.y);
      hits.length=0;
      return;
    }
    const u=(x-m[12])/m[0], v=(z-m[14])/m[10], box=g.boundingBox;
    if (box && (u<box.min.x || u>box.max.x || v<box.min.z || v>box.max.z)) return;
    const table=getStrips(g);
    const {p,ids,count,limits:b}=table;
    for (let j=0,k=0;j<b.length;j+=4,k+=stride) {
      if (u<b[j] || v<b[j+1] || u>b[j+2] || v>b[j+3]) continue;
      const end=Math.min(k+stride,count,g.drawRange.start+g.drawRange.count);
      for (let i=Math.max(k,g.drawRange.start);i+2<end;i+=3) {
        const a=ids?ids[i]:i, q=ids?ids[i+1]:i+1, c=ids?ids[i+2]:i+2;
        const ax=p.getX(a), az=p.getZ(a);
        const ux=p.getX(q)-ax, uz=p.getZ(q)-az, vx=p.getX(c)-ax, vz=p.getZ(c)-az;
        const det=ux*vz-vx*uz;
        if (Math.abs(det)<1e-9) continue;
        const s=((u-ax)*vz-(v-az)*vx)/det;
        if (s< -1e-7 || s>1.0000001) continue;
        const t=((v-az)*ux-(u-ax)*uz)/det;
        if (t< -1e-7 || t+s>1.0000001) continue;
        const y=m[13]+m[5]*(p.getY(a)*(1-s-t)+p.getY(q)*s+p.getY(c)*t);
        if (y<=from && y>=floor && y>height) height=y;
      }
    }
  }
  return (east,south,includeWater=true,ceiling=2600,range=3400) => {
    x=east; z=south; from=ceiling; floor=from-range; height=-Infinity;
    const tiles = region.contextTiles?.length ? region.contextTiles : region.subRegions || [region];
    for (const {layers,group} of tiles) {
      if (!group.visible) continue;
      if (!terrainOnly) {
        layers.airfield?.traverseVisible(test);
        layers.roads?.traverseVisible(test);
      }
      const terrain=layers.terrainMid?.visible ? layers.terrainMid : layers.terrainLow;
      if (!roadsOnly) terrain?.traverseVisible(test);
      if (!roadsOnly) layers.siteSurface?.traverseVisible(test);
    }
    // A metro tile provides terrain while its district owns the runway
    // and approach roads. A probe needs both in the same ENU frame.
    if (region.contextTiles?.length) {
      for (const {layers,group} of region.subRegions || []) {
        if (!group.visible) continue;
        if (!terrainOnly) {
          layers.airfield?.traverseVisible(test);
          layers.roads?.traverseVisible(test);
        }
        if (!roadsOnly) layers.siteSurface?.traverseVisible(test);
      }
    }
    if (!terrainOnly && !roadsOnly && includeWater) {
      const water=region.sampleWaterHeight?.(x,z);
      if (Number.isFinite(water) && water<=from && water>=floor) height=Math.max(height,water);
    }
    return Number.isFinite(height) ? height : null;
  };
}

// In the legacy Hangzhou cluster two neighbouring DEMs can both cover the
// same street. Keep short grade discrepancies from clipping the asphalt.
// Work on the live positions used by both the GPU and the wheel probes.
export function createStreetContact(THREE, region) {
  const ground = createSurfaceSampler(THREE, region, {terrainOnly:true});
  const originals = new Map();
  let x, z, revision;
  function fit(mesh) {
    if (!mesh.isMesh || mesh.material.name !== 'mat_asphalt_road_lanes') return;
    const p = mesh.geometry.attributes.position, m = mesh.matrixWorld.elements;
    if (m[5] <= 0 || m[1] || m[2] || m[4] || m[6] || m[8] || m[9]) return;
    const saved = [];
    for (let i=0; i<p.count; i++) {
      const east = p.getX(i)*m[0]+m[12];
      if (Math.abs(east-x)>420) continue;
      const south = p.getZ(i)*m[10]+m[14];
      const d2 = (east-x)**2+(south-z)**2;
      if (d2>420**2) continue;
      const y = p.getY(i)*m[5]+m[13];
      const surface = ground(east,south);
      // Do not bring tunnels to the surface or lower bridges. Feather
      // corrections outside the immediate driving area.
      if (surface == null || surface-y>1.25 || surface-y<=-0.12) continue;
      const weight = Math.min(1,(420-Math.sqrt(d2))/120);
      saved.push(i,p.getY(i));
      p.setY(i,p.getY(i)+(surface+0.12-y)*weight/m[5]);
    }
    if (saved.length) {
      originals.set(p,saved);
      p.needsUpdate = true;
    }
  }
  return (focus, version) => {
    if (!focus && x === undefined) return false;
    if (focus && revision === version && (focus.x-x)**2+(focus.z-z)**2 < 120**2) return false;
    const changed = originals.size > 0;
    for (const [p, saved] of originals) {
      for (let i=0; i<saved.length; i+=2) p.setY(saved[i],saved[i+1]);
      p.needsUpdate = true;
    }
    originals.clear();
    revision = version;
    x = focus?.x;
    z = focus?.z;
    if (focus) {
      for (const {group,layers} of region.subRegions) {
        if (group.visible) layers.roads?.traverseVisible(fit);
      }
    }
    return changed || originals.size > 0;
  };
}
