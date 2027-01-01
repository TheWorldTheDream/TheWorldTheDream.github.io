// Inspect exactly what each independent Pages site would publish, not exports
// and other GLBs that only exist in the authoring repository.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {planCityPages} from './stage_city_pages.mjs';

const catalog = JSON.parse(readFileSync('catalog.json'));
const hashes = new Map(), buffers = new Map(), layers = {}, usage = new Map(), cities = {};
const add = (map, key, value) => {
  if (!map.has(key)) map.set(key,[]);
  map.get(key).push(value);
};
function tally(obj, bytes) {
  obj.files++;
  obj.bytes+=bytes;
}
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
for (const [id, repo] of Object.entries(catalog.submodules)) {
  const city = id.split('/').pop();
  cities[city] = {files:0,bytes:0};
  const {files} = planCityPages(id,repo.commit);
  for (const [path,ref] of files) {
    if (!path.endsWith('.glb')) continue;
    const bytes = readFileSync(ref.absolute);
    const layer = path.split('/').at(-2);
    const name = layer==='buildings' || layer==='terrain' ? layer+'/'+path.split('/').at(-1) : layer;
    tally(layers[name]??={files:0,bytes:0},bytes.length);
    tally(cities[city],bytes.length);
    const source={city,path,bytes:bytes.length};
    add(hashes,sha(bytes),source);
    const end=20+bytes.readUInt32LE(12);
    if (end+8<bytes.length) add(buffers,sha(bytes.subarray(end+8)),{...source,bytes:bytes.length-end-8});
    const gltf=JSON.parse(bytes.subarray(20,end));
    for(const image of gltf.images || []) {
      const name=image.uri?.match(/materials\/(mat_[\w-]+)\//)?.[1];
      if(name && image.uri.endsWith('/albedo.png')) add(usage,name,{city,layer});
    }
  }
}
function duplicates(groups) {
  const repeated = [...groups.values()].filter(rows => rows.length>1);
  const shared = repeated.filter(rows => new Set(rows.map(r=>r.city)).size>1);
  return {unique:groups.size, repeated:repeated.length, shared:shared.length,
    sharedCopies:shared.reduce((n,rows)=>n+rows.length,0),
    redundantBytesAcrossCities:shared.reduce((n,rows)=>n+(new Set(rows.map(r=>r.city)).size-1)*rows[0].bytes,0),
    examples:shared.slice(0,4).map(rows=>rows.slice(0,3))};
}
const sum = field => Object.values(cities).reduce((n,city)=>n+city[field],0);
const textures=Object.fromEntries([...usage.entries()].map(([name,list])=>[name,
  {cities:new Set(list.map(v=>v.city)).size, files:list.length,
    mid:list.filter(v=>v.layer==='buildings').length, roads:list.filter(v=>v.layer==='roads').length}]));
console.log(JSON.stringify({total:{files:sum('files'),bytes:sum('bytes')}, files:duplicates(hashes),binaryChunks:duplicates(buffers),layers,cities,textures},null,2));
