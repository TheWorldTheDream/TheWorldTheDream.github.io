// Only write into the staged main Pages site. City releases stay independent.
import {createHash} from 'node:crypto';
import {existsSync,mkdirSync,readFileSync,renameSync,writeFileSync} from 'node:fs';
import {join,resolve,sep} from 'node:path';
import assert from 'node:assert/strict';
import {gzipSync} from 'node:zlib';
import {entryRegions} from '../../assets/city-catalog.js';
import {tours} from '../../plugins/builtin/tours.js';
import {createEnuProjection} from '../../sdk/theworld-three.mjs';
import {buildEntry} from './entry.mjs';

if (!process.argv[2]) throw Error('Pass a staging folder outside all city trees');
const out=resolve(process.argv[2]);
const json=p=>JSON.parse(readFileSync(p));
const catalog=json('catalog.json');
const indexFile=join(out,'index.json');
const index=existsSync(indexFile)?json(indexFile):{version:1,entries:{}};
assert.equal(index.version,1);
index.starts={};
let total=0;
for (const city of Object.keys(catalog.submodules)) {
  if (catalog.metros?.some(m=>m.id===city)) continue;
  const region=entryRegions(catalog,city)[0];
  if (!region) continue;
  assert.ok(out!==resolve(city) && !out.startsWith(resolve(city)+sep));
  try {
    const manifest=json(join(region.path,'manifest.json'));
    assert.equal(manifest.id,region.id);
    const enu=createEnuProjection(manifest.origin);
    const points=manifest.spawnPoints;
    const preset=tours[city];
    const centers=[];
    for (const key of ['overview','walk','drive']) {
      const point=preset?.[key] || points[key];
      if (!point) continue;
      const path=point.path || [[point.lon,point.lat]];
      for (const [lon,lat] of [path[0],path.at(-1)]) {
        if (Number.isFinite(lon) && Number.isFinite(lat)) centers.push(enu.wgs84ToLocal(lon,lat));
      }
    }
    const sections=buildEntry(manifest,centers,rel=>{
      const path=resolve(region.path,rel);
      assert.ok(path.startsWith(resolve(region.path)+sep) && path.endsWith('.glb'));
      return readFileSync(path);
    });
    const raw = Buffer.concat(sections.map(s=>s.data));
    assert.ok(raw.length<=768*1024);
    // One gzip member, independent GLBs. A streaming reader can parse the
    // first section without the road/water tail or an HTTP range round trip.
    const data = gzipSync(raw,{level:9});
    // Keep content addresses stable when macOS zlib writes OS=19 instead
    // of the Unix marker used by the Linux Pages build.
    data[9] = 3;
    const parts = sections.map(s=>s.data.length);
    const triangles = sections.reduce((n,s)=>n+s.triangles,0);
    if (total+data.length>8*1024*1024) break;
    const digest=createHash('sha256').update(data).digest('hex');
    mkdirSync(out,{recursive:true});
    writeFileSync(join(out,digest+'.bin'),data);
    index.starts[region.id]={buildId:manifest.buildId,digest,bytes:data.length,parts};
    total+=data.length;
    console.log(region.id,triangles,'triangles',parts.join('+'),'bytes',data.length,'gzip');
  } catch(error) {
    console.warn('Original only',region.id,error.message.slice(0,180));
  }
}
mkdirSync(out,{recursive:true});
writeFileSync(indexFile+'.tmp', JSON.stringify(index)+'\n');
renameSync(indexFile+'.tmp',indexFile);
console.log('Entry views:',Object.keys(index.starts).length,total,'bytes');
