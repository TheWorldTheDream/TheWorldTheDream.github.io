// Transport shared maps in sheets, keeping ordinary glTF sampler semantics.
// Each material gets its own bitmap, so mipmaps and tiled/negative UVs cannot
// bleed across atlas cells. Texture clones share one Three.js Source.
const materialPath = /(?:^|\/)materials\/(mat_[\w-]+\/(?:albedo|normal|orm|emissive)\.png)$/;

export function atlasCells(index, url) {
  const cells = new Map();
  if (index?.version !== 1 || !Array.isArray(index.sheets)) return cells;
  for (const item of index.sheets) {
    const {file,cell,columns,tiles} = item || {};
    if (!/^[a-z]+-[0-9a-f]{16}\.webp$/.test(file) || ![256,512].includes(cell) ||
        !Number.isSafeInteger(columns) || columns<1 || columns*cell>2048 || !Array.isArray(tiles) ||
        !tiles.length || Math.ceil(tiles.length/columns)*cell>2048 ||
        new Set(tiles).size!==tiles.length ||
        !tiles.every(k=>typeof k==='string' && ('materials/'+k).match(materialPath)?.[1]===k && !cells.has(k))) continue;
    const sheet = {url:new URL(file,url),cell,columns,tiles};
    for (let i=0;i<tiles.length;i++) cells.set(tiles[i], {sheet,i});
  }
  return cells;
}

export function createMaterialAtlas(THREE, manager, root, indexUrl, data) {
  if (!globalThis.createImageBitmap || !indexUrl || !manager?.addHandler) return;
  const pending = new Map(), originals = new Map();
  const fallback = new THREE.TextureLoader();
  const url = new URL(indexUrl, root);
  const index = data ? atlasCells(data,url) :
    fetch(url).then(r=>r.ok?r.json():null).then(value=>atlasCells(value,url)).catch(()=>new Map());
  const decode = {colorSpaceConversion:'none',premultiplyAlpha:'none'};
  let closed = false;
  async function unpack({url,cell,columns,tiles}) {
    const res = await fetch(url);
    if (!res.ok) throw Error('Material sheet unavailable');
    const bitmap = await createImageBitmap(await res.blob(),decode);
    try {
      if (bitmap.width!==cell*columns || bitmap.height!==cell*Math.ceil(tiles.length/columns)) throw Error('Incorrect sheet size');
      return await Promise.all(tiles.map(async (_,i)=>{
        const part = await createImageBitmap(bitmap,(i%columns)*cell,Math.floor(i/columns)*cell,cell,cell,decode);
        const source = new THREE.Texture(part);
        source.flipY = false;
        source.needsUpdate = true;
        return source;
      }));
    } finally {
      bitmap.close();
    }
  }
  async function loadAsync(address) {
    if (closed) throw Error('Material library closed');
    const key = String(address).match(materialPath)?.[1];
    if (!key) return fallback.loadAsync(address);
    const entry = (await index).get(key);
    if (closed) throw Error('Material library closed');
    if (entry && !closed) {
      const {sheet,i} = entry;
      if (!pending.has(sheet)) pending.set(sheet,unpack(sheet).catch(()=>null));
      const textures = await pending.get(sheet);
      if (closed) throw Error('Material library closed');
      if (textures && !closed) return textures[i].clone();
    }
    // A missing sheet should leave the original PNGs usable. Share the
    // fallback across every model referencing that same material.
    if (!originals.has(key)) originals.set(key,fallback.loadAsync(new URL('materials/'+key,root).href));
    return (await originals.get(key)).clone();
  }
  const handler = {
    loadAsync,
    load(address, onLoad, _onProgress, onError) {
      loadAsync(address).then(onLoad,onError);
    },
    dispose() {
      closed=true;
      manager.removeHandler(materialPath);
      for(const sheet of pending.values()) sheet.then(textures=>{
        for(const tex of textures || []) { tex.image.close();tex.dispose(); }
      });
      pending.clear();
      for (const source of originals.values()) source.then(texture=>texture.dispose(),()=>{});
      originals.clear();
    },
  };
  manager.addHandler(materialPath,handler);
  return handler;
}
