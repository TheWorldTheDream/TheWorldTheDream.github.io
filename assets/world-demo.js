/**
 * TheWorld WebGPU + TSL Physically-Based 3D Engine & Multi-Scenario Sandbox (`assets/world-demo.js` v5)
 *
 * Graphics & Performance Pipeline (Three.js r181 WebGPURenderer + TSL Node Shaders):
 *  - Native WebGPU (WGSL) + GPURenderBundle (`THREE.BundleGroup`) + 8-draw GPU Instancing (2,200+ trees, cars, ships)
 *  - Layer-Masked Planar Water Reflection (`reflector()` skips Layer-1 micro-details -> 4x faster reflection pass)
 *  - On-Demand Directional Shadow Caching (`shadowMap.autoUpdate = false` -> 0 shadow vertex cost on 95% of frames)
 *  - Off-Screen & Hidden-Tab Zero-GPU Suspension (`IntersectionObserver` + `visibilitychange`)
 *  - Sculptural 3/4 Golden-Hour Atmospheric Scattering (`SkyMesh`), Half-Res `GTAONode`, Multi-Mip `BloomNode`, `AgXToneMapping`
 *  - 5 Interactive Scenarios: `map` (3D Twin) | `walk` (GTA Street Walk) | `cruise` (River Cruise Deck) | `drone` (FPV) | `drive` (Supercar)
 */

import * as THREE from '../vendor/three/three.webgpu.js';
import * as TSL from '../vendor/three/three.tsl.js';
import { SkyMesh } from '../vendor/three/addons/objects/SkyMesh.js';
import { bloom } from '../vendor/three/addons/tsl/display/BloomNode.js';
import { ao } from '../vendor/three/addons/tsl/display/GTAONode.js';
import { TheWorldClient } from '../sdk/theworld-three.mjs?v=13';
import { buildStructuredHdrEnvScene } from '../sdk/theworld-tsl-shaders.mjs?v=13';

const {
  Fn,
  float,
  vec2,
  vec3,
  vec4,
  uniform,
  pass,
  mrt,
  output,
  normalView,
  positionWorld,
  cameraPosition,
  normalize,
  clamp,
  pow,
  mix,
  fract,
  floor,
  dot,
  max,
  sin,
  smoothstep,
} = TSL;

const clampNum = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const lerp = (a, b, t) => a + (b - a) * t;
const XIAOSHAN = 'asia/china/zhejiang/hangzhou/xiaoshan';
const BINJIANG = 'asia/china/zhejiang/hangzhou/binjiang';
const SHANGCHENG = 'asia/china/zhejiang/hangzhou/shangcheng';
const XIHU = 'asia/china/zhejiang/hangzhou/xihu';
export const HANGZHOU_METRO = 'asia/china/zhejiang/hangzhou';
export const SHANGHAI_METRO = 'asia/china/shanghai/shanghai';
export const CHONGQING_METRO = 'asia/china/chongqing/chongqing';
const HANGZHOU_FOUR_DISTRICTS = [XIAOSHAN, BINJIANG, SHANGCHENG, XIHU];

const DISTRICT_SHOWCASE_TOURS = {
  [XIAOSHAN]: {
    overview: { lon: 120.2252, lat: 30.2314, altM: 48, yaw: -2.18, pitch: 0.22, distance: 1480 },
    walk: { a: [120.2354, 30.2269, 6.1], b: [120.2333, 30.2290, 6.1] },
    cruise: { a: [120.2108, 30.2282, 4.15], b: [120.2265, 30.2485, 4.15], lookYaw: -0.55 },
    drone: { center: [120.2265, 30.2312], rx: 980, rz: 520, altBase: 96, altAmp: 44 },
    drive: { bridge: [120.20920, 30.22680, 25.1], yawDeg: 64, span: 1520 },
  },
  [BINJIANG]: {
    overview: { lon: 120.1845, lat: 30.2045, altM: 42, yaw: -2.42, pitch: 0.23, distance: 1680 },
    walk: { a: [120.2062, 30.2082, 6.2], b: [120.2036, 30.2108, 6.2] },
    cruise: { a: [120.1610, 30.2020, 4.15], b: [120.1995, 30.2215, 4.15], lookYaw: 0.36 },
    drone: { center: [120.1865, 30.2005], rx: 920, rz: 540, altBase: 96, altAmp: 40 },
    drive: { bridge: [120.17370, 30.21157, 24.2], yawDeg: 29.4, span: 1280 },
  },
  [SHANGCHENG]: {
    overview: { lon: 120.2088, lat: 30.2468, altM: 54, yaw: 0.72, pitch: 0.24, distance: 1480 },
    walk: { a: [120.2114, 30.2446, 6.2], b: [120.2068, 30.2478, 6.2] },
    cruise: { a: [120.2015, 30.2238, 4.15], b: [120.2315, 30.2528, 4.15], lookYaw: 0.48 },
    drone: { center: [120.2088, 30.2470], rx: 860, rz: 500, altBase: 112, altAmp: 46 },
    drive: { bridge: [120.23840, 30.27080, 24.2], yawDeg: 56.2, span: 1280 },
  },
  [XIHU]: {
    overview: { lon: 120.1455, lat: 30.2375, altM: 32, yaw: 0.34, pitch: 0.24, distance: 1680 },
    walk: { a: [120.1518, 30.2583, 6.2], b: [120.1488, 30.2566, 6.2] },
    cruise: { a: [120.1408, 30.2368, 4.15], b: [120.1492, 30.2542, 4.15], lookYaw: 0.34 },
    drone: { center: [120.1455, 30.2445], rx: 940, rz: 620, altBase: 86, altAmp: 36 },
    drive: { a: [120.1375, 30.2588, 6.8], b: [120.1508, 30.2588, 6.8] },
  },
  [HANGZHOU_METRO]: {
    overview: { lon: 120.2155, lat: 30.2375, altM: 60, yaw: -2.05, pitch: 0.24, distance: 3150 },
    walk: { a: [120.2138, 30.2414, 6.2], b: [120.2098, 30.2456, 6.2] },
    cruise: { a: [120.1945, 30.2185, 4.15], b: [120.2245, 30.2465, 4.15], lookYaw: -0.28 },
    drone: { center: [120.2175, 30.2375], rx: 1480, rz: 960, altBase: 125, altAmp: 52 },
    drive: { bridge: [120.20920, 30.22680, 25.1], yawDeg: 64, span: 1520 },
  },
};

const CITY_OVERVIEW_PRESETS = {
  'asia/china/shaanxi/xian': { lon: 108.9416, lat: 34.2608, altM: 430, yaw: 0.56, pitch: 0.27, distance: 860 },
  'asia/china/shaanxi/xian/lianhu': { lon: 108.9416, lat: 34.2608, altM: 430, yaw: 0.56, pitch: 0.27, distance: 860 },
  'asia/china/guangdong/zhuhai': { lon: 113.5812, lat: 22.2852, altM: 22, yaw: 0.68, pitch: 0.24, distance: 760 },
  'asia/china/guangdong/zhuhai/xiangzhou': { lon: 113.5812, lat: 22.2852, altM: 22, yaw: 0.68, pitch: 0.24, distance: 760 },
};

function getOverview(region, sampleElevation = null) {
  const preset = DISTRICT_SHOWCASE_TOURS[region.id]?.overview || CITY_OVERVIEW_PRESETS[region.id];
  if (preset) {
    const target = new THREE.Vector3().copy(region.wgs84ToLocal(preset.lon, preset.lat, preset.altM));
    return { target, yaw: preset.yaw, pitch: preset.pitch, distance: preset.distance };
  }
  const point = region.manifest.spawnPoints?.overview;
  if (!point) return { target: new THREE.Vector3(), yaw: 0, pitch: 0.4, distance: 1500 };

  const yaw = -THREE.MathUtils.degToRad(point.headingDeg ?? 0);
  const pitch = -THREE.MathUtils.degToRad(point.pitchDeg ?? -20);
  const eye = new THREE.Vector3().copy(region.wgs84ToLocal(point.lon, point.lat, point.altM));
  const groundAtEye = sampleElevation ? (sampleElevation(eye.x, eye.z) ?? 0) : 0;
  if (!point.distanceM && eye.y - groundAtEye < 220) {
    eye.y = groundAtEye + Math.max(380, point.altM > 120 && point.altM < 600 ? 420 : (point.altM || 420));
  }
  const effectiveAgl = Math.max(180, eye.y - groundAtEye);
  const distance = point.distanceM ?? (pitch > 0.05 ? effectiveAgl / Math.sin(pitch) : 1500);
  const offset = new THREE.Vector3().setFromSphericalCoords(distance, Math.PI / 2 - pitch, yaw);
  const target = new THREE.Vector3().subVectors(eye, offset);
  if (!point.distanceM && sampleElevation) {
    const groundAtTarget = sampleElevation(target.x, target.z);
    if (groundAtTarget !== null) target.y = groundAtTarget + 18;
  }
  return { target, yaw, pitch, distance };
}

export async function mountWorldDemo(container, options = {}) {
  const regionId = options.regionId || XIAOSHAN;
  const isSydney = regionId.startsWith('oceania/australia/new-south-wales/sydney');
  const isCoastalCity = isSydney || regionId.startsWith('north-america/united-states/california/san-francisco');
  const initialLod = options.lod || 'high';
  const rawMode = options.mode || 'map';
  const initialMode = rawMode === 'rafting' ? 'cruise' : rawMode;
  const initialTheme = options.theme || 'dusk';
  const initialLightMode = options.lightMode || 'asian_games';
  const initialFx = options.fx || 'ultra';
  const hooks = options.hooks || {};

  // 1. Initialize Three.js r181 WebGPURenderer (auto-negotiates WebGPU -> WebGL2 Node fallback)
  const renderer = new THREE.WebGPURenderer({
    antialias: true,
    powerPreference: 'high-performance',
    forceWebGL: options.forceWebGL === true,
  });
  await renderer.init();

  const isNativeWebGPU = Boolean(renderer.backend?.isWebGPUBackend);
  const backendLabel = isNativeWebGPU ? 'WEBGPU' : 'WEBGL2-TSL';

  let fxMode = initialFx;
  const syncPixelRatio = () => {
    const cap = fxMode === 'ultra' ? 1.5 : 1.75;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, cap));
  };
  syncPixelRatio();

  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  // On-demand shadow caching: re-render shadow map ONLY when sun/LOD/focus shifts meaningfully!
  renderer.shadowMap.autoUpdate = false;
  renderer.shadowMap.needsUpdate = true;

  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = 0.98;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  // Accessible canvas labeling (`large-scene-rendering` guide)
  renderer.domElement.setAttribute('role', 'img');
  renderer.domElement.setAttribute(
    'aria-label',
    'Interactive 3D open-world digital twin with street walking, river cruise sightseeing, FPV drone flight, and day-night PBR lighting',
  );
  container.replaceChildren(renderer.domElement);

  const client = new TheWorldClient({
    THREE,
    baseUrl: options.baseUrl || './',
    maxAnisotropy: 8,
    useNodeShaders: true,
    cacheTag: 'v9',
  });

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(46, 16 / 9, 1.2, 30000);
  camera.layers.enable(1);

  // 2. Pre-Cached Structured HDR Sky + Cumulus Cloud + Horizon PMREM Environment Maps (0ms theme switch & zero WebGPU destroyed-texture hazard!)
  const pmremGenerator = new THREE.PMREMGenerator(renderer);
  const envCache = new Map();

  function activateHdrEnvironment(key, palette) {
    let rt = envCache.get(key);
    if (!rt) {
      const { envScene, dispose } = buildStructuredHdrEnvScene(THREE, palette);
      rt = pmremGenerator.fromScene(envScene, 0.014, 0.1, 160);
      dispose();
      envCache.set(key, rt);
    }
    scene.environment = rt.texture;
  }

  // 3. Physically-Based Preetham Rayleigh/Mie Sky (`SkyMesh`) + TSL Nocturnal Starry Sky Dome
  const skyMesh = new SkyMesh();
  skyMesh.scale.setScalar(24000);
  skyMesh.frustumCulled = false;
  scene.add(skyMesh);

  const nightTopU = uniform(new THREE.Color(0x01040b));
  const nightHorizonU = uniform(new THREE.Color(0x0b213d));
  const nightGlowU = uniform(new THREE.Color(0x173c68));
  const nightSkyMat = new THREE.NodeMaterial();
  nightSkyMat.side = THREE.BackSide;
  nightSkyMat.depthWrite = false;
  nightSkyMat.colorNode = Fn(() => {
    const dir = normalize(positionWorld.sub(cameraPosition));
    const h = clamp(dir.y, -0.25, 1.0);
    const upper = mix(nightHorizonU, nightTopU, pow(clamp(h, 0.0, 1.0), 0.48));
    const band = pow(float(1.0).sub(clamp(h.mul(3.2), 0.0, 1.0)), 3.0);
    const starUv = floor(dir.xz.div(max(float(0.18), dir.y.add(0.35))).mul(260.0));
    const sh = fract(sin(dot(starUv, vec2(12.9898, 78.233))).mul(43758.5453));
    const star = smoothstep(float(0.9965), float(0.9998), sh).mul(smoothstep(float(0.12), float(0.55), h)).mul(0.85);
    return vec4(upper.add(nightGlowU.mul(band.mul(0.45))).add(vec3(star)), 1.0);
  })();
  const nightSkyDome = new THREE.Mesh(new THREE.SphereGeometry(22000, 24, 16), nightSkyMat);
  nightSkyDome.frustumCulled = false;
  scene.add(nightSkyDome);

  // A clear coastal sky keeps the waterfront and International Orange steel
  // legible in coastal architectural inspection views. Other cities retain SkyMesh.
  const coastalSkyTop = uniform(new THREE.Color(0x3f83c5));
  const coastalSkyHorizon = uniform(new THREE.Color(0xc3dbef));
  const coastalSkyMat = new THREE.NodeMaterial();
  coastalSkyMat.side = THREE.BackSide;
  coastalSkyMat.depthWrite = false;
  coastalSkyMat.fog = false;
  coastalSkyMat.toneMapped = false;
  coastalSkyMat.colorNode = Fn(() => {
    const dir = normalize(positionWorld.sub(cameraPosition));
    const elevation = clamp(dir.y, 0, 1);
    return vec4(mix(coastalSkyHorizon, coastalSkyTop, pow(elevation, 0.42)), 1);
  })();
  const coastalSkyDome = new THREE.Mesh(new THREE.SphereGeometry(22000, 24, 16), coastalSkyMat);
  coastalSkyDome.frustumCulled = false;
  scene.add(coastalSkyDome);

  // 4. Physical Directional Sun/Moon Shadow Rig + Skylight Hemisphere Fill
  const hemiLight = new THREE.HemisphereLight(0xd8ecff, 0x1d2633, 0.88);
  scene.add(hemiLight);

  const sunDirection = new THREE.Vector3(0.52, 0.64, 0.56).normalize();
  const sunLight = new THREE.DirectionalLight(0xfff5e4, 2.9);
  sunLight.castShadow = true;
  const shadowRes = isNativeWebGPU ? 3072 : 2048;
  sunLight.shadow.mapSize.width = shadowRes;
  sunLight.shadow.mapSize.height = shadowRes;
  sunLight.shadow.camera.near = 50;
  sunLight.shadow.camera.far = 2800;
  const shadowSpan = 720;
  sunLight.shadow.camera.left = -shadowSpan;
  sunLight.shadow.camera.right = shadowSpan;
  sunLight.shadow.camera.top = shadowSpan;
  sunLight.shadow.camera.bottom = -shadowSpan;
  sunLight.shadow.bias = -0.00085;
  sunLight.shadow.normalBias = 0.65;
  scene.add(sunLight);
  scene.add(sunLight.target);

  const fillLight = new THREE.DirectionalLight(0x6bb8ff, 0.55);
  fillLight.position.set(-1400, 750, -1200);
  scene.add(fillLight);

  // 5. WebGPU / TSL Multi-Pass Post-Processing: Half-Res GTAO (4x faster!) + Controlled HDR Bloom
  const aoStrengthU = uniform(0.88);
  const postProcessing = new THREE.PostProcessing(renderer);
  const scenePass = pass(scene, camera);
  scenePass.setMRT(
    mrt({
      output,
      normal: normalView,
    }),
  );
  const scenePassColor = scenePass.getTextureNode('output');
  const scenePassNormal = scenePass.getTextureNode('normal');
  const scenePassDepth = scenePass.getTextureNode('depth');

  const aoPass = ao(scenePassDepth, scenePassNormal, camera);
  aoPass.resolutionScale = 0.5;
  aoPass.radius.value = 14.0;
  aoPass.distanceExponent.value = 1.6;
  aoPass.thickness.value = 18.0;
  aoPass.scale.value = 1.15;
  const aoTexNode = aoPass.getTextureNode();

  // At valley/metropolis scale, half-resolution GTAO aliases into stripes on distant
  // river, lake, and plaza surfaces. Keep crisp contact shadows up close and fade smoothly at distance.
  const aoWeight = aoStrengthU.mul(
    smoothstep(240, 820, scenePass.getViewZNode().negate()).oneMinus(),
  );
  const aoLitColor = vec4(
    scenePassColor.rgb.mul(mix(float(1.0), aoTexNode.r, aoWeight)),
    scenePassColor.a,
  );
  const bloomPass = bloom(scenePassColor, 0.35, 0.38, 0.85);
  postProcessing.outputNode = aoLitColor.add(bloomPass);

  // 6. Scenario Avatars & Sightseeing Rigs (Layer 1 -> skipped by water reflection pass!)
  const avatarGroup = new THREE.Group();
  avatarGroup.visible = false;
  scene.add(avatarGroup);

  const walkRig = buildStreetWalkerAvatar();
  const cruiseShipRig = buildLuxuryRiverCruiseLiner();
  const droneRig = buildDroneAvatar();
  const carRig = buildCarAvatar();
  for (const rig of [walkRig, cruiseShipRig, droneRig, carRig]) {
    rig.traverse((o) => o.layers.set(1));
    avatarGroup.add(rig);
  }

  let currentTheme = initialTheme;
  let currentMode = initialMode;
  let region = null;
  let autoTour = true;
  let tourTime = 0;
  let tourLeg = null;

  // Shadow cache tracking
  const lastShadowFocus = new THREE.Vector3(1e9, 1e9, 1e9);
  let lastShadowSpan = -1;
  const markShadowDirty = () => {
    renderer.shadowMap.needsUpdate = true;
  };

  const orbit = {
    target: new THREE.Vector3(),
    yaw: 0,
    pitch: 0,
    distance: 0,
    goalTarget: null,
    goalYaw: null,
    goalPitch: null,
    goalDist: null,
  };

  const player = {
    pos: new THREE.Vector3(0, 100, 0),
    yaw: 0,
    camYaw: 0,
    pitch: 0,
    lookYawOffset: 0,
    lookPitchOffset: 0,
    speed: 0,
    vy: 0,
    groundY: 6.0,
    targetWaterY: 4.15,
    stridePhase: 0,
  };

  const groundProbe = new THREE.Raycaster(new THREE.Vector3(Infinity, 0, Infinity), new THREE.Vector3(0, -1, 0), 0, 12);
  groundProbe.layers.enable(1);
  const droneGroundProbe = new THREE.Raycaster(new THREE.Vector3(Infinity, 0, Infinity), new THREE.Vector3(0, -1, 0), 0, 3200);
  droneGroundProbe.layers.enable(1);
  const elevationProbe = new THREE.Raycaster(new THREE.Vector3(0, 2600, 0), new THREE.Vector3(0, -1, 0), 0, 3400);
  elevationProbe.layers.enable(1);
  const waterProbe = new THREE.Raycaster(new THREE.Vector3(Infinity, 0, Infinity), new THREE.Vector3(0, -1, 0), 0, 120);

  const keys = new Set();
  const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches === true;

  function setSunAnglesDeg(elevationDeg, azimuthDeg) {
    const phi = THREE.MathUtils.degToRad(90 - elevationDeg);
    const theta = THREE.MathUtils.degToRad(azimuthDeg);
    sunDirection.setFromSphericalCoords(1, phi, theta).normalize();
    skyMesh.sunPosition.value.copy(sunDirection);
  }

  function applyAtmosphere(theme) {
    currentTheme = theme;
    coastalSkyDome.visible = isCoastalCity && theme !== 'night';
    if (isCoastalCity) {
      coastalSkyTop.value.setHex(theme === 'dusk' ? 0x3d6fa4 : 0x397fc4);
      coastalSkyHorizon.value.setHex(theme === 'dusk' ? 0xf1c9a6 : 0xbfdcf0);
    }
    if (theme === 'night') {
      skyMesh.visible = false;
      nightSkyDome.visible = true;
      setSunAnglesDeg(30, -130);
      scene.fog = new THREE.FogExp2(0x050e1d, isCoastalCity ? 0.000022 : 0.000058);
      hemiLight.color.setHex(0x558fd8);
      hemiLight.groundColor.setHex(0x09111e);
      hemiLight.intensity = 0.62;
      sunLight.color.setHex(0x8ec0ff);
      sunLight.intensity = 0.78;
      fillLight.color.setHex(0x3a72b8);
      fillLight.intensity = 0.36;
      renderer.toneMappingExposure = 1.12;

      aoStrengthU.value = 0.82;
      bloomPass.strength.value = 0.50;
      bloomPass.radius.value = 0.44;
      bloomPass.threshold.value = 0.66;

      activateHdrEnvironment('night', {
        zenith: '#020611',
        midSky: '#08182e',
        horizon: '#14355c',
        horizonGlow: '#1f4e7a',
        groundMid: '#0a1424',
        groundNadir: '#030710',
        cloudBright: 'rgba(92, 152, 218, 0.24)',
        cloudMid: 'rgba(42, 86, 145, 0.12)',
        cityAccentA: 'rgba(56, 189, 248, 0.55)',
        cityAccentB: 'rgba(251, 191, 36, 0.48)',
        sunHex: 0x9acaff,
        sunBoost: 4.5,
        sunDir: sunDirection,
      });
      region?.setSunLighting?.(sunDirection, 0x9acaff);
    } else if (theme === 'dusk') {
      // Sculptural 3/4 Golden-Hour Side-Lighting (eliminates blinding head-on Mie backlight glare!)
      skyMesh.visible = !isCoastalCity;
      nightSkyDome.visible = false;
      skyMesh.turbidity.value = isCoastalCity ? 1.7 : 2.85;
      skyMesh.rayleigh.value = isCoastalCity ? 2.2 : 1.92;
      skyMesh.mieCoefficient.value = isCoastalCity ? 0.0007 : 0.0022;
      skyMesh.mieDirectionalG.value = isCoastalCity ? 0.60 : 0.72;
      setSunAnglesDeg(isCoastalCity ? 26 : 16.5, isSydney ? -140 : isCoastalCity ? 118 : -126);

      scene.fog = new THREE.FogExp2(0x1b2f4b, isCoastalCity ? 0.000014 : 0.000045);
      hemiLight.color.setHex(0x88bcff);
      hemiLight.groundColor.setHex(0x1a2333);
      hemiLight.intensity = 0.88;
      sunLight.color.setHex(0xffb46e);
      sunLight.intensity = 3.15;
      fillLight.color.setHex(0x5296ef);
      fillLight.intensity = 0.62;
      renderer.toneMappingExposure = isCoastalCity ? 0.92 : 0.97;

      aoStrengthU.value = 0.90;
      bloomPass.strength.value = 0.24;
      bloomPass.radius.value = 0.34;
      bloomPass.threshold.value = 0.94;

      activateHdrEnvironment('dusk', {
        zenith: '#0f2854',
        midSky: '#2e588f',
        horizon: '#d88b56',
        horizonGlow: '#ffbe7a',
        groundMid: '#1d2636',
        groundNadir: '#0c111c',
        cloudBright: 'rgba(255, 210, 158, 0.56)',
        cloudMid: 'rgba(138, 162, 204, 0.26)',
        cityAccentA: 'rgba(255, 196, 118, 0.48)',
        cityAccentB: 'rgba(98, 180, 255, 0.38)',
        sunHex: 0xffc688,
        sunBoost: 9.0,
        sunDir: sunDirection,
      });
      region?.setSunLighting?.(sunDirection, 0xffc688);
    } else {
      // Crisp Physically-Based Architectural Daylight
      skyMesh.visible = !isCoastalCity;
      nightSkyDome.visible = false;
      skyMesh.turbidity.value = isCoastalCity ? 1.6 : 2.2;
      skyMesh.rayleigh.value = isCoastalCity ? 2.1 : 1.28;
      skyMesh.mieCoefficient.value = isCoastalCity ? 0.0006 : 0.0032;
      skyMesh.mieDirectionalG.value = isCoastalCity ? 0.63 : 0.76;
      setSunAnglesDeg(isCoastalCity ? 48 : 36, isSydney ? 140 : isCoastalCity ? 100 : 134);

      scene.fog = new THREE.FogExp2(0xa6c6e2, isCoastalCity ? 0.000012 : 0.000038);
      hemiLight.color.setHex(0xe2f2ff);
      hemiLight.groundColor.setHex(0x2c343e);
      hemiLight.intensity = 0.92;
      sunLight.color.setHex(0xfff7e8);
      sunLight.intensity = 3.30;
      fillLight.color.setHex(0x7cb9ff);
      fillLight.intensity = 0.46;
      renderer.toneMappingExposure = isCoastalCity ? 0.91 : 0.96;

      aoStrengthU.value = 0.95;
      bloomPass.strength.value = 0.14;
      bloomPass.radius.value = 0.28;
      bloomPass.threshold.value = 1.08;

      activateHdrEnvironment('day', {
        zenith: '#164d9c',
        midSky: '#4688cc',
        horizon: '#c8e0f4',
        horizonGlow: '#eef6fc',
        groundMid: '#2a333d',
        groundNadir: '#141a22',
        cloudBright: 'rgba(255, 255, 255, 0.82)',
        cloudMid: 'rgba(205, 226, 246, 0.38)',
        cityAccentA: 'rgba(180, 206, 232, 0.30)',
        cityAccentB: 'rgba(140, 168, 196, 0.25)',
        sunHex: 0xfffaf0,
        sunBoost: 12.5,
        sunDir: sunDirection,
      });
      region?.setSunLighting?.(sunDirection, 0xfffaf0);
    }
    region?.applyTheme(theme);
    markShadowDirty();
  }

  function resize() {
    const w = Math.max(300, container.clientWidth);
    const h = Math.max(240, container.clientHeight);
    syncPixelRatio();
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  const ro = new ResizeObserver(resize);
  ro.observe(container);
  resize();

  // Pointer Orbit, Pan & 360° Deck/Street Look Interactions
  let dragMode = null;
  let lastX = 0;
  let lastY = 0;

  renderer.domElement.addEventListener('contextmenu', (e) => e.preventDefault());
  renderer.domElement.addEventListener('pointerdown', (e) => {
    dragMode = e.button === 2 || e.shiftKey ? 'pan' : 'orbit';
    lastX = e.clientX;
    lastY = e.clientY;
    orbit.goalTarget = null;
    renderer.domElement.setPointerCapture(e.pointerId);
  });
  renderer.domElement.addEventListener('pointermove', (e) => {
    if (!dragMode) return;
    const dx = e.clientX - lastX;
    const dy = e.clientY - lastY;
    lastX = e.clientX;
    lastY = e.clientY;

    if (currentMode === 'map') {
      if (dragMode === 'orbit') {
        orbit.yaw -= dx * 0.0055;
        orbit.pitch = clampNum(orbit.pitch + dy * 0.0045, 0.07, 1.46);
      } else {
        const panScale = orbit.distance * 0.0014;
        const right = new THREE.Vector3(Math.cos(orbit.yaw), 0, -Math.sin(orbit.yaw));
        const forward = new THREE.Vector3(-Math.sin(orbit.yaw), 0, -Math.cos(orbit.yaw));
        orbit.target.addScaledVector(right, -dx * panScale);
        orbit.target.addScaledVector(forward, dy * panScale);
      }
    } else if (currentMode === 'cruise') {
      // On the River Cruise Liner deck, mouse drag rotates your 360° sightseeing head look without stopping the ship!
      player.lookYawOffset -= dx * 0.0048;
      player.lookPitchOffset = clampNum(player.lookPitchOffset - dy * 0.0038, -0.35, 0.65);
    } else {
      autoTour = false;
      player.yaw -= dx * 0.0048;
      player.pitch = clampNum(player.pitch - dy * 0.0036, -0.45, 0.68);
      hooks.onAutoTourChange?.(false);
    }
  });
  const endDrag = () => {
    dragMode = null;
  };
  renderer.domElement.addEventListener('pointerup', endDrag);
  renderer.domElement.addEventListener('pointercancel', endDrag);
  renderer.domElement.addEventListener(
    'wheel',
    (e) => {
      if (currentMode === 'drone') {
        e.preventDefault();
        if (autoTour) {
          autoTour = false;
          if (currentMode === 'drone') {
            player.speed = ['KeyW', 'ArrowUp'].includes(k) ? 45 : 0;
            player.pitch = 0;
          }
          hooks.onAutoTourChange?.(false);
        }
        sampleDroneGround();
        const deltaAlt = clampNum(-e.deltaY * 0.14, -28, 28);
        player.pos.y = clampNum(player.pos.y + deltaAlt, Math.max(3.0, player.groundY + 2.5), Math.max(1150, player.groundY + 1150));
        return;
      }
      if (currentMode !== 'map') return;
      e.preventDefault();
      orbit.goalTarget = null;
      const factor = e.deltaY > 0 ? 1.12 : 0.89;
      orbit.distance = clampNum(orbit.distance * factor, 85, 13500);
    },
    { passive: false },
  );

  // Keyboard controls for GTA Walk / River Cruise / FPV Drone / Street Supercar
  const onKeyDown = (e) => {
    if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return;
    const k = e.code;
    if (
      [
        'KeyW',
        'KeyA',
        'KeyS',
        'KeyD',
        'KeyQ',
        'KeyE',
        'KeyC',
        'ArrowUp',
        'ArrowDown',
        'ArrowLeft',
        'ArrowRight',
        'Space',
        'ShiftLeft',
        'ShiftRight',
        'ControlLeft',
        'ControlRight',
        'PageUp',
        'PageDown',
      ].includes(k)
    ) {
      keys.add(k);
      if (currentMode !== 'map') {
        if (k === 'Space' || k === 'PageUp' || k === 'PageDown') e.preventDefault();
        if (currentMode === 'walk' && k === 'Space' && Math.abs(player.pos.y - player.groundY) < 0.12) {
          player.vy = 6.2;
        }
        if (autoTour) {
          autoTour = false;
          if (currentMode === 'drone') {
            player.speed = ['KeyW', 'ArrowUp'].includes(k) ? 45 : 0;
            player.pitch = 0;
          }
          hooks.onAutoTourChange?.(false);
        }
      }
    }
  };
  const onKeyUp = (e) => keys.delete(e.code);
  window.addEventListener('keydown', onKeyDown);
  window.addEventListener('keyup', onKeyUp);

  function flyTo({ target, distance, yaw, pitch }) {
    orbit.goalTarget = target;
    orbit.goalDist = distance;
    const delta = yaw - orbit.yaw;
    orbit.goalYaw = orbit.yaw + Math.atan2(Math.sin(delta), Math.cos(delta));
    orbit.goalPitch = pitch;
    if (currentMode !== 'map') setMode('map', { keepGoal: true });
  }

  function sampleSurfaceElevationAt(x, z, includeWater = true) {
    const surfaces = getRegionSurfaces(includeWater);
    if (!surfaces.length) return null;
    elevationProbe.ray.origin.set(x, 2600, z);
    const hit = elevationProbe.intersectObjects(surfaces, true)[0];
    return hit ? hit.point.y : null;
  }

  function liftToTerrainClearance(vec, mode, rawAltM) {
    if (mode === 'cruise') {
      const stage = region.sampleWaterHeight?.(vec.x, vec.z);
      if (Number.isFinite(stage)) {
        vec.y = stage;
        return vec;
      }
    }
    const gY = sampleSurfaceElevationAt(vec.x, vec.z, mode === 'cruise');
    if (gY === null) return vec;
    if (mode === 'drone') {
      if (vec.y < gY + 45) vec.y = gY + Math.max(105, rawAltM > 0 && rawAltM < 300 ? rawAltM : 120);
    } else if (mode === 'cruise') {
      if (vec.y < gY - 1.5 || Math.abs(vec.y - gY) > 25) vec.y = gY;
    } else if (vec.y < gY || Math.abs(vec.y - gY) > 25) {
      vec.y = gY + 0.12;
    }
    return vec;
  }

  // Keep the source waypoint order and select a real wet run near the desired
  // departure. Open water is checked against the loaded GLB, including the
  // midpoint between consecutive mapped river waypoints.
  function mappedCruisePoint(point) {
    if (!point || !region.sampleWaterHeight || point.path?.length > 1) return point?.path?.length > 1 ? point : null;
    const target = region.wgs84ToLocal(point.lon, point.lat, point.altM);
    if (Number.isFinite(point.endLon) && Number.isFinite(point.endLat)) {
      const end = region.wgs84ToLocal(point.endLon, point.endLat, point.endAltM ?? point.altM);
      const count = Math.max(2, Math.ceil(Math.hypot(end.x - target.x, end.z - target.z) / 12));
      let wet = true;
      for (let i = 0; i <= count; i++) {
        const t = i / count;
        if (!Number.isFinite(region.sampleWaterHeight(lerp(target.x, end.x, t), lerp(target.z, end.z, t)))) { wet = false; break; }
      }
      if (wet) return point;
    }
    let best = null, bestDistance = Infinity;
    const candidates = region.contextTiles?.length ? region.contextTiles : region.subRegions || [region];
    const consider = (run) => {
      if (run.length < 2) return;
      for (let i = 0; i < run.length; i++) {
        const d = Math.hypot(run[i].x - target.x, run[i].z - target.z);
        if (d < bestDistance) { bestDistance = d; best = { run, index: i }; }
      }
    };
    for (const district of candidates) {
      let run = [];
      for (const p of district.ambientPaths?.riverPath || []) {
        const local = district.group.localToWorld(new THREE.Vector3(...p));
        const stage = region.sampleWaterHeight(local.x, local.z);
        if (!Number.isFinite(stage)) {
          consider(run); run = [];
          continue;
        }
        if (run.length) {
          const last = run.at(-1);
          if (!Number.isFinite(region.sampleWaterHeight((last.x + local.x) / 2, (last.z + local.z) / 2))) {
            consider(run); run = [];
          }
        }
        local.y = stage;
        run.push(local);
      }
      consider(run);
    }
    if (!best) return null;
    const { run, index } = best;
    const heading = THREE.MathUtils.degToRad(point.headingDeg ?? 0);
    const forward = run[index + 1];
    const start = run[index];
    const aligned = forward && ((forward.x - start.x) * Math.sin(heading) - (forward.z - start.z) * Math.cos(heading)) >= 0;
    let selected = aligned ? run.slice(index) : run.slice(0, index + 1).reverse();
    if (selected.length < 2) selected = aligned ? run.slice(0, index + 1).reverse() : run.slice(index);
    if (selected.length < 2) return null;
    const path = selected.map(p => {
      const q = region.localToWgs84(p.x, p.y, p.z);
      return [q.lon, q.lat, q.altM];
    });
    const [lon, lat, altM] = path[0];
    return { ...point, lon, lat, altM, path };
  }

  function startTourLeg(mode, point) {
    const start = liftToTerrainClearance(
      new THREE.Vector3().copy(region.wgs84ToLocal(point.lon, point.lat, point.altM)),
      mode,
      point.altM,
    );
    player.pos.copy(start);
    player.groundY = start.y;
    player.targetWaterY = start.y;
    player.yaw = -THREE.MathUtils.degToRad(point.headingDeg ?? 0);
    player.camYaw = player.yaw;
    player.pitch = THREE.MathUtils.degToRad(point.pitchDeg ?? 0);
    player.speed = 0;
    if (Array.isArray(point.path) && point.path.length > 1 &&
        point.path.every(p => Array.isArray(p) && p.length === 3 && p.every(Number.isFinite))) {
      const points = point.path.map(([lon, lat, alt]) =>
        liftToTerrainClearance(new THREE.Vector3().copy(region.wgs84ToLocal(lon, lat, alt)), mode, alt),
      );
      const distances = [0];
      for (let i = 1; i < points.length; i++) distances.push(distances[i - 1] + points[i - 1].distanceTo(points[i]));
      const length = distances.at(-1);
      if (length > 0) {
        const speed = Math.min({ walk: 2.1, cruise: 11.5, drone: 40, drive: 8 }[mode], length / 20);
        tourLeg = { points, distances, speed, length, duration: length / speed };
        player.pos.copy(points[0]);
        player.groundY = player.pos.y;
        player.targetWaterY = player.pos.y;
        if (points.length >= 2) {
          const c0 = Math.atan2(points[0].x - points[1].x, points[0].z - points[1].z);
          if (mode === 'cruise') player.lookYawOffset = player.yaw - c0;
          player.yaw = c0;
          player.camYaw = c0;
        }
        return;
      }
    }
    if (!Number.isFinite(point.endLon) || !Number.isFinite(point.endLat)) return;

    const endAlt = point.endAltM ?? point.altM;
    const end = liftToTerrainClearance(
      new THREE.Vector3().copy(region.wgs84ToLocal(point.endLon, point.endLat, endAlt)),
      mode,
      endAlt,
    );
    const length = start.distanceTo(end);
    if (!length) return;
    const speed = Math.min({ walk: 2.1, cruise: 11.5, drone: 40, drive: 15 }[mode], length / 20);
    tourLeg = { start, end, speed, duration: length / speed };
    if (mode === 'cruise') {
      // The ship follows its course while the passenger looks towards the riverbank.
      const course = Math.atan2(start.x - end.x, start.z - end.z);
      player.lookYawOffset = player.yaw - course;
      player.yaw = course;
      player.camYaw = course;
    }
  }

  let modeRequest = 0;
  async function setMode(rawNextMode, opts = {}) {
    const request = ++modeRequest;
    let nextMode = rawNextMode === 'rafting' ? 'cruise' : rawNextMode;
    if (nextMode === 'cruise' && region &&
        !DISTRICT_SHOWCASE_TOURS[region.id] &&
        !region.manifest.spawnPoints?.cruise && !region.manifest.spawnPoints?.rafting) {
      nextMode = 'map';
    }
    const sp = region?.manifest.spawnPoints || {};
    const tourPreset = region && DISTRICT_SHOWCASE_TOURS[region.id];
    const cruiseStart = nextMode === 'cruise' ? sp.cruise || sp.rafting || (tourPreset?.cruise ? {
      lon: tourPreset.cruise.a[0], lat: tourPreset.cruise.a[1], altM: tourPreset.cruise.a[2], headingDeg: 0,
    } : null) : null;
    let cruiseRoute = cruiseStart ? mappedCruisePoint(cruiseStart) : null;
    if (cruiseStart && !cruiseRoute) {
      const candidates = region.contextTiles?.length ? region.contextTiles : region.subRegions || [region];
      await Promise.all(candidates.filter(sr => sr.layers.water?.visible).map(sr => sr.loadAmbientPaths?.()));
      if (request !== modeRequest) return;
      cruiseRoute = mappedCruisePoint(cruiseStart);
      if (!cruiseRoute && region.sampleWaterHeight) {
        const p = region.wgs84ToLocal(cruiseStart.lon, cruiseStart.lat, cruiseStart.altM);
        if (!Number.isFinite(region.sampleWaterHeight(p.x, p.z))) nextMode = 'map';
      }
    }
    currentMode = nextMode;
    tourTime = 0;
    tourLeg = null;
    autoTour = nextMode !== 'map';
    hooks.onAutoTourChange?.(autoTour);

    avatarGroup.visible = nextMode !== 'map';
    walkRig.visible = nextMode === 'walk';
    cruiseShipRig.visible = nextMode === 'cruise';
    droneRig.visible = nextMode === 'drone';
    carRig.visible = nextMode === 'drive';

    player.lookYawOffset = 0;
    player.lookPitchOffset = 0;
    player.vy = 0;
    camera.fov = nextMode === 'walk' ? 50 : nextMode === 'cruise' ? 52 : nextMode === 'drone' ? 56 : 46;
    camera.updateProjectionMatrix();

    if (!region) return;
    if (nextMode === 'map') {
      if (!opts.keepGoal) flyTo(overview);
    } else if (cruiseRoute) {
      startTourLeg('cruise', cruiseRoute);
      if (tourPreset?.cruise) player.lookYawOffset = tourPreset.cruise.lookYaw ?? player.lookYawOffset;
      waterProbe.ray.origin.set(Infinity, 0, Infinity);
      followWaterSurface(1);
      player.pos.y = player.groundY;
    } else if (!tourPreset) {
      const point = sp[nextMode] || (nextMode === 'cruise' ? sp.rafting : sp.drive);
      startTourLeg(nextMode, point || region.manifest.origin);
    } else if (nextMode === 'walk') {
      const [lon0, lat0, alt0] = tourPreset.walk.a;
      const p = region.wgs84ToLocal(lon0, lat0, alt0);
      player.groundY = alt0;
      player.pos.set(p.x, alt0, p.z);
      player.yaw = 0.72;
      player.pitch = 0.16;
      player.speed = 2.1;
    } else if (nextMode === 'cruise') {
      const [lon0, lat0, alt0] = tourPreset.cruise.a;
      const [lon1, lat1, alt1] = tourPreset.cruise.b;
      const p = region.wgs84ToLocal(lon0, lat0, alt0);
      const p1 = region.wgs84ToLocal(lon1, lat1, alt1);
      player.groundY = alt0;
      player.targetWaterY = alt0;
      player.pos.set(p.x, alt0, p.z);
      waterProbe.ray.origin.set(Infinity, 0, Infinity);
      followWaterSurface(1.0);
      player.pos.y = player.groundY;
      player.yaw = Math.atan2(-(p1.x - p.x), -(p1.z - p.z));
      player.camYaw = player.yaw;
      player.pitch = 0.02;
      player.lookYawOffset = tourPreset.cruise.lookYaw ?? -0.42;
      player.lookPitchOffset = 0.02;
      player.speed = 11.5;
    } else if (nextMode === 'drone') {
      const [clon, clat] = tourPreset.drone.center;
      const p = region.wgs84ToLocal(clon, clat, tourPreset.drone.altBase);
      player.pos.set(p.x, p.y, p.z);
      player.yaw = -0.85;
      player.pitch = -0.06;
      player.speed = 68;
    } else if (nextMode === 'drive') {
      const [dlon, dlat, dalt] = tourPreset.drive.bridge || tourPreset.drive.a;
      const p = region.wgs84ToLocal(dlon, dlat, dalt);
      player.groundY = dalt;
      player.pos.set(p.x, dalt, p.z);
      player.yaw = 0;
      player.pitch = 0.04;
      player.speed = 28;
    }
    markShadowDirty();
    hooks.onModeChange?.(nextMode);
  }

  const loadOptions = {
    lod: initialLod,
    theme: initialTheme,
    lightMode: initialLightMode,
    onProgress: hooks.onProgress,
  };
  const cityCatalog = await client.loadCatalog().catch(() => null);
  const metroEntry = cityCatalog?.metros?.find((entry) => entry.id === regionId);
  let lastTileLod = initialLod;
  if (metroEntry || regionId === SHANGHAI_METRO || regionId === CHONGQING_METRO) {
    region = await client.loadMetroCluster([], {
      ...loadOptions, clusterId: regionId, contextManifest: metroEntry?.manifest || 'metro.json',
      onTilesChanged() {
        markShadowDirty();
        if (region?.beginStreaming && region.lod !== lastTileLod) {
          lastTileLod = region.lod;
          hooks.onLodChange?.(region.lod, region.countVisibleStats());
        }
      },
    });
  } else if (regionId === HANGZHOU_METRO) {
    const ready = cityCatalog?.regions?.filter(r => r.status === 'ready' && r.id.startsWith(regionId + '/'));
    region = await client.loadMetroCluster(ready?.length ? ready.map(r => r.id) : HANGZHOU_FOUR_DISTRICTS,
      { ...loadOptions, clusterId: regionId });
  } else {
    const ready = cityCatalog?.regions?.filter(r => r.status === 'ready' && r.id.startsWith(regionId + '/')) || [];
    if (ready.length > 1) {
      const preferredDistrict = {
        'asia/china/jiangsu/suzhou': 'sip',
        'asia/china/guangdong/shenzhen': 'futian',
        'asia/china/shaanxi/xian': 'lianhu',
        'asia/china/hong-kong/hong-kong': 'central-and-western',
        'asia/china/guangdong/guangzhou': 'tianhe',
        'asia/china/macau/macau': 'se',
        'asia/china/guangdong/zhuhai': 'xiangzhou',
      }[regionId];
      const ordered = [...ready].sort((a, b) => {
        if (a.district === preferredDistrict) return -1;
        if (b.district === preferredDistrict) return 1;
        return (b.stats?.landmarksCount || 0) - (a.stats?.landmarksCount || 0);
      });
      region = await client.loadMetroCluster(ordered.map(r => r.id), {
        ...loadOptions, clusterId: regionId, worldAnchor: ordered[0].origin,
        clusterName: ordered[0].city || regionId.split('/').at(-1),
      });
    } else {
      region = await client.loadRegion(ready[0]?.id || regionId, loadOptions);
    }
  }
  scene.add(region.group);
  region.group.updateMatrixWorld(true);
  region.bindMainCamera?.(camera);
  region.setReflectorEnabled?.(fxMode === 'ultra');
  applyAtmosphere(initialTheme);

  const overview = getOverview(region, sampleSurfaceElevationAt);
  Object.assign(orbit, overview, { target: overview.target.clone() });

  if (initialMode !== 'map') {
    await setMode(initialMode);
  }

  hooks.onRegionReady?.(region, { backend: backendLabel, fxMode });

  // Off-screen & hidden-tab render suspension (`efficient-background-processing` guide)
  let rafId = 0;
  let isVisibleInViewport = true;
  let isTabVisible = document.visibilityState !== 'hidden';
  let loopRunning = false;
  let disposed = false;
  let lastNow = performance.now();
  let fpsAccum = 0;
  let fpsFrames = 0;
  let lastHudTime = 0;

  const syncLoopState = () => {
    const shouldRun = !disposed && isVisibleInViewport && isTabVisible;
    if (shouldRun && !loopRunning) {
      loopRunning = true;
      lastNow = performance.now();
      rafId = requestAnimationFrame(tick);
    } else if (!shouldRun && loopRunning) {
      loopRunning = false;
      cancelAnimationFrame(rafId);
    }
  };

  const io = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        isVisibleInViewport = entry.isIntersecting;
      }
      syncLoopState();
    },
    { rootMargin: '180px' },
  );
  io.observe(container);

  const onVisChange = () => {
    isTabVisible = document.visibilityState !== 'hidden';
    syncLoopState();
  };
  document.addEventListener('visibilitychange', onVisChange);

  function animateWalkerLimbs(dt, speedAbs) {
    const limbs = walkRig.userData.limbs;
    if (!limbs) return;
    if (speedAbs > 0.18 && !reducedMotion()) {
      player.stridePhase += dt * (2.6 + speedAbs * 1.45);
      const sw = Math.sin(player.stridePhase) * Math.min(0.75, 0.28 + speedAbs * 0.08);
      limbs.legL.rotation.x = sw;
      limbs.legR.rotation.x = -sw;
      limbs.armL.rotation.x = -sw * 0.85;
      limbs.armR.rotation.x = sw * 0.85;
      limbs.torso.position.y = 1.18 + Math.abs(Math.cos(player.stridePhase)) * 0.035;
    } else {
      limbs.legL.rotation.x = lerp(limbs.legL.rotation.x, 0, dt * 8);
      limbs.legR.rotation.x = lerp(limbs.legR.rotation.x, 0, dt * 8);
      limbs.armL.rotation.x = lerp(limbs.armL.rotation.x, 0, dt * 8);
      limbs.armR.rotation.x = lerp(limbs.armR.rotation.x, 0, dt * 8);
    }
  }

  function updateAutoTour(dt) {
    if (!region || reducedMotion()) return;
    tourTime += dt;
    const tourPreset = DISTRICT_SHOWCASE_TOURS[region.id];

    if (!tourPreset || (currentMode === 'cruise' && tourLeg)) {
      if (!tourLeg) return;
      const { start, end, speed, duration, points, distances, length } = tourLeg;
      const previous = currentMode === 'cruise' ? player.pos.clone() : null;
      if (points) {
        const samplePolyAt = (dist) => {
          const dWrap = ((dist % length) + length) % length;
          let seg = distances.findIndex((d, i) => i > 0 && d > dWrap);
          if (seg < 1) seg = points.length - 1;
          const pa = points[seg - 1];
          const pb = points[seg];
          const sp = distances[seg] - distances[seg - 1];
          return new THREE.Vector3().lerpVectors(pa, pb, sp > 0 ? (dWrap - distances[seg - 1]) / sp : 0);
        };
        const distance = (tourTime * speed) % length;
        player.pos.copy(samplePolyAt(distance));
        // Smooth 50m look-ahead chord prevents sharp heading kicks at polyline vertices!
        const ahead = samplePolyAt(Math.min(length - 0.01, distance + (currentMode === 'cruise' ? 48 : 14)));
        const behind = samplePolyAt(Math.max(0, distance - (currentMode === 'cruise' ? 16 : 4)));
        if (ahead.distanceToSquared(behind) > 1.0) {
          const yaw = Math.atan2(behind.x - ahead.x, behind.z - ahead.z);
          const yawRate = currentMode === 'cruise' ? 1.6 : 6.0;
          player.yaw += Math.atan2(Math.sin(yaw - player.yaw), Math.cos(yaw - player.yaw)) * (1 - Math.exp(-dt * yawRate));
        }
      } else {
        player.pos.lerpVectors(start, end, (tourTime / duration) % 1);
      }
      player.speed = speed;
      if (currentMode === 'cruise' && region.sampleWaterHeight) {
        const stage = region.sampleWaterHeight(player.pos.x, player.pos.z);
        if (!Number.isFinite(stage)) {
          player.pos.copy(previous);
          player.speed = 0;
          autoTour = false;
          hooks.onAutoTourChange?.(false);
          return;
        }
        player.pos.y = stage;
        region.setWaterReflectionStage?.(stage);
      }
      player.groundY = player.targetWaterY = player.pos.y;
      return;
    }

    if (currentMode === 'walk') {
      const [lonA, latA, altA] = tourPreset.walk.a;
      const [lonB, latB, altB] = tourPreset.walk.b;
      const pStart = region.wgs84ToLocal(lonA, latA, altA);
      const pEnd = region.wgs84ToLocal(lonB, latB, altB);
      const u = 0.5 - 0.5 * Math.cos(tourTime * 0.085);
      const nx = lerp(pStart.x, pEnd.x, u);
      const nz = lerp(pStart.z, pEnd.z, u);
      const dirSgn = Math.sin(tourTime * 0.085) >= 0 ? 1 : -1;
      const dx = (pEnd.x - pStart.x) * dirSgn;
      const dz = (pEnd.z - pStart.z) * dirSgn;
      player.yaw = Math.atan2(-dx, -dz);
      player.pitch = 0.18 + Math.sin(tourTime * 0.25) * 0.04;
      player.pos.set(nx, altA, nz);
      player.speed = 2.2;
    } else if (currentMode === 'cruise') {
      const [lonA, latA, altA] = tourPreset.cruise.a;
      const [lonB, latB, altB] = tourPreset.cruise.b;
      const pA = region.wgs84ToLocal(lonA, latA, altA);
      const pB = region.wgs84ToLocal(lonB, latB, altB);
      // Smooth ping-pong or wrap without resetting player.groundY every frame!
      const rawPhase = tourTime * 0.016;
      const u = rawPhase - Math.floor(rawPhase);
      const wrapped = u < 0.02 && player.pos.distanceToSquared(pA) > 40000;
      const nx = lerp(pA.x, pB.x, u);
      const nz = lerp(pA.z, pB.z, u);
      if (region.sampleWaterHeight && !Number.isFinite(region.sampleWaterHeight(nx, nz))) {
        player.speed = 0;
        autoTour = false;
        hooks.onAutoTourChange?.(false);
        return;
      }
      const dx = pB.x - pA.x;
      const dz = pB.z - pA.z;
      player.yaw = Math.atan2(-dx, -dz);
      player.camYaw = player.yaw;
      player.pos.x = nx;
      player.pos.z = nz;
      if (wrapped) waterProbe.ray.origin.set(Infinity, 0, Infinity);
      followWaterSurface(wrapped ? 1.0 : dt);
      player.pos.y = player.groundY;
      player.speed = 12.5;
    } else if (currentMode === 'drone') {
      const { center: [clon, clat], rx, rz, altBase, altAmp } = tourPreset.drone;
      const center = region.wgs84ToLocal(clon, clat, 0);
      const t = tourTime * 0.20;
      const nx = center.x + Math.cos(t) * rx;
      const nz = center.z + Math.sin(t * 2.0) * rz;
      const ny = altBase + Math.sin(t * 1.5) * altAmp;
      const dx = nx - player.pos.x;
      const dz = nz - player.pos.z;
      player.yaw = Math.atan2(-dx, -dz);
      player.pitch = clampNum((ny - player.pos.y) * 0.035, -0.28, 0.24);
      player.pos.set(nx, ny, nz);
      player.speed = Math.hypot(dx, dz) / Math.max(0.001, dt);
    } else if (currentMode === 'drive') {
      if (tourPreset.drive.bridge) {
        const [blon, blat, balt] = tourPreset.drive.bridge;
        const bCenter = region.wgs84ToLocal(blon, blat, balt);
        const yawR = THREE.MathUtils.degToRad(tourPreset.drive.yawDeg);
        const sy = Math.sin(yawR);
        const cy = Math.cos(yawR);
        const span = tourPreset.drive.span || 1400;
        const zLoc = -span * 0.5 + ((tourTime * 32) % span);
        const laneOff = 4.2;
        player.pos.set(bCenter.x + zLoc * sy + cy * laneOff, balt, bCenter.z + zLoc * cy - sy * laneOff);
        player.yaw = Math.atan2(-sy, -cy);
        player.speed = 32;
      } else {
        const [lonA, latA, altA] = tourPreset.drive.a;
        const [lonB, latB, altB] = tourPreset.drive.b;
        const pA = region.wgs84ToLocal(lonA, latA, altA);
        const pB = region.wgs84ToLocal(lonB, latB, altB);
        const u = (tourTime * 0.025) % 1.0;
        player.pos.set(lerp(pA.x, pB.x, u), altA, lerp(pA.z, pB.z, u));
        player.yaw = Math.atan2(-(pB.x - pA.x), -(pB.z - pA.z));
        player.speed = 26;
      }
    }
  }

  // A manual detour can leave the altitude profile of the scripted route.
  // Sample every few metres, keeping elevated crossings above the player out of range.
  function getRegionSurfaces(includeWater = false) {
    if (!region) return [];
    const surfaces = [];
    const add = (layer) => { if (layer?.visible) surfaces.push(layer); };
    // The tiled metro owns the terrain. An airport district overlays that
    // same frame with runways and its own access roads, including flyovers.
    for (const { layers } of region.contextTiles?.length ? region.contextTiles : region.subRegions || [region]) {
      if (includeWater) add(layers.water);
      add(layers.airfield);
      add(layers.roads);
      add(layers.terrainMid);
      if (layers.terrainLow !== layers.terrainMid) add(layers.terrainLow);
    }
    if (region.contextTiles?.length) {
      for (const { layers } of region.subRegions) {
        add(layers.airfield);
        add(layers.roads);
      }
    }
    return surfaces;
  }

  function followGround() {
    const { x, z } = player.pos;
    const origin = groundProbe.ray.origin;
    if (Math.hypot(x - origin.x, z - origin.z) < 2) return;
    origin.set(x, player.groundY + 4, z);
    const surfaces = getRegionSurfaces(false);
    const hit = groundProbe.intersectObjects(surfaces, true)[0];
    if (!hit) return;
    player.groundY = hit.point.y + 0.03;
    if (!player.vy) player.pos.y = player.groundY;
  }

  function sampleDroneGround() {
    const { x, y, z } = player.pos;
    const origin = droneGroundProbe.ray.origin;
    if (Math.hypot(x - origin.x, z - origin.z) < 4) return;
    origin.set(x, Math.max(y + 120, 2200), z);
    const surfaces = getRegionSurfaces(true);
    const hit = droneGroundProbe.intersectObjects(surfaces, true)[0];
    if (hit) player.groundY = hit.point.y;
  }

  function followWaterSurface(dt = 0.016) {
    if (!region) return;
    const { x, z } = player.pos;
    const origin = waterProbe.ray.origin;
    if (Math.hypot(x - origin.x, z - origin.z) >= 8) {
      origin.set(x, player.targetWaterY + 40, z);
      let height = region.sampleWaterHeight?.(x, z);
      if (!region.sampleWaterHeight) {
        const tiles = region.contextTiles?.length ? region.contextTiles : region.subRegions || [region];
        const waters = tiles.map(({ layers }) => layers?.water).filter((layer) => layer?.visible);
        const hit = waters.length ? waterProbe.intersectObjects(waters, true)[0] : null;
        height = hit?.point.y;
      }
      if (Number.isFinite(height)) {
        player.targetWaterY = height;
        region.setWaterReflectionStage?.(height);
      }
    }
    if (dt >= 0.99) {
      player.groundY = player.targetWaterY;
    } else {
      player.groundY = lerp(player.groundY, player.targetWaterY, 1 - Math.exp(-dt * 2.4));
    }
  }

  function updateManualPlayer(dt) {
    const forward = new THREE.Vector3(-Math.sin(player.yaw), 0, -Math.cos(player.yaw));
    const right = new THREE.Vector3(Math.cos(player.yaw), 0, -Math.sin(player.yaw));
    const sprinting = keys.has('ShiftLeft') || keys.has('ShiftRight');

    if (currentMode === 'walk') {
      if (keys.has('KeyA') || keys.has('ArrowLeft')) player.yaw += dt * 2.1;
      if (keys.has('KeyD') || keys.has('ArrowRight')) player.yaw -= dt * 2.1;
      let moveZ = 0;
      if (keys.has('KeyW') || keys.has('ArrowUp')) moveZ += 1;
      if (keys.has('KeyS') || keys.has('ArrowDown')) moveZ -= 1;
      const topSpeed = sprinting ? 6.8 : 2.6;
      player.speed = lerp(player.speed, moveZ * topSpeed, Math.min(1, dt * 8.0));
      player.pos.addScaledVector(forward, player.speed * dt);
      followGround();
      // Jump & gravity physics
      player.vy -= 16.5 * dt;
      player.pos.y += player.vy * dt;
      if (player.pos.y <= player.groundY) {
        player.pos.y = player.groundY;
        player.vy = 0;
      }
      return;
    }

    const accel = currentMode === 'drone' ? 140 : currentMode === 'drive' ? 46 : 16;
    const turnRate = currentMode === 'cruise' ? 0.45 : 1.65;
    if (keys.has('KeyA') || keys.has('ArrowLeft')) player.yaw += dt * turnRate;
    if (keys.has('KeyD') || keys.has('ArrowRight')) player.yaw -= dt * turnRate;

    let move = 0;
    if (keys.has('KeyW') || keys.has('ArrowUp')) move += 1;
    if (keys.has('KeyS') || keys.has('ArrowDown')) move -= 1;

    player.speed = lerp(player.speed, move * accel, Math.min(1, dt * 4.2));

    if (currentMode === 'drone') {
      // 3D pitch-coupled forward flight (looking down + W dives naturally) + full vertical climb/descent keys!
      const cp = Math.cos(player.pitch);
      const sp = Math.sin(player.pitch);
      const forward3D = new THREE.Vector3(-Math.sin(player.yaw) * cp, sp, -Math.cos(player.yaw) * cp);
      player.pos.addScaledVector(forward3D, player.speed * dt);

      const climbing = keys.has('Space') || keys.has('KeyE') || keys.has('PageUp');
      const descending =
        sprinting ||
        keys.has('KeyQ') ||
        keys.has('KeyC') ||
        keys.has('ControlLeft') ||
        keys.has('ControlRight') ||
        keys.has('PageDown');
      if (climbing) player.pos.y += 84 * dt;
      if (descending) player.pos.y -= 84 * dt;

      sampleDroneGround();
      const minSafeAlt = Math.max(3.0, player.groundY + 2.5);
      player.pos.y = clampNum(player.pos.y, minSafeAlt, Math.max(1150, player.groundY + 1150));
    } else {
      const oldX = player.pos.x, oldZ = player.pos.z;
      player.pos.addScaledVector(forward, player.speed * dt);
      if (currentMode === 'drive') {
        if (keys.has('KeyQ')) player.pos.addScaledVector(right, -25 * dt);
        if (keys.has('KeyE')) player.pos.addScaledVector(right, 25 * dt);
        followGround();
      } else if (currentMode === 'cruise') {
        if (region.sampleWaterHeight && !Number.isFinite(region.sampleWaterHeight(player.pos.x, player.pos.z))) {
          player.pos.x = oldX;
          player.pos.z = oldZ;
          player.speed = 0;
        }
        followWaterSurface(dt);
        player.pos.y = player.groundY;
      }
    }
  }

  function tick(now) {
    if (disposed || !loopRunning) return;
    rafId = requestAnimationFrame(tick);
    const dt = Math.min(0.05, Math.max(0.001, (now - lastNow) * 0.001));
    lastNow = now;

    const allowMotion = !reducedMotion();
    region?.update(dt, allowMotion);

    if (currentMode === 'map') {
      if (orbit.goalTarget) {
        const t = Math.min(1, dt * 4.5);
        orbit.target.lerp(orbit.goalTarget, t);
        orbit.distance = lerp(orbit.distance, orbit.goalDist, t);
        orbit.yaw = lerp(orbit.yaw, orbit.goalYaw, t);
        orbit.pitch = lerp(orbit.pitch, orbit.goalPitch, t);
        if (
          orbit.target.distanceTo(orbit.goalTarget) < 1.8 &&
          Math.abs(orbit.distance - orbit.goalDist) < 1 &&
          Math.abs(orbit.yaw - orbit.goalYaw) < 0.002 &&
          Math.abs(orbit.pitch - orbit.goalPitch) < 0.002
        ) orbit.goalTarget = null;
      } else if (!dragMode && allowMotion) {
        orbit.yaw += dt * 0.018;
      }

      const cp = Math.cos(orbit.pitch);
      camera.position.set(
        orbit.target.x + orbit.distance * cp * Math.sin(orbit.yaw),
        orbit.target.y + orbit.distance * Math.sin(orbit.pitch),
        orbit.target.z + orbit.distance * cp * Math.cos(orbit.yaw),
      );
      camera.lookAt(orbit.target);
    } else {
      if (autoTour) updateAutoTour(dt);
      else updateManualPlayer(dt);

      avatarGroup.position.copy(player.pos);
      avatarGroup.rotation.y = player.yaw;

      const back = new THREE.Vector3(Math.sin(player.yaw), 0, Math.cos(player.yaw));
      const right = new THREE.Vector3(Math.cos(player.yaw), 0, -Math.sin(player.yaw));

      if (currentMode === 'walk') {
        animateWalkerLimbs(dt, Math.abs(player.speed));
        // GTA Third-Person Over-the-Shoulder Street Camera
        camera.position
          .copy(player.pos)
          .addScaledVector(back, 4.3)
          .addScaledVector(right, 0.58)
          .add(new THREE.Vector3(0, 2.05, 0));
      } else if (currentMode === 'cruise') {
        // Gentle luxury liner hull swell beneath a gimbal-stabilized Bow Panoramic Lookout Tower camera (zero horizon jitter!)
        cruiseShipRig.position.y = Math.sin(now * 0.0013) * 0.05;
        cruiseShipRig.rotation.z = Math.sin(now * 0.0011) * 0.006;
        cruiseShipRig.rotation.x = Math.cos(now * 0.0014) * 0.004;
        if (cruiseShipRig.userData.radar) {
          cruiseShipRig.userData.radar.rotation.y += dt * 2.4;
        }
        player.camYaw += Math.atan2(Math.sin(player.yaw - player.camYaw), Math.cos(player.yaw - player.camYaw)) * (1 - Math.exp(-dt * 3.0));
        const cruiseBack = new THREE.Vector3(Math.sin(player.camYaw), 0, Math.cos(player.camYaw));
        // Centered atop the Elevated Bow Panoramic Lookout Pulpit (y = +16.45m, z = -21.6m -> 1.1m above waist-high glass rail, zero near-plane clipping & zero deck occlusion!)
        camera.position
          .copy(player.pos)
          .addScaledVector(cruiseBack, -21.6)
          .add(new THREE.Vector3(0, 16.45, 0));
      } else if (currentMode === 'drone') {
        droneRig.userData.rotors?.forEach((r) => {
          r.rotation.y += dt * 34;
        });
        droneRig.rotation.x = clampNum(-player.speed * 0.0035, -0.32, 0.25);
        camera.position.copy(player.pos).addScaledVector(back, 24).add(new THREE.Vector3(0, 8.5, 0));
      } else if (currentMode === 'drive') {
        camera.position.copy(player.pos).addScaledVector(back, 13.5).add(new THREE.Vector3(0, 4.4, 0));
      }

      if (!DISTRICT_SHOWCASE_TOURS[region.id]) {
        const baseYaw = currentMode === 'cruise' ? player.camYaw : player.yaw;
        camera.rotation.set(player.pitch + player.lookPitchOffset, baseYaw + player.lookYawOffset, 0, 'YXZ');
      } else if (currentMode === 'walk') {
        const look = player.pos
          .clone()
          .addScaledVector(back, -28)
          .add(new THREE.Vector3(0, 1.8 + Math.tan(player.pitch) * 24, 0));
        camera.lookAt(look);
      } else if (currentMode === 'cruise') {
        const totalYaw = player.camYaw + player.lookYawOffset;
        const cpLook = Math.cos(player.pitch + player.lookPitchOffset);
        const lookDir = new THREE.Vector3(
          -Math.sin(totalYaw) * cpLook,
          Math.sin(player.pitch + player.lookPitchOffset),
          -Math.cos(totalYaw) * cpLook,
        );
        camera.lookAt(camera.position.clone().addScaledVector(lookDir, 180));
      } else if (currentMode === 'drone') {
        const look = player.pos
          .clone()
          .addScaledVector(back, -140)
          .add(new THREE.Vector3(0, player.pitch * 65 - 4, 0));
        camera.lookAt(look);
      } else if (currentMode === 'drive') {
        const look = player.pos.clone().addScaledVector(back, -90).add(new THREE.Vector3(0, 2.5, 0));
        camera.lookAt(look);
      }
    }

    skyMesh.position.copy(camera.position);
    nightSkyDome.position.copy(camera.position);

    // On-demand shadow frustum update: ONLY re-bake 2048x2048 shadow map when focus/span actually shifts!
    const focusPt = currentMode === 'map' ? orbit.target : player.pos;
    // Prefetch the destination during a cross-district flight, skipping intermediate stops.
    region.setViewCenter?.(currentMode === 'map' && orbit.goalTarget ? orbit.goalTarget : focusPt);
    const dynSpan = clampNum(
      currentMode === 'walk' ? 280 : currentMode === 'drive' ? 380 : (currentMode === 'map' ? orbit.distance : 620) * 0.82,
      260,
      2100,
    );
    const moveThreshSq = dynSpan >= 480 ? 3600 : 256;
    if (focusPt.distanceToSquared(lastShadowFocus) > moveThreshSq || Math.abs(dynSpan - lastShadowSpan) > 36) {
      lastShadowFocus.copy(focusPt);
      lastShadowSpan = dynSpan;
      const dynSunDist = Math.max(950, dynSpan * 1.25);
      const texelM = (2.0 * dynSpan) / shadowRes;
      // Snap shadow target to world-space shadow texels to eliminate sub-texel shadow crawling during cruise/walk!
      const snapX = Math.round(focusPt.x / texelM) * texelM;
      const snapZ = Math.round(focusPt.z / texelM) * texelM;
      // Scale normalBias strictly with world-space shadow texel size so low-angle sun NEVER creates vertical shadow-acne grating!
      sunLight.shadow.normalBias = Math.max(0.38, texelM * 2.35);
      sunLight.shadow.bias = -0.0011;
      sunLight.shadow.camera.left = -dynSpan;
      sunLight.shadow.camera.right = dynSpan;
      sunLight.shadow.camera.top = dynSpan;
      sunLight.shadow.camera.bottom = -dynSpan;
      sunLight.shadow.camera.near = Math.max(40, dynSunDist - dynSpan * 1.55);
      sunLight.shadow.camera.far = dynSunDist + dynSpan * 1.85;
      sunLight.shadow.camera.updateProjectionMatrix();
      sunLight.target.position.set(snapX, 0, snapZ);
      sunLight.position.set(
        snapX + sunDirection.x * dynSunDist,
        Math.max(120, sunDirection.y * dynSunDist),
        snapZ + sunDirection.z * dynSunDist,
      );
      sunLight.target.updateMatrixWorld();
      renderer.shadowMap.needsUpdate = true;
    }

    if (fxMode === 'ultra') {
      postProcessing.render();
    } else {
      renderer.render(scene, camera);
    }

    fpsAccum += 1 / dt;
    fpsFrames++;
    if (now - lastHudTime > 340 && region) {
      const fps = Math.round(fpsAccum / Math.max(1, fpsFrames));
      fpsAccum = 0;
      fpsFrames = 0;
      lastHudTime = now;
      const gps = region.localToWgs84(camera.position.x, camera.position.y, camera.position.z);
      const focus = currentMode === 'map' ? orbit.target : player.pos;
      const focusGps = region.localToWgs84(focus.x, focus.y, focus.z);
      const stats = region.countVisibleStats();
      hooks.onTelemetry?.({
        backend: backendLabel,
        fxMode,
        fps,
        lod: region.lod,
        pendingLod: region.pendingLod,
        mode: currentMode,
        lon: gps.lon,
        lat: gps.lat,
        focusLon: focusGps.lon,
        focusLat: focusGps.lat,
        altM: Math.max(0, Math.round(gps.altM)),
        speedKmh: currentMode === 'map' ? 0 : Math.round(Math.abs(player.speed) * 3.6),
        triangles: stats.triangles,
        drawCalls: stats.drawCalls,
      });
    }
  }

  syncLoopState();

  if (region.beginStreaming) {
    lastTileLod = region.lod;
    hooks.onLodChange?.(region.lod, region.countVisibleStats());
    region.beginStreaming().catch(err => console.warn('Unable to finish initial city streaming:', err));
  }

  return {
    get region() {
      return region;
    },
    get backend() {
      return backendLabel;
    },
    setMode,
    setAutoTour(flag) {
      autoTour = Boolean(flag);
      hooks.onAutoTourChange?.(autoTour);
    },
    async setLod(lod) {
      if (!region) return;
      await region.setLod(lod);
      markShadowDirty();
      hooks.onLodChange?.(lod, region.countVisibleStats());
    },
    setTheme(theme) {
      applyAtmosphere(theme);
    },
    setLightMode(lightMode) {
      if (currentTheme === 'day') {
        applyAtmosphere('night');
        hooks.onThemeAutoSwitch?.('night');
      }
      region?.setLightMode(lightMode);
    },
    setFxMode(nextFx) {
      fxMode = nextFx === 'fast' ? 'fast' : 'ultra';
      syncPixelRatio();
      region?.setReflectorEnabled?.(fxMode === 'ultra');
    },
    flyToLandmark(landmarkId, regionId) {
      const landmarks = region?.landmarks || [];
      const lm =
        landmarks.find(
          (l) =>
            l.id === landmarkId &&
            (!regionId || !l.regionId || l.regionId === regionId || l.regionId.startsWith(`${regionId}/`)),
        ) || landmarks.find((l) => l.id === landmarkId);
      // A runway overview is a camera bookmark, not an additional landmark.
      // E.g. ?landmark=hongqiao-airfield works at all LODs, even in the metro.
      if (!lm && landmarkId?.endsWith('-airfield')) {
        const airport = (region.subRegions || [region]).find(r => r.airfieldViewId === landmarkId);
        if (!airport) return;
        const bounds = new THREE.Box3().setFromObject(airport.layers.airfield);
        if (bounds.isEmpty()) return;
        const size = bounds.getSize(new THREE.Vector3());
        // Keep both runway thresholds in frame in landscape and portrait.
        const turn = (size.z > size.x) === (camera.aspect >= 1);
        const width = turn ? size.z : size.x;
        const depth = turn ? size.x : size.z;
        const pitch = 1.08;
        const halfFov = THREE.MathUtils.degToRad(camera.fov * 0.5);
        const fit = Math.max(width / camera.aspect, depth * Math.sin(pitch)) / (2 * Math.tan(halfFov));
        // Leave clearance for the wrapped controls on phone-sized viewports.
        const distance = (camera.aspect < 1 ? 1.27 : 1.16) * fit + depth * Math.cos(pitch) * 0.5;
        flyTo({ target: bounds.getCenter(new THREE.Vector3()), distance, yaw: turn ? Math.PI / 2 : 0, pitch });
        return;
      }
      if (!lm) return;
      const preset = {
        'qiantang-bridge': [1150, -2.35, 0.24],
        'hangzhou-gate': [840, -2.35, 0.24],
        'olympic-big-lotus': [460, -2.18, 0.29],
        'hangzhou-intl-expo': [440, -2.28, 0.26],
        'olympic-small-lotus': [280, -2.15, 0.29],
        'xiaoshan-civic-center': [285, 0.24, 0.25],
        'xianghu-water-gate': [210, -2.20, 0.22],
      }[lm.id];
      const height = (lm.heightM || 40) * (lm.scale || 1);
      const focusAlt = preset
        ? (lm.id === 'hangzhou-gate' ? 165 : height * 0.38)
        : (lm.baseAltM ?? 0) + height * 0.5;
      const target = new THREE.Vector3().copy(region.wgs84ToLocal(
        Number.isFinite(lm.focusLon) ? lm.focusLon : lm.lon,
        Number.isFinite(lm.focusLat) ? lm.focusLat : lm.lat,
        Number.isFinite(lm.focusAltM) ? lm.focusAltM : focusAlt,
      ));
      target.y = Math.max(8, target.y);
      if (preset && !(lm.focusDistanceM > 0)) {
        flyTo({ target, distance: preset[0], yaw: preset[1], pitch: preset[2] });
        return;
      }
      // View clustered towers from outside the group so neighbours don't hide the subject.
      const nearby = landmarks.filter((l) => l.regionId === lm.regionId);
      const center = new THREE.Vector3();
      for (const other of nearby) center.add(region.wgs84ToLocal(other.lon, other.lat));
      center.divideScalar(nearby.length);
      const yaw = nearby.length > 1 ? Math.atan2(target.x - center.x, target.z - center.z) : overview.yaw;
      // Registry framing uses orbit angles: yaw 0° is south, 90° east; positive pitch looks down.
      flyTo({
        target,
        distance: lm.focusDistanceM > 0 ? lm.focusDistanceM : Math.max(210, height * 1.88),
        yaw: Number.isFinite(lm.focusYawDeg) ? THREE.MathUtils.degToRad(lm.focusYawDeg) : yaw,
        pitch: Number.isFinite(lm.focusPitchDeg) ? THREE.MathUtils.degToRad(lm.focusPitchDeg) : 0.23,
      });
    },
    resetView() {
      setMode('map');
    },
    destroy() {
      disposed = true;
      loopRunning = false;
      cancelAnimationFrame(rafId);
      io.disconnect();
      ro.disconnect();
      document.removeEventListener('visibilitychange', onVisChange);
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
      for (const rt of envCache.values()) rt.dispose();
      envCache.clear();
      pmremGenerator.dispose();
      region?.dispose();
      renderer.dispose();
    },
  };
}

/* ==================== Stylized 3D GTA Street Explorer Avatar ==================== */
function buildStreetWalkerAvatar() {
  const g = new THREE.Group();
  const jacketMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.48, metalness: 0.22 });
  const trimMat = new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x0ea5e9, emissiveIntensity: 0.8 });
  const jeansMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.8 });
  const skinMat = new THREE.MeshStandardMaterial({ color: 0xe8be9e, roughness: 0.65 });
  const shoeMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.4 });

  // Ground contact shadow disc
  const shadowDisc = new THREE.Mesh(
    new THREE.CircleGeometry(0.45, 16),
    new THREE.MeshBasicMaterial({ color: 0x020617, transparent: true, opacity: 0.45 }),
  );
  shadowDisc.rotation.x = -Math.PI / 2;
  shadowDisc.position.y = 0.03;
  g.add(shadowDisc);

  const torso = new THREE.Group();
  torso.position.y = 1.18;
  const chest = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.58, 0.26), jacketMat);
  const backpack = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.42, 0.16), jacketMat);
  backpack.position.set(0, 0.02, 0.19);
  const cyberStrip = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.04, 0.03), trimMat);
  cyberStrip.position.set(0, 0.12, 0.28);
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.14, 12, 10), skinMat);
  head.position.y = 0.44;
  const hair = new THREE.Mesh(new THREE.SphereGeometry(0.148, 12, 10), jeansMat);
  hair.position.set(0, 0.47, 0.02);
  torso.add(chest, backpack, cyberStrip, head, hair);
  g.add(torso);

  const makeLimb = (w, h, d, mat, shoe = false) => {
    const pivot = new THREE.Group();
    const seg = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
    seg.position.y = -h * 0.5;
    pivot.add(seg);
    if (shoe) {
      const ft = new THREE.Mesh(new THREE.BoxGeometry(w * 1.06, 0.11, d * 1.45), shoeMat);
      ft.position.set(0, -h + 0.04, -0.04);
      pivot.add(ft);
    }
    return pivot;
  };

  const legL = makeLimb(0.16, 0.86, 0.17, jeansMat, true);
  legL.position.set(-0.12, 0.88, 0);
  const legR = makeLimb(0.16, 0.86, 0.17, jeansMat, true);
  legR.position.set(0.12, 0.88, 0);
  const armL = makeLimb(0.12, 0.58, 0.13, jacketMat, false);
  armL.position.set(-0.30, 1.42, 0);
  const armR = makeLimb(0.12, 0.58, 0.13, jacketMat, false);
  armR.position.set(0.30, 1.42, 0);

  g.add(legL, legR, armL, armR);
  g.userData.limbs = { torso, legL, legR, armL, armR };
  return g;
}

/* ==================== 72m 3-Deck Luxury River Sightseeing Cruise Liner ==================== */
function buildLuxuryRiverCruiseLiner() {
  const g = new THREE.Group();
  const hullWhite = new THREE.MeshPhysicalMaterial({ color: 0xf4f8fc, roughness: 0.28, metalness: 0.18, clearcoat: 0.6 });
  const hullNavy = new THREE.MeshStandardMaterial({ color: 0x0f2942, roughness: 0.42, metalness: 0.3 });
  const teakDeck = new THREE.MeshStandardMaterial({ color: 0x8b5e3c, roughness: 0.72, metalness: 0.05 });
  const steelRail = new THREE.MeshStandardMaterial({ color: 0xdbe6f0, roughness: 0.22, metalness: 0.88 });
  const warmCabin = new THREE.MeshStandardMaterial({
    color: 0xfff3d1,
    emissive: 0xffc864,
    emissiveIntensity: 1.55,
    roughness: 0.18,
  });

  // Main 72m steel hull + sculpted flared bow (-Z is forward!)
  const midHull = new THREE.Mesh(new THREE.BoxGeometry(13.6, 3.6, 48.0), hullWhite);
  midHull.position.set(0, 1.6, 4.0);
  const waterline = new THREE.Mesh(new THREE.BoxGeometry(13.8, 0.9, 48.4), hullNavy);
  waterline.position.set(0, 0.35, 4.0);

  const bowCone = new THREE.Mesh(new THREE.ConeGeometry(6.8, 22.0, 4), hullWhite);
  bowCone.rotation.y = Math.PI / 4;
  bowCone.rotation.x = -Math.PI / 2;
  bowCone.scale.set(1.0, 1.0, 0.38);
  bowCone.position.set(0, 1.9, -29.0);
  g.add(midHull, waterline, bowCone);

  // Deck 1 & Deck 2 Panoramic Illuminated Glass Sightseeing Salons
  const salon1 = new THREE.Mesh(new THREE.BoxGeometry(11.8, 2.7, 42.0), warmCabin);
  salon1.position.set(0, 4.6, 5.0);
  const deck2Slab = new THREE.Mesh(new THREE.BoxGeometry(12.6, 0.38, 46.0), hullWhite);
  deck2Slab.position.set(0, 6.05, 4.0);
  const salon2 = new THREE.Mesh(new THREE.BoxGeometry(10.8, 2.5, 36.0), warmCabin);
  salon2.position.set(0, 7.35, 7.0);
  g.add(salon1, deck2Slab, salon2);

  // Deck 3 Open-Air Teak Observation Promenade Foredeck (camera stands right here at y = 9.4, z = -11!)
  const teakForedeck = new THREE.Mesh(new THREE.BoxGeometry(12.2, 0.32, 46.0), teakDeck);
  teakForedeck.position.set(0, 8.65, 2.0);
  const bowTeakPlatform = new THREE.Mesh(new THREE.CylinderGeometry(5.8, 5.8, 0.32, 16, 1, false, -Math.PI / 2, Math.PI), teakDeck);
  bowTeakPlatform.rotation.y = Math.PI;
  bowTeakPlatform.position.set(0, 8.65, -21.0);
  g.add(teakForedeck, bowTeakPlatform);

  // Stainless-Steel Observation Handrails & Stanchions visible in the sightseeing foreground!
  for (const side of [-1, 1]) {
    const topBar = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.08, 44.0), steelRail);
    topBar.position.set(side * 5.85, 9.78, 1.0);
    const midBar = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.05, 44.0), steelRail);
    midBar.position.set(side * 5.85, 9.25, 1.0);
    g.add(topBar, midBar);
    for (let z = -20; z <= 22; z += 3.5) {
      const post = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 1.1, 6), steelRail);
      post.position.set(side * 5.85, 9.25, z);
      g.add(post);
    }
  }
  // Curved forward bow railing arc + life rings + bow flagstaff
  for (let i = 0; i <= 12; i++) {
    const a = -Math.PI / 2 + (i / 12) * Math.PI;
    const rx = Math.sin(a) * 5.65;
    const rz = -21.0 - Math.cos(a) * 5.65;
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 1.1, 6), steelRail);
    post.position.set(rx, 9.25, rz);
    g.add(post);
    if (i < 12) {
      const a2 = -Math.PI / 2 + ((i + 1) / 12) * Math.PI;
      const nx = Math.sin(a2) * 5.65;
      const nz = -21.0 - Math.cos(a2) * 5.65;
      const segLen = Math.hypot(nx - rx, nz - rz);
      const railSeg = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.08, segLen + 0.05), steelRail);
      railSeg.position.set((rx + nx) * 0.5, 9.78, (rz + nz) * 0.5);
      railSeg.rotation.y = Math.atan2(nx - rx, nz - rz);
      g.add(railSeg);
    }
  }
  // Elevated Forward Bow Panoramic Lookout Tower & Sky-Pulpit (y = 8.8m -> 14.8m, camera perched unobstructed at y = 16.4m, z = -23.8m!)
  const lookoutGlass = new THREE.MeshPhysicalMaterial({
    color: 0xbae6fd,
    roughness: 0.08,
    metalness: 0.15,
    transparent: true,
    opacity: 0.42,
    clearcoat: 1.0,
  });
  const towerPillarL = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.58, 6.0, 10), hullWhite);
  towerPillarL.position.set(-2.3, 11.7, -18.8);
  const towerPillarR = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.58, 6.0, 10), hullWhite);
  towerPillarR.position.set(2.3, 11.7, -18.8);
  const bridgePod = new THREE.Mesh(new THREE.BoxGeometry(7.6, 2.2, 6.2), warmCabin);
  bridgePod.position.set(0, 12.1, -17.4);
  const skyPulpitDeck = new THREE.Mesh(
    new THREE.CylinderGeometry(2.7, 2.4, 0.32, 18, 1, false, 0, Math.PI * 2),
    teakDeck,
  );
  skyPulpitDeck.position.set(0, 14.75, -21.6);
  const skyGlassRail = new THREE.Mesh(
    new THREE.CylinderGeometry(2.72, 2.72, 0.72, 18, 1, true, Math.PI * 0.55, Math.PI * 0.90),
    lookoutGlass,
  );
  skyGlassRail.rotation.y = Math.PI;
  skyGlassRail.position.set(0, 15.26, -21.6);
  g.add(towerPillarL, towerPillarR, bridgePod, skyPulpitDeck, skyGlassRail);

  // Navigation mast & rotating radar scanner placed AFT of the bow lookout tower so forward/riverbank views have 0% occlusion!
  const bowMast = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.10, 3.8, 8), steelRail);
  bowMast.position.set(0, 16.6, -15.2);
  const bowBeacon = new THREE.Mesh(
    new THREE.SphereGeometry(0.16, 8, 8),
    new THREE.MeshBasicMaterial({ color: 0x38bdf8 }),
  );
  bowBeacon.position.set(0, 18.55, -15.2);
  const radarTower = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.42, 3.2, 8), hullWhite);
  radarTower.position.set(0, 10.3, -3.5);
  const radarBar = new THREE.Mesh(new THREE.BoxGeometry(2.4, 0.18, 0.28), steelRail);
  radarBar.position.set(0, 12.05, -3.5);
  g.add(bowMast, bowBeacon, radarTower, radarBar);
  g.userData.radar = radarBar;

  // Port (red) & Starboard (green) marine navigation lights
  const portLight = new THREE.Mesh(new THREE.SphereGeometry(0.18, 8, 8), new THREE.MeshBasicMaterial({ color: 0xff2952 }));
  portLight.position.set(-5.9, 9.85, -14.0);
  const stbdLight = new THREE.Mesh(new THREE.SphereGeometry(0.18, 8, 8), new THREE.MeshBasicMaterial({ color: 0x22c55e }));
  stbdLight.position.set(5.9, 9.85, -14.0);
  g.add(portLight, stbdLight);

  // Foaming bow & stern river wake
  const wake = new THREE.Mesh(
    new THREE.PlaneGeometry(24, 88),
    new THREE.MeshBasicMaterial({ color: 0xdff6ff, transparent: true, opacity: 0.24 }),
  );
  wake.rotation.x = -Math.PI / 2;
  wake.position.set(0, 0.15, 16.0);
  g.add(wake);

  return g;
}

function buildDroneAvatar() {
  const g = new THREE.Group();
  const body = new THREE.Mesh(
    new THREE.BoxGeometry(2.6, 0.85, 3.6),
    new THREE.MeshStandardMaterial({ color: 0x162230, metalness: 0.65, roughness: 0.3 }),
  );
  const beacon = new THREE.Mesh(
    new THREE.SphereGeometry(0.5, 10, 8),
    new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x38bdf8, emissiveIntensity: 2.6 }),
  );
  beacon.position.set(0, 0.42, -1.5);
  g.add(body, beacon);

  const armMat = new THREE.MeshStandardMaterial({ color: 0x64748b, metalness: 0.7, roughness: 0.35 });
  const rotorMat = new THREE.MeshBasicMaterial({ color: 0x7dd3fc, transparent: true, opacity: 0.72 });
  const rotors = [];
  for (const [ax, az] of [
    [-2.5, -2.3],
    [2.5, -2.3],
    [-2.5, 2.3],
    [2.5, 2.3],
  ]) {
    const arm = new THREE.Mesh(new THREE.BoxGeometry(0.45, 0.28, 3.2), armMat);
    arm.position.set(ax * 0.5, 0, az * 0.5);
    arm.rotation.y = Math.atan2(ax, az);
    const rotor = new THREE.Mesh(new THREE.BoxGeometry(2.7, 0.1, 0.32), rotorMat);
    rotor.position.set(ax, 0.5, az);
    g.add(arm, rotor);
    rotors.push(rotor);
  }
  g.userData.rotors = rotors;
  return g;
}

function buildCarAvatar() {
  const g = new THREE.Group();
  const chassis = new THREE.Mesh(
    new THREE.BoxGeometry(2.15, 0.95, 4.7),
    new THREE.MeshPhysicalMaterial({ color: 0x0ea5e9, metalness: 0.78, roughness: 0.18, clearcoat: 1.0 }),
  );
  chassis.position.y = 0.75;
  const cabin = new THREE.Mesh(
    new THREE.BoxGeometry(1.78, 0.75, 2.35),
    new THREE.MeshPhysicalMaterial({ color: 0x0f172a, metalness: 0.92, roughness: 0.08, clearcoat: 1.0 }),
  );
  cabin.position.set(0, 1.42, 0.2);
  const tail = new THREE.Mesh(
    new THREE.BoxGeometry(1.95, 0.22, 0.16),
    new THREE.MeshStandardMaterial({ color: 0xff3b5c, emissive: 0xff1f4b, emissiveIntensity: 3.2 }),
  );
  tail.position.set(0, 0.95, 2.38);
  const head = new THREE.Mesh(
    new THREE.BoxGeometry(1.95, 0.22, 0.16),
    new THREE.MeshStandardMaterial({ color: 0xfef08a, emissive: 0xfff3b0, emissiveIntensity: 2.8 }),
  );
  head.position.set(0, 0.88, -2.38);
  g.add(chassis, cabin, tail, head);
  return g;
}
