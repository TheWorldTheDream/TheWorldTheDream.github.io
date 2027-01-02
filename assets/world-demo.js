/**
 * TheWorld WebGPU + TSL Physically-Based 3D Engine & Multi-Scenario Sandbox (`assets/world-demo.js` v5)
 *
 * Graphics & Performance Pipeline (Three.js r181 WebGPURenderer + TSL Node Shaders):
 *  - Native WebGPU (WGSL) + GPURenderBundle (`THREE.BundleGroup`) + 8-draw GPU Instancing (2,200+ trees, cars, ships)
 *  - Layer-Masked Planar Water Reflection (`reflector()` skips Layer-1 micro-details -> 4x faster reflection pass)
 *  - On-Demand Directional Shadow Caching (`shadowMap.autoUpdate = false` -> 0 shadow vertex cost on 95% of frames)
 *  - Off-Screen & Hidden-Tab Zero-GPU Suspension (`IntersectionObserver` + `visibilitychange`)
 *  - Sculptural 3/4 Golden-Hour Atmospheric Scattering (`SkyMesh`), Half-Res `GTAONode`, Multi-Mip `BloomNode`, `AgXToneMapping`
 *  - Built-in interactive controllers and composable external WASM plugins
 */

import * as THREE from '../vendor/three/three.webgpu.js';
import * as TSL from '../vendor/three/three.tsl.js';
import { SkyMesh } from '../vendor/three/addons/objects/SkyMesh.js';
import { TheWorldClient } from '../sdk/theworld-three.mjs?v=20';
import { buildStructuredHdrEnvScene } from '../sdk/theworld-tsl-shaders.mjs?v=17';
import { createNaturalLook } from '../sdk/theworld-natural.mjs?v=2';
import { balanceDaylight, createAtmosphere } from './viewer-atmosphere.js?v=3';

import { createStreetContact, createSurfaceSampler } from '../sdk/theworld-ground.mjs?v=16';
import { createPluginHost } from '../sdk/theworld-plugins.mjs';
import { entryRegions } from './city-catalog.js?v=15';
import { builtinId } from '../plugins/builtin/catalog.js';
import { tours, HANGZHOU_FOUR_DISTRICTS, HANGZHOU_METRO, SHANGHAI_METRO, CHONGQING_METRO } from '../plugins/builtin/tours.js';
export { HANGZHOU_METRO, SHANGHAI_METRO, CHONGQING_METRO };

const {
  Fn,
  float,
  vec2,
  vec3,
  vec4,
  uniform,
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
const CITY_OVERVIEW_PRESETS = {
  'asia/china/shaanxi/xian': { lon: 108.9416, lat: 34.2608, altM: 430, yaw: 0.56, pitch: 0.27, distance: 860 },
  'asia/china/shaanxi/xian/lianhu': { lon: 108.9416, lat: 34.2608, altM: 430, yaw: 0.56, pitch: 0.27, distance: 860 },
  'asia/china/guangdong/zhuhai': { lon: 113.5812, lat: 22.2852, altM: 22, yaw: 0.68, pitch: 0.24, distance: 760 },
  'asia/china/guangdong/zhuhai/xiangzhou': { lon: 113.5812, lat: 22.2852, altM: 22, yaw: 0.68, pitch: 0.24, distance: 760 },
};

function getOverview(region, sampleElevation = null) {
  const preset = tours[region.id]?.overview || CITY_OVERVIEW_PRESETS[region.id];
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
  const regionId = options.regionId || HANGZHOU_METRO;
  const isSydney = regionId.startsWith('oceania/australia/new-south-wales/sydney');
  const isCoastalCity = isSydney || regionId.startsWith('north-america/united-states/california/san-francisco');
  const initialLod = options.lod || 'high';
  const initialMode = builtinId(options.mode);
  const initialTheme = options.theme || 'dusk';
  const initialLightMode = options.lightMode || 'asian_games';
  const initialFx = options.fx || 'fast';
  const hooks = options.hooks || {};

  // 1. Initialize Three.js r181 WebGPURenderer (auto-negotiates WebGPU -> WebGL2 Node fallback)
  const renderer = new THREE.WebGPURenderer({
    antialias: true,
    // A 16 cm near plane is necessary at street level. With ordinary
    // perspective depth, glass can win over a frame 30 cm closer at 1 km.
    // Preserve the camera frustum, including the drone and close interiors.
    logarithmicDepthBuffer: true,
    powerPreference: 'high-performance',
    forceWebGL: options.forceWebGL === true,
  });
  await renderer.init();

  const isNativeWebGPU = Boolean(renderer.backend?.isWebGPUBackend);
  const backendLabel = isNativeWebGPU ? 'WEBGPU' : 'WEBGL2-TSL';
  const gl = isNativeWebGPU ? null : renderer.getContext();
  const maxUniformBytes = gl ? gl.getParameter(gl.MAX_UNIFORM_BLOCK_SIZE) : 65536;

  let fxMode = initialFx;
  const syncPixelRatio = () => {
    const cap = fxMode === 'ultra' ? 1.5 : 1.25;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, cap));
  };
  syncPixelRatio();

  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;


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

  const population=options.population || {enabled:true,people:true,cars:true,plants:true};
  const natural = createNaturalLook(THREE, renderer.library, initialLod);
  let naturalEnabled = options.look === 'natural';
  const client = new TheWorldClient({
    THREE, maxUniformBytes, natural,
    population,
    baseUrl: options.baseUrl || './',
    maxAnisotropy: 8,
    useNodeShaders: true,
    cacheTag: 'v14',
    catalog: options.catalog,
    maxConcurrentLoads: 6,
    trafficModel: new URL('../plugins/models/prius-traffic.glb',import.meta.url),
    materialAtlas: new URLSearchParams(location.search).get('atlas') !== 'off'
      ? new URL('./atlases/index.json?v=15',import.meta.url) : null,
    atlasIndex: options.atlasIndex,
    previewDirectory: options.previewDirectory,
    previewIndex: new URLSearchParams(location.search).get('geometry') !== 'off'
      ? new URL('./geometry/index.json', import.meta.url) : null,
  });

  options.spatial?.then(kernel => { client.spatial = kernel; });
  const scene = new THREE.Scene();
  // r181 includes the fog node in the scene cache key but can reuse a
  // single-output shader for a two-target pass. Keep the two layouts
  // distinct, with stable identity during appearance/time changes.
  const normalFog = new THREE.FogExp2(), surfaceFog = new THREE.FogExp2();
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
  skyMesh.material.fog = false;
  scene.add(skyMesh);

  const nightTopU = uniform(new THREE.Color(0x01040b));
  const nightHorizonU = uniform(new THREE.Color(0x0b213d));
  const nightGlowU = uniform(new THREE.Color(0x173c68));
  const nightSkyMat = new THREE.NodeMaterial();
  nightSkyMat.side = THREE.BackSide;
  nightSkyMat.depthWrite = false;
  nightSkyMat.fog = false;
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
  // The r181 node renderer consults the light, not renderer.shadowMap.
  // Include layer 1 even when the water reflection is the first pass.
  sunLight.shadow.autoUpdate = false;
  sunLight.shadow.needsUpdate = true;
  sunLight.shadow.camera.layers.enable(1);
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

  const atmosphere = createAtmosphere(scene, sunDirection);
  natural.reflectedClouds = atmosphere.reflectedClouds;
  let effects, loadingEffects;
  function loadEffects() {
    if (effects || loadingEffects || fxMode !== 'ultra') return;
    loadingEffects = import('./viewer-effects.js?v=5').then(({createEffects}) => {
      if (disposed || fxMode !== 'ultra') return;
      effects = createEffects(renderer, scene, camera, region);
      applyAtmosphere(currentTheme);
    }).catch(error => {
      if (disposed || fxMode !== 'ultra') return;
      fxMode = 'fast';
      syncPixelRatio();
      region?.setReflectorEnabled?.(false);
      hooks.onEffectsError?.(error);
    }).finally(() => { loadingEffects = null; });
  }

  let currentTheme = initialTheme;
  let region, plugins;
  let surfaceVersion = 0;
  let firstFrame = true;
  let streamFrame;

  // Shadow cache tracking
  const lastShadowFocus = new THREE.Vector3(1e9, 1e9, 1e9);
  let lastShadowSpan = -1, lastController, lastStreet;
  const markShadowDirty = () => {
    sunLight.shadow.needsUpdate = true;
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

  const keys = new Set();
  const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches === true;

  function setSunAnglesDeg(elevationDeg, azimuthDeg) {
    const phi = THREE.MathUtils.degToRad(90 - elevationDeg);
    const theta = THREE.MathUtils.degToRad(azimuthDeg);
    sunDirection.setFromSphericalCoords(1, phi, theta).normalize();
    skyMesh.sunPosition.value.copy(sunDirection);
  }

  function applyAtmosphere(theme, lookOnly = false) {
    if (theme !== currentTheme) lastShadowSpan = -Infinity;
    currentTheme = theme;
    const enhanced = fxMode === 'ultra' && !!effects;
    scene.fog = enhanced && isNativeWebGPU ? surfaceFog : normalFog;
    const useAtmosphere = enhanced || naturalEnabled;
    natural.configure(naturalEnabled, theme);
    effects?.theme(theme, enhanced, naturalEnabled);
    atmosphere.set(theme, useAtmosphere, naturalEnabled ? natural : null);
    coastalSkyDome.visible = !useAtmosphere && isCoastalCity && theme !== 'night';
    if (isCoastalCity) {
      coastalSkyTop.value.setHex(theme === 'dusk' ? 0x3d6fa4 : 0x397fc4);
      coastalSkyHorizon.value.setHex(theme === 'dusk' ? 0xf1c9a6 : 0xbfdcf0);
    }
    if (theme === 'night') {
      skyMesh.visible = false;
      nightSkyDome.visible = true;
      setSunAnglesDeg(30, -130);
      scene.fog.color.setHex(0x050e1d);
      scene.fog.density = isCoastalCity ? 0.000022 : 0.000058;
      hemiLight.color.setHex(0x558fd8);
      hemiLight.groundColor.setHex(0x09111e);
      hemiLight.intensity = 0.62;
      sunLight.color.setHex(0x8ec0ff);
      sunLight.intensity = 0.78;
      fillLight.color.setHex(0x3a72b8);
      fillLight.intensity = 0.36;
      renderer.toneMappingExposure = 1.12;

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
      skyMesh.visible = !useAtmosphere && !isCoastalCity;
      nightSkyDome.visible = false;
      skyMesh.turbidity.value = isCoastalCity ? 1.7 : 2.85;
      skyMesh.rayleigh.value = isCoastalCity ? 2.2 : 1.92;
      skyMesh.mieCoefficient.value = isCoastalCity ? 0.0007 : 0.0022;
      skyMesh.mieDirectionalG.value = isCoastalCity ? 0.60 : 0.72;
      setSunAnglesDeg(isCoastalCity ? 26 : 16.5, isSydney ? -140 : isCoastalCity ? 118 : -126);

      scene.fog.color.setHex(0x1b2f4b);
      scene.fog.density = isCoastalCity ? 0.000014 : 0.000045;
      hemiLight.color.setHex(0x88bcff);
      hemiLight.groundColor.setHex(0x1a2333);
      hemiLight.intensity = 0.88;
      sunLight.color.setHex(0xffb46e);
      sunLight.intensity = 3.15;
      fillLight.color.setHex(0x5296ef);
      fillLight.intensity = 0.62;
      renderer.toneMappingExposure = isCoastalCity ? 0.92 : 0.97;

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
      skyMesh.visible = !useAtmosphere && !isCoastalCity;
      nightSkyDome.visible = false;
      skyMesh.turbidity.value = isCoastalCity ? 1.6 : 2.2;
      skyMesh.rayleigh.value = isCoastalCity ? 2.1 : 1.28;
      skyMesh.mieCoefficient.value = isCoastalCity ? 0.0006 : 0.0032;
      skyMesh.mieDirectionalG.value = isCoastalCity ? 0.63 : 0.76;
      setSunAnglesDeg(isCoastalCity ? 48 : 36, isSydney ? 140 : isCoastalCity ? 100 : 134);

      scene.fog.color.setHex(0xa6c6e2);
      scene.fog.density = isCoastalCity ? 0.000012 : 0.000038;
      hemiLight.color.setHex(0xe2f2ff);
      hemiLight.groundColor.setHex(0x2c343e);
      hemiLight.intensity = 0.92;
      sunLight.color.setHex(0xfff7e8);
      sunLight.intensity = 3.30;
      fillLight.color.setHex(0x7cb9ff);
      fillLight.intensity = 0.46;
      renderer.toneMappingExposure = isCoastalCity ? 0.91 : 0.96;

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
    if (enhanced) {
      const night = theme === 'night', dusk = theme === 'dusk';
      // Match the far-field extinction to the sky at the horizon. Keep
      // near objects clear, and use a longer sight line on the coast.
      scene.fog.color.setRGB(...(night ? [0.012,0.031,0.076] : dusk ? [0.93,0.56,0.43] : [1.05,1.43,1.92]));
      scene.fog.density = (isCoastalCity ? 0.78 : 1) * (night ? 0.000196 : dusk ? 0.000169 : 0.000149);
      hemiLight.intensity = night ? 0.36 : dusk ? 0.52 : 0.60;
      fillLight.intensity = night ? 0.15 : dusk ? 0.22 : 0.19;
      sunLight.intensity = night ? 0.46 : dusk ? 4.55 : 5.24;
      scene.environmentIntensity = night ? 0.71 : 0.78;
      renderer.toneMappingExposure = night ? 1.04 : dusk ? 0.98 : 0.96;
    } else {
      scene.environmentIntensity = 1;
    }
    if (naturalEnabled) balanceDaylight({theme, enhanced, scene, renderer, hemiLight, fillLight, sunLight, natural});
    // A style change alters neither the sun direction nor the casters.
    // Keep the cached depth map and the current light-show phase intact.
    if (!lookOnly) {
      client.enhancedLighting = enhanced;
      region?.applyTheme(theme);
      markShadowDirty();
    }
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

  // Host owns DOM events. Only the selected controller receives motion input.
  const canvas = renderer.domElement;
  canvas.tabIndex = 0;
  let drag;
  canvas.addEventListener('contextmenu', event => event.preventDefault());
  canvas.addEventListener('pointerdown', e => {
    if (!plugins?.active || !e.isPrimary) return;
    canvas.focus({ preventScroll: true });
    const look = e.button === 2 || e.shiftKey || (e.pointerType === 'touch' && plugins.active.auto);
    drag = { x: e.clientX, y: e.clientY, look, owner: plugins.active };
    if (plugins.active.pointer) {
      const rect = canvas.getBoundingClientRect();
      plugins.active.pointer(true, {
        x:2*(e.clientX-rect.left)/rect.width-1,
        y:1-2*(e.clientY-rect.top)/rect.height,
      });
    }
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove', e => {
    if (!drag || !e.isPrimary || drag.owner !== plugins.active) return;
    drag.owner.drag?.(e.clientX - drag.x, e.clientY - drag.y, drag.look);
    drag.x = e.clientX;
    drag.y = e.clientY;
  });
  const endDrag = () => {
    if (drag && drag.owner === plugins.active) drag.owner.pointer?.(false);
    drag = null;
  };
  canvas.addEventListener('pointerup', endDrag);
  canvas.addEventListener('pointercancel', endDrag);
  canvas.addEventListener('lostpointercapture', endDrag);
  canvas.addEventListener('dblclick', () => plugins?.active?.resetLens?.());
  canvas.addEventListener('wheel', e => {
    if (!plugins?.active?.wheel) return;
    e.preventDefault();
    const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? canvas.clientHeight : 1;
    plugins.active.wheel(e.deltaY * unit);
  }, {passive:false});
  const controls = new Set(['KeyW','KeyA','KeyS','KeyD','KeyQ','KeyE','KeyC','KeyR','KeyP','ArrowUp','ArrowDown',
    'ArrowLeft','ArrowRight','Space','ShiftLeft','ShiftRight','ControlLeft','ControlRight','PageUp','PageDown']);
  const onKeyDown = e => {
    if (!plugins?.active || e.metaKey || e.ctrlKey || e.altKey || e.target.closest?.('input,textarea,select,[contenteditable],.panel')) return;
    if (['KeyR','KeyP'].includes(e.code) && !plugins.active.fixedStep) return;
    if (e.target.closest?.('button,a') && !e.code.startsWith('Key')) return;
    if (!controls.has(e.code)) return;
    if (plugins.active.id !== 'map') e.preventDefault();
    keys.add(e.code);
    if (!e.repeat) plugins.active.key?.(e.code);
  };
  const onKeyUp = e => keys.delete(e.code);
  const onBlur = () => { keys.clear(); endDrag(); };
  window.addEventListener('keydown', onKeyDown);
  window.addEventListener('keyup', onKeyUp);
  window.addEventListener('blur', onBlur);

  function setMode(id) {
    if (id === 'rafting') id = 'cruise';
    return plugins.enable(id, id === 'map' ? overview : undefined);
  }
  function flyTo(goal) {
    return plugins.enable('map', goal);
  }
  const loadOptions = {
    lod: initialLod,
    theme: initialTheme,
    lightMode: initialLightMode,
    progressive: true,
    landmark: options.landmark,
    onProgress: hooks.onProgress,
    onStream: hooks.onStream,
    onLandmarkIndex: hooks.onLandmarkIndex,
    onTilesChanged() {
      markShadowDirty();
      if (!region) return;
      const surfaces = region.contextTiles?.length ? region.contextTiles : region.subRegions;
      const revision = (surfaces?.map(sr => sr.lod + (sr.layers.water?.visible ? 'w' : '') + (sr.layers.roads?.visible ? 'r' : '')).join('/') || '') +
        (region.subRegions?.map(sr=>sr.airfieldViewId ? sr.id+sr.lod :
          sr.layers.buildingsLow?.id || sr.layers.buildingsMid?.id || '').join(',') || '');
      if (revision !== lastSurfaces) {
        region.group.updateMatrixWorld(true);
        lastSurfaces = revision;
        surfaceVersion++;
        plugins?.surfacesChanged();
      }
    },
  };
  let lastSurfaces = '';
  const cityCatalog = await client.loadCatalog().catch(() => null);
  const metroEntry = cityCatalog?.metros?.find((entry) => entry.id === regionId);
  if (metroEntry || regionId === SHANGHAI_METRO || regionId === CHONGQING_METRO) {
    region = await client.loadMetroCluster([], {
      ...loadOptions, clusterId: regionId, contextManifest: metroEntry?.manifest || 'metro.json',
    });
  } else if (regionId === HANGZHOU_METRO) {
    const ready = entryRegions(cityCatalog,regionId);
    region = await client.loadMetroCluster(ready?.length ? ready.map(r => r.id) : HANGZHOU_FOUR_DISTRICTS,
      { ...loadOptions, clusterId: regionId });
  } else {
    const ordered = entryRegions(cityCatalog,regionId);
    if (ordered.length) {
      region = await client.loadMetroCluster(ordered.map(r => r.id), {
        ...loadOptions, clusterId: regionId, worldAnchor: ordered[0].origin,
        clusterName: ordered[0].city || regionId.split('/').at(-1),
      });
    } else {
      region = await client.loadRegion(regionId, { ...loadOptions, progressive: false });
    }
  }
  scene.add(region.group);
  region.group.updateMatrixWorld(true);
  region.bindMainCamera?.(camera);
  region.setReflectorEnabled?.(fxMode === 'ultra');
  applyAtmosphere(initialTheme);

  const sampleSurfaceElevationAt = createSurfaceSampler(THREE, region);
  const fitStreet = regionId === HANGZHOU_METRO ? createStreetContact(THREE, region) : null;
  client.sampleRoadHeight = sampleSurfaceElevationAt;
  const overview = getOverview(region, sampleSurfaceElevationAt);
  Object.assign(orbit, overview, { target: overview.target.clone() });

  plugins = createPluginHost({
    scene, camera, canvas, orbit, region, overview, keys, reducedMotion, hooks, population, maxUniformBytes,
    loadTrafficGeometry:()=>client.loadTrafficGeometry(),
    sampleElevation: sampleSurfaceElevationAt, surfaceVersion: () => surfaceVersion,
  });
  await plugins.enable('map');
  // Leave the map interactive while the requested vehicle is in transit.
  // The plugin host cancels this activation if the user switches modes.
  if (initialMode !== 'map') void setMode(initialMode);

  hooks.onRegionReady?.(region, { backend: backendLabel, fxMode });

  // Off-screen & hidden-tab render suspension (`efficient-background-processing` guide)
  let rafId = 0;
  let isVisibleInViewport = true;
  let isTabVisible = document.visibilityState !== 'hidden';
  let loopRunning = false;
  let disposed = false;
  let streetRequested = false;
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

  function tick(now) {
    if (disposed || !loopRunning) return;
    rafId = requestAnimationFrame(tick);
    const realDelta = now - lastNow;
    const dt = Math.min(0.05, Math.max(0.001, realDelta * 0.001));
    lastNow = now;

    const allowMotion = !reducedMotion();
    region?.update(dt, allowMotion);
    if (fitStreet?.(plugins.active.followStreet ? plugins.active.focus : null, lastSurfaces)) {
      surfaceVersion++;
      plugins.surfacesChanged();
    }

    // Game controllers integrate fixed 1/120 s substeps. Don't slow
    // gravity down under 20 fps. The loop resets lastNow on tab resume.
    plugins.step(dt, now, Math.max(0,realDelta * 0.001));
    const controller = plugins.active;
    skyMesh.position.copy(camera.position);
    nightSkyDome.position.copy(camera.position);
    atmosphere.update(camera);
    if (naturalEnabled) natural.syncOrigin(region.group);

    // On-demand shadow frustum update: ONLY re-bake 2048x2048 shadow map when focus/span actually shifts!
    const focusPt = controller.focus;
    region.setViewCenter?.(controller.destination || focusPt, camera, now, canvas.height, !!controller.destination);
    const distanceSq = camera.position.distanceToSquared(focusPt);
    const dynamic = distanceSq < 70 ** 2 && controller.id !== 'map';
    // Nearby street life is optional. City overview never needs its models.
    if (!streetRequested && distanceSq < 130 ** 2 && population.enabled && !orbit.tactical) {
      streetRequested=true;
      import('../plugins/builtin/street.js').then(({createStreet})=>{
        if (!disposed) plugins.useSystem(createStreet);
      }).catch(error=>hooks.onPluginError?.({label:'population'},error));
    }
    if (controller !== lastController || !!controller.followStreet !== lastStreet) {
      lastController = controller;
      lastStreet = !!controller.followStreet;
      region.setStreetView?.(!!controller.followStreet);
      camera.near = dynamic ? 0.16 : 1.2;
      camera.updateProjectionMatrix();
      markShadowDirty();
    }
    // A moving character casts into a small, high-density shadow frustum.
    // The city overview keeps its static cache until the view/tiles change.
    sunLight.shadow.autoUpdate = dynamic;
    const dynSpan = dynamic ? 88 : clampNum(controller.shadowSpan || 510, 205, 2100);
    const moveThreshSq = dynSpan >= 480 ? 3600 : dynamic ? 16 : 256;
    if (focusPt.distanceToSquared(lastShadowFocus) > moveThreshSq || Math.abs(dynSpan - lastShadowSpan) > 36) {
      lastShadowFocus.copy(focusPt);
      lastShadowSpan = dynSpan;
      const dynSunDist = Math.max(950, dynSpan * 1.25);
      const texelM = (2.0 * dynSpan) / shadowRes;
      // Snap shadow target to world-space shadow texels to eliminate sub-texel shadow crawling during cruise/walk!
      const snapX = Math.round(focusPt.x / texelM) * texelM;
      const snapZ = Math.round(focusPt.z / texelM) * texelM;
      const snapY = Math.round(focusPt.y / texelM) * texelM;
      sunLight.shadow.normalBias = Math.max(0.022,texelM * 1.12);
      sunLight.shadow.camera.left = -dynSpan;
      sunLight.shadow.camera.right = dynSpan;
      sunLight.shadow.camera.top = dynSpan;
      sunLight.shadow.camera.bottom = -dynSpan;
      sunLight.shadow.camera.near = Math.max(25, dynSunDist - Math.max(520, dynSpan * 1.55));
      sunLight.shadow.camera.far = dynSunDist + dynSpan * 1.85;
      sunLight.shadow.bias = -Math.max(0.008,texelM * 0.26) /
        (sunLight.shadow.camera.far - sunLight.shadow.camera.near);
      sunLight.shadow.camera.updateProjectionMatrix();
      sunLight.target.position.set(snapX, snapY, snapZ);
      sunLight.position.set(
        snapX + sunDirection.x * dynSunDist,
        snapY + sunDirection.y * dynSunDist,
        snapZ + sunDirection.z * dynSunDist,
      );
      sunLight.target.updateMatrixWorld();
      sunLight.shadow.needsUpdate = true;
    }

    if (fxMode === 'ultra' && effects) {
      effects.render(camera.position.distanceTo(focusPt),controller,surfaceVersion);
    } else {
      renderer.render(scene, camera);
    }

    if (firstFrame) {
      firstFrame = false;
      performance.mark('theworld:interactive');
      hooks.onFirstFrame?.({lod:region.lod, target:initialLod});
      streamFrame = requestAnimationFrame(() => {
        if (!disposed) {
          region.beginStreaming?.();
          loadEffects();
        }
      });
    }
    if (lastHudTime) {
      fpsAccum += realDelta;
      fpsFrames++;
    }
    if (!lastHudTime || now - lastHudTime > 450) {
      const fps = fpsAccum > 0 ? Math.round(1000 * fpsFrames / fpsAccum) : null;
      fpsAccum = 0;
      fpsFrames = 0;
      lastHudTime = now;
      const gps = region.localToWgs84(camera.position.x, camera.position.y, camera.position.z);
      const focus = controller.focus;
      const focusGps = region.localToWgs84(focus.x, focus.y, focus.z);
      const stats = region.countVisibleStats();
      hooks.onTelemetry?.({
        backend: backendLabel,
        fxMode,
        fps,
        fov: camera.fov,
        lod: region.lod,
        pendingLod: region.pendingLod,
        mode: controller.id,
        lon: gps.lon,
        lat: gps.lat,
        focusLon: focusGps.lon,
        focusLat: focusGps.lat,
        altM: Math.max(0, Math.round(gps.altM)),
        speedKmh: Math.round(Math.abs(controller.speed || 0) * 3.6),
        triangles: stats.triangles,
        drawCalls: stats.drawCalls,
      });
    }
  }

  syncLoopState();

  return {
    get region() {
      return region;
    },
    get backend() {
      return backendLabel;
    },
    plugins,
    setMode,
    setAutoTour: plugins.setAuto,
    async setLod(lod) {
      if (!region) return;
      hooks.onLodChange?.(lod);
      await region.setLod(lod);
      natural.setLod(region.lod ?? lod);
      markShadowDirty();
    },
    setLook(look) {
      const next = look === 'natural';
      if (next === naturalEnabled) return;
      naturalEnabled = next;
      applyAtmosphere(currentTheme, true);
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
      loadEffects();
      if (effects) applyAtmosphere(currentTheme);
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
        airport.layers.airfield.updateWorldMatrix(true, true);
        const bounds = new THREE.Box3().setFromObject(airport.layers.airfield);
        if (bounds.isEmpty()) return;
        const size = bounds.getSize(new THREE.Vector3());
        // Keep both runway thresholds in frame in landscape and portrait.
        const turn = (size.z > size.x) === (camera.aspect >= 1);
        const width = turn ? size.z : size.x;
        const depth = turn ? size.x : size.z;
        const pitch = 1.08;
        const halfFov = THREE.MathUtils.degToRad(46 * 0.5);
        const fit = Math.max(width / camera.aspect, depth * Math.sin(pitch)) / (2 * Math.tan(halfFov));
        // Leave clearance for the wrapped controls on phone-sized viewports.
        const distance = (camera.aspect < 1 ? 1.27 : 1.16) * fit + depth * Math.cos(pitch) * 0.5;
        flyTo({ target: bounds.getCenter(new THREE.Vector3()), distance, yaw: turn ? Math.PI / 2 : 0, pitch });
        return;
      }
      if (!lm) return;
      region.prioritizeLandmark?.(landmarkId);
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
        // A tour can frame several buildings. Otherwise use the authored
        // facade width so a long stream cannot orbit into a neighbour.
        spanM: tours[region.id]?.landmarkSpansM?.[lm.id] ?? lm.focusSpanM,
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
      window.removeEventListener('blur', onBlur);
      cancelAnimationFrame(streamFrame);
      plugins.dispose();
      for (const rt of envCache.values()) rt.dispose();
      envCache.clear();
      effects?.dispose();
      atmosphere.dispose();
      pmremGenerator.dispose();
      region?.dispose();
      natural.dispose();
      renderer.dispose();
      client.materialAtlas?.dispose();
    },
  };
}
