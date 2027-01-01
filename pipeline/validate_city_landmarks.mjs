import {createHash} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import {readFileSync} from 'node:fs';
import path from 'node:path';
import {qualityStatus, reviewedPhotoSet} from './photo_quality.mjs';

const read = file => JSON.parse(readFileSync(file, 'utf8'));
const sha = file => createHash('sha256').update(readFileSync(file)).digest('hex');
const isBuilding = lm => lm.countsTowardBuildingCoverage !== false &&
  !['bridge', 'ship', 'vessel', 'sculpture', 'archaeological-site', 'terrain'].includes(lm.category);

function localFile(root, relative) {
  if (typeof relative !== 'string' || !relative || path.isAbsolute(relative)) throw Error('Invalid overlay asset path');
  const file = path.resolve(root, relative);
  const inside = path.relative(path.resolve(root), file);
  if (inside.startsWith('..' + path.sep) || path.isAbsolute(inside)) throw Error('Overlay asset outside city');
  return file;
}

// New station towers may have a dated, dimensioned public plan but no
// independent OSM building yet. A land-use polygon is never a replacement.
// Bind the same independent outline in the inventory, registry and dossier.
function validatesPlan(lm, row, audit, bounds) {
  const site = row.sitePlan;
  if (site?.sourceType !== 'dimensioned-site-plan' || lm.replacesOsmIds?.length ||
      row.sourceIds?.length || !isDeepStrictEqual(lm.sitePlan, site) ||
      !isDeepStrictEqual(audit.siteRegistration, site) || !site.sourcePartId ||
      !site.sourceUrl?.startsWith('https://') || !audit.referenceSources?.includes(site.sourceUrl) ||
      !site.alignment || !site.footprintAccuracy || lm.towerPartId !== site.sourcePartId ||
      lm.independentBuildingId !== site.sourcePartId || audit.heightSource !== row.heightUrl ||
      audit.heightStatus !== 'documented' || site.sourceFootprint?.type !== 'Polygon' ||
      site.sourceFootprint.coordinates?.length !== 1) return false;
  const [ring] = site.sourceFootprint.coordinates;
  if (!Array.isArray(ring) || ring.length < 4 || !isDeepStrictEqual(ring[0], ring.at(-1))) return false;
  const [w, s, e, n] = bounds;
  if (!ring.every(p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite) &&
      p[0] >= w && p[0] <= e && p[1] >= s && p[1] <= n)) return false;
  const local = ring.map(([x, y]) => [(x-lm.lon)*111320*Math.cos(lm.lat*Math.PI/180), (y-lm.lat)*110575]);
  let inside = false, twiceArea = 0;
  const turn = ([x,y], [u,v], [a,b]) => (u-x)*(b-y) - (v-y)*(a-x);
  for (let i = 1; i < local.length; i++) {
    const [x,y] = local[i-1], [u,v] = local[i];
    if (x === u && y === v) return false;
    twiceArea += x*v - u*y;
    if ((y > 0) !== (v > 0) && x + (u-x)*(-y)/(v-y) > 0) inside = !inside;
    for (let j = i+2; j < local.length; j++) {
      const a = local[i-1], b = local[i], c = local[j-1], d = local[j];
      if (turn(a,b,c)*turn(a,b,d) < 0 && turn(c,d,a)*turn(c,d,b) < 0) return false;
    }
  }
  return inside && twiceArea > 0;
}

// A city can show work in progress without publishing another ready district.
// Its models still obey the same evidence, provenance and geometry checks.
export function validateCityLandmarkOverlays(cityDir, city, inspectGlb, asOf = new Date()) {
  const result = {landmarksCount: 0, landmarkBuildingsCount: 0, verifiedBuildings: 0,
    assets: [], tallLandmarks: [], ids: new Set()};
  const overlays = city.landmarkOverlays || [];
  const overlayIds = new Set();
  const physicalBuildings = new Set();
  for (const overlay of overlays) {
    if (overlay.schemaVersion !== 'theworld.landmark-overlay/v1' ||
        path.posix.dirname(overlay.id) !== city.id || overlayIds.has(overlay.id) || city.districts.includes(overlay.id)) {
      throw Error('Invalid or duplicate city landmark overlay');
    }
    overlayIds.add(overlay.id);
    const slug = path.posix.basename(overlay.id);
    if (overlay.status !== 'in-progress' || !overlay.bounds || overlay.bounds.length !== 4 ||
        !overlay.bounds.every(Number.isFinite) || overlay.bounds[0] >= overlay.bounds[2] || overlay.bounds[1] >= overlay.bounds[3] ||
        ![overlay.origin?.lon, overlay.origin?.lat, overlay.origin?.altM].every(Number.isFinite)) {
      throw Error('Invalid in-progress city overlay extent/anchor: ' + overlay.id);
    }
    const registry = read(localFile(cityDir, path.posix.join(slug, overlay.layers.landmarks)));
    const index = read(localFile(cityDir, path.posix.join(slug, overlay.layers.buildingProvenance)));
    if (registry.schemaVersion !== 'theworld.landmarks/v1' || registry.regionId !== overlay.id || index.regionId !== overlay.id) {
      throw Error('City overlay registry/provenance identity mismatch: ' + overlay.id);
    }
    const records = new Map((index.landmarks || []).map(row => [row.slug, row]));
    const quality = {'verified-recent': 0, 'legacy-unverified': 0, procedural: 0};
    const files = new Set(), towerAudits = new Map();
    let buildings = 0, verifiedBuildings = 0;
    for (const lm of registry.landmarks || []) {
      if (!lm.id || !lm.name || !lm.file || !lm.author || !lm.license || result.ids.has(lm.id) || files.has(lm.file)) {
        throw Error('Invalid or repeated city landmark: ' + lm.id);
      }
      if (!['CC0-1.0', 'CC-BY-4.0', 'MIT', 'Apache-2.0',
        'TheWorld-Reciprocal-1.0 (Non-Commercial Default / >=50%-City Commercial Grant)'].includes(lm.license)) {
        throw Error('Disallowed city landmark license: ' + lm.id);
      }
      if (![lm.lon, lm.lat, lm.baseAltM].every(Number.isFinite) || Math.abs(lm.lon) > 180 || Math.abs(lm.lat) > 90 ||
          !lm.replacesOsmIds?.length && !(lm.cutoutRadiusM > 0)) throw Error('Missing city landmark placement/cutout: ' + lm.id);
      result.ids.add(lm.id);
      files.add(lm.file);
      const uri = path.posix.join(slug, lm.file);
      const file = localFile(cityDir, uri);
      const info = inspectGlb(file);
      if (info.bytes > 8_000_000 || info.triangles > 160_000 || info.primitives > 16) {
        throw Error('City landmark exceeds geometry budget: ' + lm.id);
      }
      const record = records.get(lm.id);
      if (!record) throw Error('Missing city landmark provenance entry: ' + lm.id);
      const dossier = read(localFile(cityDir, path.posix.join(slug, record.recordFile || `building/${lm.id}.json`)));
      const digest = sha(file);
      if (dossier.modelArtifact?.sha256 !== digest || record.sha256 !== digest) throw Error('City landmark SHA-256 mismatch: ' + lm.id);
      const audit = dossier.architecturalAudit || {};
      const status = qualityStatus(lm, audit, info.triangles, asOf);
      quality[status]++;
      if (record.qualityStatus !== status || dossier.qualityStatus !== status) throw Error('Stale city landmark quality: ' + lm.id);
      if (audit.recentPhotoVerified === true && (!reviewedPhotoSet(audit, asOf) ||
          status !== 'verified-recent' || !audit.keyFeaturesVerified?.length || audit.photoReviewedSha256 !== digest)) {
        throw Error('City landmark lacks valid recent photo/geometry binding: ' + lm.id);
      }
      if (lm.qualityTier === 'photo-reviewed' && status !== 'verified-recent' ||
          info.triangles >= 5000 && status !== 'verified-recent' && lm.qualityTier !== 'procedural-footprint') {
        throw Error('New detailed city landmark requires current exterior camera evidence: ' + lm.id);
      }
      if (isBuilding(lm)) {
        buildings++;
        if (status === 'verified-recent') {
          const identity = lm.independentBuildingId || [...(lm.replacesOsmIds || [])].map(String).sort().join(',');
          if (!identity || physicalBuildings.has(identity)) throw Error('Repeated or missing independent building identity: ' + lm.id);
          physicalBuildings.add(identity);
          verifiedBuildings++;
        }
      }
      if (lm.tallBuildingRank !== undefined) {
        if (status !== 'verified-recent' || info.triangles < 25000) throw Error('Unverified city high-rise: ' + lm.id);
        if (!isBuilding(lm) || !Number.isSafeInteger(lm.tallBuildingRank) || lm.tallBuildingRank < 1) {
          throw Error('Invalid independent tower: ' + lm.id);
        }
        towerAudits.set(lm.id, audit);
        result.tallLandmarks.push({...lm, district: slug});
      }
      // Hero assets are bound to the per-overlay building/index.json ledger
      // above, just as district heroes are. The metro artifact ledger owns
      // context meshes and shared surfaces, rather than duplicating dossiers.
    }
    const stats = overlay.stats || {};
    const expected = {landmarksCount: files.size, landmarkBuildingsCount: buildings,
      recentPhotoVerifiedLandmarksCount: quality['verified-recent'], recentPhotoVerifiedBuildingCount: verifiedBuildings,
      legacyPhotoAuditPendingCount: quality['legacy-unverified'], proceduralLandmarksCount: quality.procedural};
    if (!Number.isInteger(stats.buildingsCount) || stats.buildingsCount < 0 ||
        Object.entries(expected).some(([key, value]) => stats[key] !== value)) throw Error('Stale city overlay counts: ' + overlay.id);
    const refinement = overlay.refinement;
    if (!refinement || !Number.isFinite(refinement.targetRatio) || refinement.targetRatio < .05 ||
        !Number.isInteger(refinement.denominatorBuildingPolygonParts) || refinement.denominatorBuildingPolygonParts < stats.buildingsCount) {
      throw Error('Invalid city overlay refinement denominator: ' + overlay.id);
    }
    if (slug === 'yuhang') {
      const coverage = read(localFile(cityDir, 'building-coverage-report.json'));
      if (refinement.targetRatio !== .10 || refinement.denominatorBuildingPolygonParts !==
          coverage.focusAreaSourceCoverage.yuhang.retainedScenePolygonPartsWithThisMembership) {
        throw Error('Yuhang target must use the full OSM inventory at 10%, including buildings outside the corridor');
      }
    }
    const required = Math.ceil(refinement.denominatorBuildingPolygonParts * refinement.targetRatio);
    if (verifiedBuildings < required && (refinement.incomplete !== true || refinement.status !== 'in-progress')) {
      throw Error('City overlay claims completion below its photo-verified refinement target: ' + overlay.id);
    }
    if (refinement.tallBuildingInventory) {
      const inventory = read(localFile(cityDir, path.posix.join(slug, refinement.tallBuildingInventory)));
      const towers = inventory.buildings || [];
      if (inventory.thresholdM !== 100 || inventory.count !== towers.length || towers.length !== towerAudits.size ||
          new Set(towers.map(row => row.landmarkId)).size !== towers.length ||
          new Set(towers.map(row => row.rank)).size !== towers.length) throw Error('Invalid city overlay tall building inventory');
      const planOutlines = new Set();
      for (const tower of towers) {
        const lm = result.tallLandmarks.find(row => row.id === tower.landmarkId && row.district === slug);
        const normalize = value => String(value).split('/').pop();
        const sourceMatch = lm && tower.sourceIds?.some(id => lm.replacesOsmIds?.map(normalize).includes(normalize(id)));
        const usesPlan = tower.sitePlan || lm?.sitePlan;
        const validIdentity = usesPlan
          ? lm && validatesPlan(lm, tower, towerAudits.get(lm.id), overlay.bounds)
          : sourceMatch;
        if (!lm || lm.tallBuildingRank !== tower.rank || !Number.isFinite(tower.heightM) || tower.heightM < 100 ||
            !Number.isFinite(lm.heightM) || Math.abs(lm.heightM - tower.heightM) > 2 ||
            !tower.heightUrl?.startsWith('https://') || !validIdentity) {
          throw Error('Confirmed overlay tower lacks its distinct verified model: ' + tower.name);
        }
        if (usesPlan) {
          const vertices = tower.sitePlan.sourceFootprint.coordinates[0].slice(0,-1).map(String).sort().join('|');
          if (planOutlines.has(vertices)) throw Error('Repeated tower site plan: ' + tower.name);
          planOutlines.add(vertices);
        }
      }
    } else if (towerAudits.size) {
      throw Error('Missing overlay tower inventory');
    }
    const surfaces = overlay.siteSurfaces || [];
    if (surfaces.length) {
      if (!overlay.layers.siteSurface || !overlay.layers.siteSurfaceProvenance ||
          surfaces.some(row => row.countsTowardBuildingCoverage !== false || result.ids.has(row.id) ||
            !row.terrainFootprint || !['Polygon', 'MultiPolygon'].includes(row.terrainFootprint.type))) {
        throw Error('Invalid non-building site surface ownership: ' + overlay.id);
      }
      const uri = path.posix.normalize(path.posix.join(slug, overlay.layers.siteSurface));
      const artifact = localFile(cityDir, uri);
      const surfaceLedger = read(localFile(cityDir, path.posix.join(slug, overlay.layers.siteSurfaceProvenance)));
      if (surfaceLedger.schemaVersion !== 'theworld.site-surfaces-provenance/v1' ||
          surfaceLedger.regionId !== overlay.id || surfaceLedger.countsTowardBuildingCoverage !== false ||
          surfaceLedger.artifact?.sha256 !== sha(artifact)) throw Error('Stale site surface provenance: ' + overlay.id);
      inspectGlb(artifact);
      result.assets.push(uri);
      for (const surface of surfaces) {
        const source = localFile(cityDir, path.posix.join(slug, surface.sourceModelFile));
        if (surface.sourceArtifact?.sha256 !== sha(source)) throw Error('Site surface source model hash mismatch: ' + surface.id);
      }
    }
    for (const uri of Object.values(overlay.layers.buildings || {})) {
      if (uri) result.assets.push(path.posix.normalize(path.posix.join(slug, uri)));
    }
    result.landmarksCount += files.size;
    result.landmarkBuildingsCount += buildings;
    result.verifiedBuildings += verifiedBuildings;
    console.log(`    ✓ City landmark overlay ${slug}: ${verifiedBuildings}/${required} verified buildings toward ${(refinement.targetRatio*100).toFixed(0)}% target (${refinement.status})`);
  }
  return result;
}
