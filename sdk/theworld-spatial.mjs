// Optional local CPU accelerator. Never gate the first frame on WASM or its MIME type.
export async function loadSpatialKernel() {
  try {
    const response = await fetch(new URL('./wasm/spatial.wasm', import.meta.url));
    if (!response.ok) return null;
    const { instance } = await WebAssembly.instantiate(await response.arrayBuffer());
    return instance.exports;
  } catch {
    return null;
  }
}

const RAD = Math.PI / 180;
function unit(lon, lat) {
  const phi = lat * RAD, theta = lon * RAD, r = Math.cos(phi);
  return [r * Math.cos(theta), r * Math.sin(theta), Math.sin(phi)];
}

export function distanceMeters(a, b) {
  const x = Math.sin((b.lat - a.lat) * RAD / 2);
  const y = Math.sin((b.lon - a.lon) * RAD / 2);
  const h = x*x + Math.cos(a.lat * RAD) * Math.cos(b.lat * RAD) * y*y;
  return 12742000 * Math.asin(Math.sqrt(Math.min(1, h)));
}

// A kernel has one scratch buffer. Several mounted viewers may share it.
const residentIndex = new WeakMap();

// The city owns one such index. Reuse coordinates between telemetry ticks,
// and avoid cloning/sorting the whole registry every time the camera moves.
export class LandmarkIndex {
  constructor(landmarks, kernel) {
    this.list = landmarks.filter(l => Number.isFinite(l.lon) && Number.isFinite(l.lat));
    this.kernel = kernel && this.list.length <= kernel.capacity() ? kernel : null;
    this.xyz = new Float64Array(this.list.length * 3);
    this.list.forEach((p, i) => this.xyz.set(unit(p.lon, p.lat), 3*i));
    this.orders = new Map();
  }

  nearest(position) {
    const [x, y, z] = unit(position.lon, position.lat);
    const k = this.kernel;
    if (k) {
      if (residentIndex.get(k) !== this.xyz) {
        new Float64Array(k.memory.buffer,k.points(),this.xyz.length).set(this.xyz);
        residentIndex.set(k,this.xyz);
      }
      const n = k.nearest(this.list.length, x, y, z);
      return Array.from(new Uint32Array(k.memory.buffer, k.result(), n), i => this.list[i]);
    }
    const result = [];
    const d = this.xyz;
    for (let i = 0; i < d.length; i += 3) {
      const dist = (x-d[i])**2 + (y-d[i+1])**2 + (z-d[i+2])**2;
      if (result.length === 24 && dist >= result[23].dist) continue;
      let j = result.length;
      while (j > 0 && dist < result[j-1].dist) j--;
      result.splice(j, 0, { dist, lm: this.list[i/3] });
      if (result.length > 24) result.pop();
    }
    return result.map(r => r.lm);
  }

  select(position, sort, lang) {
    if (sort === 'nearest') return this.nearest(position);
    const key = sort + lang;
    if (!this.orders.has(key)) {
      const collator = new Intl.Collator(lang);
      const name = l => lang === 'zh' ? l.name : l.nameEn || l.name;
      const compare = (a, b) => collator.compare(name(a), name(b));
      this.orders.set(key, this.list.slice().sort(sort === 'height'
        ? (a,b) => (b.heightM || 0) - (a.heightM || 0) || compare(a,b) : compare).slice(0, 24));
    }
    return this.orders.get(key);
  }
}

// One call per block, no JS callbacks from the vertex loop. Interleaved,
// normalized, skinned or non-float data stays on the three.js fallback.
export function transformMesh(kernel, positions, normals, matrix, normalMatrix, outP, outN, offset) {
  if (!kernel || positions.count < 128 || !normals || positions.count !== normals.count ||
      [positions, normals].some(a => a.itemSize !== 3 || a.normalized || a.isInterleavedBufferAttribute ||
        !(a.array instanceof Float32Array))) return false;
  const block = kernel.block_size();
  const memory = kernel.memory.buffer;
  const m = new Float64Array(memory, kernel.matrix(), 25);
  m.set(matrix.elements);
  m.set(normalMatrix.elements, 16);
  const p = new Float32Array(memory, kernel.mesh(), block * 3);
  const n = new Float32Array(memory, kernel.mesh() + block * 12, block * 3);
  for (let i = 0; i < positions.count; i += block) {
    const size = Math.min(positions.count - i, block);
    p.set(positions.array.subarray(i * 3, (i + size) * 3));
    n.set(normals.array.subarray(i * 3, (i + size) * 3));
    kernel.transform(size);
    outP.set(p.subarray(0, size * 3), (offset + i) * 3);
    outN.set(n.subarray(0, size * 3), (offset + i) * 3);
  }
  return true;
}

// One synchronous index per comparison. No WebAssembly transitions inside
// the triangle loop. Both paths compare the original directed, elevated edge.
export function matchWallEdges(kernel, low, scene) {
  const meshes = [];
  scene.traverse(({geometry}) => { if (geometry?.index) meshes.push(geometry); });
  const matched = new Uint8Array(low.ids.length / 3);
  const simple = geometry => {
    const p = geometry.attributes.position;
    return p.array instanceof Float32Array && !p.normalized && !p.isInterleavedBufferAttribute && p.itemSize === 3;
  };
  if (kernel?.match_walls && simple(low.geometry) && meshes.every(simple)) {
    const block = kernel.block_size();
    const data = new Float32Array(kernel.memory.buffer, kernel.wall_input(), 5 * block);
    const result = new Uint8Array(kernel.memory.buffer, kernel.wall_matches(), block);
    const faces = new Uint32Array(block);
    const process = (geometry, ids, insert) => {
      const {position, normal} = geometry.attributes;
      const p = position.array;
      let n = 0;
      const flush = () => {
        if (!kernel.match_walls(n, insert)) return false;
        if (!insert) for (let j = 0; j < n; j++) matched[faces[j]] = result[j];
        n = 0;
        return true;
      };
      for (let i = 0; i < ids.length; i += 3) {
        const a = ids[i] * 3, b = ids[i+1] * 3;
        if (Math.abs(normal.getY(ids[i])) >= 0.001 || p[a+1] !== p[b+1]) continue;
        const offset = n * 5;
        data[offset] = p[a+1];
        data[offset+1] = p[a];
        data[offset+2] = p[a+2];
        data[offset+3] = p[b];
        data[offset+4] = p[b+2];
        if (!insert) faces[n] = i / 3;
        if (++n === block && !flush()) return false;
      }
      return !n || flush();
    };
    kernel.clear_walls();
    if (meshes.every(g => process(g, g.index.array, 1)) && process(low.geometry, low.ids, 0)) return matched;
    matched.fill(0);
  }
  const seen = new Set();
  function scan(geometry, ids, insert) {
    const {position:p, normal:n} = geometry.attributes;
    for (let i = 0; i < ids.length; i += 3) {
      const a = ids[i], b = ids[i+1];
      if (Math.abs(n.getY(a)) >= 0.001 || p.getY(a) !== p.getY(b)) continue;
      const key = p.getY(a) + ':' + p.getX(a) + ':' + p.getZ(a) + ':' + p.getX(b) + ':' + p.getZ(b);
      if (insert) seen.add(key);
      else matched[i/3] = Number(seen.has(key));
    }
  }
  for (const g of meshes) scan(g, g.index.array, true);
  scan(low.geometry, low.ids, false);
  return matched;
}
