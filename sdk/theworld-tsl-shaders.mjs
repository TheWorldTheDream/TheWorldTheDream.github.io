/**
 * TheWorld Physically-Based TSL (Three.js Shading Language) Shader Suite (`sdk/theworld-tsl-shaders.mjs`)
 *
 * Compiles natively to WGSL on WebGPU (`WebGPURenderer`) and GLSL 300 es on WebGL2 fallback:
 *  1. Real-Time Planar Mirror Reflection + 4-Octave Wave Perturbation + Schlick Fresnel Water Shader
 *  2. World-Space Multi-Biome Procedural Terrain Shader (Urban Asphalt/Plaza Grid, Park Grass, Mountain Rock, Wet Shoreline)
 *  3. High-Dynamic-Range Volumetric Cloud & City Horizon Environment Scene for PMREM Glass/Metal IBL
 *  4. Physical Architectural Low-E Clearcoat Glass & Relief Enhancement
 */

import * as TSL from '../vendor/three/three.tsl.js';

const {
  Fn,
  float,
  vec2,
  vec3,
  vec4,
  uniform,
  texture,
  reflector,
  positionWorld,
  normalWorld,
  cameraPosition,
  vertexColor,
  time,
  sin,
  cos,
  fract,
  floor,
  abs,
  min,
  max,
  clamp,
  mix,
  smoothstep,
  pow,
  dot,
  length,
  normalize,
  reflect,
} = TSL;

/* ==================== 1. Procedural Hash & Value Noise in TSL ==================== */
const hash21 = Fn(([p]) => {
  const q = fract(p.mul(vec2(123.34, 456.21)));
  const d = dot(q, q.add(45.32));
  return fract(q.x.add(d).mul(q.y.add(d)));
});

const valueNoise2D = Fn(([p]) => {
  const i = floor(p);
  const f = fract(p);
  const u = f.mul(f).mul(float(3.0).sub(f.mul(2.0)));

  const a = hash21(i);
  const b = hash21(i.add(vec2(1.0, 0.0)));
  const c = hash21(i.add(vec2(0.0, 1.0)));
  const d = hash21(i.add(vec2(1.0, 1.0)));

  return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
});

const fbm2D = Fn(([p]) => {
  const v1 = valueNoise2D(p).mul(0.55);
  const v2 = valueNoise2D(p.mul(2.13).add(vec2(17.1, 31.7))).mul(0.28);
  const v3 = valueNoise2D(p.mul(4.47).add(vec2(53.3, 11.9))).mul(0.17);
  return v1.add(v2).add(v3);
});

/* ==================== 2. Real-Time Planar Reflection + Fresnel Wave Water ==================== */
export function createReflectiveWaterRig(THREE, waterNormalTex, options = {}) {
  const natural = options.natural;
  const sunDirUniform = uniform(new THREE.Vector3(0.45, 0.72, 0.35).normalize());
  const sunColorUniform = uniform(new THREE.Color(0xfff5e4));
  const deepWaterUniform = uniform(new THREE.Color(0x062438));
  const shallowWaterUniform = uniform(new THREE.Color(0x0d445c));
  const nightGlowUniform = uniform(0.0);
  const waveStrengthUniform = uniform(0.24);
  const referenceYUniform = uniform(options.waterLevelM ?? 4.15);
  const reflectionStrengthUniform = uniform(1.0);

  const mirror = reflector({
    resolutionScale: options.resolutionScale ?? 0.45,
    bounces: false,
    generateMipmaps: true,
  });
  // ReflectorBaseNode transforms local (0, 0, +1) by target.matrixWorld to compute plane normal.
  // Planar reflection is valid only on nearly horizontal facets at this stage.
  mirror.target.name = 'theworld-water-reflector-plane';
  mirror.target.rotation.x = -Math.PI / 2;
  mirror.target.position.set(0, referenceYUniform.value, 0);

  const normalTexNode = texture(waterNormalTex);
  const windSlopes = natural ? texture(natural.waterTexture()) : null;
  const waterPos = natural ? positionWorld.sub(natural.origin.mul(natural.active)) : positionWorld;
  const waterXZ = waterPos.xz;
  const currents = fbm2D(waterXZ.div(65.0)).toVar();
  const ripplePixel = TSL.fwidth(waterXZ);
  const footprint = max(ripplePixel.x,ripplePixel.y);
  const sampleWaveNormal = Fn(([xz]) => {
    const t = time.mul(0.65);
    const original = () => {
      const uv0 = xz.div(34.0).add(vec2(t.div(18.0), t.div(27.0)));
      const uv1 = xz.div(15.5).sub(vec2(t.div(-14.0), t.div(21.0)));
      const uv2 = xz.div(6.8).add(vec2(t.div(11.0), t.div(-13.0)));
      const uv3 = xz.div(2.7).sub(vec2(t.div(9.0), t.div(12.0)));
      const normal = uv => normalTexNode.sample(uv).rg.mul(2.0).sub(1.0);
      return normal(uv0).mul(0.34).add(normal(uv1).mul(0.30))
        .add(normal(uv2).mul(0.22)).add(normal(uv3).mul(0.14));
    };
    let blended;
    if (natural) {
      blended = vec2(0).toVar();
      // Only a uniform branch. Native texture gradients remain available.
      TSL.If(natural.active.greaterThan(0),()=>{
        const wind = vec2(xz.x.mul(.885).add(xz.y.mul(.466)), xz.y.mul(.885).sub(xz.x.mul(.466)));
        const crossed = vec2(xz.x.mul(.764).sub(xz.y.mul(.645)),xz.x.mul(.645).add(xz.y.mul(.764)));
        const swell = windSlopes.sample(wind.div(68).sub(vec2(t.div(46),t.div(135)))).rg.mul(2).sub(1);
        const chop = windSlopes.sample(crossed.div(19.3).add(swell.yx.mul(.023))
          .sub(vec2(t.div(19),t.div(-74)))).rg.mul(2).sub(1);
        const ripple = normalTexNode.sample(xz.div(13).add(swell.mul(.08))
          .sub(vec2(t.div(24),t.div(51)))).rg.mul(2).sub(1);
        // Rotate the local slope vectors back into city space.
        const a=vec2(swell.x.mul(.885).sub(swell.y.mul(.466)),swell.x.mul(.466).add(swell.y.mul(.885)));
        const b=vec2(chop.x.mul(.764).add(chop.y.mul(.645)),chop.y.mul(.764).sub(chop.x.mul(.645)));
        const fine = smoothstep(.06,.44,footprint).oneMinus().mul(natural.detail);
        const reach = smoothstep(3.4,14.8,footprint).oneMinus();
        blended.assign(a.mul(.31).add(b.mul(.36)).add(ripple.mul(.21).mul(fine))
          .mul(currents.mul(.86).add(.75)).mul(reach));
      }).Else(()=>{blended.assign(original());});
    } else blended = original();
    return vec3(blended.x.mul(waveStrengthUniform), float(0.0), blended.y.mul(waveStrengthUniform));
  });

  // Diffuse water-body scattering receives scene lights and shadows. The
  // explicit Fresnel reflection below supplies the complete specular term;
  // a second PBR specular lobe would amplify the HDR sun and overexpose water.
  const mat = new THREE.MeshLambertNodeMaterial({
    transparent: false,
    depthWrite: true,
    depthTest: true,
    opacity: 1,
    polygonOffset: true,
    // Preserve a small frontward bias at sub-decimetre shoreline separation.
    // Moving water behind the surveyed bed hides entire reaches at a far camera.
    polygonOffsetFactor: -1,
    polygonOffsetUnits: -1,
  });

  // The optional MRT pass can distinguish water without another attachment.
  mat.isTheWorldWater = true;
  const surfaceN = normalize(normalWorld.y.lessThan(0).select(normalWorld.negate(), normalWorld));
  // Real sloping facets supply the base normal; small wind ripples add detail without flattening them.
  const phase = natural ? vec2(currents.sub(.5), valueNoise2D(waterXZ.div(18.3)).sub(.5))
    .mul(vec2(19.4,8.7)).mul(natural.active) : vec2(0);
  const rippleN = sampleWaveNormal(waterXZ.add(phase));
  const waveN = normalize(surfaceN.add(rippleN));
  const toEye = cameraPosition.sub(positionWorld);
  const eyeDist = max(float(1.0), length(toEye));
  const viewDir = normalize(toEye);

  // Distance-attenuated fine river-ripple UV distortion (sharp vertical reflection trails without blotchy ocean swells)
  let uvDistort = rippleN.xz.mul(float(0.005).add(min(float(0.012), float(0.35).div(eyeDist))));
  if (natural) {
    // A slope along the sight line breaks up vertical reflections most.
    // Keep the horizon and the banks stable at grazing angles.
    const across = dot(rippleN.xz,vec2(viewDir.z,viewDir.x.negate()));
    const along = dot(rippleN.xz,viewDir.xz);
    const offset = vec2(across.mul(.049),along.mul(.198)).mul(smoothstep(.006,.075,viewDir.y));
    uvDistort = mix(uvDistort,offset,natural.active);
    mirror.biasNode = natural.active.mul(float(.62).add(smoothstep(80,1200,eyeDist).mul(1.26)));
  }
  mirror.uvNode = mirror.uvNode.add(uvDistort);

  const NdotV = clamp(dot(viewDir, waveN), 0.0, 1.0);
  // The air-water interface reflects about 2% at normal incidence and rises toward grazing angles.
  const fresnel = clamp(float(0.022).add(float(0.978).mul(pow(float(1.0).sub(NdotV), 5.0))), 0.022, 1.0);

  // Diffuse subsurface Beer-Lambert river scatter (receives scene lights & building shadows naturally)
  mat.colorNode = Fn(() => {
    const depthTone = natural ? mix(currents,currents.mul(.90).add(.05),natural.active) : currents;
    const bodyCol = mix(
      deepWaterUniform,
      shallowWaterUniform,
      clamp(depthTone.mul(0.8).add(float(1.0).sub(NdotV).mul(0.35)), 0.0, 1.0),
    );
    const scatter = natural ? mix(bodyCol,bodyCol.mul(vec3(1.21,1.09,.91))
      .add(bodyCol.g.mul(vec3(.18,.026,.03))),natural.active) : bodyCol;
    return scatter.mul(float(1.0).sub(fresnel));
  })();

  // Air-water surface Fresnel mirror radiance + multi-altitude 3D sky/horizon reflection + solar/lunar glints
  mat.emissiveNode = Fn(() => {
    const reflDir = reflect(viewDir.negate(), waveN);
    const reflSun = reflect(sunDirUniform.negate(), waveN);
    const specTight = pow(max(dot(viewDir, reflSun), 0.0), 160.0).mul(0.16);
    const specBroad = pow(max(dot(viewDir, reflSun), 0.0), 34.0).mul(0.023);
    const sunGlitter = sunColorUniform.mul(specTight.add(specBroad))
      .mul(Math.min(1, options.glintGain ?? 1)).mul(mix(1.0, 0.12, nightGlowUniform));

    // Planar reflector is exact near its reference stage; sloped upstream/downstream reaches & elevated lakes/reservoirs
    // smoothly blend into true 3D normal-reflected sky/horizon/city-glow radiance (zero horizontal plane clipping!).
    const elevDiff = abs(waterPos.y.sub(referenceYUniform));
    const planarWeight = float(1.0).sub(smoothstep(float(0.12), float(0.5), elevDiff))
      .mul(smoothstep(float(0.998), float(0.99995), surfaceN.y)).mul(reflectionStrengthUniform);

    const skyElev = clamp(reflDir.y, 0.0, 1.0);
    const horizonBand = pow(float(1.0).sub(skyElev), 3.4);
    const daySkyZenith = mix(vec3(0.16, 0.36, 0.64), vec3(0.03, 0.08, 0.17), nightGlowUniform);
    const daySkyHorizon = mix(
      sunColorUniform.mul(0.62).add(vec3(0.18, 0.28, 0.38)),
      vec3(0.12, 0.26, 0.44).add(vec3(0.18, 0.13, 0.07).mul(horizonBand)),
      nightGlowUniform,
    );
    let envReflRgb = mix(daySkyHorizon, daySkyZenith, pow(skyElev, 0.55));
    let coverage = planarWeight;
    if (natural) {
      const altitude = float(1).sub(pow(skyElev.oneMinus(),4.2)).pow(.65);
      const sky = mix(natural.horizon,natural.zenith,altitude).toVar();
      if (natural.reflectedClouds) {
        TSL.If(natural.active.greaterThan(0).and(natural.detail.greaterThan(0)).and(nightGlowUniform.lessThan(1)),()=>{
          sky.assign(natural.reflectedClouds(reflDir,skyElev,sky));
        });
      }
      envReflRgb = mix(envReflRgb,sky,natural.active.mul(.77));
      coverage = planarWeight.mul(natural.active.mul(currents.mul(.14).sub(.31)).add(1));
    }

    const planarRgb = clamp(mirror.rgb, vec3(0.0), vec3(1.0)).mul(float(0.88).add(nightGlowUniform.mul(0.12)));
    const reflRgb = mix(envReflRgb, planarRgb, coverage);
    return reflRgb.mul(fresnel).add(sunGlitter);
  })();

  return {
    material: mat,
    target: mirror.target,
    mirror,
    setReferenceLevel(level, localLevel = level) {
      if (!Number.isFinite(level)) return;
      referenceYUniform.value = level;
      mirror.target.position.y = localLevel;
    },
    setEnabled(enabled, resolutionScale = options.resolutionScale ?? 0.45) {
      reflectionStrengthUniform.value = enabled ? 1.0 : 0.0;
      mirror.reflector.resolutionScale = resolutionScale;
      mirror.reflector.updateBeforeType = enabled ? TSL.NodeUpdateType.FRAME : TSL.NodeUpdateType.NONE;
    },
    uniforms: {
      sunDir: sunDirUniform,
      sunColor: sunColorUniform,
      deepWater: deepWaterUniform,
      shallowWater: shallowWaterUniform,
      nightGlow: nightGlowUniform,
      waveStrength: waveStrengthUniform,
    },
  };
}

/* ==================== 3. World-Space Multi-Biome Terrain Detail Shader ==================== */
export function createDetailedTerrainMaterial(THREE, waterLevelM = 4.15, natural) {
  const nightBounceUniform = uniform(0.0);

  const mat = new THREE.MeshStandardNodeMaterial({
    metalness: 0.03,
    roughness: 0.88,
  });

  const terrainPos = natural ? positionWorld.sub(natural.origin.mul(natural.active)) : positionWorld;
  const xz = terrainPos.xz;
  const altY = terrainPos.y;
  const vCol = vertexColor();

  // Detect lush vegetation hills & actual riverbank/lakefront shoreline from biome vertex color (no flat sea-level threshold!)
  const greenExcess = clamp(vCol.g.sub(vCol.b).mul(7.5), 0.0, 1.0);
  const blueShoreMask = clamp(vCol.b.sub(vCol.r).sub(0.065).mul(9.5), 0.0, 1.0);
  const hillMask = clamp(smoothstep(float(15.0), float(38.0), altY).add(greenExcess.mul(0.75)), 0.0, 1.0);
  const urbanMask = float(1.0).sub(hillMask);
  const slopeSteep = clamp(float(1.0).sub(normalWorld.y).mul(3.2), 0.0, 1.0);

  // Multi-scale organic procedural noise fields (ZERO artificial graph-paper grid lines!)
  const macroNoise = fbm2D(xz.div(220.0));
  const midNoise = fbm2D(xz.div(34.0));
  const detailNoise = fbm2D(xz.div(7.5));
  const fineGrain = valueNoise2D(xz.div(1.9));
  // Reuse the terrain's own fields and biome weights. No changes to the
  // shoreline, vegetation mask, elevations or textures. Filter subpixel grain.
  const pixels = TSL.fwidth(xz);
  const urbanWeight = natural ? natural.strength.mul(urbanMask).mul(blueShoreMask.oneMinus()) : float(0);
  const pixel = max(pixels.x,pixels.y);
  const paving = natural ? natural.aggregate(xz,pixel,vec2(detailNoise,midNoise),
    urbanWeight.mul(greenExcess.oneMinus())).toVar() : float(0);

  mat.colorNode = Fn(() => {
    // Natural satellite-matched urban ground: mottled dark slate concrete, warm earth plazas & lush riverside park lawns
    const urbanSlate = vec3(0.135, 0.148, 0.165);
    const urbanWarm = vec3(0.178, 0.182, 0.188);
    const parkLawn = vec3(0.088, 0.182, 0.106);

    // Blend WorldCover green park weight + organic macro park patches
    const parkWeight = clamp(greenExcess.mul(0.85).add(smoothstep(float(0.58), float(0.82), macroNoise).mul(0.45)), 0.0, 1.0);
    const urbanBase = mix(urbanSlate, urbanWarm, smoothstep(float(0.30), float(0.72), midNoise));
    let urbanNatural = mix(urbanBase, parkLawn, parkWeight)
      .mul(float(0.88).add(detailNoise.mul(0.16)).add(fineGrain.mul(0.08)));
    if (natural) {
      const fine = smoothstep(.29,1.8,pixel).oneMinus().mul(natural.detail);
      const tint = macroNoise.sub(.5).mul(vec3(.21,.063,-.145)).add(vec3(.041,.012,-.022));
      const variation = detailNoise.sub(.5).mul(.145).add(fineGrain.sub(.5).mul(.10)).mul(fine);
      const diffuse = urbanBase.mul(tint.add(1)).mul(variation.add(1));
      urbanNatural = mix(urbanNatural,diffuse,urbanWeight.mul(parkWeight.oneMinus()))
        .mul(paving.mul(parkWeight.oneMinus()).add(1));
    }

    // Natural Xianghu mountain forest canopy + rock outcrops on steep ridges
    const forestDeep = vec3(0.062, 0.148, 0.082);
    const forestSun = vec3(0.128, 0.238, 0.118);
    const cliffRock = vec3(0.23, 0.22, 0.20);
    const forestCol = mix(forestDeep, forestSun, clamp(midNoise.mul(0.70).add(detailNoise.mul(0.35)), 0.0, 1.0));
    const hillDetailed = mix(forestCol, cliffRock, slopeSteep);

    const combined = mix(urbanNatural, hillDetailed, hillMask);

    // Wet shoreline darkening strictly along mapped river/lake banks at any altitude (never darkens dry low plains!)
    return combined.mul(float(1.0).sub(blueShoreMask.mul(0.36)));
  })();

  // Wet banks & smooth plazas reflect subtle skylight; park lawns & forests stay matte
  mat.roughnessNode = Fn(() => {
    const baseRough = mix(float(0.82).sub(detailNoise.mul(0.10)), float(0.94), hillMask);
    return clamp(baseRough.sub(blueShoreMask.mul(0.46)).add(fineGrain.sub(0.5).mul(0.06))
      .add(urbanWeight.mul(midNoise.sub(.44)).mul(.16)).add(paving.mul(.34)), 0.18, 0.98);
  })();

  // Keep the legacy field in Original. Terrain noise does not identify
  // streetlights: in Natural let road and building lights provide the local
  // contrast and use only a faint, low-frequency urban fill on the ground.
  mat.emissiveNode = Fn(() => {
    const legacy = smoothstep(float(0.42), float(0.78), midNoise).mul(0.22);
    const fill = macroNoise.mul(.012).add(.016).mul(blueShoreMask.oneMinus())
      .mul(greenExcess.mul(.8).oneMinus());
    const glow = natural ? mix(legacy,fill,natural.active) : legacy;
    return vec3(0.22, 0.15, 0.08).mul(urbanMask).mul(glow).mul(nightBounceUniform);
  })();

  return {
    material: mat,
    uniforms: {
      nightBounce: nightBounceUniform,
    },
  };
}

/* ==================== 4. Structured HDR Sky + Cloud + Horizon IBL Scene ==================== */
export function buildStructuredHdrEnvScene(THREE, palette) {
  const envScene = new THREE.Scene();

  // Procedural Canvas Equirectangular Sky + Lit Cumulus Clouds + Sun Specular + City Horizon Bounce
  const w = 512;
  const h = 256;
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');

  // Sky zenith -> horizon -> ground bounce vertical gradient
  const grad = ctx.createLinearGradient(0, 0, 0, h);
  grad.addColorStop(0.0, palette.zenith);
  grad.addColorStop(0.44, palette.midSky);
  grad.addColorStop(0.51, palette.horizon);
  grad.addColorStop(0.55, palette.horizonGlow);
  grad.addColorStop(0.72, palette.groundMid);
  grad.addColorStop(1.0, palette.groundNadir);
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, w, h);

  // Crisp cloud deck bands & lit cumulus silhouettes so glass curtain walls show realistic sky structure!
  ctx.save();
  for (let i = 0; i < 42; i++) {
    const cx = ((i * 97.3) % w);
    const cy = h * (0.20 + ((i * 37) % 100) / 380);
    const rx = 26 + ((i * 19) % 58);
    const ry = 6 + ((i * 11) % 14);
    const cGrad = ctx.createRadialGradient(cx, cy - ry * 0.3, 2, cx, cy, rx);
    cGrad.addColorStop(0.0, palette.cloudBright);
    cGrad.addColorStop(0.55, palette.cloudMid);
    cGrad.addColorStop(1.0, 'rgba(255,255,255,0)');
    ctx.fillStyle = cGrad;
    ctx.beginPath();
    ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
    ctx.fill();
  }

  // City horizon architectural reflection bands (crucial for nighttime & dusk metallic/glass Fresnel!)
  for (let i = 0; i < 64; i++) {
    const bx = (i / 64) * w;
    const bw = 4 + (i % 5) * 2;
    const bh = 6 + ((i * 23) % 24);
    ctx.fillStyle = i % 3 === 0 ? palette.cityAccentA : palette.cityAccentB;
    ctx.fillRect(bx, h * 0.51 - bh * 0.4, bw, bh);
  }
  ctx.restore();

  const envTex = new THREE.CanvasTexture(canvas);
  envTex.colorSpace = THREE.SRGBColorSpace;

  const dome = new THREE.Mesh(
    new THREE.SphereGeometry(80, 32, 20),
    new THREE.MeshBasicMaterial({ map: envTex, side: THREE.BackSide }),
  );
  envScene.add(dome);

  // High-intensity HDR Solar / Lunar Specular Emitter Disc
  const sunDisc = new THREE.Mesh(
    new THREE.SphereGeometry(5.5, 16, 12),
    new THREE.MeshBasicMaterial({ color: new THREE.Color(palette.sunHex).multiplyScalar(palette.sunBoost) }),
  );
  sunDisc.position.copy(palette.sunDir).multiplyScalar(62);
  envScene.add(sunDisc);

  return { envScene, dispose: () => envTex.dispose() };
}
