const MB = 1024 * 1024;
export const LIMIT = 16 * MB;

// Check the decoded surface budget before handing an embedded image to
// the browser. The compressed download size alone is not a texture budget.
function imagePixels(bytes, mime) {
  const u8 = i => bytes.getUint8(i);
  const u16 = i => bytes.getUint16(i);
  const u24 = i => bytes.getUint16(i,true) + u8(i+2)*65536;
  const u32 = i => bytes.getUint32(i);
  let w=0, h=0;
  if (mime === 'image/png' && u32(0) === 0x89504e47 && u32(12) === 0x49484452) {
    w=u32(16); h=u32(20);
  } else if (mime === 'image/jpeg' && u16(0) === 0xffd8) {
    let p=2;
    while (p < bytes.byteLength && u8(p++) === 255) {
      while (u8(p) === 255) p++;
      const marker=u8(p++), size=u16(p);
      if (size < 2 || marker === 0xda) break;
      if (marker >= 0xc0 && marker <= 0xc3) { w=u16(p+5); h=u16(p+3); break; }
      p+=size;
    }
  } else if (mime === 'image/webp' && u32(0) === 0x52494646 && u32(8) === 0x57454250) {
    if (u32(12)===0x56503858 && !(u8(20)&2)) { w=1+u24(24); h=1+u24(27); }
    if (u32(12)===0x56503820) { w=bytes.getUint16(26,true)&16383; h=bytes.getUint16(28,true)&16383; }
    if (u32(12)===0x5650384c) { w=1+(u24(21)&16383); h=1+((u24(22)>>6)&16383); }
  }
  if (!w || !h || w>4096 || h>4096) throw Error('Invalid or oversized image');
  return w*h;
}

function validateBuffers(doc,header) {
  const offset = 20 + header.getUint32(12,true);
  const size = doc.buffers[0].byteLength;
  if (doc.asset?.version !== '2.0' || offset+8>header.byteLength || header.getUint32(offset+4,true)!==0x004e4942 ||
      !Number.isSafeInteger(size) || size<1 || header.getUint32(offset,true) !== header.byteLength-offset-8 ||
      !(header.byteLength-offset-8-size>=0 && header.byteLength-offset-8-size<=3)) throw Error('Invalid GLB binary chunk');
  const natural = n => Number.isSafeInteger(n) && n>=0;
  for (const v of doc.bufferViews || []) {
    if (v.buffer!==0 || !natural(v.byteOffset ?? 0) || !natural(v.byteLength) || v.byteLength+(v.byteOffset ?? 0)>size ||
        v.byteStride!=null && (!natural(v.byteStride) || v.byteStride<4 || v.byteStride>252 || v.byteStride%4)) throw Error('Invalid buffer view');
  }
  for (const a of doc.accessors) {
    const view = doc.bufferViews?.[a.bufferView];
    const width = ({SCALAR:1,VEC2:2,VEC3:3,VEC4:4}[a.type]) * ({5120:1,5121:1,5122:2,5123:2,5125:4,5126:4}[a.componentType]);
    if (!view || !width || !natural(a.byteOffset ?? 0) || !a.count ||
        (view.byteStride ?? width)<width || (a.byteOffset ?? 0)+width+(a.count-1)*(view.byteStride ?? width)>view.byteLength) {
      throw Error('Invalid static mesh accessor');
    }
  }
  let pixels=0;
  for (const img of doc.images || []) {
    const v=doc.bufferViews[img.bufferView];
    if (!v) throw Error('Missing embedded image');
    pixels+=imagePixels(new DataView(header.buffer,offset+8+(v.byteOffset ?? 0),v.byteLength),img.mimeType);
    if (pixels>16*1024*1024) throw Error('Decoded texture budget exceeded');
  }
}

// Only static, self-contained binary glTF. No indirect remote requests or
// GPU instancing extensions from an unreviewed model.
export function validateModel(bytes) {
  if (bytes.byteLength > LIMIT) throw Error('File too large');
  const header = new DataView(bytes);
  if (bytes.byteLength < 20 || header.getUint32(0, true) !== 0x46546c67 ||
    header.getUint32(4, true) !== 2 || header.getUint32(8, true) !== bytes.byteLength ||
    header.getUint32(16, true) !== 0x4e4f534a || header.getUint32(12, true) > MB) throw Error('Expected GLB 2.0');
  const doc = JSON.parse(new TextDecoder().decode(new Uint8Array(bytes, 20, header.getUint32(12, true))));
  if (doc.buffers?.length !== 1 || doc.buffers[0].uri != null || doc.buffers[0].byteLength > LIMIT ||
      doc.images?.some(img => img.uri != null || !['image/png','image/jpeg','image/webp'].includes(img.mimeType)) ||
      doc.images?.length > 16 || doc.animations?.length || doc.skins?.length ||
      doc.extensionsUsed?.some(ext => !['KHR_materials_unlit','KHR_texture_transform','EXT_texture_webp'].includes(ext)) ||
      doc.nodes?.length > 512 || doc.meshes?.length > 128 || doc.materials?.length > 128 ||
      !doc.accessors?.length || doc.accessors.some(a => !Number.isInteger(a.count) || a.count < 0 || a.sparse) ||
      doc.accessors.reduce((sum, a) => sum + a.count, 0) > 3_000_000) throw Error('Use a small, static, self-contained GLB');
  validateBuffers(doc,header);
  for (const texture of doc.textures || []) {
    const webp = texture.extensions?.EXT_texture_webp;
    if (webp !== undefined && (!Number.isInteger(webp?.source) || doc.images?.[webp.source]?.mimeType !== 'image/webp')) {
      throw Error('Missing embedded WebP texture');
    }
  }
  const seen = new Set();
  let primitives = 0, vertices = 0;
  function inspect(i, depth) {
    const node = doc.nodes?.[i];
    if (!Number.isInteger(i) || !node || node.extensions?.EXT_mesh_gpu_instancing || seen.has(i) || depth > 48) throw Error('Invalid GLB node tree');
    seen.add(i);
    for (const child of node.children || []) inspect(child, depth + 1);
    if (node.mesh == null) return;
    for (const primitive of doc.meshes[node.mesh].primitives) {
      if (primitive.targets?.length) throw Error('Static models only');
      primitives++;
      vertices += doc.accessors[primitive.indices ?? primitive.attributes.POSITION].count;
    }
  }
  if (!doc.scenes?.[doc.scene ?? 0]?.nodes?.length) throw Error('Missing default scene');
  for (const scene of doc.scenes) {
    seen.clear();
    for (const i of scene.nodes || []) inspect(i,0);
  }
  if (!primitives || primitives > 256 || vertices > 1_500_000) throw Error('Invalid GLB draw budget');
}
