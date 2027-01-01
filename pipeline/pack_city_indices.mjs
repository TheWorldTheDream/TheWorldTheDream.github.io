// Lossless, core glTF transport optimisation for generated static city models.
// Keep canonical assets and their provenance in the source repository intact.
// Unsupported layouts, skins, extensions and shared accessors pass through.
export function packCityIndices(raw) {
  if (raw.length < 28 || raw.readUInt32LE(0) !== 0x46546c67 || raw.readUInt32LE(4) !== 2 ||
      raw.readUInt32LE(8) !== raw.length || raw.readUInt32LE(16) !== 0x4e4f534a) return raw;
  const offset = 20 + raw.readUInt32LE(12);
  if (offset + 8 > raw.length || raw.readUInt32LE(offset + 4) !== 0x004e4942 ||
      offset + 8 + raw.readUInt32LE(offset) !== raw.length) return raw;
  const doc = JSON.parse(raw.toString('utf8', 20, offset));
  if (doc.buffers?.length !== 1 || doc.buffers[0].uri || !doc.bufferViews ||
      doc.extensionsUsed?.length || doc.skins || doc.animations ||
      !doc.accessors || doc.accessors.some(a => a.sparse) ||
      doc.images?.some(a => a.bufferView !== undefined)) return raw;
  const src = raw.subarray(offset + 8);
  const views = doc.bufferViews;
  const uses = new Map();
  const indices = new Set();
  for (const a of doc.accessors) uses.set(a.bufferView, (uses.get(a.bufferView) || 0) + 1);
  for (const mesh of doc.meshes || []) for (const p of mesh.primitives) {
    if (p.targets || p.extensions) return raw;
    if (p.indices !== undefined) indices.add(p.indices);
  }
  for (const mesh of doc.meshes || []) for (const p of mesh.primitives) {
    if (Object.values(p.attributes).some(i => indices.has(i))) return raw;
  }
  const replacements = new Map();
  for (const i of indices) {
    const a = doc.accessors[i];
    if (a.type !== 'SCALAR' || a.componentType !== 5125 || a.normalized || a.byteOffset ||
        uses.get(a.bufferView) !== 1) continue;
    const v = views[a.bufferView];
    if (v.buffer || v.byteStride || v.extensions || v.target !== 34963 ||
        v.byteLength !== a.count * 4 || ((v.byteOffset || 0) & 3)) continue;
    const values = new Uint32Array(src.buffer, src.byteOffset + (v.byteOffset || 0), a.count);
    // glTF reserves the largest representable index as primitive restart.
    if (values.some(x => x >= 65535)) continue;
    const packed = Uint16Array.from(values);
    if (!packed.every((x, j) => x === values[j])) throw new Error('Changed glTF index order');
    replacements.set(a.bufferView, Buffer.from(packed.buffer));
    a.componentType = 5123;
  }
  if (!replacements.size) return raw;
  const blocks = [];
  let size = 0, last = 0;
  for (const [i, v] of views.entries()) {
    const start = v.byteOffset || 0;
    if (v.buffer || v.extensions || last > start || start % 4 || start + v.byteLength > src.length) return raw;
    last = start + v.byteLength;
    const part = replacements.get(i) || src.subarray(start, last);
    v.byteOffset = size;
    v.byteLength = part.length;
    const padding = (4 - part.length % 4) % 4;
    blocks.push(part, Buffer.alloc(padding));
    size += part.length + padding;
  }
  doc.buffers[0].byteLength = size;
  const json = Buffer.from(JSON.stringify(doc));
  const header = Buffer.from(raw.subarray(0, 20));
  const padding = Buffer.alloc((4 - json.length % 4) % 4, 32);
  const total = 28 + json.length + padding.length + size;
  if (total >= raw.length) return raw;
  header.writeUInt32LE(total, 8);
  header.writeUInt32LE(json.length + padding.length, 12);
  const bin = Buffer.from(raw.subarray(offset, offset + 8));
  bin.writeUInt32LE(size);
  return Buffer.concat([header, json, padding, bin, ...blocks]);
}
