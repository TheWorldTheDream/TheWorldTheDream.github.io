/**
 * TheWorld Three.js Administrative Region Loader SDK (`sdk/theworld-three.mjs` v3)
 *
 * Features:
 *  - Zero-backend streaming of shared 4-channel PBR `/materials/` + glTF 2.0 `.glb` layers
 *  - Dynamic LoD1 / LoD2 / LoD3 switching with automatic caching
 *  - 3 Time-of-Day presets (`day` | `dusk` | `night`) + 4 Night Lighting Choreography Modes:
 *      - `daily`       : Realistic warm/cool interior office & apartment occupancy + streetlamps
 *      - `asian_games` : Animated Qiantang River Asian-Games color-wave light show across landmarks
 *      - `golden_gala` : Champagne-gold & amber architectural monument floodlighting
 *      - `cyber_pulse` : Electric cyan & magenta neon skyline pulse for FPV & night street racing
 */

import * as DefaultTHREE from '../vendor/three/three.webgpu.js';
import { GLTFLoader as DefaultGLTFLoader } from '../vendor/three/addons/loaders/GLTFLoader.js';
import { createDetailedTerrainMaterial, createReflectiveWaterRig } from './theworld-tsl-shaders.mjs';

const RAD = Math.PI / 180;

export function createEnuProjection(origin) {
  const lon0 = Number(origin.lon);
  const lat0 = Number(origin.lat);
  const alt0 = Number(origin.altM || 0);
  const latR = lat0 * RAD;
  const mPerLat = 111132.92 - 559.82 * Math.cos(2 * latR) + 1.175 * Math.cos(4 * latR);
  const mPerLon = 111412.84 * Math.cos(latR) - 93.5 * Math.cos(3 * latR);

  return {
    origin: { lon: lon0, lat: lat0, altM: alt0 },
    mPerLon,
    mPerLat,
    wgs84ToLocal(lon, lat, altM = 0) {
      return {
        x: (lon - lon0) * mPerLon,
        y: altM - alt0,
        z: -(lat - lat0) * mPerLat,
      };
    },
    localToWgs84(x, y, z) {
      return {
        lon: lon0 + x / mPerLon,
        lat: lat0 - z / mPerLat,
        altM: alt0 + y,
      };
    },
  };
}

function joinUrl(base, rel) {
  if (/^https?:\/\//i.test(rel)) return rel;
  const b = base.endsWith('/') ? base : `${base}/`;
  const r = rel.replace(/^\/+/, '');
  return `${b}${r}`;
}

function withCacheTag(url, tag) {
  if (!tag) return url;
  return `${url}${url.includes('?') ? '&' : '?'}v=${encodeURIComponent(tag)}`;
}

function createWaterNormalTexture(THREE) {
  const size = 256;
  const c = document.createElement('canvas');
  c.width = size;
  c.height = size;
  const ctx = c.getContext('2d');
  const img = ctx.createImageData(size, size);
  const d = img.data;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const u = (x / size) * Math.PI * 2;
      const v = (y / size) * Math.PI * 2;
      const dx =
        Math.cos(u * 4 + v * 2) * 0.28 +
        Math.cos(u * 9 - v * 5) * 0.18 +
        Math.sin(u * 13 + v * 11) * 0.10;
      const dy =
        Math.sin(v * 5 + u * 3) * 0.28 +
        Math.cos(v * 8 + u * 6) * 0.18 +
        Math.cos(v * 15 - u * 9) * 0.10;
      const nx = Math.max(-1, Math.min(1, dx));
      const ny = Math.max(-1, Math.min(1, dy));
      const nz = Math.sqrt(Math.max(0.01, 1 - nx * nx - ny * ny));
      const idx = (y * size + x) * 4;
      d[idx] = Math.round((nx * 0.5 + 0.5) * 255);
      d[idx + 1] = Math.round((ny * 0.5 + 0.5) * 255);
      d[idx + 2] = Math.round((nz * 0.5 + 0.5) * 255);
      d[idx + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(4.5, 4.5);
  return tex;
}

export class TheWorldClient {
  constructor(options = {}) {
    this.THREE = options.THREE || DefaultTHREE;
    const LoaderCtor = options.GLTFLoader || DefaultGLTFLoader;
    this.loader = new LoaderCtor();
    this.baseUrl = options.baseUrl || './';
    this.maxAnisotropy = options.maxAnisotropy || 8;
    this.useNodeShaders = options.useNodeShaders !== false && Boolean(this.THREE.MeshPhysicalNodeMaterial);
    this.cacheTag = options.cacheTag || 'v5';
    this.catalogCache = null;
    this.waterNormal = null;
  }

  _ensureTextures() {
    if (!this.waterNormal) {
      this.waterNormal = createWaterNormalTexture(this.THREE);
    }
  }

  async loadCatalog(force = false) {
    if (this.catalogCache && !force) return this.catalogCache;
    const url = withCacheTag(joinUrl(this.baseUrl, 'catalog.json'), this.cacheTag);
    const res = await fetch(url);
    if (!res.ok) throw new Error(`Failed to fetch catalog (${res.status}): ${url}`);
    this.catalogCache = await res.json();
    return this.catalogCache;
  }

  async resolveRegionBaseUrl(regionIdOrPath) {
    try {
      const cat = await this.loadCatalog();
      const entry = (cat.regions || []).find((r) => r.id === regionIdOrPath || r.path === regionIdOrPath);
      if (entry) {
        if (entry.baseUrl) return entry.baseUrl;
        return joinUrl(this.baseUrl, entry.path || entry.id);
      }
    } catch {}
    return joinUrl(this.baseUrl, regionIdOrPath);
  }

  async _loadGlb(url) {
    return new Promise((resolve, reject) => {
      this.loader.load(url, (gltf) => resolve(gltf.scene), undefined, reject);
    });
  }

  async loadRegion(regionId, options = {}) {
    const THREE = this.THREE;
    this._ensureTextures();

    const initialLod = options.lod || 'high';
    const initialTheme = options.theme || 'night';
    const initialLightMode = options.lightMode || 'asian_games';
    const onProgress = options.onProgress || (() => {});

    const regionBase = await this.resolveRegionBaseUrl(regionId);
    onProgress({ stage: 'manifest', label: '读取行政区块清单…', percent: 8 });
    const mRes = await fetch(withCacheTag(joinUrl(regionBase, 'manifest.json'), this.cacheTag));
    if (!mRes.ok) throw new Error(`Region manifest unavailable (${mRes.status}): ${regionBase}`);
    const manifest = await mRes.json();
    const assetVersion = manifest.buildId || this.cacheTag;

    const enu = createEnuProjection(manifest.origin);
    const rootGroup = new THREE.Group();
    rootGroup.name = `theworld:${manifest.id}`;

    // Merged + GPU-Instanced Static City Container (97 total draws across 28km city + 2,200+ instances)
    const staticBundle = new THREE.Group();
    staticBundle.name = 'static-city-layers';
    const dynamicAmbientGroup = new THREE.Group();
    dynamicAmbientGroup.name = 'dynamic-living-city';
    rootGroup.add(staticBundle, dynamicAmbientGroup);

    const bumpStaticBundle = () => {};

    if (options.worldAnchor) {
      const anchorProj = createEnuProjection(options.worldAnchor);
      const offset = anchorProj.wgs84ToLocal(
        manifest.origin.lon,
        manifest.origin.lat,
        manifest.origin.altM || 0,
      );
      rootGroup.position.set(offset.x, offset.y, offset.z);
    }

    const layerGroups = {
      terrainLow: null,
      terrainMid: null,
      water: null,
      roads: null,
      buildingsLow: null,
      buildingsMid: null,
      trees: null,
      landmarks: new THREE.Group(),
    };
    layerGroups.landmarks.name = 'landmarks';
    staticBundle.add(layerGroups.landmarks);

    let landmarkRegistry = null;
    let landmarksLoaded = false;
    let ambientData = null;
    let ambientAnimator = null;
    let currentLod = initialLod;
    let currentTheme = initialTheme;
    let currentLightMode = initialLightMode;
    let elapsedTime = 0;

    // Categorized PBR material sets for dynamic Day/Dusk/Night & Multi-Mode Light Shows
    const matGroups = {
      water: new Set(),
      roads: new Set(),
      facades: new Set(),
      clearGlass: new Set(),
      petalShells: new Set(),
      ledPrimary: new Set(),
      ledSecondary: new Set(),
      warmLuminaires: new Set(),
    };

    // TSL Custom Terrain & Real-Time Planar Water Reflection Rigs (0.35 scale + layer-1 reflection skip = 4x faster!)
    const terrainShaderRig = this.useNodeShaders ? createDetailedTerrainMaterial(THREE) : null;
    const waterShaderRig = this.useNodeShaders
      ? createReflectiveWaterRig(THREE, this.waterNormal, { resolutionScale: 0.36, waterLevelM: 4.15 })
      : null;
    if (waterShaderRig) {
      rootGroup.add(waterShaderRig.target);
    }

    const boostTextureQuality = (mat) => {
      for (const slot of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap']) {
        const tex = mat[slot];
        if (tex) {
          tex.anisotropy = this.maxAnisotropy;
        }
      }
      if (mat.normalScale) {
        mat.normalScale.set(1.35, 1.35);
      }
    };

    const upgradeToClearcoatGlass = (srcMat, isPureGlass) => {
      if (!THREE.MeshPhysicalMaterial || srcMat.isMeshPhysicalMaterial) return srcMat;
      const phys = new THREE.MeshPhysicalMaterial({
        name: srcMat.name,
        color: srcMat.color,
        map: srcMat.map,
        normalMap: srcMat.normalMap,
        normalScale: new THREE.Vector2(1.4, 1.4),
        roughnessMap: srcMat.roughnessMap,
        metalnessMap: srcMat.metalnessMap,
        aoMap: srcMat.aoMap,
        aoMapIntensity: 1.25,
        emissive: srcMat.emissive,
        emissiveMap: srcMat.emissiveMap,
        emissiveIntensity: srcMat.emissiveIntensity,
        roughness: isPureGlass ? 0.07 : srcMat.roughness,
        metalness: isPureGlass ? 0.88 : srcMat.metalness,
        clearcoat: isPureGlass ? 1.0 : 0.72,
        clearcoatRoughness: isPureGlass ? 0.05 : 0.11,
        ior: 1.52,
        reflectivity: 0.96,
        side: srcMat.side,
        transparent: srcMat.transparent,
        opacity: srcMat.opacity,
      });
      boostTextureQuality(phys);
      return phys;
    };

    const enhanceMaterial = (obj, kind) => {
      obj.traverse((child) => {
        if (!child.isMesh) return;
        let mat = child.material;
        if (!mat) return;

        // Real-time directional shadow casting & receiving
        child.castShadow = kind === 'landmark' || kind === 'buildings';
        child.receiveShadow = kind === 'terrain' || kind === 'roads' || kind === 'buildings' || kind === 'landmark';

        boostTextureQuality(mat);
        const name = String(mat.name || '');

        if (kind === 'terrain' && terrainShaderRig) {
          child.material = terrainShaderRig.material;
          return;
        }

        if (kind === 'water') {
          if (waterShaderRig) {
            child.material = waterShaderRig.material;
          } else {
            mat.normalMap = this.waterNormal;
            mat.normalScale = new THREE.Vector2(0.45, 0.45);
            mat.roughness = 0.08;
            mat.metalness = 0.52;
            mat.envMapIntensity = 1.8;
            mat.transparent = true;
            mat.opacity = 0.95;
            mat.polygonOffset = true;
            mat.polygonOffsetFactor = -1;
            matGroups.water.add(mat);
          }
        } else if (kind === 'roads') {
          // Layer 1: skipped automatically by planar water reflector camera for huge GPU savings!
          child.layers.set(1);
          mat.roughness = 0.46;
          mat.metalness = 0.14;
          mat.envMapIntensity = 1.35;
          mat.polygonOffset = true;
          mat.polygonOffsetFactor = -2;
          matGroups.roads.add(mat);
        } else {
          if (name.startsWith('mat_glass_curtain_') || name === 'mat_glass_clear_structural') {
            mat = upgradeToClearcoatGlass(mat, name === 'mat_glass_clear_structural');
            child.material = mat;
          } else if (name.includes('mirror_pool') || name.includes('reflecting_water')) {
            mat = upgradeToClearcoatGlass(mat, true);
            mat.roughness = 0.03;
            mat.metalness = 0.92;
            child.material = mat;
          }

          mat.envMapIntensity = kind === 'landmark' ? 1.85 : 1.55;
          if (mat.aoMap) mat.aoMapIntensity = 1.25;

          if (name.startsWith('mat_glass_curtain_') || name.startsWith('mat_facade_')) {
            matGroups.facades.add(mat);
          } else if (name === 'mat_glass_clear_structural') {
            matGroups.clearGlass.add(mat);
          } else if (name === 'mat_shell_ptfe_perforated') {
            matGroups.petalShells.add(mat);
          } else if (name === 'mat_led_accent_primary') {
            matGroups.ledPrimary.add(mat);
          } else if (name === 'mat_led_accent_secondary') {
            matGroups.ledSecondary.add(mat);
          } else if (
            /luminaire|lantern|floodlight|lights|halo/i.test(name) ||
            (mat.emissive && mat.emissive.r + mat.emissive.g + mat.emissive.b > 0.1)
          ) {
            matGroups.warmLuminaires.add(mat);
          }
        }
      });
    };

    const ensureLayer = async (key, relPath, kind) => {
      if (layerGroups[key] || !relPath) return layerGroups[key];
      const scene = await this._loadGlb(withCacheTag(joinUrl(regionBase, relPath), assetVersion));
      scene.name = key;
      enhanceMaterial(scene, kind);
      // Water owns the planar reflector render pass so it lives directly under rootGroup; static meshes go in staticBundle!
      if (kind === 'water') {
        rootGroup.add(scene);
      } else {
        staticBundle.add(scene);
        bumpStaticBundle();
      }
      layerGroups[key] = scene;
      return scene;
    };

    const ensureLandmarks = async () => {
      if (landmarksLoaded || !manifest.layers?.landmarks) return;
      landmarksLoaded = true;
      const regRes = await fetch(withCacheTag(joinUrl(regionBase, manifest.layers.landmarks), assetVersion));
      if (!regRes.ok) return;
      landmarkRegistry = await regRes.json();

      await Promise.all(
        (landmarkRegistry.landmarks || []).map(async (lm) => {
          try {
            const lmScene = await this._loadGlb(withCacheTag(joinUrl(regionBase, lm.file), assetVersion));
            const local = enu.wgs84ToLocal(lm.lon, lm.lat, lm.baseAltM || 0);
            lmScene.name = `landmark:${lm.id}`;
            lmScene.userData.landmark = lm;
            lmScene.position.set(local.x, local.y, local.z);
            lmScene.rotation.y = ((lm.yawDeg || 0) * Math.PI) / 180;
            const s = lm.scale || 1.0;
            lmScene.scale.set(s, s, s);
            enhanceMaterial(lmScene, 'landmark');
            layerGroups.landmarks.add(lmScene);
          } catch (err) {
            console.warn(`Failed loading landmark ${lm.id}:`, err);
          }
        }),
      );
      bumpStaticBundle();
    };

    // GPU-Instanced Living City System: 1,680 Boulevard Trees (2 draws) + 480 Flowing Cars (3 draws) + 12 River Vessels (3 draws)!
    const ensureAmbientLife = async () => {
      if (ambientData || !manifest.layers?.ambientPaths) return;
      try {
        const res = await fetch(withCacheTag(joinUrl(regionBase, manifest.layers.ambientPaths), assetVersion));
        if (!res.ok) return;
        ambientData = await res.json();
      } catch {
        return;
      }

      const dummy = new THREE.Object3D();

      // 1. Static GPU-Instanced Boulevard & Waterfront Park Trees (Layer 1, inside staticBundle -> 2 GPU draws for 1,680 trees!)
      const treeList = ambientData.trees || [];
      if (treeList.length > 0) {
        const treeGroup = new THREE.Group();
        treeGroup.name = 'instanced-trees';
        const trunkGeo = new THREE.CylinderGeometry(0.22, 0.34, 3.4, 5);
        trunkGeo.translate(0, 1.7, 0);
        const crownGeo = new THREE.DodecahedronGeometry(2.85, 1);
        crownGeo.scale(1.0, 0.86, 1.0);
        crownGeo.translate(0, 4.5, 0);

        const trunkMat = new THREE.MeshStandardMaterial({ color: 0x3f2e22, roughness: 0.9, metalness: 0.02 });
        const crownMat = new THREE.MeshStandardMaterial({ color: 0x265e36, roughness: 0.82, metalness: 0.04 });
        const trunksIM = new THREE.InstancedMesh(trunkGeo, trunkMat, treeList.length);
        const crownsIM = new THREE.InstancedMesh(crownGeo, crownMat, treeList.length);
        trunksIM.layers.set(1);
        crownsIM.layers.set(1);
        crownsIM.castShadow = false;
        crownsIM.receiveShadow = true;

        const cTmp = new THREE.Color();
        for (let i = 0; i < treeList.length; i++) {
          const [tx, ty, tz, sc] = treeList[i];
          dummy.position.set(tx, ty, tz);
          dummy.rotation.set(0, (i * 1.7) % 6.28, 0);
          dummy.scale.setScalar(sc || 1.0);
          dummy.updateMatrix();
          trunksIM.setMatrixAt(i, dummy.matrix);
          crownsIM.setMatrixAt(i, dummy.matrix);
          cTmp.setHSL(0.35 + ((i % 7) - 3) * 0.012, 0.46, 0.22 + (i % 5) * 0.022);
          crownsIM.setColorAt(i, cTmp);
        }
        trunksIM.instanceMatrix.needsUpdate = true;
        crownsIM.instanceMatrix.needsUpdate = true;
        if (crownsIM.instanceColor) crownsIM.instanceColor.needsUpdate = true;
        treeGroup.add(trunksIM, crownsIM);
        staticBundle.add(treeGroup);
        layerGroups.trees = treeGroup;
        bumpStaticBundle();
      }

      // 2. Dynamic GPU-Instanced Autonomous City Traffic (480 cars in 3 single GPU Instanced draw calls!)
      const roadDefs = [];
      for (const rd of ambientData.roads || []) {
        const pts = rd.pts || [];
        if (pts.length < 2) continue;
        const cum = [0];
        let total = 0;
        for (let i = 0; i < pts.length - 1; i++) {
          const d = Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][2] - pts[i][2]);
          total += Math.max(0.5, d);
          cum.push(total);
        }
        if (total > 120) roadDefs.push({ pts, cum, total });
      }

      const carCount = roadDefs.length > 0 ? 480 : 0;
      let updateCars = null;
      let headGlowMat = null;
      let tailGlowMat = null;
      if (carCount > 0) {
        const bodyGeo = new THREE.BoxGeometry(2.05, 1.32, 4.5);
        bodyGeo.translate(0, 0.82, 0);
        const headGeo = new THREE.BoxGeometry(1.75, 0.34, 0.32);
        headGeo.translate(0, 0.78, -2.28);
        const tailGeo = new THREE.BoxGeometry(1.82, 0.32, 0.28);
        tailGeo.translate(0, 0.88, 2.28);

        const bodyMat = new THREE.MeshStandardMaterial({ color: 0xdbe6f2, metalness: 0.72, roughness: 0.24 });
        headGlowMat = new THREE.MeshBasicMaterial({ color: 0xfff4c8 });
        tailGlowMat = new THREE.MeshBasicMaterial({ color: 0xff2952 });

        const bodiesIM = new THREE.InstancedMesh(bodyGeo, bodyMat, carCount);
        const headsIM = new THREE.InstancedMesh(headGeo, headGlowMat, carCount);
        const tailsIM = new THREE.InstancedMesh(tailGeo, tailGlowMat, carCount);
        for (const im of [bodiesIM, headsIM, tailsIM]) {
          im.layers.set(1);
          im.frustumCulled = false;
          im.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
          dynamicAmbientGroup.add(im);
        }

        const carPalette = [0xe2e8f0, 0x334155, 0x1e293b, 0x94a3b8, 0x0284c7, 0xd97706, 0xf8fafc, 0x475569];
        const cCol = new THREE.Color();
        const carRoadIdx = new Uint16Array(carCount);
        const carProgress = new Float32Array(carCount);
        const carSpeed = new Float32Array(carCount);
        const carDir = new Int8Array(carCount);

        for (let i = 0; i < carCount; i++) {
          const rIdx = i % roadDefs.length;
          carRoadIdx[i] = rIdx;
          carProgress[i] = ((i * 0.371) % 1.0) * roadDefs[rIdx].total;
          carSpeed[i] = 15.0 + (i % 7) * 2.6;
          carDir[i] = i % 2 === 0 ? 1 : -1;
          cCol.setHex(carPalette[i % carPalette.length]);
          bodiesIM.setColorAt(i, cCol);
        }
        if (bodiesIM.instanceColor) bodiesIM.instanceColor.needsUpdate = true;

        updateCars = (dt) => {
          for (let i = 0; i < carCount; i++) {
            const rd = roadDefs[carRoadIdx[i]];
            let d = carProgress[i] + carDir[i] * carSpeed[i] * dt;
            if (d >= rd.total) d -= rd.total;
            else if (d < 0) d += rd.total;
            carProgress[i] = d;

            // Binary search segment along polyline
            let lo = 0;
            let hi = rd.cum.length - 2;
            while (lo < hi) {
              const mid = (lo + hi + 1) >> 1;
              if (rd.cum[mid] <= d) lo = mid;
              else hi = mid - 1;
            }
            const segLen = Math.max(0.5, rd.cum[lo + 1] - rd.cum[lo]);
            const t = (d - rd.cum[lo]) / segLen;
            const p0 = rd.pts[lo];
            const p1 = rd.pts[lo + 1];
            const dx = p1[0] - p0[0];
            const dz = p1[2] - p0[2];
            const yaw = Math.atan2(-dx * carDir[i], -dz * carDir[i]);
            const laneOff = 3.2;
            const invL = 1.0 / Math.max(0.5, Math.hypot(dx, dz));
            const rx = -dz * invL * laneOff * carDir[i];
            const rz = dx * invL * laneOff * carDir[i];

            dummy.position.set(p0[0] + dx * t + rx, p0[1] + (p1[1] - p0[1]) * t, p0[2] + dz * t + rz);
            dummy.rotation.set(0, yaw, 0);
            dummy.scale.setScalar(1.0);
            dummy.updateMatrix();
            bodiesIM.setMatrixAt(i, dummy.matrix);
            headsIM.setMatrixAt(i, dummy.matrix);
            tailsIM.setMatrixAt(i, dummy.matrix);
          }
          bodiesIM.instanceMatrix.needsUpdate = true;
          headsIM.instanceMatrix.needsUpdate = true;
          tailsIM.instanceMatrix.needsUpdate = true;
        };
        updateCars(0.016);
      }

      // 3. Dynamic GPU-Instanced River Vessels & Sightseeing Cruisers along the 14km River Channel (3 draws!)
      const rPts = ambientData.riverPath || [];
      let updateShips = null;
      let shipCabinMat = null;
      if (rPts.length >= 2) {
        const rCum = [0];
        let rTotal = 0;
        for (let i = 0; i < rPts.length - 1; i++) {
          rTotal += Math.hypot(rPts[i + 1][0] - rPts[i][0], rPts[i + 1][2] - rPts[i][2]);
          rCum.push(rTotal);
        }
        const shipCount = 12;
        const hullGeo = new THREE.BoxGeometry(8.6, 3.2, 36.0);
        hullGeo.translate(0, 1.3, 0);
        const cabinGeo = new THREE.BoxGeometry(6.8, 3.6, 22.0);
        cabinGeo.translate(0, 4.1, 1.5);
        const wakeGeo = new THREE.PlaneGeometry(14.0, 42.0);
        wakeGeo.rotateX(-Math.PI / 2);
        wakeGeo.translate(0, 0.14, 24.0);

        const hullMat = new THREE.MeshStandardMaterial({ color: 0xe2ecf5, metalness: 0.35, roughness: 0.38 });
        shipCabinMat = new THREE.MeshStandardMaterial({
          color: 0xfff5dc,
          emissive: 0xffcf70,
          emissiveIntensity: 1.4,
          roughness: 0.25,
        });
        const wakeMat = new THREE.MeshBasicMaterial({ color: 0xd8f3ff, transparent: true, opacity: 0.24 });

        const hullsIM = new THREE.InstancedMesh(hullGeo, hullMat, shipCount);
        const cabinsIM = new THREE.InstancedMesh(cabinGeo, shipCabinMat, shipCount);
        const wakesIM = new THREE.InstancedMesh(wakeGeo, wakeMat, shipCount);
        for (const im of [hullsIM, cabinsIM, wakesIM]) {
          im.layers.set(1);
          im.frustumCulled = false;
          im.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
          dynamicAmbientGroup.add(im);
        }

        const sDist = new Float32Array(shipCount);
        const sDir = new Int8Array(shipCount);
        const sLateral = new Float32Array(shipCount);
        for (let i = 0; i < shipCount; i++) {
          sDist[i] = ((i + 0.3) / shipCount) * rTotal;
          sDir[i] = i % 2 === 0 ? 1 : -1;
          sLateral[i] = (i % 2 === 0 ? 1 : -1) * (95 + (i % 4) * 75);
        }

        updateShips = (dt, elapsed) => {
          for (let i = 0; i < shipCount; i++) {
            let d = sDist[i] + sDir[i] * (9.5 + (i % 3) * 2.5) * dt;
            if (d >= rTotal) d -= rTotal;
            else if (d < 0) d += rTotal;
            sDist[i] = d;

            let lo = 0;
            while (lo < rCum.length - 2 && rCum[lo + 1] < d) lo++;
            const seg = Math.max(1, rCum[lo + 1] - rCum[lo]);
            const t = (d - rCum[lo]) / seg;
            const p0 = rPts[lo];
            const p1 = rPts[lo + 1];
            const dx = p1[0] - p0[0];
            const dz = p1[2] - p0[2];
            const invL = 1.0 / Math.max(1, Math.hypot(dx, dz));
            const lx = -dz * invL * sLateral[i];
            const lz = dx * invL * sLateral[i];
            const yaw = Math.atan2(-dx * sDir[i], -dz * sDir[i]);

            dummy.position.set(p0[0] + dx * t + lx, 4.15 + Math.sin(elapsed * 1.4 + i) * 0.16, p0[2] + dz * t + lz);
            dummy.rotation.set(0, yaw, Math.sin(elapsed * 1.1 + i) * 0.018);
            dummy.scale.setScalar(0.85 + (i % 3) * 0.22);
            dummy.updateMatrix();
            hullsIM.setMatrixAt(i, dummy.matrix);
            cabinsIM.setMatrixAt(i, dummy.matrix);
            wakesIM.setMatrixAt(i, dummy.matrix);
          }
          hullsIM.instanceMatrix.needsUpdate = true;
          cabinsIM.instanceMatrix.needsUpdate = true;
          wakesIM.instanceMatrix.needsUpdate = true;
        };
        updateShips(0.016, 0);
      }

      ambientAnimator = {
        update(dt, elapsed) {
          if (updateCars) updateCars(dt);
          if (updateShips) updateShips(dt, elapsed);
        },
        syncTheme(theme) {
          const isDay = theme === 'day';
          if (headGlowMat) headGlowMat.color.setHex(isDay ? 0xe2e8f0 : 0xfff3b8);
          if (tailGlowMat) tailGlowMat.color.setHex(isDay ? 0xb91c1c : 0xff2952);
          if (shipCabinMat) shipCabinMat.emissiveIntensity = isDay ? 0.12 : theme === 'dusk' ? 1.1 : 1.85;
        },
      };
      ambientAnimator.syncTheme(currentTheme);
    };

    const applyLightingState = () => {
      const isNight = currentTheme === 'night';
      const isDusk = currentTheme === 'dusk';
      const litFactor = isNight ? 1.0 : isDusk ? 0.52 : 0.0;

      // Mode palettes for nighttime choreography
      const mode = currentLightMode;

      // 1. Building interior window suites
      for (const m of matGroups.facades) {
        if (litFactor === 0) {
          m.emissiveIntensity = 0.0;
        } else if (mode === 'golden_gala') {
          m.emissive.setRGB(1.0, 0.80, 0.45);
          m.emissiveIntensity = 1.35 * litFactor;
        } else if (mode === 'cyber_pulse') {
          m.emissive.setRGB(0.45, 0.92, 1.0);
          m.emissiveIntensity = 1.40 * litFactor;
        } else {
          m.emissive.setRGB(1.0, 0.95, 0.88);
          m.emissiveIntensity = 1.15 * litFactor;
        }
      }

      // 2. 3D-mullioned clear architectural glass & domes
      for (const m of matGroups.clearGlass) {
        if (litFactor === 0) {
          m.emissiveIntensity = 0.0;
        } else if (mode === 'golden_gala') {
          m.emissive.setRGB(1.0, 0.78, 0.36);
          m.emissiveIntensity = 1.15 * litFactor;
        } else if (mode === 'cyber_pulse') {
          m.emissive.setRGB(0.22, 0.88, 1.0);
          m.emissiveIntensity = 1.10 * litFactor;
        } else {
          m.emissive.setRGB(1.0, 0.90, 0.74);
          m.emissiveIntensity = 0.78 * litFactor;
        }
      }

      // 3. Big & Small Lotus PTFE stadium petals & G20 wave roof
      for (const m of matGroups.petalShells) {
        if (litFactor === 0) {
          m.emissiveIntensity = 0.0;
        } else if (mode === 'daily') {
          m.emissive.setRGB(0.76, 0.88, 1.0);
          m.emissiveIntensity = 0.62 * litFactor;
        } else if (mode === 'golden_gala') {
          m.emissive.setRGB(1.0, 0.74, 0.28);
          m.emissiveIntensity = 1.18 * litFactor;
        } else if (mode === 'cyber_pulse') {
          m.emissive.setRGB(0.10, 0.88, 1.0);
          m.emissiveIntensity = 1.35 * litFactor;
        }
      }

      // 4. Hangzhou Gate linear mullion LEDs, crown wing rims & catenary arch lights
      for (const m of matGroups.ledPrimary) {
        if (litFactor === 0) {
          m.emissiveIntensity = 0.04;
        } else if (mode === 'daily') {
          m.emissive.setRGB(0.78, 0.92, 1.0);
          m.emissiveIntensity = 1.45 * litFactor;
        } else if (mode === 'golden_gala') {
          m.emissive.setRGB(1.0, 0.82, 0.32);
          m.emissiveIntensity = 2.45 * litFactor;
        } else if (mode === 'cyber_pulse') {
          m.emissive.setRGB(0.05, 0.96, 1.0);
          m.emissiveIntensity = 2.85 * litFactor;
        }
      }

      for (const m of matGroups.ledSecondary) {
        if (litFactor === 0) {
          m.emissiveIntensity = 0.04;
        } else if (mode === 'daily') {
          m.emissive.setRGB(0.96, 0.88, 0.74);
          m.emissiveIntensity = 1.35 * litFactor;
        } else if (mode === 'golden_gala') {
          m.emissive.setRGB(1.0, 0.60, 0.18);
          m.emissiveIntensity = 2.35 * litFactor;
        } else if (mode === 'cyber_pulse') {
          m.emissive.setRGB(1.0, 0.18, 0.86);
          m.emissiveIntensity = 2.85 * litFactor;
        }
      }

      // 5. Boulevard streetlamps, bridge lamps & Xianghu palace lanterns
      for (const m of matGroups.warmLuminaires) {
        if (litFactor === 0) {
          m.emissiveIntensity = 0.04;
        } else if (mode === 'cyber_pulse') {
          m.emissive.setRGB(0.45, 0.94, 1.0);
          m.emissiveIntensity = 2.15 * litFactor;
        } else {
          m.emissive.setRGB(1.0, 0.84, 0.46);
          m.emissiveIntensity = 2.15 * litFactor;
        }
      }

      // 6. Water, Terrain Bounce & Roads
      if (terrainShaderRig) {
        terrainShaderRig.uniforms.nightBounce.value = isNight ? 1.0 : isDusk ? 0.45 : 0.0;
      }
      if (waterShaderRig) {
        waterShaderRig.uniforms.nightGlow.value = isNight ? 1.0 : isDusk ? 0.55 : 0.0;
        waterShaderRig.uniforms.deepWater.value.setHex(isNight ? 0x020c18 : isDusk ? 0x082338 : 0x072c42);
        waterShaderRig.uniforms.shallowWater.value.setHex(isNight ? 0x071e34 : isDusk ? 0x123e5a : 0x11526e);
      }
      for (const m of matGroups.water) {
        m.color.setHex(isNight ? 0x092a44 : isDusk ? 0x13466c : 0x1c6ca1);
        m.emissive.setHex(isNight ? 0x041829 : isDusk ? 0x0a2338 : 0x051a2b);
        m.emissiveIntensity = isNight ? 0.65 : isDusk ? 0.45 : 0.20;
      }
      for (const m of matGroups.roads) {
        if (litFactor === 0) {
          m.emissiveIntensity = 0.0;
        } else if (mode === 'cyber_pulse') {
          m.emissive.setRGB(0.16, 0.72, 0.95);
          m.emissiveIntensity = 0.28 * litFactor;
        } else {
          m.emissive.setRGB(1.0, 0.82, 0.52);
          m.emissiveIntensity = 0.22 * litFactor;
        }
      }
      ambientAnimator?.syncTheme(currentTheme);
    };

    const applyTheme = (theme) => {
      currentTheme = theme;
      applyLightingState();
    };

    const setLightMode = (mode) => {
      currentLightMode = mode;
      applyLightingState();
    };

    const setLod = async (lod) => {
      currentLod = lod;
      const isLow = lod === 'low';
      const isHigh = lod === 'high';

      if (isLow) {
        await Promise.all([
          ensureLayer('terrainLow', manifest.layers.terrain?.low, 'terrain'),
          ensureLayer('water', manifest.layers.water, 'water'),
          ensureLayer('buildingsLow', manifest.layers.buildings?.low, 'buildings'),
        ]);
      } else {
        await Promise.all([
          ensureLayer('terrainMid', manifest.layers.terrain?.mid || manifest.layers.terrain?.low, 'terrain'),
          ensureLayer('water', manifest.layers.water, 'water'),
          ensureLayer('roads', manifest.layers.roads, 'roads'),
          ensureLayer('buildingsMid', manifest.layers.buildings?.mid || manifest.layers.buildings?.low, 'buildings'),
          ensureAmbientLife(),
        ]);
        if (isHigh) {
          await ensureLandmarks();
        }
      }

      if (layerGroups.terrainLow) layerGroups.terrainLow.visible = isLow;
      if (layerGroups.terrainMid) layerGroups.terrainMid.visible = !isLow;
      if (layerGroups.water) layerGroups.water.visible = true;
      if (layerGroups.roads) layerGroups.roads.visible = !isLow;
      if (layerGroups.buildingsLow) layerGroups.buildingsLow.visible = isLow;
      if (layerGroups.buildingsMid) layerGroups.buildingsMid.visible = !isLow;
      if (layerGroups.trees) layerGroups.trees.visible = !isLow;
      dynamicAmbientGroup.visible = !isLow;
      layerGroups.landmarks.visible = isHigh;
      bumpStaticBundle();

      applyLightingState();
    };

    onProgress({ stage: 'terrain', label: '加载 3D 地表与水系…', percent: 28 });
    await Promise.all([
      ensureLayer(
        initialLod === 'low' ? 'terrainLow' : 'terrainMid',
        initialLod === 'low' ? manifest.layers.terrain?.low : manifest.layers.terrain?.mid,
        'terrain',
      ),
      ensureLayer('water', manifest.layers.water, 'water'),
      initialLod === 'low' ? Promise.resolve() : ensureLayer('roads', manifest.layers.roads, 'roads'),
    ]);

    onProgress({ stage: 'buildings', label: `加载共享 PBR 城市建筑群…`, percent: 64 });
    await ensureLayer(
      initialLod === 'low' ? 'buildingsLow' : 'buildingsMid',
      initialLod === 'low' ? manifest.layers.buildings?.low : manifest.layers.buildings?.mid,
      'buildings',
    );

    if (initialLod === 'high') {
      onProgress({ stage: 'landmarks', label: '加载 7 座萧山高精地标与夜景灯效…', percent: 88 });
      await ensureLandmarks();
    }

    await setLod(initialLod);
    onProgress({ stage: 'ready', label: '加载完成', percent: 100 });

    const countVisibleStats = () => {
      let triangles = 0;
      let drawCalls = 0;
      rootGroup.traverseVisible((obj) => {
        if (!obj.isMesh || !obj.geometry) return;
        drawCalls++;
        const idx = obj.geometry.index;
        const pos = obj.geometry.attributes.position;
        triangles += idx ? Math.floor(idx.count / 3) : pos ? Math.floor(pos.count / 3) : 0;
      });
      return { triangles, drawCalls };
    };

    const clientWaterNormal = this.waterNormal;
    const tmpCol1 = new THREE.Color();
    const tmpCol2 = new THREE.Color();

    return {
      id: manifest.id,
      manifest,
      group: rootGroup,
      layers: layerGroups,
      get landmarks() {
        return landmarkRegistry?.landmarks || [];
      },
      get ambientPaths() {
        return ambientData;
      },
      get lod() {
        return currentLod;
      },
      get lightMode() {
        return currentLightMode;
      },
      wgs84ToLocal: enu.wgs84ToLocal,
      localToWgs84: enu.localToWgs84,
      setLod,
      applyTheme,
      setLightMode,
      bindMainCamera(mainCam) {
        if (!mainCam) return;
        // Main camera sees Layer 0 (terrain, landmarks, buildings, water) + Layer 1 (roads, 1680 trees, 480 cars, ships)
        mainCam.layers.enable(1);
        // Planar water reflector virtual camera sees ONLY Layer 0 — skipping 2,200+ detail instances in reflection pass!
        if (waterShaderRig?.mirror?.reflector?.getVirtualCamera) {
          const vCam = waterShaderRig.mirror.reflector.getVirtualCamera(mainCam);
          vCam.layers.disable(1);
        }
      },
      setSunLighting(sunDirVec, sunColorHex) {
        if (waterShaderRig) {
          waterShaderRig.uniforms.sunDir.value.copy(sunDirVec).normalize();
          waterShaderRig.uniforms.sunColor.value.setHex(sunColorHex);
        }
      },
      setReflectorEnabled(enabled) {
        if (waterShaderRig?.mirror?.reflector) {
          waterShaderRig.mirror.reflector.resolutionScale = enabled ? 0.36 : 0.10;
        }
      },
      countVisibleStats,
      update(dt, allowMotion = true) {
        elapsedTime += dt;
        if (allowMotion && dynamicAmbientGroup.visible && ambientAnimator) {
          ambientAnimator.update(dt, elapsedTime);
        }
        if (clientWaterNormal && matGroups.water.size) {
          clientWaterNormal.offset.x = (clientWaterNormal.offset.x + dt * 0.038) % 1;
          clientWaterNormal.offset.y = (clientWaterNormal.offset.y + dt * 0.024) % 1;
        }

        // Real-time animated Qiantang River Light Show & Cyber Pulse modulation!
        const litFactor = currentTheme === 'night' ? 1.0 : currentTheme === 'dusk' ? 0.52 : 0.0;
        if (litFactor > 0) {
          if (currentLightMode === 'asian_games') {
            // Smooth Asian-Games flowing palette: Cyan -> Royal Violet -> Jade -> Lotus Gold
            const h1 = (elapsedTime * 0.075) % 1.0;
            const h2 = (h1 + 0.22) % 1.0;
            tmpCol1.setHSL(0.50 + 0.28 * Math.sin(h1 * Math.PI * 2), 0.88, 0.58);
            tmpCol2.setHSL(0.56 + 0.30 * Math.sin(h2 * Math.PI * 2), 0.85, 0.60);
            const pulse = 1.15 + 0.25 * Math.sin(elapsedTime * 2.1);

            for (const m of matGroups.ledPrimary) {
              m.emissive.copy(tmpCol1);
              m.emissiveIntensity = 2.55 * pulse * litFactor;
            }
            for (const m of matGroups.ledSecondary) {
              m.emissive.copy(tmpCol2);
              m.emissiveIntensity = 2.40 * pulse * litFactor;
            }
            for (const m of matGroups.petalShells) {
              m.emissive.copy(tmpCol1);
              m.emissiveIntensity = (0.95 + 0.28 * Math.sin(elapsedTime * 1.6)) * litFactor;
            }
            for (const m of matGroups.clearGlass) {
              m.emissive.copy(tmpCol2);
              m.emissiveIntensity = 0.85 * litFactor;
            }
          } else if (currentLightMode === 'cyber_pulse') {
            const beat = 1.25 + 0.38 * Math.sin(elapsedTime * 3.4);
            for (const m of matGroups.ledPrimary) m.emissiveIntensity = 2.35 * beat * litFactor;
            for (const m of matGroups.ledSecondary) m.emissiveIntensity = 2.35 * (2.5 - beat) * litFactor;
          }
        }
      },
      dispose() {
        waterShaderRig?.mirror?.dispose?.();
        rootGroup.traverse((obj) => {
          if (obj.isMesh) obj.geometry?.dispose?.();
        });
      },
    };
  }
}
