import assert from 'node:assert/strict';

// Only TheWorld's static, tightly-packed, untransformed triangle primitives.
// Material splits are preserved. Count uncompressed geometry only, excluding
// both JSON tables, texture payloads, HTTP headers and GPU residency.
export function readGeometry(data) {
  assert.equal(data.toString('ascii', 0, 4), 'glTF');
  const size = data.readUInt32LE(12);
  const gltf = JSON.parse(data.subarray(20, 20 + size));
  assert.equal(gltf.buffers.length, 1);
  assert.ok(!gltf.extensionsUsed && !gltf.animations && !gltf.skins && !gltf.buffers[0].uri);
  assert.ok((gltf.images || []).every(image => /^(?:\.\.\/)+materials\/[\w/-]+\.png$/.test(image.uri)));
  assert.equal(data.toString('ascii', 20 + size + 4, 20 + size + 8), 'BIN\x00');
  assert.ok(gltf.nodes.every(n => !n.matrix && !n.translation && !n.rotation && !n.scale && !n.skin));
  const used = new Set();
  function attribute(id, type) {
    const a = gltf.accessors[id], v = gltf.bufferViews[a.bufferView];
    assert.equal(a.type, type);
    assert.ok(!v.byteStride && !a.sparse && !a.normalized && !v.buffer);
    const Type = {5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array}[a.componentType];
    if (type !== 'SCALAR') assert.equal(Type, Float32Array);
    used.add(a.bufferView);
    return new Type(data.buffer, data.byteOffset + 28 + size + (v.byteOffset || 0) + (a.byteOffset || 0),
      a.count * ({SCALAR: 1, VEC2: 2, VEC3: 3}[type]));
  }
  const parts = gltf.meshes.flatMap(m => m.primitives).map(p => {
    assert.equal(p.mode ?? 4, 4);
    assert.ok(!p.targets && Object.keys(p.attributes).length === 3);
    const position = attribute(p.attributes.POSITION, 'VEC3');
    const normal = attribute(p.attributes.NORMAL, 'VEC3');
    const uv = attribute(p.attributes.TEXCOORD_0, 'VEC2');
    const index = new Uint32Array(attribute(p.indices, 'SCALAR'));
    return {position, normal, uv, index};
  });
  const bytes = [...used].reduce((n, i) => n + gltf.bufferViews[i].byteLength, 0);
  return {parts, bytes, gltf};
}

// Take a cut from the ORIGINAL floating-point DAG, before ThreeRT packs UVs
// into [-4,4]. Keep materials, repeated UVs, node names and normals per part.
function simplify(mesh, buildDag, threshold) {
  if (mesh.index.length <= 64 * 3) return mesh;
  const dag = buildDag(mesh, {weights:{uv:0.02}});
  const used = new Map(), indices = [];
  for (const cluster of dag.clusters) {
    if (cluster.error > threshold || cluster.parentError <= threshold) continue;
    for (const i of cluster.triangles) {
      if (!used.has(i)) used.set(i, used.size);
      indices.push(used.get(i));
    }
  }
  // A tiny part may disappear entirely during simplification. Retain it.
  if (!indices.length || indices.length >= mesh.index.length) return mesh;
  const position = new Float32Array(used.size * 3), normal = new Float32Array(position.length);
  const uv = new Float32Array(used.size * 2);
  for (const [i, k] of used) {
    position.set(dag.position.subarray(i * 3, i * 3 + 3), k * 3);
    normal.set(dag.normal.subarray(i * 3, i * 3 + 3), k * 3);
    const source = dag.source[i];
    uv.set(mesh.uv.subarray(source * 2, source * 2 + 2), k * 2);
  }
  const Index = used.size < 65535 ? Uint16Array : Uint32Array;
  return {position, normal, uv, index:Index.from(indices)};
}

export function createPreview(input, buildDag, threshold) {
  const {parts, gltf} = readGeometry(input);
  const chunks = [];
  gltf.accessors = [];
  gltf.bufferViews = [];
  let offset = 0, triangles = 0;
  function append(array, type, position = false) {
    const target = type === 'SCALAR' ? 34963 : 34962;
    const bytes = Buffer.from(array.buffer, array.byteOffset, array.byteLength);
    const bufferView = gltf.bufferViews.push({buffer:0, byteOffset:offset, byteLength:bytes.length, target}) - 1;
    chunks.push(bytes);
    offset += bytes.length;
    if (offset % 4) {
      const padding = 4 - offset % 4;
      chunks.push(Buffer.alloc(padding));
      offset += padding;
    }
    const componentType = array instanceof Float32Array ? 5126 : array instanceof Uint16Array ? 5123 : 5125;
    const count = array.length / {VEC2:2, VEC3:3, SCALAR:1}[type];
    const accessor = {bufferView, componentType, count, type};
    if (componentType === 5126) assert.ok(array.every(Number.isFinite));
    if (position) {
      accessor.min = [Infinity, Infinity, Infinity];
      accessor.max = [-Infinity, -Infinity, -Infinity];
      for (let i = 0; i < array.length; i++) {
        const k = i % 3;
        accessor.min[k] = Math.min(accessor.min[k], array[i]);
        accessor.max[k] = Math.max(accessor.max[k], array[i]);
      }
    }
    return gltf.accessors.push(accessor) - 1;
  }
  gltf.meshes.flatMap(m => m.primitives).forEach((p, i) => {
    const {position, normal, uv, index} = simplify(parts[i], buildDag, threshold);
    assert.ok(index.every(v => v < position.length / 3));
    assert.equal(position.length, normal.length);
    assert.equal(position.length / 3, uv.length / 2);
    triangles += index.length / 3;
    p.attributes = { POSITION:append(position,'VEC3',true), NORMAL:append(normal,'VEC3'), TEXCOORD_0:append(uv,'VEC2') };
    p.indices = append(index,'SCALAR');
  });
  gltf.buffers[0].byteLength = offset;
  gltf.asset.generator = 'TheWorld | ThreeRT offline DAG cut';
  const text = Buffer.from(JSON.stringify(gltf));
  const jsonSize = Math.ceil(text.length / 4) * 4;
  const header = Buffer.alloc(20 + jsonSize + 8, 32);
  header.write('glTF');
  header.writeUInt32LE(2, 4);
  header.writeUInt32LE(header.length + offset, 8);
  header.writeUInt32LE(jsonSize, 12);
  header.write('JSON',16);
  text.copy(header,20);
  header.writeUInt32LE(offset, 20 + jsonSize);
  header.write('BIN\0',24 + jsonSize);
  return {data:Buffer.concat([header,...chunks]), triangles};
}
