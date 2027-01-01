// Estimate angular size and framing once per change of view, not per building
// per frame. ENU is east/up/south, camera basis vectors are column-major.
export function createViewSampler(enu) {
  let previous, current;
  return function sample(focus, camera, now, height, traveling = false) {
    if (!camera || !Number.isFinite(now) || !height) return;
    const elapsed = now - (previous?.time ?? -Infinity);
    if (elapsed < 200) return;
    camera.updateWorldMatrix(true, false);
    const m = camera.matrixWorld.elements;
    const x = m[12], y = m[13], z = m[14];
    const tan = Math.tan(camera.fov * Math.PI / 360) / (camera.zoom || 1);
    const aspect = camera.aspect;
    const focal = height / (2 * tan);
    // Predict only continuous motion of the focus. An orbit or teleport
    // must not pull an unrelated district into the working set.
    const dx = focus.x - previous?.x, dz = focus.z - previous?.z;
    const speed = Math.hypot(dx, dz) * 1000 / elapsed;
    const ahead = !traveling && !previous?.traveling && elapsed <= 1200 && speed >= 3 && speed <= 250
      ? Math.min(1500 / elapsed, 300 / Math.hypot(dx,dz)) : 0;
    const ax = ahead ? dx * ahead : 0, az = ahead ? dz * ahead : 0;
    previous = {time:now, x:focus.x, z:focus.z, traveling};
    if (current && current.traveling === traveling &&
        Math.hypot(x-current.x,y-current.y,z-current.z) < 85 &&
        Math.hypot(ax-current.ax,az-current.az) < 65 &&
        current.fx*m[8] + current.fy*m[9] + current.fz*m[10] > 0.88 &&
        Math.abs(focal/current.focal - 1) < 0.2 && Math.abs(aspect-current.aspect) < 0.15) return;
    const basis = m.slice(0, 11);
    current = {x,y,z,ax,az,focal,aspect,traveling, fx:m[8],fy:m[9],fz:m[10]};
    return function evaluate(lm) {
      const h = Math.max(6, lm.heightM || 30) * (lm.scale || 1);
      const point = enu.wgs84ToLocal(lm.lon, lm.lat, (lm.baseAltM || 0) + h/2);
      const rx = point.x-x, ry = point.y-y, rz = point.z-z;
      const radius = Math.max(h/2, lm.extentRadiusM || 16);
      const depth = -(rx*basis[8] + ry*basis[9] + rz*basis[10]);
      const inFrame = depth > -radius &&
        Math.abs(rx*basis[0] + ry*basis[1] + rz*basis[2]) <= Math.max(0,depth)*tan*aspect + radius &&
        Math.abs(rx*basis[4] + ry*basis[5] + rz*basis[6]) <= Math.max(0,depth)*tan + radius;
      const distance = Math.hypot(rx,ry,rz);
      const predicted = Math.hypot(rx-ax,ry,rz-az);
      const pixelsPerMeter = focal / Math.max(1, Math.min(distance,predicted) - radius);
      const lead = Math.max(-300, Math.min(300, distance-predicted));
      const priority = traveling ? 0 : (inFrame ? Math.min(560, 160 + h * pixelsPerMeter * 2) : -180) + lead;
      return {priority, pixelsPerMeter, inFrame};
    };
  };
}

// Hash-addressed, optional cuts. A missing, malformed or out-of-date index
// cannot block the normal GLB path. Fetches are never retried by the viewer.
export function preparePreviews(url, data) {
  const starts = new Map(), landmarks = new Map();
  loadPreviewIndex(url,starts,data).then(entries=>{
    for (const [hash,item] of entries) landmarks.set(hash,item);
  });
  return {starts,landmarks};
}

function validParts(parts) {
  return Array.isArray(parts) && parts.length > 0 && parts.length <= 2 &&
    parts.every(n=>Number.isSafeInteger(n) && n >= 28 && n%4===0) &&
    parts.reduce((sum,n)=>sum+n,0) <= 768 * 1024;
}

// One response, one gzip member, one or two independent GLBs. Never pass an
// incomplete GLB to Three. Do not buffer the entire download to draw part 1.
export async function* readEntryStream(body, parts) {
  if (!validParts(parts)) throw Error('Invalid entry sizes');
  const reader = body.pipeThrough(new DecompressionStream('gzip')).getReader();
  let chunk, offset=0;
  try {
    for (const length of parts) {
      const bytes = new Uint8Array(length);
      let filled=0;
      while (filled < length) {
        if (!chunk || offset===chunk.length) {
          const next = await reader.read();
          if (next.done) throw Error('Incomplete entry');
          chunk=next.value;
          offset=0;
        }
        const n=Math.min(chunk.length-offset,length-filled);
        bytes.set(chunk.subarray(offset,offset+n),filled);
        filled+=n;
        offset+=n;
      }
      const h = new DataView(bytes.buffer);
      if (h.getUint32(0)!==0x676c5446 || h.getUint32(4,true)!==2 || h.getUint32(8,true)!==length)
        throw Error('Invalid entry GLB');
      yield bytes.buffer;
    }
    if (offset!==chunk.length || !(await reader.read()).done) throw Error('Unlisted entry data');
  } finally {
    await reader.cancel().catch(()=>{});
    reader.releaseLock();
  }
}

export async function loadPreviewIndex(url, starts, data) {
  const previews = new Map();
  try {
    if (!data) {
      const result = await fetch(url, {credentials:'omit'});
      if (!result.ok) return previews;
      data = await result.json();
    }
    if (data.version !== 1) return previews;
    const hash = /^[a-f0-9]{64}$/;
    if (starts) for (const [key,item] of Object.entries(data.starts || {})) {
      if (!hash.test(item?.digest) || !item.buildId || !validParts(item.parts) || !Number.isSafeInteger(item.bytes) ||
          item.bytes<=0 || item.bytes>768*1024) continue;
      starts.set(key,{buildId:item.buildId,url:new URL(item.digest+'.bin',url).href,parts:item.parts});
    }
    for (const [key, item] of Object.entries(data.entries || {})) {
      if (!hash.test(key) || !hash.test(item?.digest) || !(item.maxErrorM > 0 && item.maxErrorM <= 5) ||
          !Number.isSafeInteger(item.bytes) || item.bytes <= 0 || item.bytes > 8_000_000) continue;
      previews.set(key, {...item, url:new URL(item.digest + '.glb', url).href});
    }
  } catch { /* Optional build artifact. */ }
  return previews;
}
