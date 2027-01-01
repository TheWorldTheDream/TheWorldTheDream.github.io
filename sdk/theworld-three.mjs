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
import { createStreetInstances, streetBatch } from './theworld-street-instances.mjs';
import * as TSL from '../vendor/three/three.tsl.js';
import { GLTFLoader as DefaultGLTFLoader } from '../vendor/three/addons/loaders/GLTFLoader.js';
import { cityMeshopt } from './theworld-meshopt.mjs';
import { createDetailedTerrainMaterial, createReflectiveWaterRig } from './theworld-tsl-shaders.mjs?v=17';
import { photographic } from './theworld-natural.mjs?v=2';
import { clipWaterCoverage, createWaterSurfaceSampler, waterCoverageOrder } from './theworld-water.mjs';
import { createTerrainCoverage } from './theworld-ground.mjs?v=16';
import { createBuildingDetail } from './theworld-building-detail.mjs?v=17';
import { loadEntryView } from './theworld-entry.mjs?v=2';
import { createMaterialAtlas } from './theworld-material-atlas.mjs';

import { preparePreviews } from './theworld-view.mjs?v=15';
import { transformMesh } from './theworld-spatial.mjs';
import { createLandmarkQueue } from './theworld-landmark-queue.mjs';
import { createCityStream, mapLimited } from './theworld-stream.mjs?v=15';

const RAD = Math.PI / 180;

// Optional authored luminaire colour in linear RGB. Invalid glTF extras
// should receive the same fallback and pool key as a legacy material.
function nightColor(material) {
  const rgb = material.userData.nightColor;
  return Array.isArray(rgb) && rgb.length === 3 &&
    rgb.every(v => Number.isFinite(v) && v >= 0 && v <= 1) ? rgb : null;
}

// Keep surveyed pavement in its original ENU frame. At approach distances
// centimetres between paint, paving and grass can round to the same depth.
// Draw in construction order, with a small integer bias for each surface.
const airfieldOrder = { grass: 1, apron: 2, shoulder: 3, taxiway: 4, runway: 5, yellow: 6, white: 7 };

// Keep subpixel edge lights visible on distant night approaches. The analytic
// halo stays centred on each connected GLB lens. No new fixture positions.
function lampBloom(THREE, mesh, src) {
  const { index, attributes: { position: p } } = mesh.geometry;
  if (!index || !p || src.map || src.emissiveMap) return src;
  const parents = Array.from({ length: p.count }, (_, i) => i);
  const root = i => {
    while (parents[i] !== i) i = parents[i];
    return i;
  };
  for (let i = 0; i < index.count; i += 3) {
    const a = root(index.getX(i));
    parents[root(index.getX(i + 1))] = a;
    parents[root(index.getX(i + 2))] = a;
  }
  const centres = new Map();
  for (let i = 0; i < p.count; i++) {
    const id = root(i);
    if (!centres.has(id)) centres.set(id, new THREE.Vector3());
    const c = centres.get(id);
    c.x += p.getX(i);
    c.z += p.getZ(i);
    c.y++;
  }
  const spread = new Float32Array(2 * p.count);
  for (let i = 0; i < p.count; i++) {
    const c = centres.get(root(i));
    const dx = p.getX(i) - c.x / c.y;
    const dz = p.getZ(i) - c.z / c.y;
    if (dx * dx + dz * dz > 1) return src;
    spread.set([dx, dz], i * 2);
  }
  mesh.geometry.setAttribute('lampOffset', new THREE.BufferAttribute(spread, 2));
  const mat = new THREE.MeshStandardNodeMaterial({
    name: src.name, color: src.color, emissive: src.emissive, emissiveIntensity: src.emissiveIntensity,
    roughness: src.roughness, metalness: src.metalness, side: src.side,
  });
  const night = mat.userData.airfieldGlow = TSL.uniform(0);
  const offset = TSL.attribute('lampOffset', 'vec2');
  const depth = TSL.modelViewMatrix.mul(TSL.vec4(TSL.positionLocal, 1)).z.negate();
  // A 1.5-pixel diameter in the current render target. Never shrink a close
  // light or enlarge a distant one beyond 6.4 times the authored radius.
  const apparentRadius = depth.mul(1.5).div(TSL.cameraProjectionMatrix.element(1).y.mul(TSL.screenSize.y));
  const spreadFactor = TSL.clamp(apparentRadius.div(TSL.max(TSL.length(offset), .02)).sub(1), 0, 5.4).mul(night);
  mat.positionNode = TSL.positionLocal.add(TSL.vec3(offset.x, 0, offset.y).mul(spreadFactor));
  src.dispose();
  return mat;
}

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
  if (!tag || /^https:\/\/raw\.githubusercontent\.com\/[^/]+\/[^/]+\/[0-9a-f]{40}\//i.test(url)) return url;
  return `${url}${url.includes('?') ? '&' : '?'}v=${encodeURIComponent(tag)}`;
}

function submoduleFor(catalog, regionIdOrPath) {
  const clean = String(regionIdOrPath || '').replace(/^\/+|\/+$/g, '');
  return Object.entries(catalog?.submodules || {}).find(([prefix]) => clean === prefix || clean.startsWith(prefix + '/'));
}

// Mid and high share geometry. Queue rapid changes so each mesh loads once.
function serializeLodChanges(apply) {
  let pending = Promise.resolve();
  return (lod) => {
    const next = pending.then(() => apply(lod));
    pending = next.catch(() => {});
    return next;
  };
}

function districtClusterWindow(enu, districts, maxHighDistricts = 4, maxMidDistricts = 4, maxLowDistricts = Infinity) {
  const districtBounds = districts.map((region) => {
    const [w, s, e, n] = region.manifest.bounds;
    const a = enu.wgs84ToLocal(w, n), b = enu.wgs84ToLocal(e, s);
    const o = enu.wgs84ToLocal(region.manifest.origin.lon, region.manifest.origin.lat);
    return {
      region,
      minX: Math.min(a.x, b.x),
      maxX: Math.max(a.x, b.x),
      minZ: Math.min(a.z, b.z),
      maxZ: Math.max(a.z, b.z),
      ox: o.x,
      oz: o.z,
    };
  });
  return ({ x, z }, lod) => {
    const score = (d) => {
      const boxDist = Math.hypot(Math.max(0, d.minX - x, x - d.maxX), Math.max(0, d.minZ - z, z - d.maxZ));
      const originDist = Math.hypot(d.ox - x, d.oz - z);
      return boxDist * 0.65 + originDist * 0.35;
    };
    const ranked = [...districtBounds].sort((u, v) => score(u) - score(v));
    const plan = new Map(ranked.map(({region}, i) => [region, i < maxLowDistricts ? 'low' : 'surface']));
    if (lod !== 'low') {
      for (const { region } of ranked.slice(0, maxHighDistricts)) {
        plan.set(region, lod);
      }
      if (lod === 'high' && maxMidDistricts > 0) {
        for (const { region } of ranked.slice(maxHighDistricts, maxHighDistricts + maxMidDistricts)) {
          plan.set(region, 'mid');
        }
      }
    }
    return plan;
  };
}

// Rank projected rectangles, not their origins. A river crossing a tile edge
// and the district on the opposite bank should be visible at the same time.
function metroWindow(enu, tiles, districts, settings) {
  const rect = (region) => {
    const [w, s, e, n] = region.manifest.bounds;
    const a = enu.wgs84ToLocal(w, n), b = enu.wgs84ToLocal(e, s);
    return { region, a, b };
  };
  const tileBounds = tiles.map(rect);
  const districtBounds = districts.map(rect);
  const intersects = (t, d) => t.a.x < d.b.x && t.a.z < d.b.z && t.b.x > d.a.x && t.b.z > d.a.z;
  return ({ x, z }, lod) => {
    const distance = ({ a, b }) => Math.hypot(Math.max(0, a.x - x, x - b.x), Math.max(0, a.z - z, z - b.z));
    const rank = (items, radius, limit) => items.filter((r) => distance(r) <= radius)
      .sort((a, b) => distance(a) - distance(b)).slice(0, limit);
    const nearby = rank(tileBounds, settings.radiusM ?? 7200, settings.maxTiles ?? 10);
    const plan = new Map(nearby.map(({ region }) => [region, lod]));
    if (lod !== 'low') {
      // Mid context omits each district's buildings. Restore the low massing
      // where a tile overlaps a district outside the detailed window.
      const visible = districtBounds.filter((d) => nearby.some((t) => intersects(t, d)));
      for (const { region } of visible) plan.set(region, 'low');
      for (const { region } of rank(visible, settings.districtRadiusM ?? 5600, settings.maxDistricts ?? 4)) {
        plan.set(region, lod);
      }
    }
    return plan;
  };
}

// Mountainous sites cannot use elevation as a proxy for building height.
// A wall triangle in build_region._extrude_prism spans the full facade, with
// V=0 at the eave and one UV repeat every 12 m. Allow for the foundation.
function markFacadeHeights(THREE, geometry) {
  const { uv, normal, color, facadeHeight } = geometry.attributes;
  if (facadeHeight) return true;
  const { index } = geometry;
  if (!index || !uv || !normal || !color) return false;
  const heights = new Float32Array(uv.count);
  for (let i = 0; i < index.count; i += 3) {
    const a = index.getX(i), b = index.getX(i + 1), c = index.getX(i + 2);
    if (Math.abs(normal.getY(a)) > 0.001) continue;
    // Skip the two industrial palettes even for factories on steep ground.
    const r = Math.round(100 * color.getX(a)), g = Math.round(100 * color.getY(a));
    if ((r === 56 && g === 60) || (r === 58 && g === 64)) continue;
    const height = Math.max(uv.getY(a), uv.getY(b), uv.getY(c)) * 12 - 2.6;
    heights[a] = heights[b] = heights[c] = Math.max(0, height);
  }
  geometry.setAttribute('facadeHeight', new THREE.BufferAttribute(heights, 1));
  return true;
}

// Keep one draw per context tile. Reuse two existing district textures for
// taller walls, keeping the original per-building vertex tint.
function metroContextFacade(THREE, districts, pinned, contextStyle) {
  const materials = new Map();
  for (const district of districts) {
    district.layers.buildingsMid?.traverse(({ material }) => {
      if (material?.map && material.emissiveMap) materials.set(material.name, material);
    });
  }
  const flats = materials.get('mat_facade_residential_modern');
  const offices = materials.get('mat_facade_office_stone');
  if (!flats || !offices) return null;
  // These two stay in their original lighting groups when their district
  // leaves the view. The context still uses their maps and uniforms.
  pinned?.add(flats);
  pinned?.add(offices);

  // build_region._extrude_prism gives walls a top-down V at 12 m per repeat.
  // Reconstruct the eave elevation to exclude low-rise sheds. Shanghai's grade
  // is 2–6 m. The normal mask excludes roofs and sloped structures.
  const uv = TSL.uv();
  const eave = pinned ? TSL.attribute('facadeHeight', 'float') : TSL.positionLocal.y.add(uv.y.mul(12));
  const coastalRows = ['san-francisco', 'sydney'].includes(contextStyle);
  const wall = TSL.abs(TSL.normalLocal.y).lessThan(0.001)
    .select(coastalRows
      ? TSL.smoothstep(3.5, 14, eave).mul(0.52).add(TSL.smoothstep(24, 50, eave).mul(0.28))
      : TSL.smoothstep(pinned ? 14 : 24, pinned ? 24 : 34, eave), TSL.float(0));
  const tower = TSL.smoothstep(50, 72, eave);
  const sample = (channel) => TSL.mix(
    TSL.texture(flats[channel], uv.mul(TSL.vec2(12 / 16, 12 / 12.8))).rgb,
    TSL.texture(offices[channel], uv.mul(12 / 16)).rgb,
    tower,
  );
  const mat = new THREE.MeshStandardNodeMaterial({
    name: 'metro-context-facades', vertexColors: true, roughness: 0.65, metalness: 0.14,
  });
  mat.colorNode = TSL.mix(TSL.vec3(coastalRows ? 0.96 : 0.62), sample('map'), wall);
  mat.emissiveNode = sample('emissiveMap').mul(wall).mul(0.62)
    .mul(TSL.uniform(flats.emissive)).mul(TSL.reference('emissiveIntensity', 'float', flats));
  return mat;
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
    if (this.THREE.Cache) this.THREE.Cache.enabled = true;
    this.baseUrl = options.baseUrl || './';
    const baseHref = new URL(this.baseUrl, globalThis.location?.href || 'https://theworldthedream.github.io/');
    const host = baseHref.hostname;
    const search = globalThis.location?.search || '';
    const srcParam = search ? new URLSearchParams(search).get('source') : null;
    const isLocalHost = /^(localhost|127\.0\.0\.1|\[::1\])$/.test(host);
    // Each city publishes its own minimal project Pages site. The main portal
    // and city assets share an origin, while local checkouts read local files.
    // Keep explicit source=raw and the existing SDK override for diagnostics.
    const preferredSource = options.source || srcParam;
    this.assetSource = options.useRawSubmodules !== undefined
      ? (options.useRawSubmodules ? 'raw' : 'local')
      : ['pages', 'raw', 'local'].includes(preferredSource) ? preferredSource : isLocalHost ? 'local' : 'pages';
    this.useRawSubmodules = this.assetSource === 'raw';

    const LoaderCtor = options.GLTFLoader || DefaultGLTFLoader;
    if (this.THREE.LoadingManager) {
      const manager = new this.THREE.LoadingManager();
      const materialsHref = new URL('materials/', baseHref).href;
      manager.setURLModifier((url) => {
        const marker = '/materials/';
        const idx = url.indexOf(marker);
        if (idx !== -1) {
          return materialsHref + url.slice(idx + marker.length);
        }
        return url;
      });
      this.materialAtlas = createMaterialAtlas(this.THREE, manager, baseHref, options.materialAtlas, options.atlasIndex);
      this.loader = new LoaderCtor(manager);
    } else {
      this.loader = new LoaderCtor();
    }
    if (!this.loader.meshoptDecoder) this.loader.setMeshoptDecoder?.(cityMeshopt);
    this.maxAnisotropy = options.maxAnisotropy || 8;
    this.useNodeShaders = options.useNodeShaders !== false && Boolean(this.THREE.MeshPhysicalNodeMaterial);
    this.natural = this.useNodeShaders ? options.natural : null;
    this.cacheTag = options.cacheTag || 'v5';
    this.catalogCache = options.catalog || null;
    this.spatial = options.spatial || null;
    this.previewIndex = options.previewIndex && new URL(options.previewIndex, baseHref);
    // Race this optional index with manifest discovery. Never wait on its
    // availability before falling back to the city's own low layers.
    const previews = options.previewDirectory || (this.previewIndex && preparePreviews(this.previewIndex));
    this.entryViews = previews?.starts ?? new Map();
    this.previews = previews?.landmarks ?? null;
    this.trafficUrl = options.trafficModel && new URL(options.trafficModel,baseHref).href;
    this.population = options.population;
    this.maxUniformBytes = options.maxUniformBytes;
    this.waterNormal = null;
    this.glbLimit = options.maxConcurrentLoads || Infinity;
    this.glbActive = 0;
    this.glbQueue = [];
  }

  _ensureTextures() {
    if (!this.waterNormal) {
      this.waterNormal = createWaterNormalTexture(this.THREE);
    }
  }

  loadTrafficGeometry() {
    if (!this.trafficUrl) return Promise.resolve(null);
    return this.trafficGeometry ??= this._loadGlb(this.trafficUrl)
      .then(group=>group.getObjectByProperty('isMesh',true)?.geometry)
      .catch(()=>null);
  }

  async loadCatalog(force = false) {
    if (this.catalogCache && !force) return this.catalogCache;
    const url = withCacheTag(joinUrl(this.baseUrl, 'catalog.json'), this.cacheTag);
    const res = await fetch(url, { cache: 'no-cache' });
    if (!res.ok) throw new Error(`Failed to fetch catalog (${res.status}): ${url}`);
    this.catalogCache = await res.json();
    return this.catalogCache;
  }

  async resolveRegionBaseUrl(regionIdOrPath) {
    try {
      const cat = await this.loadCatalog();
      const entry = [...(cat.regions || []), ...(cat.metros || [])]
        .find((r) => r.id === regionIdOrPath || r.path === regionIdOrPath);
      if (entry?.baseUrl) return entry.baseUrl;
      if (this.assetSource !== 'local') {
        const entryUrl = this.useRawSubmodules ? entry?.rawBaseUrl : entry?.pagesBaseUrl;
        if (entryUrl) return entryUrl;
        const matched = submoduleFor(cat, entry?.path || regionIdOrPath);
        if (matched) {
          const [prefix, info] = matched;
          const remote = this.useRawSubmodules ? info.rawRootUrl : info.pagesRootUrl;
          const suffix = String(entry?.path || regionIdOrPath).replace(/^\/+|\/+$/g, '').slice(prefix.length);
          if (remote) return suffix ? joinUrl(remote, suffix) : remote;
        }
      }
      if (entry) return joinUrl(this.baseUrl, entry.path || entry.id);
    } catch {}
    return joinUrl(this.baseUrl, regionIdOrPath);
  }

  async _loadGlb(url, signal, onProgress) {
    return new Promise((resolve, reject) => {
      const start = () => {
        this.glbActive++;
        const finish = (callback, value) => {
          // Keep the parsed scene and shared textures, not a second unbounded
          // copy of every fetched GLB in Three's global FileLoader cache.
          this.THREE.Cache?.remove?.('file:' + url);
          this.glbActive--;
          callback(value);
          if (this.glbQueue.length && this.glbActive < this.glbLimit) this.glbQueue.shift()();
        };
        try {
          signal?.throwIfAborted();
          // Abort only the superseded model request. Aborting a shared
          // LoadingManager would also interrupt terrain and material images.
          if (signal && this.loader.parseAsync) {
            fetch(url, {signal}).then(async response => {
              if (!response.ok) throw Error('GLB HTTP ' + response.status);
              const data = await response.arrayBuffer();
              signal.throwIfAborted();
              return this.loader.parseAsync(data, new URL('.', response.url).href);
            }).then(gltf => finish(resolve, gltf.scene), error => finish(reject, error));
            return;
          }
          this.loader.load(url, (gltf) => finish(resolve, gltf.scene), onProgress, (err) => finish(reject, err));
        } catch (err) {
          finish(reject, err);
        }
      };
      if (this.glbActive < this.glbLimit) start();
      else this.glbQueue.push(start);
    });
  }

  async _readManifest(regionId, file = 'manifest.json') {
    const regionBase = await this.resolveRegionBaseUrl(regionId);
    const pin = this.assetSource === 'pages' ? submoduleFor(this.catalogCache, regionId)?.[1]?.commit : null;
    const url = withCacheTag(joinUrl(regionBase, file), pin || this.cacheTag);
    const res = await fetch(url);
    if (!res.ok) throw new Error(`Region manifest unavailable (${res.status}): ${url}`);
    return { regionBase, manifest: await res.json() };
  }

  async loadRegion(regionId, options = {}) {
    const THREE = this.THREE;
    this._ensureTextures();

    const initialLod = options.lod || 'high';
    const initialTheme = options.theme || 'night';
    const initialLightMode = options.lightMode || 'asian_games';
    const onProgress = options.onProgress || (() => {});

    onProgress({ stage: 'manifest', label: '读取行政区块清单…', percent: 8 });
    const { regionBase, manifest } = options.source || await this._readManifest(regionId);
    // City tiles include low-detail buildings. Districts supply the detailed
    // cutouts, airfields, and any access roads excluded from the city tiles.
    const overlay = options.buildingsOnly;
    const layers = overlay ? {
      landmarks: manifest.layers.landmarks,
      siteSurface: options.districtLayers?.siteSurface ?? manifest.layers.siteSurface,
      airfield: options.districtLayers?.airfield ?? manifest.layers.airfield,
      airfieldNetwork: options.districtLayers?.airfieldNetwork ?? manifest.layers.airfieldNetwork,
      roads: options.districtLayers?.roads,
      roadNetwork: options.districtLayers?.roadNetwork ?? manifest.layers.roadNetwork,
      ambientPaths: options.districtLayers?.ambientPaths,
      buildings: {
        low: options.streamed ? options.districtLayers?.buildings?.low || manifest.layers.buildings?.low : null,
        mid: options.districtLayers?.buildings?.mid || manifest.layers.buildings?.mid,
      },
    } : manifest.layers;
    // A metro tile with no remaining footprints deliberately has no mid asset.
    // Its low layer still represents the entire tile, including the landmarks
    // owned by the detailed districts. Older, single-LOD manifests reuse low.
    const fullyReplaced = options.contextCity && layers.buildings?.mid === null &&
      manifest.stats?.contextBuildingsCount === 0;
    const midBuildings = fullyReplaced ? null : layers.buildings?.mid || layers.buildings?.low;
    const assetVersion = manifest.buildId || this.cacheTag;

    const enu = createEnuProjection(manifest.origin);
    const rootGroup = new THREE.Group();
    rootGroup.name = `theworld:${manifest.id}`;

    // Merged + GPU-Instanced Static City Container (97 total draws across 28km city + 2,200+ instances)
    const staticBundle = new THREE.Group();
    staticBundle.name = 'static-city-layers';
    const dynamicAmbientGroup = new THREE.Group();
    dynamicAmbientGroup.name = 'dynamic-living-city';
    dynamicAmbientGroup.visible = !options.streamed;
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
      // ENU metres per degree vary with the origin latitude. Reproject each
      // tile as well as translating it so adjacent borders meet exactly.
      rootGroup.scale.set(anchorProj.mPerLon / enu.mPerLon, 1, anchorProj.mPerLat / enu.mPerLat);
    }

    const layerGroups = {
      terrainLow: null,
      terrainMid: null,
      water: null,
      roads: null,
      airfield: null,
      siteSurface: null,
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
    const streetInstances=createStreetInstances(THREE,this.population);
    let ambientAnimator = null, trafficCamera;
    let currentLod = options.streamed ? null : initialLod;
    let currentTheme = initialTheme;
    let currentLightMode = initialLightMode;
    let elapsedTime = 0;
    let waterSampler = null;
    let waterSourceLoaded = false;
    let waterCoverage = null;
    let delegatedWaterHeight = null;
    let worldSamplerBounds = null;
    const waterPoint = new THREE.Vector3();

    // Categorized PBR material sets for dynamic Day/Dusk/Night & Multi-Mode Light Shows
    const matGroups = {
      water: new Set(),
      roads: new Set(),
      airfieldLights: new Set(),
      facades: new Set(),
      clearGlass: new Set(),
      petalShells: new Set(),
      ledPrimary: new Set(),
      ledSecondary: new Set(),
      warmLuminaires: new Set(),
    };

    // TSL Custom Terrain & Real-Time Planar Water Reflection Rigs (shared across districts in Metro mode -> 1 reflection pass!)
    const ownsWaterRig = !options.sharedWaterRig;
    const terrainShaderRig = overlay ? null :
      options.sharedTerrainRig ||
      (this.useNodeShaders ? createDetailedTerrainMaterial(THREE, manifest.waterLevelM, this.natural) : null);
    const waterShaderRig = overlay ? null :
      options.sharedWaterRig ||
      (this.useNodeShaders && layers.water
        ? createReflectiveWaterRig(THREE, this.waterNormal, {
            natural: this.natural,
            resolutionScale: 0.36,
            waterLevelM: (manifest.waterLevelM ?? 4.15) - (manifest.origin.altM || 0),
            glintGain: manifest.lighting?.waterGlintGain ?? 1,
          })
        : null);
    if (waterShaderRig && ownsWaterRig) {
      rootGroup.add(waterShaderRig.target);
    }

    const sampleLocalWater = (x, z) => {
      if (waterSampler) return waterSampler.sample(x, z);
      if (!delegatedWaterHeight) return null;
      const world = rootGroup.localToWorld(waterPoint.set(x, 0, z));
      const y = delegatedWaterHeight(world.x, world.z);
      return Number.isFinite(y) ? rootGroup.worldToLocal(waterPoint.setY(y)).y : null;
    };
    const currentWaterReference = () => {
      if (!waterSampler) return null;
      const [w, s, e, n] = waterSampler.bounds;
      return { height: rootGroup.localToWorld(new THREE.Vector3(0, waterSampler.referenceHeight, 0)).y,
        area: (e - w) * (n - s) };
    };
    const prepareWaterSurface = (scene) => {
      if (!scene) return;
      waterSourceLoaded = true;
      if (waterCoverage && !scene.userData.waterCoverageClipped) {
        clipWaterCoverage(THREE, scene, waterCoverage);
        scene.userData.waterCoverageClipped = true;
      }
      waterSampler = createWaterSurfaceSampler(THREE, rootGroup, scene);
      worldSamplerBounds = null;
      if (waterSampler) {
        const [w, s, e, n] = waterSampler.bounds;
        const a = rootGroup.localToWorld(new THREE.Vector3(w, 0, s));
        const b = rootGroup.localToWorld(new THREE.Vector3(e, 0, n));
        worldSamplerBounds = [Math.min(a.x, b.x), Math.min(a.z, b.z), Math.max(a.x, b.x), Math.max(a.z, b.z)];
      }
      if (ownsWaterRig && waterShaderRig && waterSampler) {
        const localStage = Number.isFinite(manifest.waterLevelM)
          ? manifest.waterLevelM - (manifest.origin.altM || 0) : waterSampler.referenceHeight;
        waterShaderRig.setReferenceLevel(rootGroup.localToWorld(new THREE.Vector3(0, localStage, 0)).y, localStage);
      }
    };
    const waterCoverageBounds = () => {
      if (!manifest.bounds || !layers.water) return null;
      const [w, s, e, n] = manifest.bounds;
      const southwest = enu.wgs84ToLocal(w, s, manifest.origin.altM || 0);
      const northeast = enu.wgs84ToLocal(e, n, manifest.origin.altM || 0);
      const a = rootGroup.localToWorld(new THREE.Vector3(southwest.x, southwest.y, southwest.z));
      const b = rootGroup.localToWorld(new THREE.Vector3(northeast.x, northeast.y, northeast.z));
      return [Math.min(a.x, b.x), Math.min(a.z, b.z), Math.max(a.x, b.x), Math.max(a.z, b.z)];
    };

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
        roughness: isPureGlass ? 0.14 : Math.max(0.24,srcMat.roughness),
        // The glazing is a dielectric. Preserve the ORM masks for painted
        // mullions and trim rather than making the whole sheet a mirror.
        metalness: isPureGlass ? 0.02 : Math.min(0.38,srcMat.metalness),
        clearcoat: isPureGlass ? 0.42 : 0.23,
        clearcoatRoughness: isPureGlass ? 0.095 : 0.18,
        ior: 1.52,
        specularIntensity: 1.0,
        side: srcMat.side,
        transparent: srcMat.transparent,
        opacity: srcMat.opacity,
        vertexColors: srcMat.vertexColors,
      });
      phys.userData = {...srcMat.userData};
      boostTextureQuality(phys);
      return phys;
    };

    // Shared per-region canonical PBR material pool: deduplicates `/materials/mat_*` GPU textures across 100-500 landmarks!
    const detail = createBuildingDetail(this, manifest, rootGroup, options);
    const canonicalMatPool = new Map();
    const disposeDuplicateMaterial = (dupMat, keepMat) => {
      if (!dupMat || dupMat === keepMat) return;
      for (const slot of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap']) {
        const tex = dupMat[slot];
        if (tex && tex !== keepMat[slot]) tex.dispose?.();
      }
      dupMat.dispose?.();
    };

    const enhanceMaterial = (obj, kind, lm) => {
      const natural = this.natural && !photographic(lm) && !photographic(obj.userData) ? this.natural : null;
      const procedural = lm && detail?.prepareLandmark(obj, lm);
      if (procedural) obj.updateMatrixWorld(true);
      obj.traverse((child) => {
        if (!child.isMesh) return;
        let mat = child.material;
        if (!mat) return;

        // Real-time directional shadow casting & receiving
        child.castShadow = kind === 'landmark' || kind === 'buildings';
        child.receiveShadow = kind === 'terrain' || kind === 'siteSurface' || kind === 'roads' || kind === 'airfield' ||
          kind === 'buildings' || kind === 'landmark';

        const name = String(mat.name || '');
        const family = natural?.classify(child,kind);
        const canPool =
          kind === 'landmark' &&
          name.startsWith('mat_') &&
          (Boolean(mat.map) || procedural) &&
          !mat.vertexColors;
        // An authored light circuit may share an albedo and base colour
        // with unlit steel. Pool only identical finishes in that case.
        const gain = kind === 'landmark' ? mat.userData?.nightGain : undefined;
        const finish = (procedural && !mat.map) || Number.isFinite(gain)
          ? [mat.metalness, mat.roughness, mat.opacity, mat.emissive?.getHexString?.(),
              mat.userData?.finish, gain, nightColor(mat)].join('/')
          : '';
        const poolKey = canPool ? [procedural ? 'context' : 'base', name,
          mat.color?.getHexString?.(), mat.side, finish, family].join(':') : null;
        if (poolKey && canonicalMatPool.has(poolKey)) {
          const shared = canonicalMatPool.get(poolKey);
          disposeDuplicateMaterial(mat, shared);
          child.material = shared;
          return;
        }

        boostTextureQuality(mat);

        if (kind === 'terrain' && terrainShaderRig) {
          child.material = terrainShaderRig.material;
          return;
        }
        if (kind === 'siteSurface' && name === 'terrain_surface' && options.sharedTerrainRig) {
          // Archaeological ground shares the city's biome colours and world
          // noise. Its bank/soil primitives retain their independent PBR.
          child.material = options.sharedTerrainRig.material;
          return;
        }

        if (kind === 'water') {
          if (waterShaderRig) {
            child.material = waterShaderRig.material;
          } else {
            mat.normalMap = this.waterNormal;
            mat.normalScale = new THREE.Vector2(0.18, 0.18);
            mat.roughness = 0.24;
            mat.metalness = 0;
            mat.envMapIntensity = 0.65;
            mat.transparent = false;
            mat.opacity = 1;
            mat.depthWrite = true;
            mat.depthTest = true;
            mat.polygonOffset = true;
            mat.polygonOffsetFactor = -1;
            mat.polygonOffsetUnits = -1;
            matGroups.water.add(mat);
          }
        } else if (kind === 'airfield') {
          // Keep baked PBR and navigation-light hues out of the city light shows.
          child.layers.set(1);
          const surface = name.toLowerCase().replace(/^airfield[._-]?/, '');
          const light = surface.startsWith('light');
          const order = light ? 8 : airfieldOrder[surface] ?? 2;
          if (light && this.useNodeShaders) mat = child.material = lampBloom(THREE, child, mat);
          child.renderOrder = order;
          mat.polygonOffset = true;
          mat.polygonOffsetFactor = -0.12 * order;
          mat.polygonOffsetUnits = -order;
          if (light && mat.emissive) {
            mat.userData.nightIntensity ??= mat.emissiveIntensity;
            matGroups.airfieldLights.add(mat);
          }
        } else if (kind === 'roads') {
          // Layer 1: skipped automatically by planar water reflector camera for huge GPU savings!
          child.layers.set(1);
          mat.roughness = 0.46;
          mat.metalness = 0.14;
          mat.envMapIntensity = 1.35;
          mat.polygonOffset = true;
          mat.polygonOffsetFactor = -2;
          if (family) mat = child.material = natural.bind(mat, family);
          matGroups.roads.add(mat);
        } else {
          if (name.startsWith('mat_glass_curtain_') || name === 'mat_glass_clear_structural') {
            const prev = mat;
            mat = upgradeToClearcoatGlass(mat, name === 'mat_glass_clear_structural');
            if (mat !== prev) prev.dispose?.();
            child.material = mat;
          } else if (name.includes('mirror_pool') || name.includes('reflecting_water')) {
            mat = upgradeToClearcoatGlass(mat, true);
            mat.roughness = 0.03;
            mat.metalness = 0.92;
            child.material = mat;
          }

          mat.envMapIntensity = kind === 'landmark' ? 1.85 : 1.55;
          if (mat.aoMap) mat.aoMapIntensity = 1.25;
          if (detail?.legacy && (kind === 'buildings' || procedural)) {
            // Repeated context towers stay below the brightness of individually authored landmarks.
            mat.userData.contextGain = name === 'mat_glass_clear_structural' ? 0.044
              : name.startsWith('mat_led_accent_') ? 0.37 : 0.66;
            if (procedural && name === 'mat_glass_clear_structural') {
              mat.envMapIntensity = 1.18;
              mat.metalness = 0.08;
              mat.roughness = 0.19;
            }
          } else if (detail && kind === 'buildings' && name === 'mat_shell_ptfe_perforated') {
            // A generic podium canopy should not illuminate like an arena.
            mat.userData.contextGain = 0.13;
          }
          if (mat.map?.userData?.sharedSheet && mat.emissiveMap) {
            mat.userData.contextGain = name.startsWith('mat_glass') ? 0.38 : 0.58;
          }
          if (Number.isFinite(gain)) mat.userData.contextGain = gain;
          if (family) mat = child.material = natural.bind(mat, family);
          if (poolKey) canonicalMatPool.set(poolKey, mat);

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

    let pendingSheet, deferSheets = options.deferSheets;
    const finishBaseMaterials = async () => {
      deferSheets = false;
      if (!pendingSheet || regionDisposed) return;
      const scene = pendingSheet;
      pendingSheet = null;
      await detail?.prepareLow(scene);
      if (regionDisposed) return;
      scene.traverse(({ geometry }) => {
        if (geometry?.attributes.color) geometry.attributes.color.needsUpdate = true;
        if (geometry?.attributes.uv) geometry.attributes.uv.needsUpdate = true;
      });
      enhanceMaterial(scene, 'buildings');
      applyLightingState();
    };

    const loadLayer = async (key, relPath, kind, onProgress) => {
      const version = Object.values(options.districtLayers?.buildings || {}).includes(relPath) ? options.contextVersion : null;
      const scene = await this._loadGlb(withCacheTag(joinUrl(regionBase, relPath), version || assetVersion),undefined,onProgress);
      scene.name = key;
      scene.visible = false;
      if (kind === 'reference') return scene;
      if (key === 'buildingsLow' || (key === 'buildingsMid' && detail?.context)) {
        if (deferSheets && key === 'buildingsLow') pendingSheet = scene;
        else await detail?.prepareLow(scene);
      }
      if (key === 'buildingsMid') detail?.prepareMid(scene);
      enhanceMaterial(scene, kind);
      // Water owns the planar reflector render pass so it lives directly under rootGroup; static meshes go in staticBundle!
      if (kind === 'water') {
        rootGroup.add(scene);
        prepareWaterSurface(scene);
      } else {
        staticBundle.add(scene);
        bumpStaticBundle();
      }
      return scene;
    };

    // A context tile without district cutouts can use one GLB at both LODs.
    const layerCache = new Map();
    const ensureLayer = async (key, relPath, kind, onProgress) => {
      if (layerGroups[key] || !relPath) return layerGroups[key];
      if (!layerCache.has(relPath)) {
        layerCache.set(relPath, loadLayer(key, relPath, kind, onProgress).catch((err) => {
          layerCache.delete(relPath);
          throw err;
        }));
      }
      layerGroups[key] = await layerCache.get(relPath);
      return layerGroups[key];
    };

    let indexPromise;
    const ensureLandmarkRegistry = () => {
      if (landmarkRegistry || !layers.landmarks || regionDisposed) return;
      return indexPromise ??= (async () => {
        const res = await fetch(withCacheTag(joinUrl(regionBase, layers.landmarks), assetVersion));
        if (!res.ok) {
          if (options.progressive) throw new Error('Landmark registry HTTP ' + res.status);
          return;
        }
        landmarkRegistry = await res.json();
        // The standalone district and its continuous city mesh can sample
        // different ground elevations. Resolve once for previews, full
        // models, merged batches and the camera's landmark list alike.
        if (options.districtLayers) {
          for (const lm of landmarkRegistry.landmarks || []) {
            if (Number.isFinite(lm.metroBaseAltM)) lm.baseAltM = lm.metroBaseAltM;
          }
        }
      })();
    };

    const failedLandmarks = new Set();
    let landmarkQueue;
    const dropGroup = (object, ids, replacing) => {
      object.removeFromParent();
      if (!replacing) detail?.forget?.(new Set(ids));
      const shared = new Set(canonicalMatPool.values());
      object.traverse(child => {
        if (!child.isMesh) return;
        child.geometry.dispose();
        for (const material of [child.material].flat()) {
          if (!material || shared.has(material) || options.pinnedMaterials?.has(material)) continue;
          for (const set of Object.values(matGroups)) set.delete(material);
          material.dispose();
        }
      });
    };
    const planLandmarks = (focus, priority, view) => {
      if (regionDisposed || !landmarkRegistry) return;
      if (!landmarkQueue) {
        const list = landmarkRegistry.landmarks;
        const silhouettes = detail?.planSilhouettes(list, enu);
        // Never leave a cutout empty in a dataset without fallback massing.
        const budget = silhouettes ? options.landmarksPerDistrict ?? 96 : Infinity;
        landmarkQueue = createLandmarkQueue(list, budget);
      }
      landmarkQueue.plan(focus, priority, view, this.previews);
      landmarkQueue.trim(dropGroup);
      if (currentLod === 'high') showBuildings();
    };
    const showBuildings = () => {
      const loaded = landmarkQueue?.loaded;
      const incomplete = loaded && loaded.size < landmarkRegistry.landmarks.length;
      detail?.show(currentLod, incomplete ? loaded : null);
    };
    const loadLandmarkBatch = async (signal) => {
      if (regionDisposed || !landmarkQueue) return;
      const {batch, first} = landmarkQueue.take();
      if (!batch.length) return;
      const cancelled = new Set();
      if (first || batch.length === 1) await Promise.all(batch.map(lm => mountSingleLandmark(lm, signal, cancelled)));
      else await mountMergedLandmarkChunk(batch, signal, cancelled);
      if (regionDisposed) return;
      landmarkQueue.complete(batch, failedLandmarks, cancelled);
      landmarkQueue.trim(dropGroup);
      if (currentLod === 'high') showBuildings();
      applyLightingState();
      bumpStaticBundle();
    };

    const mountSingleLandmark = async (lm, signal, cancelled) => {
      try {
        const preview = landmarkQueue?.previews.get(lm.id);
        let lmScene, isPreview = false;
        if (preview) {
          try {
            lmScene = await this._loadGlb(preview.url, signal);
            isPreview = true;
          } catch (err) {
            if (signal?.aborted) throw err;
            this.previews.delete(lm.stats.sha256);
          }
        }
        lmScene ??= await this._loadGlb(withCacheTag(joinUrl(regionBase, lm.file), assetVersion), signal);
        if (regionDisposed) return;
        const local = enu.wgs84ToLocal(lm.lon, lm.lat, lm.baseAltM || 0);
        lmScene.name = `landmark:${lm.id}`;
        lmScene.userData.landmark = lm;
        lmScene.position.set(local.x, local.y, local.z);
        lmScene.rotation.y = ((lm.yawDeg || 0) * Math.PI) / 180;
        const s = lm.scale || 1.0;
        lmScene.scale.set(s, s, s);
        enhanceMaterial(lmScene, 'landmark', isPreview ? null : lm);
        // Swap only after the full model and textures have parsed successfully.
        if (!isPreview) landmarkQueue?.replacePreview(lm.id, dropGroup);
        lmScene.userData.isPreview = isPreview;
        layerGroups.landmarks.add(lmScene);
        landmarkQueue?.retain(lmScene, [lm], isPreview);
      } catch (err) {
        if (signal?.aborted && err.name === 'AbortError') { cancelled.add(lm.id); return; }
        failedLandmarks.add(lm.id);
        console.warn(`Failed loading landmark ${lm.id}:`, err);
      }
    };

    const mountMergedLandmarkChunk = async (chunkLms, signal, cancelled) => {
      const loadedScenes = await Promise.all(
        chunkLms.map(async (lm) => {
          try {
            const lmScene = await this._loadGlb(withCacheTag(joinUrl(regionBase, lm.file), assetVersion), signal);
            if (regionDisposed) return;
            const local = enu.wgs84ToLocal(lm.lon, lm.lat, lm.baseAltM || 0);
            lmScene.position.set(local.x, local.y, local.z);
            lmScene.rotation.y = ((lm.yawDeg || 0) * Math.PI) / 180;
            const s = lm.scale || 1.0;
            lmScene.scale.set(s, s, s);
            lmScene.updateMatrixWorld(true);
            enhanceMaterial(lmScene, 'landmark', lm);
            return lmScene;
          } catch (err) {
            if (signal?.aborted && err.name === 'AbortError') { cancelled.add(lm.id); return null; }
            failedLandmarks.add(lm.id);
            console.warn(`Failed loading landmark ${lm.id}:`, err);
            return null;
          }
        }),
      );
      if (regionDisposed) return;

      const byMaterial = new Map();
      const vTmp = new THREE.Vector3();
      const nTmp = new THREE.Vector3();
      const nMat = new THREE.Matrix3();

      for (const lmScene of loadedScenes) {
        if (!lmScene) continue;
        lmScene.traverse((child) => {
          if (!child.isMesh || !child.geometry || !child.material) return;
          const geo = child.geometry;
          const posAttr = geo.getAttribute('position');
          if (!posAttr || Array.isArray(child.material)) return;
          let bucket = byMaterial.get(child.material);
          if (!bucket) {
            bucket = { items: [], totalVerts: 0, totalIndices: 0, anyUv: false };
            byMaterial.set(child.material, bucket);
          }
          const idxAttr = geo.getIndex();
          const vCount = posAttr.count;
          const iCount = idxAttr ? idxAttr.count : vCount;
          if (geo.getAttribute('uv')) bucket.anyUv = true;
          bucket.items.push({ geo, matrix: child.matrixWorld.clone(), vCount, iCount });
          bucket.totalVerts += vCount;
          bucket.totalIndices += iCount;
        });
      }

      const chunkGroup = new THREE.Group();
      chunkGroup.name = 'landmark-merged-chunk';
      for (const [mat, bucket] of byMaterial.entries()) {
        const posOut = new Float32Array(bucket.totalVerts * 3);
        const norOut = new Float32Array(bucket.totalVerts * 3);
        const uvOut = bucket.anyUv ? new Float32Array(bucket.totalVerts * 2) : null;
        const idxOut =
          bucket.totalVerts > 65535
            ? new Uint32Array(bucket.totalIndices)
            : new Uint16Array(bucket.totalIndices);
        let vOff = 0;
        let iOff = 0;

        for (const { geo, matrix, vCount, iCount } of bucket.items) {
          const posAttr = geo.getAttribute('position');
          const norAttr = geo.getAttribute('normal');
          const uvAttr = geo.getAttribute('uv');
          const idxAttr = geo.getIndex();
          nMat.getNormalMatrix(matrix);

          const accelerated = transformMesh(this.spatial, posAttr, norAttr, matrix, nMat, posOut, norOut, vOff);
          if (!accelerated) for (let k = 0; k < vCount; k++) {
            vTmp.fromBufferAttribute(posAttr, k).applyMatrix4(matrix);
            const p3 = (vOff + k) * 3;
            posOut[p3] = vTmp.x;
            posOut[p3 + 1] = vTmp.y;
            posOut[p3 + 2] = vTmp.z;

            if (norAttr) {
              nTmp.fromBufferAttribute(norAttr, k).applyMatrix3(nMat).normalize();
              norOut[p3] = nTmp.x;
              norOut[p3 + 1] = nTmp.y;
              norOut[p3 + 2] = nTmp.z;
            } else {
              norOut[p3 + 1] = 1;
            }

          }
          if (uvOut && uvAttr) {
            if (!uvAttr.normalized && !uvAttr.isInterleavedBufferAttribute && uvAttr.itemSize === 2) {
              uvOut.set(uvAttr.array, vOff * 2);
            } else for (let k = 0; k < vCount; k++) {
              const u2 = (vOff + k) * 2;
              uvOut[u2] = uvAttr.getX(k);
              uvOut[u2 + 1] = uvAttr.getY(k);
            }
          }

          if (idxAttr) {
            for (let k = 0; k < iCount; k++) {
              idxOut[iOff + k] = idxAttr.getX(k) + vOff;
            }
          } else {
            for (let k = 0; k < iCount; k++) {
              idxOut[iOff + k] = vOff + k;
            }
          }

          vOff += vCount;
          iOff += iCount;
          geo.dispose();
        }

        const mergedGeo = new THREE.BufferGeometry();
        mergedGeo.setAttribute('position', new THREE.BufferAttribute(posOut, 3));
        mergedGeo.setAttribute('normal', new THREE.BufferAttribute(norOut, 3));
        if (uvOut) mergedGeo.setAttribute('uv', new THREE.BufferAttribute(uvOut, 2));
        mergedGeo.setIndex(new THREE.BufferAttribute(idxOut, 1));
        mergedGeo.computeBoundingSphere();

        const mergedMesh = new THREE.Mesh(mergedGeo, mat);
        mergedMesh.castShadow = true;
        mergedMesh.receiveShadow = true;
        chunkGroup.add(mergedMesh);
      }
      if (chunkGroup.children.length) {
        layerGroups.landmarks.add(chunkGroup);
        landmarkQueue?.retain(chunkGroup, chunkLms.filter((_,i) => loadedScenes[i]));
      }
    };

    let regionDisposed = false;
    let landmarksPromise = null;
    const ensureLandmarks = async () => {
      if (landmarksLoaded || !layers.landmarks || regionDisposed) return;
      if (landmarksPromise) return landmarksPromise;
      landmarksPromise = (async () => {
        await ensureLandmarkRegistry();
        if (!landmarkRegistry || regionDisposed) return;
        const allLms = landmarkRegistry.landmarks || [];
        const heroBatchCount = options.streamed ? Math.min(24, allLms.length) : options.worldAnchor ? 8 : 14;
        const heroLms = allLms.slice(0, heroBatchCount);
        const secondaryLms = [...allLms.slice(heroBatchCount)].sort(
          (a, b) => (Number(b.heightM) || 0) - (Number(a.heightM) || 0),
        );

        await Promise.all(heroLms.map(lm => mountSingleLandmark(lm)));
        landmarksLoaded = true;
        bumpStaticBundle();

        if (secondaryLms.length > 0 && !regionDisposed) {
          const loadSecondary = async () => {
            const chunkSize = 56;
            for (let i = 0; i < secondaryLms.length; i += chunkSize) {
              if (regionDisposed) return;
              await mountMergedLandmarkChunk(secondaryLms.slice(i, i + chunkSize));
              if (regionDisposed) return;
              applyLightingState();
              bumpStaticBundle();
              await new Promise((r) => setTimeout(r, 12));
            }
          };
          if (options.completeLandmarkBatch) await loadSecondary();
          else loadSecondary();
        }
      })();
      return landmarksPromise;
    };

    // Graphs are optional for simulation clients. Rendering only needs the GLBs.
    const networkReader = path => {
      let pending;
      return () => {
        if (!path) return Promise.resolve(null);
        return pending ??= (async () => {
          const url = withCacheTag(joinUrl(regionBase, path), assetVersion);
          const res = await fetch(url);
          if (!res.ok) throw new Error(`Transport network unavailable (${res.status}): ${url}`);
          return res.json();
        })().catch(err => {
          pending = null;
          throw err;
        });
      };
    };

    // GPU-Instanced Living City System: 1,680 Boulevard Trees (2 draws) + 480 Flowing Cars (3 draws) + 12 River Vessels (3 draws)!
    let ambientPathsPromise;
    const loadAmbientPaths = () => {
      if (ambientData || !layers.ambientPaths) return Promise.resolve(ambientData);
      return ambientPathsPromise ??= (async () => {
        try {
          const res = await fetch(withCacheTag(joinUrl(regionBase, layers.ambientPaths), assetVersion));
          if (res.ok) ambientData = await res.json();
        } catch { /* A missing ambient path leaves manual navigation available. */ }
        return ambientData;
      })();
    };
    const ensureAmbientLife = async () => {
      if (ambientAnimator || !layers.ambientPaths) return;
      await loadAmbientPaths();
      if (ambientAnimator || !ambientData || regionDisposed) return;

      const dummy = new THREE.Object3D();

      // 1. Static GPU-Instanced Boulevard & Waterfront Park Trees (Layer 1, inside staticBundle -> 2 GPU draws for 1,680 trees!)
      const treeList = ambientData.trees || [];
      if (treeList.length > 0) {
        const treeGroup = new THREE.Group();
        treeGroup.name = 'instanced-trees';
        treeGroup.visible = false;
        const trunkGeo = new THREE.CylinderGeometry(0.22, 0.34, 3.4, 5);
        trunkGeo.translate(0, 1.7, 0);
        const crownGeo = new THREE.DodecahedronGeometry(2.85, 1);
        crownGeo.scale(1.0, 0.86, 1.0);
        crownGeo.translate(0, 4.5, 0);

        const trunkMat = new THREE.MeshStandardMaterial({ color: 0x3f2e22, roughness: 0.9, metalness: 0.02 });
        const crownMat = new THREE.MeshStandardMaterial({ color: 0x265e36, roughness: 0.82, metalness: 0.04 });
        const trunksIM = streetBatch(THREE, trunkGeo, trunkMat, treeList.length, this.maxUniformBytes);
        const crownsIM = streetBatch(THREE, crownGeo, crownMat, treeList.length, this.maxUniformBytes);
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
        streetInstances.register('plants',trunksIM,crownsIM);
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
        if (total > 120) roadDefs.push({
          pts, cum, total, oneway: rd.oneway === true,
          lane: Number.isFinite(rd.laneOffsetM) ? rd.laneOffsetM : rd.hw==='secondary' ? 2.55 : 3.2,
          speed: Number.isFinite(rd.speedMps) && rd.speedMps > 0 ? rd.speedMps : null,
        });
      }

      const carCount = roadDefs.length > 0 ? (options.carCount ?? 480) : 0;
      let updateCars = null, traffic;
      let headGlowMat = null;
      let tailGlowMat = null;
      if (carCount > 0) {
        const bodyGeo = new THREE.BoxGeometry(2.05, 1.32, 4.5);
        bodyGeo.translate(0, 0.82, 0);
        // Two lenses on each end, still only one draw per light colour.
        const lightPair = (y,z) => {
          const lens = new THREE.BoxGeometry(0.35,0.145,0.14);
          const p = lens.attributes.position, ids = lens.index.array;
          const both = new Float32Array(2*p.array.length);
          for (let i=0;i<2;i++) {
            both.set(p.array,i*p.array.length);
            for (let j=0;j<p.count;j++) both[(i*p.count+j)*3]+=(i?1:-1)*0.64;
          }
          const g = new THREE.BufferGeometry();
          g.setAttribute('position',new THREE.BufferAttribute(both,3));
          g.setIndex([...ids,...ids.map(n=>n+p.count)]);
          g.computeVertexNormals();
          lens.dispose();
          return g.translate(0,y,z);
        };
        const headGeo = lightPair(0.64,-2.115);
        const tailGeo = lightPair(0.85,2.17);
        const bodyMat = new THREE.MeshStandardMaterial({color:0xf2f4f8,metalness:0.23,roughness:0.34,side:THREE.DoubleSide});
        headGlowMat = new THREE.MeshBasicMaterial({ color: 0xfff4c8 });
        tailGlowMat = new THREE.MeshBasicMaterial({ color: 0xff2952 });

        const bodiesIM = streetBatch(THREE, bodyGeo, bodyMat, carCount, this.maxUniformBytes);
        const headsIM = streetBatch(THREE, headGeo, headGlowMat, carCount, this.maxUniformBytes);
        const tailsIM = streetBatch(THREE, tailGeo, tailGlowMat, carCount, this.maxUniformBytes);
        traffic=streetInstances.register('cars',bodiesIM,headsIM,tailsIM);
        for (const im of [bodiesIM, headsIM, tailsIM]) {
          im.layers.set(1);
          im.frustumCulled = false;
          im.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
          dynamicAmbientGroup.add(im);
        }

        bodiesIM.receiveShadow=true;
        // Share a single low-detail body download across districts without
        // delaying city readiness or fetching the drivable car's textures.
        if (this.trafficUrl) {
          this.loadTrafficGeometry().then(geometry=>{
            if (!geometry || regionDisposed) return;
            bodiesIM.geometry=geometry.clone();
            bodyMat.vertexColors=true;
            bodyMat.needsUpdate=true;
            bodyGeo.dispose();
          });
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
          carSpeed[i] = roadDefs[rIdx].speed ?? 12.0 + (i % 7) * 1.7;
          carDir[i] = roadDefs[rIdx].oneway || i % 2 === 0 ? 1 : -1;
          cCol.setHex(carPalette[i % carPalette.length]);
          bodiesIM.setColorAt(i, cCol);
        }
        if (bodiesIM.instanceColor) bodiesIM.instanceColor.needsUpdate = true;

        const world = new THREE.Vector3();
        const handedness = /(?:hong-kong|macau|sydney)/.test(manifest.id) ? -1 : 1;
        updateCars = (dt) => {
          for (let i = 0; i < carCount; i++) {
            if (traffic.saved.size && traffic.saved.has(i)) continue;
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
            const laneOff = rd.lane * handedness;
            const invL = 1.0 / Math.max(0.5, Math.hypot(dx, dz));
            const rx = -dz * invL * laneOff * carDir[i];
            const rz = dx * invL * laneOff * carDir[i];

            const dh = p1[1]-p0[1];
            dummy.position.set(p0[0]+dx*t+rx,p0[1]+dh*t-0.14+staticBundle.position.y,p0[2]+dz*t+rz);
            if (trafficCamera && this.sampleRoadHeight) {
              world.copy(dummy.position).applyMatrix4(rootGroup.matrixWorld);
              if (world.distanceToSquared(trafficCamera.position)<175**2) {
                const deck=this.sampleRoadHeight(world.x,world.z,false,world.y+1.6,3.2);
                if (deck!=null) dummy.position.y+=deck+0.016-world.y;
              }
            }
            dummy.rotation.set(Math.atan2(dh*carDir[i],segLen),yaw,0,'YXZ');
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
        const shipCount = options.shipCount ?? 12;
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
          sLateral[i] = (i % 2 === 0 ? 1 : -1) * Math.min(95 + (i % 4) * 75, ambientData.maxShipOffsetM ?? Infinity);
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

            const centerX = p0[0] + dx * t, centerZ = p0[2] + dz * t;
            let x = centerX + lx, z = centerZ + lz;
            let surfaceY = sampleLocalWater(x, z);
            if (!Number.isFinite(surfaceY)) {
              x = centerX; z = centerZ;
              surfaceY = sampleLocalWater(x, z);
            }
            // Before a streamed water layer arrives, use the source river-path stage.
            // Once loaded, a missing facet means land: do not put a ship or wake there.
            if (!waterSourceLoaded && !delegatedWaterHeight) surfaceY = p0[1] + (p1[1] - p0[1]) * t;
            const afloat = Number.isFinite(surfaceY);
            dummy.position.set(x, (afloat ? surfaceY : 0) + Math.sin(elapsed * 1.4 + i) * 0.12, z);
            dummy.rotation.set(0, yaw, Math.sin(elapsed * 1.1 + i) * 0.018);
            dummy.scale.setScalar(afloat ? 0.85 + (i % 3) * 0.22 : 0);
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
          if (updateCars && traffic.enabled()) updateCars(dt);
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

    // Tall, fully glazed towers need less ambient emission to keep their
    // modeled strips, lit floors and crown screens visible through the glass.
    const glassGain = manifest.lighting?.glassGain ?? 1;
    const applyLightingState = () => {
      const isNight = currentTheme === 'night';
      const isDusk = currentTheme === 'dusk';
      const litFactor = isNight ? 1.0 : isDusk ? 0.52 : 0.0;
      detail?.light(currentLod, litFactor);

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
        m.emissiveIntensity *= (manifest.lighting?.facadeGain ?? 1) * (m.userData.contextGain ?? 1);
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
        if (m.userData.finish === 'sky' && mode !== 'golden_gala') m.emissive.setRGB(0.41, 0.72, 1);
        m.emissiveIntensity *= glassGain * (m.userData.contextGain ?? 1);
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
        m.emissiveIntensity *= m.userData.contextGain ?? 1;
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
        m.emissiveIntensity *= m.userData.contextGain ?? 1;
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
        m.emissiveIntensity *= m.userData.contextGain ?? 1;
      }

      // 5. Boulevard streetlamps, bridge lamps & Xianghu palace lanterns
      for (const m of matGroups.warmLuminaires) {
        if (Number.isFinite(m.userData.nightGain)) {
          // Keep station lettering legible and narrow linear features
          // distinct from office windows and unfinished curtain walls.
          const rgb = nightColor(m);
          if (m.userData.finish === 'red') m.emissive.setRGB(1, 0.012, 0.004);
          else if (mode === 'cyber_pulse') m.emissive.setRGB(0.45, 0.94, 1);
          else if (rgb) m.emissive.setRGB(...rgb);
          else if (m.userData.finish === 'amber') m.emissive.setRGB(1, 0.26, 0.08);
          else m.emissive.setRGB(1, 0.80, 0.46);
          m.emissiveIntensity = 2.15 * litFactor * m.userData.nightGain;
        } else if (litFactor === 0) {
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
        terrainShaderRig.uniforms.nightBounce.value = (isNight ? 1.0 : isDusk ? 0.45 : 0.0) * (detail ? 0.18 : 1);
      }
      if (waterShaderRig) {
        waterShaderRig.uniforms.nightGlow.value = isNight ? 1.0 : isDusk ? 0.55 : 0.0;
        waterShaderRig.uniforms.deepWater.value.setHex(isNight ? 0x020c18 : isDusk ? 0x082338 : 0x072c42);
        waterShaderRig.uniforms.shallowWater.value.setHex(isNight ? 0x071e34 : isDusk ? 0x123e5a : 0x11526e);
      }
      for (const m of matGroups.water) {
        m.color.setHex(isNight ? 0x071c2d : isDusk ? 0x103447 : 0x22556e);
        m.emissive.setHex(isNight ? 0x041322 : isDusk ? 0x081c29 : 0x051720);
        m.emissiveIntensity = isNight ? 0.22 : isDusk ? 0.12 : 0.03;
      }
      for (const m of matGroups.airfieldLights) {
        m.emissiveIntensity = m.userData.nightIntensity * litFactor;
        if (m.userData.airfieldGlow) m.userData.airfieldGlow.value = litFactor;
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
        if (detail?.legacy) m.emissiveIntensity *= 0.43;
        // Under local lights let asphalt receive illumination instead of
        // glowing at the same intensity as its lane markings.
        if (this.enhancedLighting && m.name==='mat_asphalt_road_lanes') m.emissiveIntensity *= 0.12;
        m.emissiveIntensity *= manifest.lighting?.roadGain ?? 1;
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

    // The entry and the full layer cache have separate lifetimes.
    let entry;
    const showEntry = async () => {
      const item = this.entryViews.get(manifest.id);
      if (this.assetSource !== 'pages' || !item || item.buildId !== manifest.buildId ||
          !globalThis.DecompressionStream || !this.loader.parseAsync) return false;
      try {
        entry = await loadEntryView(this,item,layerGroups,detail,options.onTilesChanged);
        if (regionDisposed) { releaseEntry(); return false; }
        staticBundle.add(entry.scene);
        return true;
      } catch (error) {
        console.warn('Using original city layers', manifest.id, error);
        return false;
      }
    };
    const releaseEntry = () => {
      entry?.release();
      entry = null;
    };

    // Keep the previous frame intact while all tiles and districts load.
    // A metro commits their visibility changes together in a single frame.
    const prepareLod = async (lod, { deferWater = false, includeRoads = false, onPart } = {}) => {
      // A mapped terrain detail replaces base ground in every LOD. It must
      // arrive before the matching cut-out terrain frame can be committed.
      await ensureLayer('siteSurface', layers.siteSurface, 'siteSurface');
      const surfaceOnly = lod === 'surface';
      const isLow = lod === 'low' || surfaceOnly;
      const isHigh = lod === 'high';

      if (isLow) {
        await Promise.all([
          ensureLayer('terrainLow', layers.terrain?.low, 'terrain').then(onPart),
          includeRoads && ensureLayer('roads', layers.roads, 'roads'),
          !deferWater && ensureLayer('water', layers.water, 'water'),
          !options.progressive && ensureLayer('airfield', layers.airfield, 'airfield'),
          !surfaceOnly && ensureLayer('buildingsLow', layers.buildings?.low, 'buildings').then(onPart),
        ]);
      } else {
        await Promise.all([
          ensureLayer('terrainMid', layers.terrain?.mid || layers.terrain?.low, 'terrain'),
          !deferWater && ensureLayer('water', layers.water, 'water'),
          !options.progressive && ensureLayer('airfield', layers.airfield, 'airfield'),
          ensureLayer('roads', layers.roads, 'roads'),
          ensureLayer('buildingsMid', midBuildings, 'buildings'),
          (!isHigh || (options.progressive && detail?.hasSilhouettes)) && detail && manifest.stats?.landmarkCutouts &&
            ensureLayer('buildingsLow', layers.buildings?.low || manifest.layers.buildings?.low, 'buildings'),
          ensureAmbientLife(),
        ]);
        if (isHigh) {
          if (options.progressive) await ensureLandmarkRegistry();
          else await ensureLandmarks();
        }
        if ((!isHigh || (options.progressive && detail?.hasSilhouettes)) &&
            detail && layerGroups.buildingsMid !== layerGroups.buildingsLow) {
          // Some districts have a metro-specific mid mesh sampled at a
          // different grade. Compare against the matching district pair so
          // that copies removed along administrative seams stay excluded.
          const variants = options.districtLayers?.buildings;
          if (variants?.mid && !variants.low) {
            const ref = await ensureLayer('districtMidReference', manifest.layers.buildings.mid, 'reference');
            detail.fillMid(layerGroups.buildingsMid, ref);
          } else {
            detail.fillMid(layerGroups.buildingsMid);
          }
        }
      }

      return () => {
        releaseEntry();
        currentLod = lod;
        if (layerGroups.terrainLow) layerGroups.terrainLow.visible = isLow;
        if (layerGroups.terrainMid) layerGroups.terrainMid.visible = !isLow || layerGroups.terrainMid === layerGroups.terrainLow;
        if (layerGroups.water) layerGroups.water.visible = true;
        if (layerGroups.airfield) layerGroups.airfield.visible = true;
        if (layerGroups.siteSurface) layerGroups.siteSurface.visible = true;
        if (layerGroups.roads) layerGroups.roads.visible = !isLow || includeRoads;
        // A district's low mesh may have been read solely for mid-level infill.
        // In that case the metro tile already owns all visible low massing.
        const showLow = lod === 'low' && Boolean(layers.buildings?.low);
        if (layerGroups.buildingsLow) layerGroups.buildingsLow.visible = showLow;
        if (layerGroups.buildingsMid) layerGroups.buildingsMid.visible = !surfaceOnly &&
          (!isLow || (showLow && layerGroups.buildingsMid === layerGroups.buildingsLow));
        if (layerGroups.trees) layerGroups.trees.visible = !isLow;
        dynamicAmbientGroup.visible = !isLow;
        layerGroups.landmarks.visible = isHigh;
        showBuildings();
        bumpStaticBundle();
        applyLightingState();
      };
    };
    const setLod = serializeLodChanges(async (lod) => {
      const commit = await prepareLod(lod);
      commit();
    });

    // A streamed city needs only metadata and its complete landmark index
    // before the first selection. Avoid loading distant roads or GLBs here.
    if (options.streamed) {
      await ensureLayer('siteSurface', layers.siteSurface, 'siteSurface');
      if (!options.progressive && (overlay || options.preloadLandmarkIndex)) await ensureLandmarkRegistry();
    } else {
      onProgress({ stage: 'terrain', label: '加载 3D 地表与水系…', percent: 28 });
      await Promise.all([
        ensureLayer(
          initialLod === 'low' ? 'terrainLow' : 'terrainMid',
          initialLod === 'low' ? layers.terrain?.low : layers.terrain?.mid,
          'terrain',
        ),
        ensureLayer('water', layers.water, 'water'),
        ensureLayer('airfield', layers.airfield, 'airfield'),
        initialLod === 'low' ? Promise.resolve() : ensureLayer('roads', layers.roads, 'roads'),
        ensureLandmarkRegistry(),
      ]);
      onProgress({ stage: 'buildings', label: '加载共享 PBR 城市建筑群…', percent: 64 });
      await ensureLayer(
        initialLod === 'low' ? 'buildingsLow' : 'buildingsMid',
        initialLod === 'low' ? layers.buildings?.low : midBuildings,
        'buildings',
      );
      if (initialLod === 'high') {
        onProgress({ stage: 'landmarks', label: '加载高精地标与夜景灯效…', percent: 88 });
        await ensureLandmarks();
      }
      await setLod(initialLod);
      onProgress({ stage: 'ready', label: '加载完成', percent: 100 });
    }

    // Keep water, airfields and terrainLow resident. Evict other layers only after the
    // next window is ready, and never dispose the shared surface shaders.
    const releaseDetail = () => {
      if (!options.streamed) return;
      detail?.reset();
      canonicalMatPool.clear();
      const scenes = new Set(layerGroups.landmarks.children);
      for (const key of ['terrainMid', 'roads', 'buildingsLow', 'buildingsMid']) {
        const scene = layerGroups[key];
        if (scene && scene !== layerGroups.terrainLow) scenes.add(scene);
        layerGroups[key] = null;
      }
      landmarksPromise = null;
      landmarksLoaded = false;
      landmarkQueue = null;
      failedLandmarks.clear();
      for (const path of [layers.terrain?.mid, layers.roads, layers.buildings?.low, layers.buildings?.mid]) {
        if (path && path !== layers.terrain?.low) layerCache.delete(path);
      }
      const materials = new Set();
      for (const scene of scenes) {
        scene.removeFromParent();
        scene.traverse((obj) => {
          if (!obj.isMesh) return;
          obj.geometry.dispose();
          const mat = obj.userData.massingMaterial || obj.material;
          if (mat && mat !== terrainShaderRig?.material && !options.pinnedMaterials?.has(mat)) materials.add(mat);
        });
      }
      for (const mat of materials) {
        for (const set of Object.values(matGroups)) set.delete(mat);
        for (const tex of Object.values(mat)) if (tex?.isTexture && !tex.userData?.sharedSheet) tex.dispose();
        mat.dispose();
      }
    };

    const countVisibleStats = () => {
      let triangles = 0;
      let drawCalls = 0;
      rootGroup.traverseVisible((obj) => {
        if (!obj.isMesh || !obj.geometry) return;
        drawCalls++;
        const idx = obj.geometry.index;
        const pos = obj.geometry.attributes.position;
        const instances = obj.isInstancedMesh && obj.name.startsWith('procedural-') ? obj.count : 1;
        triangles += instances * (idx ? Math.floor(idx.count / 3) : pos ? Math.floor(pos.count / 3) : 0);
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
      get layers() { return entry?.visible ?? layerGroups; },
      visitStreetInstances: streetInstances.visit,
      hasRoads: Boolean(layers.roads),
      showEntry,
      get airfieldViewId() {
        return layerGroups.airfield ? manifest.id.split('/').pop().replace(/-airport$/, '') + '-airfield' : null;
      },
      get landmarks() {
        if (!manifest.siteSurfaces?.length) return landmarkRegistry?.landmarks || [];
        return [...(landmarkRegistry?.landmarks || []), ...(manifest.siteSurfaces || [])
          .map(site => ({...site, countsTowardBuildingCoverage:false, renderLayer:'siteSurface'}))];
      },
      get ambientPaths() {
        return ambientData;
      },
      loadAmbientPaths,
      ensureWater: layers.water ? async onProgress => {
        const layer = await ensureLayer('water', layers.water, 'water', onProgress);
        if (regionDisposed) return;
        if (entry?.visible.water && entry.visible.water !== layer) {
          entry.visible.water.visible = false;
          delete entry.visible.water;
        }
        layer.visible = true;
        applyLightingState();
      } : undefined,
      // Optional transport overlays can load after the first frame even at
      // low LOD, independent of the detail window and the landmark registry.
      ensureAirfield: layers.airfield ? async () => {
        const layer = await ensureLayer('airfield', layers.airfield, 'airfield');
        if (regionDisposed) return;
        layer.visible = true;
        applyLightingState();
      } : undefined,
      loadAirfieldNetwork: networkReader(layers.airfieldNetwork),
      loadRoadNetwork: networkReader(layers.roadNetwork),
      get lod() {
        return currentLod;
      },
      get lightMode() {
        return currentLightMode;
      },
      wgs84ToLocal: enu.wgs84ToLocal,
      localToWgs84: enu.localToWgs84,
      waterCoverageBounds,
      waterCoverageExtent() {
        const terrain = layerGroups.terrainLow || layerGroups.terrainMid;
        if (!terrain) return null;
        const box = new THREE.Box3().setFromObject(terrain);
        return box.isEmpty() ? null : [box.min.x, box.min.z, box.max.x, box.max.z];
      },
      setWaterCoverage(coverage) {
        waterCoverage = coverage;
        if (layerGroups.water) prepareWaterSurface(layerGroups.water);
      },
      setStaticOverlapOffset(y) {
        staticBundle.position.y = y;
      },
      waterReferenceStage: currentWaterReference,
      setWaterSamplerDelegate(sample) {
        delegatedWaterHeight = sample;
      },
      sampleWaterHeight(x, z) {
        if (!layerGroups.water?.visible || !waterSampler || !worldSamplerBounds) return null;
        const [w, s, e, n] = worldSamplerBounds;
        if (x < w - 1e-4 || x > e + 1e-4 || z < s - 1e-4 || z > n + 1e-4) return null;
        const local = rootGroup.worldToLocal(waterPoint.set(x, 0, z));
        const height = waterSampler.sample(local.x, local.z);
        return Number.isFinite(height) ? rootGroup.localToWorld(waterPoint.setY(height)).y : null;
      },
      setWaterReflectionStage(y) {
        if (ownsWaterRig && waterShaderRig && Number.isFinite(y)) {
          waterShaderRig.setReferenceLevel(y, rootGroup.worldToLocal(waterPoint.set(0, y, 0)).y);
        }
      },
      hasLowBuildings: Boolean(layers.buildings?.low),
      ensureLandmarkRegistry,
      finishBaseMaterials,
      planLandmarks,
      loadLandmarkBatch,
      get landmarkProgress() {
        return landmarkQueue?.progress || {done: 0, total: landmarkRegistry?.landmarks.length || 0, failed: 0};
      },
      prepareLod,
      releaseDetail,
      setLod,
      applyTheme,
      setLightMode,
      bindMainCamera(mainCam) {
        if (!mainCam) return;
        detail?.bind(mainCam);
        trafficCamera = mainCam;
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
        waterShaderRig?.setEnabled(enabled, 0.36);
      },
      countVisibleStats,
      update(dt, allowMotion = true) {
        elapsedTime += dt;
        detail?.update(currentLod);
        if (ambientAnimator) streetInstances.sync();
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
              m.emissiveIntensity = 2.55 * pulse * litFactor * (m.userData.contextGain ?? 1);
            }
            for (const m of matGroups.ledSecondary) {
              m.emissive.copy(tmpCol2);
              m.emissiveIntensity = 2.40 * pulse * litFactor * (m.userData.contextGain ?? 1);
            }
            for (const m of matGroups.petalShells) {
              m.emissive.copy(tmpCol1);
              m.emissiveIntensity = (0.95 + 0.28 * Math.sin(elapsedTime * 1.6)) * litFactor * (m.userData.contextGain ?? 1);
            }
            for (const m of matGroups.clearGlass) {
              m.emissive.copy(tmpCol2);
              m.emissiveIntensity = 0.85 * litFactor * glassGain * (m.userData.contextGain ?? 1);
            }
          } else if (currentLightMode === 'cyber_pulse') {
            const beat = 1.25 + 0.38 * Math.sin(elapsedTime * 3.4);
            for (const m of matGroups.ledPrimary) m.emissiveIntensity = 2.35 * beat * litFactor * (m.userData.contextGain ?? 1);
            for (const m of matGroups.ledSecondary) m.emissiveIntensity = 2.35 * (2.5 - beat) * litFactor * (m.userData.contextGain ?? 1);
          }
        }
      },
      dispose() {
        regionDisposed = true;
        releaseEntry();
        detail?.reset();
        if (ownsWaterRig) {
          waterShaderRig?.mirror?.dispose?.();
        }
        rootGroup.traverse((obj) => {
          if (obj.isInstancedMesh) obj.dispose();
          if (obj.isMesh) obj.geometry?.dispose?.();
        });
      },
    };
  }

  /**
   * Load districts into one ENU frame with shared surface shaders and water reflection.
   * For a tiled city, pass [] and { clusterId, contextManifest: 'metro.json' }.
   * Tile layers resolve from the city directory, districtLayers from each district.
   * For streaming cities, call cluster.setViewCenter?.({ x, z }) in city ENU
   * metres when panning or flying. Anchor it to the ground point in view.
   */
  async loadMetroCluster(regionIds, options = {}) {
    const THREE = this.THREE;
    this._ensureTextures();
    const source = options.contextManifest
      ? await this._readManifest(options.clusterId, options.contextManifest)
      : null;
    const city = source?.manifest;
    // In-progress city landmark overlays are embedded manifests, not new ready
    // administrative regions. Reuse the same streaming and LOD ownership path.
    const cityOverlays = new Map((city?.landmarkOverlays || []).map(overlay => [overlay.id, overlay]));
    const districtIds = city ? [...city.districts, ...cityOverlays.keys()] : regionIds;
    const tiles = city ? city.contextTiles || [city] : [];
    if (city && (!districtIds?.length || !tiles.length)) {
      throw new Error(`Incomplete metropolitan manifest: ${options.clusterId}`);
    }
    const anchor = options.worldAnchor || city?.origin || { lon: 120.195, lat: 30.228, altM: 0 };
    const enu = createEnuProjection(anchor);
    const metroGroup = new THREE.Group();
    metroGroup.name = options.clusterId || 'theworld:metro-cluster';

    const waterLevelM = city?.waterLevelM ?? 4.15;
    const coastalContext = ['san-francisco', 'sydney'].includes(city?.contextStyle) ||
      ['north-america/united-states/california/san-francisco', 'oceania/australia/new-south-wales/sydney'].includes(city?.id);
    const coastalWater = coastalContext || options.clusterId === 'asia/china/hong-kong/hong-kong';
    const progressive = options.progressive ?? Boolean(coastalContext && city?.streaming && this.assetSource !== 'local');
    const largeDistrictCluster = !city && (districtIds?.length || 0) >= 6;
    if (progressive || largeDistrictCluster) this.glbLimit = Math.min(this.glbLimit, progressive ? 6 : 16);
    if (progressive) options.onProgress?.({ stage: 'manifest', percent: 12 });
    const reflectionScale = coastalContext ? 0.58 : 0.34;
    const sharedTerrainRig = this.useNodeShaders ? createDetailedTerrainMaterial(THREE, waterLevelM, this.natural) : null;
    const sharedWaterRig = this.useNodeShaders
      ? createReflectiveWaterRig(THREE, this.waterNormal, {
          natural: this.natural,
          resolutionScale: reflectionScale, waterLevelM,
          glintGain: coastalWater ? Math.min(0.32, city?.lighting?.waterGlintGain ?? 1) : city?.lighting?.waterGlintGain ?? 1,
        })
      : null;
    if (sharedWaterRig) {
      metroGroup.add(sharedWaterRig.target);
    }

    const onProgress = options.onProgress || (() => {});
    const progresses = new Array(districtIds.length + tiles.length).fill(0);
    const reportClusterProgress = (idx, p) => {
      if (progressive) return;
      progresses[idx] = p.percent || 0;
      const avg = Math.round(progresses.reduce((a, b) => a + b, 0) / progresses.length);
      onProgress({ stage: p.stage, label: p.label, percent: Math.min(99, avg) });
    };

    const pinnedMaterials = city?.streaming ? new Set() : null;
    const shared = {
      ...options, worldAnchor: anchor, sharedTerrainRig, sharedWaterRig, carCount: 150, shipCount: 5,
      progressive, streamed: Boolean(progressive || city?.streaming || largeDistrictCluster),
      preloadLandmarkIndex: largeDistrictCluster,
      pinnedMaterials,
    };
    const initialCount = progressive ? (city ? 0 : 1) : districtIds.length;
    const initialIds = progressive && city
      ? districtIds.filter(id => cityOverlays.get(id)?.layers.siteSurface)
      : districtIds.slice(0, initialCount);
    const loadDistrict = (rid, idx) => this.loadRegion(rid, {
      ...shared, buildingsOnly: Boolean(city), coastalContext, deferSheets: progressive && !city && idx === 0,
      districtLayers: city?.districtLayers?.[rid] || city?.districtLayers?.[rid.split('/').pop()],
      ...(cityOverlays.has(rid) ? { source: {
        regionBase: joinUrl(source.regionBase, rid.slice(city.id.length + 1)),
        manifest: { ...cityOverlays.get(rid), buildId: city.buildId },
      } } : {}),
      contextVersion: city?.buildId,
      onProgress: (p) => reportClusterProgress(tiles.length + idx, p),
    });
    const allRegions = await Promise.all([
      ...tiles.map((tile, idx) => this.loadRegion(tile.id, {
        ...shared,
        contextCity: city.id, deferSheets: progressive,
        source: {
          regionBase: source.regionBase,
          manifest: { buildId: city.buildId, origin: city.origin, lighting: city.lighting, waterLevelM, ...tile },
        },
        onProgress: (p) => reportClusterProgress(idx, p),
      })),
      ...initialIds.map(id => loadDistrict(id, districtIds.indexOf(id))),
    ]);
    const contextTiles = allRegions.slice(0, tiles.length);
    const subRegions = allRegions.slice(tiles.length);
    let surfaceRegions = city ? contextTiles : subRegions;
    const sampleMetroWater = (x, z) => {
      for (const sr of surfaceRegions) {
        const height = sr.sampleWaterHeight(x, z);
        if (Number.isFinite(height)) return height;
      }
      return null;
    };
    const updateTerrainCoverage = options.clusterId === 'asia/china/zhejiang/hangzhou'
      ? createTerrainCoverage(THREE, enu) : null;
    let legacyWaterAssigned = false;
    const refreshLegacyReflection = () => {
      if (city) return;
      updateTerrainCoverage?.(subRegions);
      const districtsWithWater = subRegions.filter(sr => sr.manifest.layers.water);
      if (!legacyWaterAssigned && subRegions.length === districtIds.length &&
          districtsWithWater.every(sr => sr.layers.water && sr.waterCoverageExtent())) {
        surfaceRegions = waterCoverageOrder(districtsWithWater);
        legacyWaterAssigned = true;
      }
      if (!sharedWaterRig) return;
      const reference = surfaceRegions.map(sr => sr.waterReferenceStage()).filter(Boolean).sort((a, b) => b.area - a.area)[0];
      if (reference) sharedWaterRig.setReferenceLevel(reference.height);
    };
    if (city) {
      for (const sr of subRegions) sr.setWaterSamplerDelegate(sampleMetroWater);
    } else {
      // The older district-only city has no single declared stage. Reflect at
      // the measured mesh's dominant water body; other heights use local sky reflection.
      refreshLegacyReflection();
    }
    let contextFacade;
    const syncContextFacade = (lod) => {
      if (!this.useNodeShaders || !city) return;
      if (lod !== 'low') contextFacade ??= metroContextFacade(THREE, subRegions, pinnedMaterials, city.contextStyle);
      if (!contextFacade) return;
      this.natural?.context(contextFacade);
      for (const tile of contextTiles) {
        tile.layers.buildingsMid?.traverse((child) => {
          if (!child.isMesh) return;
          // Textured, physically modeled high rises retain their own PBR slots.
          if (child.material?.map && !child.userData.massingMaterial) return;
          if (pinnedMaterials && !markFacadeHeights(THREE, child.geometry)) return;
          child.userData.massingMaterial ??= child.material;
          child.material = lod === 'low' ? child.userData.massingMaterial : contextFacade;
        });
      }
    };
    let activeLod = options.lod || 'high';
    let desiredLod = activeLod;
    let disposed = false;
    let focus;
    let selectWindow = city?.streaming
      ? metroWindow(enu, contextTiles, subRegions, city.streaming)
      : largeDistrictCluster
        ? districtClusterWindow(enu, subRegions, 4)
        : null;
    const applyPlan = async (plan, lod) => {
      const changes = [];
      for (const sr of allRegions) {
        const next = plan ? plan.get(sr) ?? 'surface' : lod;
        if (sr.lod !== next) changes.push({ sr, next });
      }
      let ready = 0;
      const initial = changes.length === allRegions.length && !allRegions[0]?.lod;
      const commits = await Promise.all(changes.map(async ({ sr, next }) => {
        const commit = await sr.prepareLod(next);
        if (initial) onProgress({ stage: 'terrain', label: '加载城市地形与建筑…',
          percent: Math.round(10 + 89 * ++ready / changes.length) });
        return commit;
      }));
      if (disposed) {
        for (const { sr } of changes) sr.dispose();
        return 0;
      }
      for (const commit of commits) commit();
      for (const { sr, next } of changes) if (next === 'surface') sr.releaseDetail();
      return changes.length;
    };
    const changeLod = serializeLodChanges(async (requested) => {
      if (disposed) return;
      const lod = requested ?? desiredLod;
      const plan = selectWindow?.(focus, lod);
      if (await applyPlan(plan, lod)) options.onTilesChanged?.();
      if (disposed) return;
      const lodChanged = activeLod !== lod;
      activeLod = lod;
      syncContextFacade(lod);
      if (lodChanged) options.onTilesChanged?.();
    });
    const setLod = (lod) => {
      desiredLod = lod;
      return changeLod(lod);
    };
    let setViewCenter;
    let stream, mainCamera, cachedLandmarks;
    let theme = options.theme || 'night', lightMode = options.lightMode || 'asian_games';
    const overview = city?.spawnPoints?.overview ?? subRegions[0]?.manifest?.spawnPoints?.overview ?? anchor;
    focus = enu.wgs84ToLocal(overview.lon, overview.lat);
    const distance = (overview.distanceM || 0) * Math.cos((overview.pitchDeg || 0) * RAD);
    focus.x += distance * Math.sin((overview.headingDeg || 0) * RAD);
    focus.z -= distance * Math.cos((overview.headingDeg || 0) * RAD);
    const onFocus = (x, z) => {
      const stage = sampleMetroWater(x, z);
      if (!coastalWater && Number.isFinite(stage)) sharedWaterRig?.setReferenceLevel(stage);
    };
    if (progressive) {
      const windowForCity = () => city
        ? metroWindow(enu, contextTiles, subRegions, city.streaming ? {
            ...city.streaming,
            maxDistricts: Math.min(city.streaming.maxDistricts ?? 4, options.detailDistricts ?? 4),
          } : {radiusM: Infinity, maxTiles: tiles.length, maxDistricts: districtIds.length, districtRadiusM: Infinity})
        : districtClusterWindow(enu, subRegions, options.detailDistricts ?? 2, 1, 6);
      selectWindow = windowForCity();
      const discover = async () => {
        let missing = 0;
        const materials = Promise.all(allRegions.map(sr => sr.finishBaseMaterials()));
        const remaining = districtIds.filter(id => !initialIds.includes(id));
        const additions = await mapLimited(remaining, 4, async (id, i) => {
          if (disposed) return;
          try { return await loadDistrict(id, districtIds.indexOf(id)); }
          catch (error) {
            missing++;
            console.warn('City manifest unavailable', id, error);
          }
        });
        for (const sr of additions) {
          if (!sr) continue;
          if (disposed) { sr.dispose(); continue; }
          if (city) sr.setWaterSamplerDelegate(sampleMetroWater);
          else sr.setStaticOverlapOffset(-subRegions.length * 0.03);
          if (mainCamera) sr.bindMainCamera(mainCamera);
          sr.applyTheme(theme);
          sr.setLightMode(lightMode);
          subRegions.push(sr);
          allRegions.push(sr);
          metroGroup.add(sr.group);
        }
        await materials;
        if (disposed) return missing;
        selectWindow = windowForCity();
        refreshLegacyReflection();
        return missing;
      };
      stream = createCityStream({
        enu, city, tiles: contextTiles, districts: subRegions, discover,
        select: (point, lod) => selectWindow(point, lod),
        initialFocus: focus, initialLod: activeLod, landmark: options.landmark,
        isDisposed: () => disposed, onStatus: options.onStream, onFocus,
        onIndex(sr) {
          cachedLandmarks = null;
          options.onLandmarkIndex?.(sr);
        },
        onChange(lod) {
          refreshLegacyReflection();
          if (activeLod !== lod || !contextFacade) syncContextFacade(lod);
          activeLod = lod;
          options.onTilesChanged?.();
        },
      });
      onProgress({stage: 'terrain', percent: 36});
      let parts = 0;
      await stream.bootstrap(() => onProgress({ stage:'base', percent:36 + ++parts * 24 }));
      activeLod = 'low';
      setViewCenter = stream.setViewCenter;
    } else if (selectWindow) {
      await changeLod(activeLod);
      // Coalesce camera movement while a slow request is outstanding. The
      // next pass uses the latest focus and the most recently committed LOD.
      let tracking = false;
      setViewCenter = ({ x, z }) => {
        if (disposed || Math.hypot(x - focus.x, z - focus.z) < 300) return;
        focus = { x, z };
        onFocus(x, z);
        if (tracking) return;
        tracking = true;
        const refresh = async () => {
          try {
            let target;
            do {
              target = focus;
              await changeLod();
            } while (!disposed && target !== focus);
          } catch (err) {
            console.warn('Unable to refresh metropolitan tiles:', err);
          } finally {
            tracking = false;
          }
        };
        return refresh();
      };
    } else {
      syncContextFacade(activeLod);
    }
    for (let idx = 0; idx < allRegions.length; idx++) {
      const sr = allRegions[idx];
      if (!city && idx > 0) {
        sr.setStaticOverlapOffset(-idx * 0.03);
      }
      metroGroup.add(sr.group);
    }
    refreshLegacyReflection();
    onProgress(progressive ? {stage: 'base', percent: 90} : { stage: 'ready', label: '全域加载完成', percent: 100 });

    const stats = districtIds.map(id => subRegions.find(sr => sr.id === id)?.manifest.stats ?? cityOverlays.get(id)?.stats ??
      this.catalogCache?.regions?.find(r => r.id === id)?.stats);
    const totalBuildings = city?.stats?.buildingsCount ?? stats.reduce((n, s) => n + (s?.buildingsCount || 0), 0);
    const totalLandmarks = stats.reduce((n, s) => n + (s?.landmarksCount || 0), 0);
    const metroManifest = {
      ...(city || {
        adcode: '330100',
        name: options.clusterName || '杭州',
        nameEn: options.clusterName || 'Hangzhou',
        spawnPoints: options.clusterName ? subRegions[0]?.manifest?.spawnPoints : {
          overview: { lon: 120.212, lat: 30.236, altM: 1250, headingDeg: 130, pitchDeg: -24 },
        },
      }),
      schemaVersion: 'theworld.metro/v1',
      id: options.clusterId || 'asia/china/zhejiang/hangzhou',
      origin: anchor,
      districts: city?.districts || districtIds.slice(),
      stats: {
        ...city?.stats,
        buildingsCount: totalBuildings,
        landmarksCount: totalLandmarks,
      },
    };

    return {
      id: metroManifest.id,
      isMetroCluster: true,
      manifest: metroManifest,
      subRegions,
      contextTiles,
      group: metroGroup,
      layers: {
        get roads() {
          return allRegions[0]?.layers?.roads;
        },
        get terrainMid() {
          return allRegions[0]?.layers?.terrainMid;
        },
        get terrainLow() {
          return allRegions[0]?.layers?.terrainLow;
        },
      },
      get landmarks() {
        return cachedLandmarks ??= subRegions.flatMap((sr) =>
          (sr.landmarks || []).map((lm) => ({
            ...lm,
            regionId: sr.id,
            districtName: sr.manifest?.name?.split('（')[0] || sr.id,
            districtNameEn: sr.manifest?.nameEn?.split(/[,(]/)[0].trim(),
          })),
        );
      },
      get lod() {
        return stream?.lod ?? activeLod;
      },
      get pendingLod() {
        return stream?.pendingLod ?? null;
      },
      get lightMode() {
        return subRegions[0]?.lightMode || 'asian_games';
      },
      wgs84ToLocal: enu.wgs84ToLocal,
      localToWgs84: enu.localToWgs84,
      sampleWaterHeight: sampleMetroWater,
      ensureBaseWater: stream?.ensureBaseWater,
      setStreetView: stream?.setStreetView,
      setWaterReflectionStage(y) {
        if (!coastalWater && Number.isFinite(y)) sharedWaterRig?.setReferenceLevel(y);
      },
      setLod: stream?.setLod ?? setLod,
      setViewCenter,
      beginStreaming: stream?.beginStreaming,
      prioritizeLandmark: stream?.prioritize,
      applyTheme(next) {
        theme = next;
        for (const sr of allRegions) sr.applyTheme(theme);
      },
      setLightMode(mode) {
        lightMode = mode;
        for (const sr of allRegions) sr.setLightMode(mode);
      },
      bindMainCamera(mainCam) {
        if (!mainCam) return;
        mainCamera = mainCam;
        mainCam.layers.enable(1);
        for (const sr of subRegions) sr.bindMainCamera(mainCam);
        if (sharedWaterRig?.mirror?.reflector?.getVirtualCamera) {
          const vCam = sharedWaterRig.mirror.reflector.getVirtualCamera(mainCam);
          vCam.layers.disable(1);
        }
      },
      setSunLighting(sunDirVec, sunColorHex) {
        if (sharedWaterRig) {
          sharedWaterRig.uniforms.sunDir.value.copy(sunDirVec).normalize();
          sharedWaterRig.uniforms.sunColor.value.setHex(sunColorHex);
        }
      },
      setReflectorEnabled(enabled) {
        sharedWaterRig?.setEnabled(enabled, reflectionScale);
      },
      countVisibleStats() {
        let triangles = 0;
        let drawCalls = 0;
        metroGroup.traverseVisible((obj) => {
          if (!obj.isMesh || !obj.geometry) return;
          drawCalls++;
          const idx = obj.geometry.index;
          const pos = obj.geometry.attributes.position;
          const instances = obj.isInstancedMesh && obj.name.startsWith('procedural-') ? obj.count : 1;
          triangles += instances * (idx ? Math.floor(idx.count / 3) : pos ? Math.floor(pos.count / 3) : 0);
        });
        return { triangles, drawCalls };
      },
      update(dt, allowMotion = true) {
        for (const sr of allRegions) if (sr.lod && sr.lod !== 'surface') sr.update(dt, allowMotion);
      },
      dispose() {
        disposed = true;
        stream?.cancelModels();
        contextFacade?.dispose();
        for (const mat of pinnedMaterials || []) {
          for (const tex of Object.values(mat)) if (tex?.isTexture) tex.dispose();
          mat.dispose();
        }
        sharedWaterRig?.mirror?.dispose?.();
        for (const sr of allRegions) sr.dispose();
      },
    };
  }
}
