#!/usr/bin/env node
/**
 * TheWorld Automated Region & Landmark QA Gate (`pipeline/validate_region.mjs`)
 *
 * Enforces docs/ACCEPTANCE_CRITERIA.md:
 *  - Valid manifest.json & landmarks/registry.json structure
 *  - Valid glTF 2.0 binary (.glb) headers, JSON chunks, finite bounds & triangle counts
 *  - File size & triangle budgets per layer
 *  - Strict open/commercial-safe license audit (blocks CC-BY-NC / Proprietary)
 */

import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { validateMetro } from "./validate_metro.mjs";
import { captureCutoff, qualityStatus, reviewedPhotoSet } from "./photo_quality.mjs";

const ROOT = process.cwd();
const publishedPhotoRegistry = JSON.parse(readFileSync(new URL('./legacy_photo_registry.json', import.meta.url), 'utf8')).regions;
const qaDate = new Date();
qaDate.setUTCHours(0, 0, 0, 0);
const cityRegistrations = new Map();

function registeredLocations(cityDirectory) {
  if (cityRegistrations.has(cityDirectory)) return cityRegistrations.get(cityDirectory);
  const owners = new Map();
  for (const entry of readdirSync(cityDirectory, { withFileTypes: true })) {
    const registryFile = path.join(cityDirectory, entry.name, 'landmarks/registry.json');
    if (!entry.isDirectory() || !existsSync(registryFile)) continue;
    const registry = JSON.parse(readFileSync(registryFile, 'utf8'));
    for (const landmark of registry.landmarks || []) {
      const locations = owners.get(landmark.id) || new Set();
      locations.add(registry.regionId);
      owners.set(landmark.id, locations);
    }
  }
  cityRegistrations.set(cityDirectory, owners);
  return owners;
}
const CONTINENTS = new Set([
  "asia",
  "europe",
  "north-america",
  "south-america",
  "africa",
  "oceania",
  "antarctica",
]);

const BUDGETS = {
  terrainLow: { maxMb: 1.5, maxTris: 25_000 },
  terrainMid: { maxMb: 6.0, maxTris: 125_000 },
  water: { maxMb: 3.0, maxTris: 55_000 },
  roads: { maxMb: 9.0, maxTris: 160_000 },
  airfield: { maxMb: 12.0, maxTris: 200_000 },
  buildingsLow: { maxMb: 12.0, maxTris: 260_000 },
  buildingsMid: { maxMb: 36.0, maxTris: 720_000 },
  landmark: { maxMb: 8.0, maxTris: 160_000 },
  regionTotalMb: 180.0,
  minLandmarkRatio: 0.05,
};

const CUSTOM_MIN_LANDMARK_RATIOS = new Map([
  ["asia/china/zhejiang/hangzhou/xiaoshan", 0.30],
]);

// Keep the 1% release gate for the 20 already published IDs during their upgrade.
// All other region paths must meet 5% before publication.
const LEGACY_LANDMARK_REGIONS = new Set([
  "asia/china/chongqing/chongqing/banan",
  "asia/china/chongqing/chongqing/beibei",
  "asia/china/chongqing/chongqing/dadukou",
  "asia/china/chongqing/chongqing/jiulongpo",
  "asia/china/chongqing/chongqing/liangjiang",
  "asia/china/chongqing/chongqing/nanan",
  "asia/china/chongqing/chongqing/shapingba",
  "asia/china/chongqing/chongqing/yuzhong",
  "asia/china/shanghai/shanghai/changning",
  "asia/china/shanghai/shanghai/hongkou",
  "asia/china/shanghai/shanghai/huangpu",
  "asia/china/shanghai/shanghai/jingan",
  "asia/china/shanghai/shanghai/pudong",
  "asia/china/shanghai/shanghai/putuo",
  "asia/china/shanghai/shanghai/xuhui",
  "asia/china/shanghai/shanghai/yangpu",
  "asia/china/zhejiang/hangzhou/binjiang",
  "asia/china/zhejiang/hangzhou/shangcheng",
  "asia/china/zhejiang/hangzhou/xiaoshan",
  "asia/china/zhejiang/hangzhou/xihu",
]);

const DISALLOWED_UPSTREAM_LICENSE = /\b(cc-by-nc|by-nc|non-?commercial|proprietary|all rights reserved only)\b/i;

function inspectGlb(filePath) {
  const buf = readFileSync(filePath);
  if (buf.byteLength < 20) {
    throw new Error(`GLB truncated (${buf.byteLength} bytes)`);
  }
  const magic = buf.readUInt32LE(0);
  const version = buf.readUInt32LE(4);
  const length = buf.readUInt32LE(8);
  if (magic !== 0x46546c67) {
    throw new Error(`Invalid GLB magic 0x${magic.toString(16)} (expected 0x46546c67)`);
  }
  if (version !== 2) {
    throw new Error(`Unsupported glTF version ${version} (expected 2)`);
  }
  if (length !== buf.byteLength) {
    throw new Error(`GLB header length ${length} != file size ${buf.byteLength}`);
  }
  const jsonLen = buf.readUInt32LE(12);
  const jsonType = buf.readUInt32LE(16);
  if (jsonType !== 0x4e4f534a) {
    throw new Error("First GLB chunk is not JSON");
  }
  const gltf = JSON.parse(buf.subarray(20, 20 + jsonLen).toString("utf8"));
  const accessors = gltf.accessors || [];
  let triangles = 0;
  let primitives = 0;

  for (const mesh of gltf.meshes || []) {
    for (const prim of mesh.primitives || []) {
      primitives++;
      const posAcc = accessors[prim.attributes?.POSITION];
      if (!posAcc) throw new Error("Primitive missing POSITION accessor");
      const mm = [...(posAcc.min || []), ...(posAcc.max || [])];
      if (mm.some((v) => !Number.isFinite(v))) {
        throw new Error("Non-finite POSITION bounds (NaN/Infinity)");
      }
      if (prim.indices !== undefined && accessors[prim.indices]) {
        triangles += Math.floor(accessors[prim.indices].count / 3);
      } else {
        triangles += Math.floor(posAcc.count / 3);
      }
    }
  }

  return {
    bytes: buf.byteLength,
    mb: buf.byteLength / (1024 * 1024),
    triangles,
    primitives,
  };
}

function findAllRegionDirs(baseDir) {
  const results = [];
  function walk(dir, depth) {
    if (depth > 6) return;
    if (existsSync(path.join(dir, "manifest.json"))) {
      results.push(dir);
      return;
    }
    for (const ent of readdirSync(dir, { withFileTypes: true })) {
      if (!ent.isDirectory() || ent.name.startsWith(".")) continue;
      if (depth === 0 && !CONTINENTS.has(ent.name)) continue;
      walk(path.join(dir, ent.name), depth + 1);
    }
  }
  walk(baseDir, 0);
  return results;
}

function inspectAirportRoadNetwork(network) {
  const canonical = network.schema === 'theworld.road-network/v1';
  if (!canonical && network.schemaVersion !== 'theworld.airport-road-network/v1') {
    throw new Error('Invalid airport road network schema');
  }
  const validPosition = point => Array.isArray(point) && point.length === 3 && point.every(Number.isFinite);
  const nodes = new Set();
  const graphEdges = new Map();
  if (canonical) {
    if (!Array.isArray(network.nodes) || !Array.isArray(network.edges)) throw new Error('Missing canonical road graph');
    for (const node of network.nodes) {
      if (typeof node.id !== 'string' || nodes.has(node.id) || !validPosition(node.position)) throw new Error(`Invalid road node ${node.id}`);
      nodes.add(node.id);
    }
    for (const edge of network.edges) {
      if (typeof edge.id !== 'string' || graphEdges.has(edge.id) || !nodes.has(edge.fromNode) || !nodes.has(edge.toNode) ||
          !Array.isArray(edge.pts) || edge.pts.length < 2 || !edge.pts.every(validPosition) ||
          !Number.isFinite(edge.widthM) || edge.widthM <= 0 || !Number.isFinite(edge.lengthM) || edge.lengthM <= 0) {
        throw new Error(`Invalid road edge ${edge.id}`);
      }
      graphEdges.set(edge.id, edge);
    }
  }
  const ways = Object.entries(network.ways || {});
  for (const [id, way] of ways) {
    if (!Array.isArray(way.nodeIds) || way.nodeIds.length < 2 || !way.nodeIds.every(Number.isSafeInteger) ||
        !Array.isArray(way.points) || way.points.length !== way.nodeIds.length ||
        !way.points.every(validPosition) ||
        !Number.isFinite(way.widthM) || way.widthM <= 0 || typeof way.oneway !== 'boolean') {
      throw new Error(`Invalid geometry or topology for road ${id}`);
    }
  }
  for (const route of network.routes || []) {
    if (!Array.isArray(route.sections) || !route.sections.length) throw new Error(`Empty road route ${route.id}`);
    let lastNode;
    for (const { wayId, startIndex, endIndex } of route.sections) {
      const way = network.ways[wayId];
      if (!way || !Number.isInteger(startIndex) || !Number.isInteger(endIndex) ||
          startIndex < 0 || endIndex < 0 || startIndex >= way.nodeIds.length || endIndex >= way.nodeIds.length ||
          startIndex === endIndex || (way.oneway && endIndex < startIndex)) {
        throw new Error(`Invalid road route direction or segment ${route.id}/${wayId}`);
      }
      if (lastNode !== undefined && lastNode !== way.nodeIds[startIndex]) throw new Error(`Disconnected road route ${route.id}/${wayId}`);
      lastNode = way.nodeIds[endIndex];
    }
  }
  for (const route of network.verifiedRoutes || []) {
    if (!Array.isArray(route.sections) || !route.sections.length) throw new Error(`Empty graph route ${route.id}`);
    let lastNode;
    for (const { edgeId, reversed } of route.sections) {
      const edge = graphEdges.get(edgeId);
      if (!edge || edge.public === false || (reversed && edge.oneway === 1) || (!reversed && edge.oneway === -1)) {
        throw new Error(`Invalid graph route direction or access ${route.id}/${edgeId}`);
      }
      const start = reversed ? edge.toNode : edge.fromNode;
      const end = reversed ? edge.fromNode : edge.toNode;
      if (lastNode !== undefined && lastNode !== start) throw new Error(`Disconnected graph route ${route.id}/${edgeId}`);
      lastNode = end;
    }
  }
  return { ways: ways.length || network.stats?.sourceWays || 0, edges: network.edges?.length || 0,
    routes: (network.routes?.length || 0) + (network.verifiedRoutes?.length || 0) };
}

function validateRegion(regionDir) {
  const rel = path.relative(ROOT, regionDir) || ".";
  const relPosix = rel.split(path.sep).join("/");
  const legacy = LEGACY_LANDMARK_REGIONS.has(relPosix);
  const errors = [];
  const warnings = [];
  const manifestPath = path.join(regionDir, "manifest.json");

  if (!existsSync(manifestPath)) {
    return { rel, errors: ["Missing manifest.json"], warnings, totalMb: 0 };
  }

  let manifest;
  try {
    manifest = JSON.parse(readFileSync(manifestPath, "utf8"));
  } catch (err) {
    return { rel, errors: [`Invalid manifest.json: ${err.message}`], warnings, totalMb: 0 };
  }

  if (manifest.schemaVersion !== "theworld.region/v1") {
    errors.push(`manifest.schemaVersion must be "theworld.region/v1"`);
  }
  if (!manifest.id || !manifest.name || !manifest.nameEn) {
    errors.push("manifest missing id / name / nameEn");
  }
  if (!manifest.origin || !Number.isFinite(manifest.origin.lon) || !Number.isFinite(manifest.origin.lat)) {
    errors.push("manifest.origin requires finite lon/lat");
  }
  if (!Array.isArray(manifest.bounds) || manifest.bounds.length !== 4 || manifest.bounds[0] >= manifest.bounds[2] || manifest.bounds[1] >= manifest.bounds[3]) {
    errors.push("manifest.bounds must be [west, south, east, north] with west < east and south < north");
  }
  if (!manifest.license || !Array.isArray(manifest.attribution) || manifest.attribution.length === 0) {
    errors.push("manifest must declare license and non-empty attribution[]");
  }
  const upstreamLicText = (manifest.attribution || [])
    .filter((a) => !/theworld/i.test(String(a.name || "")))
    .map((a) => a.license || "")
    .join(" ");
  if (DISALLOWED_UPSTREAM_LICENSE.test(upstreamLicText)) {
    errors.push(`Disallowed third-party non-commercial/proprietary upstream data detected in attribution[]: ${upstreamLicText}`);
  }

  let totalBytes = 0;

  function checkAsset(relFile, budgetKey, label) {
    if (!relFile) return;
    const full = path.join(regionDir, relFile);
    if (!existsSync(full)) {
      errors.push(`Missing ${label} asset: ${relFile}`);
      return;
    }
    try {
      const info = inspectGlb(full);
      totalBytes += info.bytes;
      const b = BUDGETS[budgetKey];
      if (b && info.mb > b.maxMb) {
        errors.push(`${label} (${relFile}) size ${info.mb.toFixed(2)} MB exceeds budget ${b.maxMb} MB`);
      }
      if (b && info.triangles > b.maxTris) {
        warnings.push(`${label} (${relFile}) has ${info.triangles} tris (recommended <= ${b.maxTris})`);
      }
      console.log(
        `    ✓ ${relFile.padEnd(36)} ${String(info.triangles).padStart(7)} tris  ${info.mb.toFixed(2).padStart(5)} MB  (${info.primitives} prim)`,
      );
      return info;
    } catch (err) {
      errors.push(`Invalid GLB ${relFile}: ${err.message}`);
    }
  }

  const layers = manifest.layers || {};
  console.log(`\nValidating region: ${rel} (${manifest.name || "?"})`);
  checkAsset(layers.terrain?.low, "terrainLow", "terrain.low");
  checkAsset(layers.terrain?.mid, "terrainMid", "terrain.mid");
  checkAsset(layers.water, "water", "water");
  const roadsAsset = checkAsset(layers.roads, "roads", "roads");
  if (layers.roadNetwork) {
    try {
      const networkPath = path.join(regionDir, layers.roadNetwork);
      const network = JSON.parse(readFileSync(networkPath, 'utf8'));
      const counts = inspectAirportRoadNetwork(network);
      if (network.asset) {
        const roadPath = layers.roads && path.join(regionDir, layers.roads);
        if (!roadsAsset || path.resolve(path.dirname(networkPath), network.asset.path) !== path.resolve(roadPath) ||
            network.asset.sha256 !== createHash('sha256').update(readFileSync(roadPath)).digest('hex') ||
            network.asset.bytes !== roadsAsset.bytes || network.asset.triangles !== roadsAsset.triangles) {
          throw new Error('Road network geometry provenance mismatch');
        }
      }
      console.log(`    ✓ Airport road network: ${counts.ways} source ways, ${counts.edges} connected graph edges, ${counts.routes} verified traffic routes`);
    } catch (error) {
      errors.push(`Invalid airport road network: ${error.message}`);
    }
  }
  if (layers.airfield || layers.airfieldNetwork) {
    const surface = checkAsset(layers.airfield, "airfield", "airfield");
    const networkPath = layers.airfieldNetwork && path.join(regionDir, layers.airfieldNetwork);
    try {
      if (!surface || !networkPath || !existsSync(networkPath)) throw new Error('Both airfield mesh and aviation network are required');
      const network = JSON.parse(readFileSync(networkPath, 'utf8'));
      const validPoint = p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite) && Math.abs(p[0]) <= 180 && Math.abs(p[1]) <= 90;
      if (network.schema !== 'theworld.airfield-network/v1' || network.crs !== 'EPSG:4326' ||
          !Array.isArray(network.runways) || !network.runways.length || !Array.isArray(network.taxiways) || !Array.isArray(network.aprons)) {
        throw new Error('Invalid airfield network schema');
      }
      for (const runway of network.runways) {
        if (runway.status !== 'operational' || !Array.isArray(runway.designators) || runway.designators.length !== 2 ||
            !Number.isFinite(runway.lengthM) || runway.lengthM <= 0 || !Number.isFinite(runway.widthM) || runway.widthM <= 0 ||
            !Array.isArray(runway.endpoints) || runway.endpoints.length !== 2 || !runway.endpoints.every(validPoint) ||
            !runway.sourceUrls?.length) throw new Error(`Invalid operational runway ${runway.ref || '?'}`);
      }
      const file = path.join(regionDir, layers.airfield);
      if (network.asset?.sha256 !== createHash('sha256').update(readFileSync(file)).digest('hex') ||
          network.asset?.bytes !== surface.bytes || network.asset?.triangles !== surface.triangles ||
          path.resolve(path.dirname(networkPath), network.asset?.path || '') !== path.resolve(file)) {
        throw new Error('Airfield mesh provenance mismatch');
      }
      if (manifest.stats?.bytes?.airfield !== undefined && manifest.stats.bytes.airfield !== surface.bytes ||
          manifest.stats?.triangles?.airfield !== undefined && manifest.stats.triangles.airfield !== surface.triangles) {
        throw new Error('Airfield manifest geometry statistics mismatch');
      }
      console.log(`    ✓ Airfield network: ${network.runways.length} runway(s), ${network.taxiways.length} taxiway feature(s), ${network.aprons.length} apron feature(s)`);
    } catch (error) {
      errors.push(`Invalid airport surface/network: ${error.message}`);
    }
  }
  checkAsset(layers.buildings?.low, "buildingsLow", "buildings.low");
  checkAsset(layers.buildings?.mid, "buildingsMid", "buildings.mid");

  let registeredLandmarks = 0;
  let registeredBuildingLandmarks = 0;
  let qualifiedCoverage = 0;
  let verifiedBuildings = 0;
  const qualityCounts = { 'verified-recent': 0, 'legacy-unverified': 0, procedural: 0 };
  const previouslyPublished = Object.hasOwn(publishedPhotoRegistry, relPosix);
  const cityPrefix = relPosix.slice(0, relPosix.lastIndexOf('/') + 1);
  const historicalIds = new Set(publishedPhotoRegistry[relPosix] || []);
  const sameCityHistoricalIds = new Set(previouslyPublished
    ? Object.entries(publishedPhotoRegistry).filter(([id]) => id.slice(0, id.lastIndexOf('/') + 1) === cityPrefix).flatMap(([, ids]) => ids) : []);
  const currentLocations = previouslyPublished ? registeredLocations(path.dirname(regionDir)) : new Map();
  let provenanceBuildingCount;
  if (layers.landmarks) {
    const regFull = path.join(regionDir, layers.landmarks);
    if (!existsSync(regFull)) {
      errors.push(`Missing landmarks registry: ${layers.landmarks}`);
    } else {
      const reg = JSON.parse(readFileSync(regFull, "utf8"));
      if (reg.schemaVersion !== "theworld.landmarks/v1") {
        errors.push("landmarks registry schemaVersion must be theworld.landmarks/v1");
      }
      const landmarks = reg.landmarks || [];
      registeredLandmarks = landmarks.length;
      registeredBuildingLandmarks = landmarks.filter(lm =>
        lm.countsTowardBuildingCoverage !== false &&
        !["bridge", "ship", "vessel", "sculpture"].includes(String(lm.category || "").toLowerCase())
      ).length;
      if (new Set(landmarks.map(lm => lm.id)).size !== registeredLandmarks ||
          new Set(landmarks.map(lm => lm.file)).size !== registeredLandmarks) {
        errors.push("Landmarks registry contains duplicate IDs or GLB file paths");
      }
      const bIndexFull = path.join(regionDir, "building/index.json");
      const bIndex = existsSync(bIndexFull)
        ? JSON.parse(readFileSync(bIndexFull, "utf8"))
        : null;
      if (!bIndex) {
        errors.push(`Missing ${rel}/building/index.json provenance ledger (run \`npm run provenance:sync\`)`);
      } else {
        provenanceBuildingCount = bIndex.summary?.batchBuildingsCount;
        console.log(
          `    ✓ ${"building/index.json".padEnd(36)} (${bIndex.landmarks?.length || 0} LoD3 dossiers + ${bIndex.batches?.length || 0} batch)`,
        );
      }

      const records = new Map((bIndex?.landmarks || []).map(record => [record.slug, record]));
      for (const lm of landmarks) {
        const isBuilding = lm.countsTowardBuildingCoverage !== false && !["bridge", "ship", "vessel", "sculpture"].includes(String(lm.category || "").toLowerCase());
        if (!lm.id || !lm.name || !lm.file || !lm.license || !lm.author) {
          errors.push(`Landmark entry missing required metadata: ${JSON.stringify(lm.id || lm)}`);
        }
        if (/proprietary|all rights reserved only/i.test(String(lm.license || ""))) {
          errors.push(`Landmark ${lm.id} uses disallowed proprietary license: ${lm.license}`);
        }
        const assetInfo = checkAsset(lm.file, "landmark", `landmark:${lm.id}`);
        if (lm.tallBuildingRank !== undefined && assetInfo && assetInfo.triangles < 25000) {
          errors.push(`Confirmed high-rise ${lm.id} has ${assetInfo.triangles} triangles; provide at least 25,000 triangles of meaningful independently audited facade, podium and roof detail`);
        }

        // Enforce per-region 3D building provenance & architectural audit dossier in `<region>/building/`!
        if (bIndex) {
          const hit = records.get(lm.id);
          const recRel = hit?.recordFile || `building/${lm.id}.json`;
          const recFull = path.join(regionDir, recRel);
          if (!hit || !existsSync(recFull)) {
            errors.push(`Landmark ${lm.id} missing provenance dossier in ${rel}/building/ (run npm run provenance:sync)`);
          } else {
            const dossier = JSON.parse(readFileSync(recFull, "utf8"));
            const glbBytes = readFileSync(path.join(regionDir, lm.file));
            const actualSha = createHash("sha256").update(glbBytes).digest("hex");
            if (dossier.modelArtifact?.sha256 !== actualSha) {
              errors.push(`Landmark ${lm.id} SHA-256 mismatch with ${rel}/${recRel} (run npm run provenance:sync)`);
            }
            const audit = dossier.architecturalAudit || {};
            if (audit.recentPhotoVerified === true && !audit.keyFeaturesVerified?.length) {
              errors.push(`Landmark ${lm.id} claims recent verification without architecturalAudit.keyFeaturesVerified[]`);
            }
            const status = qualityStatus(lm, audit, assetInfo?.triangles ?? 0, qaDate);
            qualityCounts[status]++;
            const verified = status === 'verified-recent';
            if (verified && isBuilding) verifiedBuildings++;
            const historical = historicalIds.has(lm.id) || (sameCityHistoricalIds.has(lm.id) && currentLocations.get(lm.id)?.size === 1);
            if ((verified || historical) && (legacy || isBuilding)) qualifiedCoverage++;
            if (audit.recentPhotoVerified === true && (!reviewedPhotoSet(audit, qaDate) || !verified)) {
              errors.push(`Landmark ${lm.id} claims recent photo verification without sufficient geometry and dated, observed photographs captured since ${captureCutoff(qaDate).toISOString().slice(0, 10)}`);
            }
            if (audit.recentPhotoVerified === true && audit.photoReviewedSha256 !== actualSha) {
              errors.push(`Landmark ${lm.id} photo review does not match the actual geometry SHA-256`);
            }
            if (lm.qualityTier === 'photo-reviewed' && !verified) {
              errors.push(`Landmark ${lm.id} is labeled photo-reviewed without valid recent real-camera exterior evidence`);
            }
            if (!historical && !verified && assetInfo?.triangles >= 5000 && lm.qualityTier !== 'procedural-footprint') {
              errors.push(`New detailed landmark ${lm.id} requires actual recent exterior camera photography; satellite imagery, orthophotos and renders cannot establish LoD3`);
            }
            if (!historical && !verified && lm.qualityTier !== 'procedural-footprint' && audit.recentPhotoVerified !== false) {
              errors.push(`New landmark ${lm.id} requires a valid recent photo audit or an explicit provisional quality designation`);
            }
            if (!historical && lm.tallBuildingRank !== undefined && !verified) {
              errors.push(`New confirmed high-rise ${lm.id} requires recent photo verification`);
            }
            if (dossier.qualityStatus && (dossier.qualityStatus !== status || hit.qualityStatus !== status)) {
              errors.push(`Landmark ${lm.id} quality status is stale; run provenance:sync`);
            }
          }
        }
      }
    }
  }

  const bldsCount = Number(manifest.stats?.buildingsCount || 0);
  const lmsCount = qualifiedCoverage;
  const minLandmarkRatio = CUSTOM_MIN_LANDMARK_RATIOS.get(relPosix) ?? (legacy ? 0.01 : BUDGETS.minLandmarkRatio);
  if (Number(manifest.stats?.landmarksCount || 0) !== registeredLandmarks) {
    errors.push(`manifest.stats.landmarksCount must match the ${registeredLandmarks} registered LoD3 landmarks`);
  }
  if (manifest.stats?.landmarkBuildingsCount !== undefined &&
      manifest.stats.landmarkBuildingsCount !== registeredBuildingLandmarks) {
    errors.push(`manifest.stats.landmarkBuildingsCount must match the ${registeredBuildingLandmarks} registered building landmarks`);
  }
  if (manifest.stats?.recentPhotoVerifiedBuildingCount !== undefined && (
    manifest.stats.recentPhotoVerifiedBuildingCount !== verifiedBuildings ||
    manifest.stats.recentPhotoVerifiedLandmarksCount !== qualityCounts['verified-recent'] ||
    manifest.stats.legacyPhotoAuditPendingCount !== qualityCounts['legacy-unverified'] ||
    manifest.stats.proceduralLandmarksCount !== qualityCounts.procedural)) {
    errors.push('Manifest photo/geometry quality totals are stale; run provenance:sync');
  }
  if (!Number.isSafeInteger(bldsCount) || bldsCount < 0 || (!legacy && bldsCount === 0)) {
    errors.push("manifest.stats.buildingsCount must declare the valid building footprint count");
  }
  if (!legacy && provenanceBuildingCount !== bldsCount) {
    errors.push("building/index.json summary.batchBuildingsCount must match manifest.stats.buildingsCount");
  }
  if (manifest.stats?.unmodeledOver100mCount !== undefined) {
    const unmodeled100 = Number(manifest.stats.unmodeledOver100mCount);
    if (!Number.isSafeInteger(unmodeled100) || unmodeled100 > 0) {
      errors.push(
        `Mandatory >100m LoD3 refinement rule violated: ${unmodeled100} building(s) taller than 100m remain unmodeled in procedural mid.glb (must be 0)`,
      );
    } else {
      console.log(`    ✓ Mandatory >100m high-rise LoD3 refinement gate: 0 unmodeled >100m buildings`);
    }
  }
  if (bldsCount > 0) {
    const ratio = lmsCount / bldsCount;
    const minReq = Math.ceil(bldsCount * minLandmarkRatio);
    const threshold = `${(minLandmarkRatio * 100).toFixed(2)}%`;
    if (lmsCount < minReq) {
      errors.push(
        `Landmark-to-building ratio ${(ratio * 100).toFixed(2)}% (${lmsCount} / ${bldsCount}) is below the mandatory ${threshold} threshold (need >= ${minReq} LoD3 landmarks)`,
      );
    } else {
      console.log(
        `    ✓ Landmark coverage: ${lmsCount} / ${bldsCount} = ${(ratio * 100).toFixed(2)}% (>= ${threshold}${previouslyPublished ? " transitional historical inventory gate" : " recent-photo verified gate"})`,
      );
    }
    console.log(`    Recent-photo verified buildings: ${verifiedBuildings} / ${bldsCount} (${(verifiedBuildings / bldsCount * 100).toFixed(2)}%); ${qualityCounts.procedural} procedural, ${qualityCounts['legacy-unverified']} pending review`);
  }

  const totalMb = totalBytes / (1024 * 1024);
  if (totalMb > BUDGETS.regionTotalMb) {
    warnings.push(
      `Region total ${totalMb.toFixed(2)} MB exceeds ${BUDGETS.regionTotalMb} MB inline target — consider Git Submodule or federated baseUrl.`,
    );
  }

  // Validate optional cross-engine outputs (OGC 3D Tiles 1.1 + Unity/UE5 descriptor)
  const tilesetPath = path.join(regionDir, "tileset.json");
  if (existsSync(tilesetPath)) {
    const ts = JSON.parse(readFileSync(tilesetPath, "utf8"));
    if (ts.asset?.version !== "1.1" || !Array.isArray(ts.root?.transform) || ts.root.transform.length !== 16) {
      errors.push("Invalid OGC 3D Tiles 1.1 tileset.json (requires asset.version='1.1' and 16-element root.transform)");
    } else {
      console.log(`    ✓ tileset.json (OGC 3D Tiles 1.1 · Cesium for Unreal / Unity ready)`);
    }
  }
  const engPath = path.join(regionDir, "engine-manifest.json");
  if (existsSync(engPath)) {
    const em = JSON.parse(readFileSync(engPath, "utf8"));
    if (em.schemaVersion !== "theworld.engine-export/v1") {
      errors.push("Invalid engine-manifest.json schemaVersion");
    } else {
      console.log(`    ✓ engine-manifest.json (Unity m + UE5 cm transforms for ${em.landmarks?.length || 0} landmarks)`);
    }
  }

  console.log(`  Region total GLB payload: ${totalMb.toFixed(2)} MB`);

  return { rel, errors, warnings, totalMb };
}

function main() {
  const cliTargets = process.argv.slice(2).filter((a) => !a.startsWith("-"));
  const dirs = cliTargets.length
    ? cliTargets.map((t) => path.resolve(ROOT, t))
    : findAllRegionDirs(ROOT);

  if (!dirs.length) {
    console.error("No region directories containing manifest.json found.");
    process.exit(1);
  }

  // Validate catalog.json if present
  const catalogPath = path.join(ROOT, "catalog.json");
  let totalErrors = 0;
  if (existsSync(catalogPath)) {
    const cat = JSON.parse(readFileSync(catalogPath, "utf8"));
    if (cat.schemaVersion !== "theworld.catalog/v1" || !Array.isArray(cat.regions)) {
      console.error("✗ Invalid root catalog.json");
      totalErrors++;
    } else {
      console.log(`✓ Root catalog.json valid (${cat.regions.length} indexed entries)`);
    }
  }

  const matCatalogPath = path.join(ROOT, "materials/catalog.json");
  if (existsSync(matCatalogPath)) {
    const mc = JSON.parse(readFileSync(matCatalogPath, "utf8"));
    console.log(
      `✓ Universal PBR Material Library valid (${mc.materials?.length || 0} materials, ${((mc.totalBytes || 0) / (1024 * 1024)).toFixed(2)} MB)`,
    );
  }

  for (const dir of dirs) {
    if (!existsSync(dir) || !statSync(dir).isDirectory()) {
      console.error(`✗ Region directory not found: ${dir}`);
      totalErrors++;
      continue;
    }
    const res = validateRegion(dir);
    for (const w of res.warnings) console.warn(`  ⚠ ${w}`);
    for (const e of res.errors) console.error(`  ✗ ${e}`);
    totalErrors += res.errors.length;
  }

  // A city can share a continuous set of context layers between its districts.
  if (!cliTargets.length) {
    for (const cityDir of new Set(dirs.map(dir => path.dirname(dir)))) {
      if (!existsSync(path.join(cityDir, "metro.json"))) continue;
      try {
        validateMetro(cityDir, inspectGlb);
      } catch (err) {
        console.error(`  ✗ Metropolitan scene ${path.relative(ROOT, cityDir)}: ${err.message}`);
        totalErrors++;
      }
    }
    if (dirs.some(dir => path.relative(ROOT, dir).split(path.sep).join('/').startsWith('asia/china/'))) {
      const duplicateCheck = spawnSync('python3', ['pipeline/audit_building_registrations.py', '--strict'], { cwd: ROOT, stdio: 'inherit' });
      if (duplicateCheck.status !== 0) {
        console.error('  ✗ Chinese city physical landmark registration audit failed');
        totalErrors++;
      }
    }
  }

  if (totalErrors > 0) {
    console.error(`\n✗ QA Gate FAILED with ${totalErrors} error(s).`);
    process.exit(1);
  }
  console.log(`\n✓ TheWorld QA Gate PASSED across ${dirs.length} region(s).`);
}

main();
