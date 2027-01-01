// Losslessly repack the embedded images of the audited CC0 driving model.
// Usage and immutable input are documented in plugins/models/README.md.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
import {validateModel} from '../sdk/theworld-plugin-model.mjs';

const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const original = readFileSync(0);
assert.equal(hash(original),'6669413ffa694e4406d9fc3edb07a9259f9bb5d4bc463b46e90a87a98783d5f6',
  'Pass the original PNG-based GLB on stdin');
const size = original.readUInt32LE(12);
const doc = JSON.parse(original.toString('utf8',20,20+size));
const binary = original.subarray(28+size);
const convert = (tool,args,input) => execFileSync(tool,args,{input,maxBuffer:8*1024*1024});
const rgba = data => convert('ffmpeg',['-v','error','-i','pipe:0','-frames:v','1','-pix_fmt','rgba','-f','rawvideo','pipe:1'],data);
const parts = [];
let cursor = 0;
for (const [i,v] of doc.bufferViews.entries()) {
  let data = binary.subarray(v.byteOffset,v.byteOffset+v.byteLength);
  const image = doc.images.find(img=>img.bufferView===i);
  if (image) {
    assert.equal(image.mimeType,'image/png');
    const webp = convert('cwebp',['-quiet','-lossless','-exact','-m','6','-q','100','-o','-','--','-'],data);
    const pixels = rgba(data);
    assert.equal(pixels.length,data.readUInt32BE(16)*data.readUInt32BE(20)*4);
    assert.ok(pixels.equals(rgba(webp)),'Image pixels changed');
    image.mimeType = 'image/webp';
    data = webp;
  }
  v.byteOffset = cursor;
  v.byteLength = data.length;
  const pad = (4-data.length%4)%4;
  parts.push(data,Buffer.alloc(pad));
  cursor += data.length+pad;
}
for (const texture of doc.textures) {
  texture.extensions = {EXT_texture_webp:{source:texture.source}};
  delete texture.source;
}
doc.extensionsUsed = doc.extensionsRequired = ['EXT_texture_webp'];
doc.buffers[0].byteLength = cursor;
const json = Buffer.from(JSON.stringify(doc));
const header = Buffer.alloc(Math.ceil(json.length/4)*4,32);
json.copy(header);
const u32 = (...values) => {
  const bytes = Buffer.alloc(4*values.length);
  values.forEach((v,i)=>bytes.writeUInt32LE(v,4*i));
  return bytes;
};
const output = Buffer.concat([u32(0x46546c67,2,28+header.length+cursor,header.length,0x4e4f534a),
  header,u32(cursor,0x004e4942),...parts]);
validateModel(Uint8Array.from(output).buffer);
assert.ok(output.length<original.length);
writeFileSync(new URL('../plugins/models/prius-hybrid.glb',import.meta.url),output);
console.log('Verified',doc.images.length,'images,',output.length,'bytes',hash(output));
