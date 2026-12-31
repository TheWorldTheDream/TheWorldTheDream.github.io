import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import path from 'node:path';

const readJson = filename => JSON.parse(readFileSync(filename, 'utf8'));
const area = ([w, s, e, n]) => (e - w) * (n - s);
const overlapArea = (a, b) =>
  Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) *
  Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));

export function validateMetro(cityDir, inspectGlb) {
  const fail = reason => { throw new Error(reason); };
  const city = readJson(path.join(cityDir, 'metro.json'));
  const ledger = readJson(path.join(cityDir, city.provenance));
  if (city.schemaVersion !== 'theworld.metro/v1' || ledger.schemaVersion !== 'theworld.metro-provenance/v1') {
    fail('Invalid metropolitan manifest or provenance schema');
  }
  if (!city.contextTiles?.length || !city.districts?.length || !city.attribution?.length) fail('Incomplete metropolitan manifest');
  const tiles = city.contextTiles;
  const expectedArea = area(city.bounds);
  const tolerance = Math.max(1e-10, expectedArea * 1e-7);
  if (tiles.some(t => !t.bounds.every(Number.isFinite) || area(t.bounds) <= 0 ||
      Math.abs(overlapArea(t.bounds, city.bounds) - area(t.bounds)) > tolerance)) fail('Invalid metropolitan tile extent');
  if (Math.abs(tiles.reduce((n, t) => n + area(t.bounds), 0) - expectedArea) > tolerance) fail('Tiles do not cover the metropolitan extent');
  for (let i = 0; i < tiles.length; i++) {
    for (let j = i + 1; j < tiles.length; j++) {
      if (overlapArea(tiles[i].bounds, tiles[j].bounds) > tolerance) fail('Overlapping metropolitan tile extents');
    }
  }
  const assets = new Set();
  for (const tile of tiles) {
    const l = tile.layers;
    for (const uri of [l.terrain.low, l.terrain.mid, l.roads, l.water, l.buildings.low, l.buildings.mid]) {
      if (uri) assets.add(uri);
    }
  }
  let registeredLandmarks = 0;
  for (const id of city.districts) {
    if (path.posix.dirname(id) !== city.id) fail('District outside metropolitan city');
    const slug = path.posix.basename(id);
    const district = readJson(path.join(cityDir, slug, 'manifest.json'));
    registeredLandmarks += district.stats.landmarksCount;
    const override = city.districtLayers?.[id] || city.districtLayers?.[slug];
    for (const uri of Object.values(override?.buildings || {})) {
      if (uri) assets.add(path.posix.normalize(path.posix.join(slug, uri)));
    }
  }
  if (new Set(city.districts).size !== city.districts.length || registeredLandmarks !== city.stats.landmarksCount) fail('Inconsistent metropolitan district/landmark count');
  if (tiles.reduce((n, t) => n + t.stats.buildingsCount, 0) !== city.stats.buildingsCount ||
      tiles.reduce((n, t) => n + t.stats.contextBuildingsCount, 0) !== city.stats.contextBuildingsCount ||
      city.stats.contextBuildingsCount + city.stats.districtFootprints !== city.stats.buildingsCount) fail('Inconsistent metropolitan building counts');
  for (const uri of assets) {
    const record = ledger.artifacts?.[uri];
    if (!record) fail('Missing metropolitan provenance record: ' + uri);
    const file = path.join(cityDir, uri);
    const info = inspectGlb(file);
    if (info.bytes !== record.bytes ||
        createHash('sha256').update(readFileSync(file)).digest('hex') !== record.sha256) fail('Metropolitan artifact mismatch: ' + uri);
  }
  for (const name of ['tileset.json', 'tileset-low.json', 'engine-manifest.json']) {
    const data = readJson(path.join(cityDir, 'metro', name));
    if (name.startsWith('tileset') && (data.asset?.version !== '1.1' || data.root?.transform?.length !== 16)) fail('Invalid metropolitan tileset: ' + name);
    if (name === 'engine-manifest.json' && data.schemaVersion !== 'theworld.metro-engine-export/v1') fail('Invalid metropolitan engine manifest');
  }
  console.log('    ✓ Metropolitan scene: ' + tiles.length + ' continuous tiles, ' + city.stats.buildingsCount +
    ' footprints, ' + registeredLandmarks + ' landmarks, ' + assets.size + ' SHA-256 verified GLBs');
}
