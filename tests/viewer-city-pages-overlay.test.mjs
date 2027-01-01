import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { planCityPages } from '../pipeline/stage_city_pages.mjs';

test('Pages ships city work layers, their shared surfaces, and model evidence', t => {
  const root = mkdtempSync(path.join(tmpdir(), 'city-pages-overlay-'));
  t.after(() => rmSync(root, {recursive: true, force: true}));
  const expected = new Set();
  function save(name, record) {
    const file = path.join(root, name);
    mkdirSync(path.dirname(file), {recursive: true});
    expected.add(name);
    if (name.endsWith('.glb')) {
      const buffer = Buffer.alloc(24);
      buffer.write('glTF');
      buffer.writeUInt32LE(2, 4);
      buffer.writeUInt32LE(buffer.length, 8);
      buffer.writeUInt32LE(4, 12);
      buffer.write('JSON{}  ', 16);
      writeFileSync(file, buffer);
    } else writeFileSync(file, JSON.stringify(record));
  }
  const id = 'asia/china/zhejiang/hangzhou';
  const overlay = {
    id: id + '/yuhang',
    layers: {
      buildings: {low: '../metro/low.glb', mid: '../metro/mid.glb'},
      siteSurface: '../metro/surface.glb', siteSurfaceProvenance: 'surface.json',
      landmarks: 'landmarks/registry.json', buildingProvenance: 'building/index.json',
    },
    refinement: {tallBuildingInventory: 'building/towers.json'},
    siteSurfaces: [{sourceModelFile: 'site/source.glb', sourceDossier: 'site/source.json'}],
  };
  save('metro.json', {id, districts: [], contextTiles: [], landmarkOverlays: [overlay]});
  save('yuhang/overlay.json', overlay);
  save('yuhang/landmarks/registry.json', {landmarks: [{file: 'landmarks/a.glb'}]});
  save('yuhang/building/index.json', {landmarks: [{recordFile: 'building/a.json'}]});
  for (const name of ['metro/low.glb', 'metro/mid.glb', 'metro/surface.glb', 'yuhang/site/source.glb',
    'yuhang/landmarks/a.glb', 'yuhang/building/towers.json', 'yuhang/building/a.json',
    'yuhang/surface.json', 'yuhang/site/source.json']) save(name, {});
  writeFileSync(path.join(root, 'private-input.json'), '{}');
  const plan = planCityPages(root, 'fixture');
  assert.deepEqual(new Set(plan.files.keys()), new Set([...expected, 'index.html', 'release.json']));
  assert.equal(plan.release.cityLevelOnly, true);
  assert.equal(plan.release.cityId, id);
});
