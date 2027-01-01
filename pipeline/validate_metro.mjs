import { createHash } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { validateCityLandmarkOverlays } from './validate_city_landmarks.mjs';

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
  let registeredBuildingLandmarks = 0;
  const tallLandmarks = new Map();
  const districtLandmarkIds = new Set();
  for (const id of city.districts) {
    if (path.posix.dirname(id) !== city.id) fail('District outside metropolitan city');
    const slug = path.posix.basename(id);
    const district = readJson(path.join(cityDir, slug, 'manifest.json'));
    registeredLandmarks += district.stats.landmarksCount;
    registeredBuildingLandmarks += district.stats.landmarkBuildingsCount ?? district.stats.landmarksCount;
    const registry = readJson(path.join(cityDir, slug, district.layers.landmarks));
    for (const landmark of registry.landmarks || []) {
      districtLandmarkIds.add(landmark.id);
      if (landmark.tallBuildingRank === undefined) continue;
      if (!Number.isSafeInteger(landmark.tallBuildingRank) || tallLandmarks.has(landmark.tallBuildingRank)) {
        fail('Invalid or duplicate tall building rank ' + landmark.tallBuildingRank);
      }
      tallLandmarks.set(landmark.tallBuildingRank, { ...landmark, district: slug });
    }
    const override = city.districtLayers?.[id] || city.districtLayers?.[slug];
    for (const uri of Object.values(override?.buildings || {})) {
      if (uri) assets.add(path.posix.normalize(path.posix.join(slug, uri)));
    }
    for (const uri of [override?.airfield || district.layers.airfield, override?.roads]) {
      if (uri) assets.add(path.posix.normalize(path.posix.join(slug, uri)));
    }
  }
  const extraLandmarks = validateCityLandmarkOverlays(cityDir, city, inspectGlb);
  if ([...extraLandmarks.ids].some(id => districtLandmarkIds.has(id))) fail('City overlay duplicates a district landmark ID');
  for (const uri of extraLandmarks.assets) assets.add(uri);
  for (const landmark of extraLandmarks.tallLandmarks) {
    if (tallLandmarks.has(landmark.tallBuildingRank)) fail('Duplicate city overlay tall building rank');
    tallLandmarks.set(landmark.tallBuildingRank, landmark);
  }
  registeredLandmarks += extraLandmarks.landmarksCount;
  registeredBuildingLandmarks += extraLandmarks.landmarkBuildingsCount;
  if (new Set(city.districts).size !== city.districts.length || registeredLandmarks !== city.stats.landmarksCount) fail('Inconsistent metropolitan district/landmark count');
  if (city.stats.landmarkBuildingsCount !== undefined && registeredBuildingLandmarks !== city.stats.landmarkBuildingsCount) {
    fail('Inconsistent metropolitan building landmark count');
  }
  const inventoryPath = path.join(cityDir, city.tallBuildingInventory || 'tall-building-inventory.json');
  if (existsSync(inventoryPath)) {
    const inventory = readJson(inventoryPath);
    if (city.tallBuildingInventory && ledger.tallBuildingInventory?.sha256 !== createHash('sha256').update(readFileSync(inventoryPath)).digest('hex')) {
      fail('Tall building inventory SHA-256 mismatch');
    }
    const towers = inventory.buildings || [];
    const ranks = new Set(towers.map(t => t.rank));
    if (inventory.thresholdM !== 100 || inventory.count !== towers.length || ranks.size !== towers.length ||
        towers.some(t => !Number.isSafeInteger(t.rank) || !Number.isFinite(t.heightM) || t.heightM < 100 || !t.heightUrl || !t.sourceIds?.length)) {
      fail('Invalid 100m building inventory');
    }
    const normalizedId = id => String(id).split('/').pop();
    const unmodeled = [];
    for (const tower of towers) {
      const lm = tallLandmarks.get(tower.rank);
      const replaced = new Set((lm?.replacesOsmIds || []).map(normalizedId));
      if (!lm || lm.district !== tower.district || lm.countsTowardBuildingCoverage === false ||
          !Number.isFinite(lm.heightM) || lm.heightM < 98 ||
          !tower.sourceIds.some(id => replaced.has(normalizedId(id))) ||
          (tower.towerPartId && !replaced.has(normalizedId(tower.towerPartId)) && normalizedId(lm.towerPartId) !== normalizedId(tower.towerPartId))) {
        unmodeled.push(tower.name);
      }
    }
    if ([...tallLandmarks.keys()].some(rank => !ranks.has(rank))) fail('Registered tall building rank absent from source inventory');
    if (unmodeled.length) fail(`${unmodeled.length}/${towers.length} confirmed 100m+ buildings lack distinct valid LoD3: ${unmodeled.slice(0, 12).join(', ')}`);
    console.log(`    ✓ Tall building inventory: ${towers.length}/${towers.length} confirmed 100m+ buildings have distinct LoD3 models`);
  } else if (city.tallBuildingInventory) {
    fail('Missing declared 100m+ building inventory: ' + city.tallBuildingInventory);
  }
  if (city.tallBuildingLevelReview) {
    const reviewPath = path.join(cityDir, city.tallBuildingLevelReview);
    if (!existsSync(reviewPath) || ledger.tallBuildingLevelReview?.sha256 !== createHash('sha256').update(readFileSync(reviewPath)).digest('hex')) {
      fail('Level-only building review SHA-256 mismatch: ' + city.tallBuildingLevelReview);
    }
  }
  if (ledger.contextEncodingAudit?.file) {
    const encodingPath = path.join(cityDir, ledger.contextEncodingAudit.file);
    if (!existsSync(encodingPath) || createHash('sha256').update(readFileSync(encodingPath)).digest('hex') !== ledger.contextEncodingAudit.sha256) {
      fail('Context encoding audit SHA-256 mismatch');
    }
  }
  if (city.highRiseRefinement) {
    const reportPath = path.join(cityDir, city.highRiseRefinement);
    const report = readJson(reportPath);
    const sha = filename => createHash('sha256').update(readFileSync(filename)).digest('hex');
    if (report.schemaVersion !== 'theworld.high-rise-refinement/v1' || report.thresholdExclusiveM !== 100 ||
        ledger.highRiseRefinement?.sha256 !== sha(reportPath)) fail('Invalid high-rise refinement audit');
    const ids = new Set();
    const counts = {};
    const hashes = new Map();
    for (const entry of report.entries || []) {
      if (!entry.sourceId || ids.has(entry.sourceId) || !Number.isFinite(entry.sourceHeightM) || entry.sourceHeightM <= 100 ||
          !['refined','existing-landmark','podium-parent'].includes(entry.status)) fail('Invalid or duplicate high-rise source entry');
      ids.add(entry.sourceId);
      counts[entry.status] = (counts[entry.status] || 0) + 1;
      if (entry.status === 'podium-parent') continue;
      if (!entry.asset || !entry.sha256) fail('High-rise lacks model provenance: ' + entry.sourceId);
      const modelPath = path.join(cityDir, entry.asset);
      if (!hashes.has(modelPath)) hashes.set(modelPath, sha(modelPath));
      if (hashes.get(modelPath) !== entry.sha256) fail('High-rise asset hash mismatch: ' + entry.sourceId);
      if (entry.status === 'refined' && (!entry.profile?.kind || !entry.referenceUrls?.length || entry.modelHeightM <= 100)) {
        fail('Incomplete high-rise facade audit: ' + entry.sourceId);
      }
    }
    if (Object.entries(report.counts).some(([key, count]) => counts[key] !== count) ||
        counts.refined !== city.stats.refinedHighRiseCount) fail('High-rise refinement count mismatch');
    console.log(`    ✓ High-rise audit: ${counts.refined} refined footprints, ${counts['existing-landmark'] || 0} existing replacements, ${counts['podium-parent'] || 0} shared podium parents`);
  }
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
