// Build into the temporary portal only. Keep the SDK, plugins and the local
// development entry independently importable. No network dependency at runtime.
import { build } from 'esbuild';
import {readFileSync,writeFileSync,mkdirSync,lstatSync,realpathSync} from 'node:fs';
import {dirname,resolve,relative,sep} from 'node:path';
import {gzipSync} from 'node:zlib';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';

if (!process.argv[2]) throw Error('Pass the staged portal directory');
const out=realpathSync(process.argv[2]);
assert.notEqual(out,realpathSync('.'));
for (const name of ['viewer.html','index.html']) assert.ok(lstatSync(resolve(out,name)).isFile());
mkdirSync(resolve(out,'assets'),{recursive:true});
assert.equal(realpathSync(resolve(out,'assets')),resolve(out,'assets'));
const relativeAsset=path=>{
  const rel=relative(resolve('assets'),path).split(sep).join('/');
  return rel.startsWith('.')?rel:'./'+rel;
};
// Ship the two tiny directories with the matching script. A slow index
// request must not make the viewer miss the smaller first frame.
const directory = name=>JSON.parse(readFileSync(resolve(out,'assets',name,'index.json'),'utf8'));
const result=await build({
  entryPoints:['assets/viewer.js'], bundle:true, format:'esm', platform:'browser', target:'es2022',
  minify:true, keepNames:true, legalComments:'inline', write:false, metafile:true,
  define:{
    __THEWORLD_INDEXES__:JSON.stringify({geometry:directory('geometry'),atlases:directory('atlases')}),
    // This import-free host script and its handshake must match the viewer.
    // No third-party plugin code is bundled or run on the main thread.
    __THEWORLD_WORKER_SOURCE__:JSON.stringify(readFileSync('sdk/theworld-plugin-worker.mjs','utf8')),
  },
  plugins:[{
    name:'viewer-paths',
    setup(builder) {
      // Keep the large stable renderer files cacheable across app releases.
      builder.onResolve({filter:/\/(?:three\.(?:core|webgpu|tsl)\.js|meshopt_decoder(?:_reference)?\.mjs)$/},args=>({
        path:relativeAsset(resolve(args.resolveDir,args.path)), external:true,
      }));
      // A worker, WASM or model URL is relative to the file that declares it.
      builder.onLoad({filter:/\.[cm]?js$/},({path})=>{
        const source=readFileSync(path,'utf8');
        const contents=source.replace(/new URL\(\s*(['"])(\.{1,2}\/[^'"]+)\1\s*,\s*import\.meta\.url\s*\)/g,
          (_,q,file)=>'new URL('+JSON.stringify(relativeAsset(resolve(dirname(path),file)))+',import.meta.url)');
        return {contents};
      });
    },
  }],
});
const bytes=result.outputFiles[0].contents;
const file='viewer-'+createHash('sha256').update(bytes).digest('hex').slice(0,16)+'.js';
const imports=Object.values(result.metafile.outputs)[0].imports;
assert.ok(imports.every(item=>/^\.\.\/vendor\/(?:three\/three\.(core|tsl|webgpu)\.js|meshoptimizer\/meshopt_decoder(?:_reference)?\.mjs)$/.test(item.path)));
const entry='./assets/'+file;
const update=(name,transform)=>{
  const path=resolve(out,name);
  const text=transform(readFileSync(path,'utf8')).replace(/\.\/assets\/viewer\.js\?v=\d+/g,entry);
  assert.ok(text.includes(entry),'Missing viewer reference in '+name);
  writeFileSync(path,text);
};
writeFileSync(resolve(out,entry),bytes);
update('viewer.html',text=>text.replace(/^\s*<link rel="modulepreload" href="(?!\.\/vendor\/three\/three\.)[^"]+" \/>\n/gm,''));
update('index.html',text=>text);
console.log(Object.keys(result.metafile.inputs).length,'modules ->',entry,bytes.length,'bytes',gzipSync(bytes).length,'gzip');
