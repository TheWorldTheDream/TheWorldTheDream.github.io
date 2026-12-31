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
import { TheWorldClient } from '../sdk/theworld-three.mjs';
import { buildStructuredHdrEnvScene } from '../sdk/theworld-tsl-shaders.mjs';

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

export async function mountWorldDemo(container, options = {}) {
  const regionId = options.regionId || 'asia/china/zhejiang/hangzhou/xiaoshan';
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
    cacheTag: 'v5',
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

  // 4. Physical Directional Sun/Moon Shadow Rig + Skylight Hemisphere Fill
  const hemiLight = new THREE.HemisphereLight(0xd8ecff, 0x1d2633, 0.88);
  scene.add(hemiLight);

  const sunDirection = new THREE.Vector3(0.52, 0.64, 0.56).normalize();
  const sunLight = new THREE.DirectionalLight(0xfff5e4, 2.9);
  sunLight.castShadow = true;
  sunLight.shadow.mapSize.width = 2048;
  sunLight.shadow.mapSize.height = 2048;
  sunLight.shadow.camera.near = 50;
  sunLight.shadow.camera.far = 2800;
  const shadowSpan = 720;
  sunLight.shadow.camera.left = -shadowSpan;
  sunLight.shadow.camera.right = shadowSpan;
  sunLight.shadow.camera.top = shadowSpan;
  sunLight.shadow.camera.bottom = -shadowSpan;
  sunLight.shadow.bias = -0.00035;
  sunLight.shadow.normalBias = 0.03;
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

  const aoLitColor = vec4(
    scenePassColor.rgb.mul(mix(float(1.0), aoTexNode.r, aoStrengthU)),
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

  // Shadow cache tracking
  const lastShadowFocus = new THREE.Vector3(1e9, 1e9, 1e9);
  let lastShadowSpan = -1;
  const markShadowDirty = () => {
    renderer.shadowMap.needsUpdate = true;
  };

  const orbit = {
    target: new THREE.Vector3(-1200, 30, -3200),
    yaw: -2.22,
    pitch: 0.23,
    distance: 1320,
    goalTarget: null,
    goalYaw: null,
    goalPitch: null,
    goalDist: null,
  };

  const player = {
    pos: new THREE.Vector3(0, 100, 0),
    yaw: 0,
    pitch: 0,
    lookYawOffset: 0,
    lookPitchOffset: 0,
    speed: 0,
    vy: 0,
    groundY: 6.0,
    stridePhase: 0,
  };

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
    if (theme === 'night') {
      skyMesh.visible = false;
      nightSkyDome.visible = true;
      setSunAnglesDeg(30, -130);
      scene.fog = new THREE.FogExp2(0x050e1d, 0.000058);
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
      skyMesh.visible = true;
      nightSkyDome.visible = false;
      skyMesh.turbidity.value = 2.85;
      skyMesh.rayleigh.value = 1.92;
      skyMesh.mieCoefficient.value = 0.0022;
      skyMesh.mieDirectionalG.value = 0.72;
      setSunAnglesDeg(16.5, -126);

      scene.fog = new THREE.FogExp2(0x1b2f4b, 0.000045);
      hemiLight.color.setHex(0x88bcff);
      hemiLight.groundColor.setHex(0x1a2333);
      hemiLight.intensity = 0.88;
      sunLight.color.setHex(0xffb46e);
      sunLight.intensity = 3.15;
      fillLight.color.setHex(0x5296ef);
      fillLight.intensity = 0.62;
      renderer.toneMappingExposure = 0.97;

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
      skyMesh.visible = true;
      nightSkyDome.visible = false;
      skyMesh.turbidity.value = 2.2;
      skyMesh.rayleigh.value = 1.28;
      skyMesh.mieCoefficient.value = 0.0032;
      skyMesh.mieDirectionalG.value = 0.76;
      setSunAnglesDeg(36, 134);

      scene.fog = new THREE.FogExp2(0xa6c6e2, 0.000038);
      hemiLight.color.setHex(0xe2f2ff);
      hemiLight.groundColor.setHex(0x2c343e);
      hemiLight.intensity = 0.92;
      sunLight.color.setHex(0xfff7e8);
      sunLight.intensity = 3.30;
      fillLight.color.setHex(0x7cb9ff);
      fillLight.intensity = 0.46;
      renderer.toneMappingExposure = 0.96;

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
        'ArrowUp',
        'ArrowDown',
        'ArrowLeft',
        'ArrowRight',
        'Space',
        'ShiftLeft',
        'ShiftRight',
      ].includes(k)
    ) {
      keys.add(k);
      if (currentMode !== 'map') {
        if (k === 'Space') e.preventDefault();
        if (currentMode === 'walk' && k === 'Space' && Math.abs(player.pos.y - player.groundY) < 0.12) {
          player.vy = 6.2;
        }
        if (autoTour) {
          autoTour = false;
          hooks.onAutoTourChange?.(false);
        }
      }
    }
  };
  const onKeyUp = (e) => keys.delete(e.code);
  window.addEventListener('keydown', onKeyDown);
  window.addEventListener('keyup', onKeyUp);

  function flyToWgs84(lon, lat, altM = 40, dist = 680, yaw = 0.55, pitch = 0.38) {
    if (!region) return;
    const p = region.wgs84ToLocal(lon, lat, altM);
    orbit.goalTarget = new THREE.Vector3(p.x, Math.max(8, p.y), p.z);
    orbit.goalDist = dist;
    orbit.goalYaw = yaw;
    orbit.goalPitch = pitch;
    if (currentMode !== 'map') setMode('map', { keepGoal: true });
  }

  function setMode(rawNextMode, opts = {}) {
    const nextMode = rawNextMode === 'rafting' ? 'cruise' : rawNextMode;
    currentMode = nextMode;
    tourTime = 0;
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
    const sp = region.manifest.spawnPoints || {};
    if (nextMode === 'map') {
      if (!opts.keepGoal) {
        // Frame Panoramic Riverfront Skyline: Qiantang River + 1.68km Cable-Stayed Bridge + Big/Small Lotus + 310m Hangzhou Gate + G20!
        const p = region.wgs84ToLocal(120.2252, 30.2314, 48);
        orbit.goalTarget = new THREE.Vector3(p.x, 48, p.z);
        orbit.goalDist = 1480;
        orbit.goalYaw = -2.18;
        orbit.goalPitch = 0.22;
      }
    } else if (nextMode === 'walk') {
      // GTA Third-Person Street Walk along the CBD Central Gateway Boulevard facing BOTH 310m Twin Towers & 60m Moon-Gate Arch!
      const p = region.wgs84ToLocal(120.2350, 30.2273, 6.1);
      player.groundY = 6.1;
      player.pos.set(p.x, 6.1, p.z);
      player.yaw = 0.72;
      player.pitch = 0.16;
      player.speed = 2.1;
    } else if (nextMode === 'cruise') {
      // Sightseeing River Cruise Liner sailing NE down the wide river channel toward Qiantang Cable-Stayed Bridge & Olympic Skyline!
      const p = region.wgs84ToLocal(120.2095, 30.2275, 4.15);
      player.pos.set(p.x, 4.15, p.z);
      player.yaw = -0.46;
      player.pitch = 0.05;
      player.lookYawOffset = -0.32; // Glance gently starboard toward the illuminated stadiums & twin towers!
      player.lookPitchOffset = 0.06;
      player.speed = 11.5;
    } else if (nextMode === 'drone') {
      const pt = sp.drone || { lon: 120.2225, lat: 30.2315, altM: 115 };
      const p = region.wgs84ToLocal(pt.lon, pt.lat, pt.altM);
      player.pos.set(p.x, p.y, p.z);
      player.yaw = -0.85;
      player.pitch = -0.06;
      player.speed = 68;
    } else if (nextMode === 'drive') {
      const pt = sp.drive || { lon: 120.2598, lat: 30.1830, altM: 6.8 };
      const p = region.wgs84ToLocal(pt.lon, pt.lat, 6.8);
      player.pos.set(p.x, 6.8, p.z);
      player.yaw = 0;
      player.pitch = 0.04;
      player.speed = 28;
    }
    markShadowDirty();
    hooks.onModeChange?.(nextMode);
  }

  // Load region & bind layer-masked reflector camera + atmosphere
  region = await client.loadRegion(regionId, {
    lod: initialLod,
    theme: initialTheme,
    lightMode: initialLightMode,
    onProgress: hooks.onProgress,
  });
  scene.add(region.group);
  region.bindMainCamera?.(camera);
  applyAtmosphere(initialTheme);

  const initCenter = region.wgs84ToLocal(120.2252, 30.2314, 48);
  orbit.target.set(initCenter.x, 48, initCenter.z);
  orbit.yaw = -2.18;
  orbit.pitch = 0.22;
  orbit.distance = 1480;

  if (initialMode !== 'map') {
    setMode(initialMode);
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

    if (currentMode === 'walk') {
      // Stroll smoothly along the CBD Central Gateway Avenue facing BOTH 310m Twin Towers & Moon-Gate Arch!
      const pStart = region.wgs84ToLocal(120.2354, 30.2269, 6.1);
      const pEnd = region.wgs84ToLocal(120.2333, 30.2290, 6.1);
      const u = 0.5 - 0.5 * Math.cos(tourTime * 0.085);
      const nx = lerp(pStart.x, pEnd.x, u);
      const nz = lerp(pStart.z, pEnd.z, u);
      const dirSgn = Math.sin(tourTime * 0.085) >= 0 ? 1 : -1;
      const dx = (pEnd.x - pStart.x) * dirSgn;
      const dz = (pEnd.z - pStart.z) * dirSgn;
      player.yaw = Math.atan2(-dx, -dz);
      player.pitch = 0.18 + Math.sin(tourTime * 0.25) * 0.04;
      player.pos.set(nx, 6.1, nz);
      player.speed = 2.2;
    } else if (currentMode === 'cruise') {
      // Sail smoothly along the 14km deep-water river navigation channel right under Qiantang Bridge's 490m main span & past Olympic Skyline!
      const pA = region.wgs84ToLocal(120.2055, 30.2210, 4.15);
      const pB = region.wgs84ToLocal(120.2195, 30.2415, 4.15);
      const u = (tourTime * 0.018) % 1.0;
      const nx = lerp(pA.x, pB.x, u);
      const nz = lerp(pA.z, pB.z, u);
      const dx = pB.x - pA.x;
      const dz = pB.z - pA.z;
      player.yaw = Math.atan2(-dx, -dz);
      player.pos.set(nx, 4.15 + Math.sin(tourTime * 1.4) * 0.12, nz);
      player.speed = 12.5;
    } else if (currentMode === 'drone') {
      // Acro FPV figure-8 threading Hangzhou Gate, Big Lotus, and Qiantang Bridge!
      const center = region.wgs84ToLocal(120.2265, 30.2312, 0);
      const t = tourTime * 0.20;
      const nx = center.x + Math.cos(t) * 980;
      const nz = center.z + Math.sin(t * 2.0) * 520;
      const ny = 96 + Math.sin(t * 1.5) * 44;
      const dx = nx - player.pos.x;
      const dz = nz - player.pos.z;
      player.yaw = Math.atan2(-dx, -dz);
      player.pitch = clampNum((ny - player.pos.y) * 0.035, -0.28, 0.24);
      player.pos.set(nx, ny, nz);
      player.speed = Math.hypot(dx, dz) / Math.max(0.001, dt);
    } else if (currentMode === 'drive') {
      // Cruise across the 1,680m Qiantang Double-Deck Cable-Stayed Bridge highway deck!
      const bCenter = region.wgs84ToLocal(120.20920, 30.22680, 25.1);
      const yawR = THREE.MathUtils.degToRad(64);
      const sy = Math.sin(yawR);
      const cy = Math.cos(yawR);
      const zLoc = -760 + ((tourTime * 32) % 1520);
      const laneOff = 4.2;
      player.pos.set(bCenter.x + zLoc * sy + cy * laneOff, 25.1, bCenter.z + zLoc * cy - sy * laneOff);
      player.yaw = Math.atan2(-sy, -cy);
      player.speed = 32;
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
    player.pos.addScaledVector(forward, player.speed * dt);

    if (currentMode === 'drone') {
      if (keys.has('Space')) player.pos.y += 58 * dt;
      if (sprinting) player.pos.y -= 58 * dt;
      player.pos.y = clampNum(player.pos.y, 14, 950);
    } else if (currentMode === 'drive') {
      if (keys.has('KeyQ')) player.pos.addScaledVector(right, -25 * dt);
    } else if (currentMode === 'cruise') {
      player.pos.y = 4.15 + Math.sin(performance.now() * 0.0016) * 0.12;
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
        if (orbit.target.distanceTo(orbit.goalTarget) < 1.8) orbit.goalTarget = null;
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
        const look = player.pos
          .clone()
          .addScaledVector(back, -28)
          .add(new THREE.Vector3(0, 1.8 + Math.tan(player.pitch) * 24, 0));
        camera.lookAt(look);
      } else if (currentMode === 'cruise') {
        // Gentle luxury liner pitch/roll on river swell + 3rd-Deck Forward Observation Promenade Camera!
        cruiseShipRig.rotation.z = Math.sin(now * 0.0011) * 0.012;
        cruiseShipRig.rotation.x = Math.cos(now * 0.0014) * 0.008;
        if (cruiseShipRig.userData.radar) {
          cruiseShipRig.userData.radar.rotation.y += dt * 2.4;
        }
        // Stand on Deck 3 Open-Air Foredeck (y = +9.4m, 11m forward toward the sculpted bow railing!)
        camera.position
          .copy(player.pos)
          .addScaledVector(back, -11.0)
          .add(new THREE.Vector3(0, 9.4, 0));
        const totalYaw = player.yaw + player.lookYawOffset;
        const lookDir = new THREE.Vector3(-Math.sin(totalYaw), Math.sin(player.pitch + player.lookPitchOffset), -Math.cos(totalYaw));
        camera.lookAt(camera.position.clone().addScaledVector(lookDir, 180));
      } else if (currentMode === 'drone') {
        droneRig.userData.rotors?.forEach((r) => {
          r.rotation.y += dt * 34;
        });
        droneRig.rotation.x = clampNum(-player.speed * 0.0035, -0.32, 0.25);
        camera.position.copy(player.pos).addScaledVector(back, 24).add(new THREE.Vector3(0, 8.5, 0));
        const look = player.pos
          .clone()
          .addScaledVector(back, -140)
          .add(new THREE.Vector3(0, player.pitch * 65 - 4, 0));
        camera.lookAt(look);
      } else if (currentMode === 'drive') {
        camera.position.copy(player.pos).addScaledVector(back, 13.5).add(new THREE.Vector3(0, 4.4, 0));
        const look = player.pos.clone().addScaledVector(back, -90).add(new THREE.Vector3(0, 2.5, 0));
        camera.lookAt(look);
      }
    }

    skyMesh.position.copy(camera.position);
    nightSkyDome.position.copy(camera.position);

    // On-demand shadow frustum update: ONLY re-bake 2048x2048 shadow map when focus/span actually shifts!
    const focusPt = currentMode === 'map' ? orbit.target : player.pos;
    const dynSpan = clampNum(
      currentMode === 'walk' ? 280 : currentMode === 'drive' ? 380 : (currentMode === 'map' ? orbit.distance : 620) * 0.82,
      260,
      2100,
    );
    if (focusPt.distanceToSquared(lastShadowFocus) > 256 || Math.abs(dynSpan - lastShadowSpan) > 36) {
      lastShadowFocus.copy(focusPt);
      lastShadowSpan = dynSpan;
      sunLight.shadow.camera.left = -dynSpan;
      sunLight.shadow.camera.right = dynSpan;
      sunLight.shadow.camera.top = dynSpan;
      sunLight.shadow.camera.bottom = -dynSpan;
      sunLight.shadow.camera.far = Math.max(2600, dynSpan * 3.2);
      sunLight.shadow.camera.updateProjectionMatrix();
      const dynSunDist = Math.max(950, dynSpan * 1.25);
      sunLight.target.position.set(focusPt.x, 0, focusPt.z);
      sunLight.position.set(
        focusPt.x + sunDirection.x * dynSunDist,
        Math.max(120, sunDirection.y * dynSunDist),
        focusPt.z + sunDirection.z * dynSunDist,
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
      const stats = region.countVisibleStats();
      hooks.onTelemetry?.({
        backend: backendLabel,
        fxMode,
        fps,
        lod: region.lod,
        mode: currentMode,
        lon: gps.lon,
        lat: gps.lat,
        altM: Math.max(0, Math.round(gps.altM)),
        speedKmh: currentMode === 'map' ? 0 : Math.round(Math.abs(player.speed) * 3.6),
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
    flyToLandmark(landmarkId) {
      const lm = region?.landmarks?.find((l) => l.id === landmarkId);
      if (!lm) return;
      const preset = {
        'qiantang-bridge': [1150, -2.35, 0.24],
        'hangzhou-gate': [680, -2.35, 0.21],
        'olympic-big-lotus': [460, -2.18, 0.29],
        'hangzhou-intl-expo': [440, -2.28, 0.26],
        'olympic-small-lotus': [280, -2.15, 0.29],
        'xiaoshan-civic-center': [285, 0.24, 0.25],
        'xianghu-water-gate': [210, -2.20, 0.22],
      }[lm.id] || [460, -0.52, 0.28];
      const focusAlt = lm.id === 'hangzhou-gate' ? 116 : (lm.heightM || 40) * 0.38;
      flyToWgs84(lm.lon, lm.lat, focusAlt, preset[0], preset[1], preset[2]);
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
  // Sightseeing teak lounge benches on the foredeck
  for (const bx of [-2.8, 2.8]) {
    const bench = new THREE.Mesh(new THREE.BoxGeometry(2.1, 0.48, 1.1), teakDeck);
    bench.position.set(bx, 8.98, -16.2);
    g.add(bench);
  }
  // Forward jackstaff mast + navigation beacons + rotating radar scanner
  const bowMast = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.08, 3.6, 8), steelRail);
  bowMast.position.set(0, 10.4, -26.2);
  const bowBeacon = new THREE.Mesh(
    new THREE.SphereGeometry(0.16, 8, 8),
    new THREE.MeshBasicMaterial({ color: 0x38bdf8 }),
  );
  bowBeacon.position.set(0, 12.25, -26.2);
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
