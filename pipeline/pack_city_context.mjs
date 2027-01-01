// Standard EXT_meshopt_compression, used only for the Pages transport copy.
// No simplification, reordering, filtering or quantisation. INDICES preserves
// the first vertex as well as the winding. See vendor/meshoptimizer/README.md.
import { MeshoptEncoder } from './vendor/meshoptimizer/meshopt_encoder.mjs';
import { MeshoptDecoder } from '../vendor/meshoptimizer/meshopt_decoder.mjs';

export const MESHOPT = 'EXT_meshopt_compression';
await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready]);

export function packCityContext(raw) {
  if (raw.length < 28 || raw.readUInt32LE(0) !== 0x46546c67 || raw.readUInt32LE(4) !== 2 ||
      raw.readUInt32LE(8) !== raw.length || raw.readUInt32LE(16) !== 0x4e4f534a) return raw;
  const end = 20 + raw.readUInt32LE(12);
  if (end + 8 > raw.length || raw.readUInt32LE(end + 4) !== 0x004e4942 ||
      end + 8 + raw.readUInt32LE(end) !== raw.length) return raw;
  const doc = JSON.parse(raw.toString('utf8', 20, end));
  const src = raw.subarray(end+8);
  // Only the static, tightly-packed context arrays emitted by build_region.
  // Embedded images, animation and extension payloads are never rewritten.
  if (!doc.meshes?.length || doc.extensionsUsed?.length || doc.skins || doc.animations ||
      doc.buffers?.length !== 1 || doc.buffers[0].uri || !doc.bufferViews?.length ||
      doc.images?.some(x => x.bufferView !== undefined) || doc.accessors?.some(x => x.sparse)) return raw;
  const accessors = new Map();
  for (const a of doc.accessors || []) {
    if (a.bufferView === undefined || accessors.has(a.bufferView) || a.byteOffset) return raw;
    accessors.set(a.bufferView, a);
  }

  const chunks = [];
  let offset = 0;
  for (const [i, view] of doc.bufferViews.entries()) {
    const a = accessors.get(i);
    const start = view.byteOffset || 0;
    if (view.buffer || view.extensions || !a?.count || start % 4 || start+view.byteLength > src.length ||
        ![34962,34963].includes(view.target)) return raw;
    const stride = view.byteLength / a.count;
    const index = view.target === 34963;
    if ((view.byteStride && view.byteStride !== stride) || !(stride > 0 && stride <= 256) ||
        (index ? ![2,4].includes(stride) : stride % 4)) return raw;
    const mode = index ? 'INDICES' : 'ATTRIBUTES';
    const array = src.subarray(start, start + view.byteLength);
    const packed = MeshoptEncoder.encodeGltfBuffer(array, a.count, stride, mode, 0);
    const checked = Buffer.alloc(array.length);
    MeshoptDecoder.decodeGltfBuffer(checked, a.count, stride, packed, mode, 'NONE');
    if (!checked.equals(array)) throw new Error('Changed bytes in context buffer view '+i);
    // Retain the original decoded offsets and lengths in a placeholder
    // fallback buffer. The packed data occupies the first, GLB-backed buffer.
    view.buffer = 1;
    view.extensions = { [MESHOPT]: { buffer:0, byteOffset:offset, byteLength:packed.length,
      byteStride:stride, count:a.count, mode } };
    const pad = (4 - packed.length % 4) % 4;
    chunks.push(packed, Buffer.alloc(pad));
    offset += packed.length + pad;
  }
  doc.buffers = [{ byteLength:offset },
    { ...doc.buffers[0], extensions:{[MESHOPT]:{fallback:true}} }];
  doc.extensionsUsed = [MESHOPT];
  doc.extensionsRequired = [MESHOPT];
  const json = Buffer.from(JSON.stringify(doc));
  const spaces = Buffer.alloc((4 - json.length % 4) % 4, 32);
  const size = 28 + json.length + spaces.length + offset;
  if (size >= raw.length) return raw;
  const header = Buffer.from(raw.subarray(0,20));
  header.writeUInt32LE(size,8);
  header.writeUInt32LE(json.length+spaces.length,12);
  const bin = Buffer.from(raw.subarray(end,end+8));
  bin.writeUInt32LE(offset);
  return Buffer.concat([header, json, spaces, bin, ...chunks], size);
}
