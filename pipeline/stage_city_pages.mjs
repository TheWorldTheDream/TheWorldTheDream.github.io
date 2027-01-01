#!/usr/bin/env node
// Publish the city-level Viewer dependency graph, leaving source, audit and
// standalone district-only layers in their original Git repository.
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { parseArgs } from 'node:util';
import { pathToFileURL } from 'node:url';
import { MESHOPT, packCityContext } from './pack_city_context.mjs';
import { packCityIndices } from './pack_city_indices.mjs';

const PAGE_LIMIT = 1_000_000_000;
const readJson = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const jsonText = value => JSON.stringify(value, null, 2) + '\n';

function glbReferences(file) {
  const fd = fs.openSync(file, 'r');
  try {
    const header = Buffer.alloc(20);
    if (fs.readSync(fd, header, 0, header.length, 0) !== header.length ||
        header.readUInt32LE(0) !== 0x46546c67 || header.readUInt32LE(16) !== 0x4e4f534a) {
      throw new Error(`Invalid GLB header: ${file}`);
    }
    const length = header.readUInt32LE(12);
    const json = Buffer.alloc(length);
    if (fs.readSync(fd, json, 0, length, 20) !== length) throw new Error(`Truncated GLB: ${file}`);
    const data = JSON.parse(json.toString('utf8'));
    return [...(data.images || []), ...(data.buffers || [])].map(item => item.uri)
      .filter(uri => uri && !uri.startsWith('data:'));
  } finally {
    fs.closeSync(fd);
  }
}

export function planCityPages(cityRoot, sourceCommit, { compressContext = false } = {}) {
  const root = path.resolve(cityRoot);
  const metroPath = path.join(root, 'metro.json');
  const metro = fs.existsSync(metroPath) ? readJson(metroPath) : null;
  const indexPath = path.join(root, 'index.json');
  const index = fs.existsSync(indexPath) ? readJson(indexPath) : null;
  const districtManifests = fs.readdirSync(root, { withFileTypes: true })
    .filter(entry => entry.isDirectory() && fs.existsSync(path.join(root, entry.name, 'manifest.json')))
    .map(entry => readJson(path.join(root, entry.name, 'manifest.json')));
  const cityId = metro?.id || index?.id || districtManifests[0]?.id?.split('/').slice(0, 4).join('/');
  if (!cityId || cityId.split('/').length !== 4) throw new Error(`Missing city ID in ${root}`);
  const files = new Map();
  const candidates = new Set();
  const context = new Set();

  function include(base, reference, data) {
    if (!reference) return;
    const absolute = path.resolve(base, reference);
    const relative = path.relative(root, absolute);
    if (!relative || relative.startsWith('..' + path.sep) || path.isAbsolute(relative)) {
      throw new Error(`Asset outside city repository: ${reference} (${base})`);
    }
    if (!fs.statSync(absolute).isFile()) throw new Error(`Missing city asset: ${absolute}`);
    const key = relative.split(path.sep).join('/');
    if (files.has(key) && data === undefined) return;
    files.set(key, { absolute, data, bytes: data === undefined ? fs.statSync(absolute).size : Buffer.byteLength(data) });
    if (key.endsWith('.glb')) {
      for (const uri of glbReferences(absolute)) {
        // The portal's LoadingManager resolves canonical shared PBR textures
        // against its /materials/ directory, even for project Pages URLs.
        if (/(?:^|\/)materials\//.test(uri)) continue;
        if (/^(?:[a-z]+:|\/)/i.test(uri)) throw new Error(`External GLB dependency: ${key} -> ${uri}`);
        include(path.dirname(absolute), decodeURIComponent(uri));
      }
    }
  }

  function surfaceLayers(base, layers, metroContext = false) {
    function add(ref) {
      include(base, ref);
      if (metroContext && ref?.endsWith('.glb')) {
        const key = path.relative(root, path.resolve(base, ref)).split(path.sep).join('/');
        if (key.startsWith('metro/') && !key.startsWith('metro/overlays/')) context.add(key);
      }
    }
    for (const kind of ['terrain', 'buildings']) {
      for (const ref of Object.values(layers[kind] || {})) add(ref);
    }
    for (const kind of ['water', 'roads']) add(layers[kind]);
    for (const kind of ['ambientPaths', 'roadNetwork', 'airfield', 'airfieldNetwork', 'siteSurface']) include(base, layers[kind]);
  }

  function landmarks(base, registryPath, shipDossiers = false) {
    if (!registryPath) return;
    include(base, registryPath);
    for (const landmark of readJson(path.join(base, registryPath)).landmarks || []) {
      include(base, landmark.file);
      // Public dossiers bind the exact source bytes on work overlays.
      if (!shipDossiers && landmark.file?.endsWith('.glb')) {
        candidates.add(path.relative(root, path.resolve(base, landmark.file)).split(path.sep).join('/'));
      }
    }
  }

  function districtDirectory(id) {
    if (!id.startsWith(cityId + '/')) throw new Error(`District ${id} is outside ${cityId}`);
    return path.join(root, id.slice(cityId.length + 1));
  }

  if (metro) {
    include(root, 'metro.json');
    for (const tile of metro.contextTiles || [metro]) surfaceLayers(root, tile.layers, true);
    for (const id of metro.districts || []) {
      const base = districtDirectory(id);
      const manifest = readJson(path.join(base, 'manifest.json'));
      const override = metro.districtLayers?.[id] || metro.districtLayers?.[path.basename(base)];
      const buildings = {
        ...(metro.streaming ? { low: override?.buildings?.low || manifest.layers.buildings?.low } : {}),
        mid: override?.buildings?.mid || manifest.layers.buildings?.mid,
      };
      const layers = { buildings, landmarks: manifest.layers.landmarks };
      for (const key of ['airfield', 'airfieldNetwork']) {
        const ref = override?.[key] || manifest.layers[key];
        if (ref) layers[key] = ref;
      }
      for (const key of ['roads', 'ambientPaths', 'roadNetwork']) {
        if (override?.[key]) layers[key] = override[key];
      }
      surfaceLayers(base, layers, true);
      landmarks(base, layers.landmarks);
      // The published manifest describes the city overlay actually provided.
      // Standalone district terrain and ordinary roads are supplied by the metro tiles.
      // Explicit transport overlays (e.g. an airport) retain their owned layers.
      include(base, 'manifest.json', jsonText({ ...manifest, layers }));
    }
    for (const overlay of metro.landmarkOverlays || []) {
      const base = districtDirectory(overlay.id);
      surfaceLayers(base, { buildings: overlay.layers.buildings, siteSurface: overlay.layers.siteSurface });
      landmarks(base, overlay.layers.landmarks, true);
      include(base, 'overlay.json');
      if (overlay.layers.buildingProvenance) {
        include(base, overlay.layers.buildingProvenance);
        const provenance = readJson(path.join(base, overlay.layers.buildingProvenance));
        for (const entry of provenance.landmarks || []) include(base, entry.recordFile);
      }
      if (overlay.layers.siteSurfaceProvenance) include(base, overlay.layers.siteSurfaceProvenance);
      if (overlay.refinement?.tallBuildingInventory) include(base, overlay.refinement.tallBuildingInventory);
      for (const site of overlay.siteSurfaces || []) {
        if (site.sourceModelFile) include(base, site.sourceModelFile);
        if (site.sourceDossier) include(base, site.sourceDossier);
      }
    }
  } else {
    const districts = districtManifests;
    if (!districts.length) throw new Error(`No ready districts in ${cityId}`);
    for (const region of districts) {
      const base = districtDirectory(region.id);
      const manifest = readJson(path.join(base, 'manifest.json'));
      const { buildingProvenance, ...layers } = manifest.layers;
      surfaceLayers(base, layers);
      landmarks(base, layers.landmarks);
      include(base, 'manifest.json', jsonText({ ...manifest, layers }));
    }
  }

  // Keep city source attribution available to consumers of the static assets.
  for (const entry of fs.readdirSync(root, { withFileTypes: true })) {
    if (entry.isFile() && /^(LICENSE|ATTRIBUTION)(?:\.|-|$)/i.test(entry.name)) include(root, entry.name);
  }

  const escapeHtml = value => String(value).replace(/[&<>"']/g, s => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[s]);
  const name = escapeHtml(metro?.name || index?.name || cityId.split('/').at(-1));
  const viewer = `https://theworldthedream.github.io/viewer.html?region=${encodeURIComponent(cityId)}&amp;lod=high&amp;mode=map`;
  const landing = `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${name} · TheWorld</title><style>body{font:16px system-ui;margin:12vh auto;max-width:38rem;padding:1.5rem;color:#182724}a{color:#16764e}</style><h1>${name}</h1><p><a href="${viewer}">打开三维城市地图 ↗</a></p><p><a href="https://theworldthedream.github.io/">TheWorld</a></p></html>\n`;
  files.set('index.html', { data: landing, bytes: Buffer.byteLength(landing) });
  const sourceBytes = [...files.values()].reduce((total, file) => total + file.bytes, 0);
  let assetBytes = sourceBytes;
  function pack(keys, encode) {
    const before = assetBytes;
    let count = 0;
    for (const key of keys) {
      const file = files.get(key);
      const data = encode(fs.readFileSync(file.absolute));
      if (data.length >= file.bytes) continue;
      assetBytes -= file.bytes - data.length;
      files.set(key, { absolute: file.absolute, data, bytes: data.length });
      count++;
    }
    return count ? { files:count, savedBytes:before - assetBytes } : null;
  }

  // Try ordinary glTF first. Only require a decoder if the city still
  // exceeds the Pages budget. Keep exact landmark binaries where possible.
  const overLimit = () => assetBytes > PAGE_LIMIT - 4096;
  let compactIndices, compressed;
  if (!compressContext && overLimit()) compactIndices = pack(candidates, packCityIndices);
  if (compressContext || overLimit()) {
    if (compactIndices) {
      for (const key of candidates) {
        const file = files.get(key);
        if (file.data) files.set(key, { absolute:file.absolute, bytes:fs.statSync(file.absolute).size });
      }
      compactIndices = null;
      assetBytes = sourceBytes;
    }
    compressed = pack(context, packCityContext);
    if (overLimit()) compactIndices = pack(candidates, packCityIndices);
  }
  const release = { schemaVersion: 'theworld.city-pages/v1', cityId, sourceCommit,
    assetCount: files.size, assetBytes, cityLevelOnly: true };
  if (compactIndices) release.compactIndices = compactIndices;
  if (compressed) release.contextCompression = { extension:MESHOPT, lossless:true, ...compressed };
  const releaseText = jsonText(release);
  files.set('release.json', { data: releaseText, bytes: Buffer.byteLength(releaseText) });
  const totalBytes = assetBytes + Buffer.byteLength(releaseText);
  if (totalBytes > PAGE_LIMIT) throw new Error(`${cityId}: ${totalBytes} bytes exceeds the 1 GB GitHub Pages limit`);
  return { files, release, totalBytes };
}

export function stageCityPages(plan, output) {
  fs.mkdirSync(output, { recursive: true });
  if (fs.readdirSync(output).length) throw new Error(`Output directory must be empty: ${output}`);
  for (const [relative, file] of plan.files) {
    const destination = path.join(output, relative);
    fs.mkdirSync(path.dirname(destination), { recursive: true });
    if (file.data === undefined) fs.copyFileSync(file.absolute, destination);
    else fs.writeFileSync(destination, file.data);
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const { values } = parseArgs({ options: {
    'city-root': { type: 'string', default: '.' }, output: { type: 'string' },
    commit: { type: 'string' }, report: { type: 'boolean' }, 'compress-context': { type: 'boolean' },
  } });
  if (!values.report && !values.output) throw new Error('Specify --output or --report');
  const commit = values.commit || execFileSync('git', ['-C', values['city-root'], 'rev-parse', 'HEAD'], { encoding: 'utf8' }).trim();
  const plan = planCityPages(values['city-root'], commit, { compressContext:values['compress-context'] });
  console.log(JSON.stringify({ ...plan.release, publishedBytes: plan.totalBytes, publishedMB: +(plan.totalBytes / 1e6).toFixed(1) }, null, 2));
  if (!values.report) stageCityPages(plan, values.output);
}
