import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, mkdirSync, writeFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {validateCityLandmarkOverlays} from '../pipeline/validate_city_landmarks.mjs';

function fixture(t) {
  const root = mkdtempSync(path.join(tmpdir(), 'city-overlay-test-'));
  t.after(() => rmSync(root, {recursive: true, force: true}));
  const save = (file, data) => {
    const target = path.join(root, file);
    mkdirSync(path.dirname(target), {recursive: true});
    writeFileSync(target, JSON.stringify(data));
  };
  const bytes = Buffer.from('unit-test-placeholder');
  const digest = createHash('sha256').update(bytes).digest('hex');
  mkdirSync(path.join(root, 'yuhang/landmarks'), {recursive: true});
  writeFileSync(path.join(root, 'yuhang/landmarks/example.glb'), bytes);
  const lm = {id: 'example', name: 'Test source volume', file: 'landmarks/example.glb', author: 'test',
    license: 'MIT', qualityTier: 'procedural-footprint', lon: 120, lat: 30, baseAltM: 5, replacesOsmIds: ['way/123']};
  const id = 'asia/china/zhejiang/hangzhou/yuhang';
  const overlay = {schemaVersion: 'theworld.landmark-overlay/v1', id, status: 'in-progress',
    bounds: [119.7, 30.1, 120.15, 30.5], origin: {lon: 119.92, lat: 30.3, altM: 0},
    layers: {landmarks: 'landmarks/registry.json', buildingProvenance: 'building/index.json', buildings: {}},
    stats: {buildingsCount: 7895, landmarksCount: 1, landmarkBuildingsCount: 1,
      recentPhotoVerifiedLandmarksCount: 0, recentPhotoVerifiedBuildingCount: 0,
      legacyPhotoAuditPendingCount: 0, proceduralLandmarksCount: 1},
    refinement: {targetRatio: .1, denominatorBuildingPolygonParts: 7895, incomplete: true, status: 'in-progress'}};
  save('yuhang/landmarks/registry.json', {schemaVersion: 'theworld.landmarks/v1', regionId: id, landmarks: [lm]});
  save('yuhang/building/index.json', {regionId: id, landmarks: [{slug: 'example', sha256: digest,
    qualityStatus: 'procedural', recordFile: 'building/example.json'}]});
  save('yuhang/building/example.json', {modelArtifact: {sha256: digest}, qualityStatus: 'procedural',
    architecturalAudit: {recentPhotoVerified: false}});
  save('building-coverage-report.json', {focusAreaSourceCoverage: {yuhang: {retainedScenePolygonPartsWithThisMembership: 7895}}});
  const city = {id: 'asia/china/zhejiang/hangzhou', districts: [], landmarkOverlays: [overlay]};
  // Geometry parsing is covered by the real asset gate; these tests isolate
  // quota/evidence decisions using a deliberately non-GLB placeholder.
  const inspect = () => ({bytes: bytes.length, triangles: 6000, primitives: 1});
  return {root, save, city, overlay, lm, inspect, digest};
}

test('city context can remain explicitly in progress without giving procedural models refinement credit', t => {
  const f = fixture(t);
  const result = validateCityLandmarkOverlays(f.root, f.city, f.inspect);
  assert.equal(result.landmarksCount, 1);
  assert.equal(result.verifiedBuildings, 0);
});

test('the corridor cannot replace the full Yuhang denominator', t => {
  const f = fixture(t);
  f.overlay.stats.buildingsCount = 874;
  f.overlay.refinement.denominatorBuildingPolygonParts = 874;
  assert.throws(() => validateCityLandmarkOverlays(f.root, f.city, f.inspect), /full OSM inventory at 10%/);
});

test('a city overlay cannot claim its 10% target is complete before the independent buildings are verified', t => {
  const f = fixture(t);
  f.overlay.refinement = {...f.overlay.refinement, incomplete: false, status: 'complete'};
  assert.throws(() => validateCityLandmarkOverlays(f.root, f.city, f.inspect), /claims completion below/);
});

test('a photo-reviewed label cannot promote unreviewed geometry into a detailed model', t => {
  const f = fixture(t);
  f.lm.qualityTier = 'photo-reviewed';
  f.save('yuhang/landmarks/registry.json', {schemaVersion: 'theworld.landmarks/v1', regionId: f.overlay.id, landmarks: [f.lm]});
  assert.throws(() => validateCityLandmarkOverlays(f.root, f.city, f.inspect), /Stale city landmark quality|exterior camera evidence/);
});

function plannedTower(t, change = () => {}) {
  const f = fixture(t);
  const {lm, overlay, digest, save} = f;
  const sourceUrl = 'https://example.org/plan';
  const heightUrl = 'https://example.org/height';
  const plan = {
    sourceType: 'dimensioned-site-plan', sourcePartId: 'site/A', sourceUrl,
    alignment: 'Measured axes', footprintAccuracy: 'Plan approximation',
    sourceFootprint: {type: 'Polygon', coordinates: [[
      [119.9998,30.2998], [120.0002,30.2998], [120.0002,30.3002], [119.9998,30.3002], [119.9998,30.2998],
    ]]},
  };
  const audit = {
    recentPhotoVerified: true, photoReviewDate: '2027-01-01', architecturalHeightM: 320,
    photoReviewedSha256: digest, keyFeaturesVerified: ['crown'], referenceSources: [sourceUrl],
    heightStatus: 'documented', heightSource: heightUrl, siteRegistration: plan,
    photoReferences: [{sourceType: 'camera-photo', viewType: 'ground', descriptionUrl: 'https://example.org/photo',
      captureDate: '2026-09-04', dateEvidence: 'EXIF', observation: 'Crown', viewHeightEvidence: 'Street level'}],
  };
  Object.assign(lm, {lat: 30.3, independentBuildingId: 'site/A', towerPartId: 'site/A', tallBuildingRank: 1, heightM: 320,
    qualityTier: 'photo-reviewed', replacesOsmIds: [], cutoutRadiusM: .25, sitePlan: plan});
  const tower = {name: 'A', landmarkId: lm.id, sitePlan: plan, rank: 1, heightM: 320, sourceIds: [], heightUrl};
  change({lm, audit, plan, tower});
  Object.assign(overlay.stats, {proceduralLandmarksCount: 0, recentPhotoVerifiedLandmarksCount: 1,
    recentPhotoVerifiedBuildingCount: 1});
  overlay.refinement.tallBuildingInventory = 'building/tall-building-inventory.json';
  const regionId = overlay.id;
  const qualityStatus = 'verified-recent';
  save('yuhang/landmarks/registry.json', {schemaVersion: 'theworld.landmarks/v1', regionId, landmarks: [lm]});
  save('yuhang/building/index.json', {regionId, landmarks: [{slug: lm.id, sha256: digest,
    qualityStatus, recordFile: 'building/example.json'}]});
  save('yuhang/building/example.json', {modelArtifact: {sha256: digest}, qualityStatus, architecturalAudit: audit});
  save('yuhang/building/tall-building-inventory.json', {thresholdM: 100, count: 1, buildings: [tower]});
  return () => validateCityLandmarkOverlays(f.root, f.city,
    () => ({...f.inspect(), triangles: 27000}), new Date('2027-01-01T12:00:00Z'));
}

test('a reviewed independent tower can have a registered plan before a mapped building exists', t => {
  const result = plannedTower(t)();
  assert.equal(result.verifiedBuildings, 1);
  assert.equal(result.tallLandmarks[0].independentBuildingId, 'site/A');
});

test('a plan without a matching position, source, dossier or part never certifies a tower', t => {
  for (const change of [
    ({lm}) => { lm.lon += .003; },
    ({audit}) => { audit.siteRegistration = undefined; },
    ({plan}) => { plan.sourceFootprint.coordinates[0].pop(); },
    ({plan}) => { plan.sourcePartId = 'site/B'; },
    ({plan}) => { plan.sourceType = 'parcel'; },
    ({tower}) => { tower.sourceIds = ['way/123']; },
    ({lm}) => { lm.replacesOsmIds = ['way/123']; },
  ]) assert.throws(plannedTower(t, change), /lacks its distinct verified model/);
});
