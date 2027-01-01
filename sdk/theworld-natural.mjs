// Opt-in shading of known, static city surfaces. No geometry attributes, IDs,
// per-object uniforms, source texture edits or screen-space history required.
import { NormalBlending, SRGBColorSpace, NoColorSpace } from '../vendor/three/three.webgpu.js';
import { Fn, If, float, vec2, vec3, vec4, uniform, renderGroup, texture, diffuseColor, materialReference, materialRoughness,
  materialClearcoat, materialClearcoatRoughness,
  positionWorld, cameraPosition, distance, max, fwidth, log2, smoothstep } from '../vendor/three/three.tsl.js';

// Explicit catalogue IDs only. In particular, façade LEDs, ground markings,
// aerial imagery, airport guidance and arbitrary plugin shaders aren't PBR walls.
const finishes = new Map(Object.entries({
  mat_asphalt_road_lanes: 'asphalt',
  mat_stone_granite_plaza: 'paving', mat_granite_paving_plaza: 'paving',
  mat_concrete_architectural: 'mineral', mat_stone_travertine_warm: 'mineral',
  mat_facade_brick_academic: 'mineral', mat_facade_jiangnan_whitewall: 'mineral',
  mat_facade_office_stone: 'wall', mat_facade_residential_balcony: 'wall',
  mat_facade_residential_modern: 'wall', mat_facade_residential_warm: 'wall',
  mat_facade_retail_podium: 'wall', mat_roof_clay_tile_jiangnan: 'wall',
  mat_steel_structural_dark: 'metal', mat_metal_anodized_silver: 'metal',
  mat_metal_champagne_bronze: 'metal', mat_facade_industrial_metal: 'metal',
  mat_glass_clear_structural: 'glass', mat_glass_curtain_sky: 'glass',
  mat_glass_curtain_charcoal: 'glass', mat_glass_curtain_gold: 'glass', mat_glass_curtain_teal: 'glass',
  buildings_lod1_massing: 'context',
}));
const channels = ['map','emissiveMap','normalMap','roughnessMap','metalnessMap','aoMap'];

export function photographic(meta) {
  if (!meta) return false;
  return !!(meta.photogrammetry || meta.isPhotogrammetry || meta.photoTexture || meta.bakedLighting ||
    meta.isPhoto || meta.phototextured || /photo|orthomosaic|orthoimage|satellite|aerial[-_ ]?image|reality[-_ ]?mesh/i
      .test([meta.textureSource,meta.sourceType,meta.textureType,meta.captureMethod,meta.materialSource,meta.meshType].join(' ')));
}

export function surfaceFamily(m, kind, geometry) {
  const attrs=geometry?.attributes;
  const count=attrs?.position?.count;
  if (!m || !['roads','buildings','landmark','siteSurface'].includes(kind) ||
      !(m.isMeshStandardMaterial || m.isMeshStandardNodeMaterial) ||
      m.isShaderMaterial || m.transparent || m.opacity !== 1 || m.alphaTest || m.alphaHash || m.alphaMap ||
      m.transmission || m.transmissionMap || m.depthWrite === false || m.blending !== NormalBlending ||
      m.lightMap || m.displacementMap || m.userData?.unlit || m.userData?.nightGain > 0 ||
      /^(led|light|neon|lamp|sign|luminaire)([-_ ]|$)/i.test(m.userData?.finish) ||
      photographic(m.userData) || photographic(geometry?.userData) || !count ||
      attrs.normal?.itemSize !== 3 || attrs.normal.count !== count) return;
  if (m.isNodeMaterial) {
    // Only two SDK-owned node graphs are composable. Leave other graphs intact.
    if (kind === 'buildings' && m.name === 'mat_facade_district' && attrs.facadeClass?.count === count &&
        attrs.uv?.count === count && m.colorNode && m.roughnessNode && !m.fragmentNode) return 'context';
    return;
  }
  const family = finishes.get(m.name);
  if (!family || (family === 'asphalt' && kind !== 'roads') ||
      (family === 'context' && (kind !== 'buildings' || m.map || !m.vertexColors || attrs.color?.count !== count))) return;
  // A known material name alone doesn't qualify an arbitrary texture. Accept
  // the catalogue's own albedo or a sheet loaded directly by the SDK.
  if (m.map && !m.map.userData?.sharedSheet && m.map.name !== m.name+'_albedo') return;
  // Interior masks on known window sheets and paint on road sheets are
  // separate emissive channels. All other luminous finishes pass through.
  if (m.emissiveMap || m.emissive?.getHex() > 0) {
    if (!m.emissiveMap || !(family==='glass' || family==='asphalt' || m.name.startsWith('mat_facade_'))) return;
    if (!m.emissiveMap.userData?.sharedSheet && m.emissiveMap.name!==m.name+'_emissive') return;
  }
  for (const key of channels) {
    const tex = m[key];
    if (!tex) continue;
    const uv = tex.channel ? 'uv'+tex.channel : 'uv';
    const space=key==='map' || key==='emissiveMap' ? SRGBColorSpace : NoColorSpace;
    if (attrs[uv]?.count !== count || attrs[uv].itemSize < 2 || tex.colorSpace !== space ||
        photographic(tex.userData) || tex.isVideoTexture ||
        tex.isRenderTargetTexture || /photo|orthophoto|satellite/i.test(tex.name)) return;
  }
  return family;
}

// One 64 KiB linear field, plus mipmaps. Independent periodic lattices are
// sampled in two non-parallel projections with incommensurate metre scales.
// The seam is interpolated across the last cell, not faded out at tile edges.
export function finishField() {
  const size = 128;
  const data = new Uint8Array(size*size*4);
  let seed = 0x7346218d;
  const random = () => (seed = (Math.imul(seed,1664525)+1013904223) >>> 0) / 4294967296;
  const smooth = t => t*t*(3-2*t);
  for (const [channel,n] of [7,23,53,13].entries()) {
    const grid = Float32Array.from({length:n*n},random);
    const sample = (x,y) => grid[(y%n)*n+x%n];
    let mean = 0;
    for (let y=0;y<size;y++) for (let x=0;x<size;x++) {
      const u=x*n/size, v=y*n/size, i=Math.floor(u), j=Math.floor(v);
      const a=smooth(u-i), b=smooth(v-j);
      const top=sample(i,j)*(1-a)+sample(i+1,j)*a;
      const bottom=sample(i,j+1)*(1-a)+sample(i+1,j+1)*a;
      const p=(y*size+x)*4+channel;
      data[p]=Math.round(255*(top*(1-b)+bottom*b));
      mean+=data[p];
    }
    // Zero-centred modulation avoids a systematic tint or darkening.
    const bias=Math.round(127.5-mean/(size*size));
    for (let i=channel;i<data.length;i+=4) data[i]=Math.min(255,Math.max(0,data[i]+bias));
  }
  return {data,size};
}

// A tileable, zero-mean slope field for water only. Integer wave numbers
// keep the gradients continuous at the edges. Two oblique drifts sample
// the same 32 KiB tile at unrelated scales, so the crests don't form rows.
export function waterSlopes() {
  const size=128, count=48;
  const field=new Float32Array(size*size*2);
  let seed=0x5ad78016;
  const rand=()=>(seed=(Math.imul(1664525,seed)+1013904223)>>>0)/4294967296;
  const table=new Float32Array(size);
  for (let i=0;i<count;i++) {
    const direction=(rand()+rand()-1)*1.47;
    const k=4+rand()*19;
    const u=Math.round(k*Math.cos(direction)), v=Math.round(k*Math.sin(direction));
    const gain=.074/Math.hypot(u,v), phase=rand()*Math.PI*2;
    for (let j=0;j<size;j++) table[j]=Math.cos(j*Math.PI*2/size+phase)*gain;
    for (let y=0;y<size;y++) for (let x=0;x<size;x++) {
      const slope=table[(y*v+x*u)&(size-1)], j=(y*size+x)*2;
      field[j]+=slope*u;
      field[j+1]+=slope*v;
    }
  }
  return {size,data:Uint8Array.from(field,v=>Math.max(0,Math.min(255,Math.round(v*127.5+127.5))))};
}

function tiledTexture(T,name,{data,size},format) {
  const map=new T.DataTexture(data,size,size,format);
  map.name=name;
  map.wrapS=map.wrapT=T.RepeatWrapping;
  map.magFilter=T.LinearFilter;
  map.minFilter=T.LinearMipmapLinearFilter;
  map.generateMipmaps=true;
  map.needsUpdate=true;
  return map;
}

// Linear luminance spread, warm/cool variation, roughness spread and bias.
// The dry road adjustment is masked off the brighter lane paint.
const response = {
  asphalt: [0.22,0.032,0.090,0.18],
  paving:  [0.18,0.034,0.073,0.035],
  mineral: [0.17,0.035,0.067,0.012],
  wall:    [0.14,0.027,0.047,0.008],
  context: [0.11,0.023,0.033,0.009],
  metal:   [0.09,0.013,0.047,0.014],
  glass:   [0.105,0.016,0.029,0.016],
};

export function createNaturalLook(THREE, library, initialLod) {
  // These four inputs belong to the view. Like cameraPosition they are
  // shared by all static objects in each render (including the mirror).
  const active = uniform(0).setGroup(renderGroup), detail = uniform(1).setGroup(renderGroup);
  const strength = uniform(0).setGroup(renderGroup);
  const zenith = uniform(new THREE.Color()), horizon = uniform(new THREE.Color());
  const root = uniform(new THREE.Vector3()).setGroup(renderGroup);
  const finish=finishField(), {size}=finish;
  const field=tiledTexture(THREE,'theworld-finish-variation',finish,THREE.RGBAFormat);
  const tex=texture(field);
  let wind;
  const waterTexture=()=>wind??=tiledTexture(THREE,'theworld-wind-slopes',waterSlopes(),THREE.RGFormat);
  // A faint aggregate layer on near paving. Bend its coordinates with the
  // local, larger field to prevent the same cluster repeating every few metres.
  const aggregate=Fn(([xz,pixel,bend,mask])=>{
    const amount=mask.mul(detail).mul(smoothstep(.024,.16,pixel).oneMinus());
    const value=float(0).toVar();
    If(amount.greaterThan(0),()=>{
      const uv=vec2(xz.x.mul(.731).add(xz.y.mul(.683)),xz.y.mul(.731).sub(xz.x.mul(.683)));
      const lod=log2(pixel.max(.001).mul(size/6.7)).max(0);
      const s=tex.sample(uv.div(6.7).add(bend.mul(.14))).level(lod).sub(.5);
      value.assign(s.b.mul(.17).add(s.g.mul(.095)).sub(s.a.mul(.063)).mul(amount));
    });
    return value;
  });
  const paving=materialReference('naturalFinish.paving','float');
  // All streamed tiles and merged batches are already in the city anchor's
  // ENU metres. Remove only the common root translation. Never hash camera
  // coordinates, the tile index, mesh UUIDs or the selected LOD.
  const pattern = Fn(()=>{
    const p=positionWorld.sub(root);
    const extent=fwidth(p).toVar();
    const pixel=max(max(extent.x,extent.z),extent.y).max(0.001);
    const d=distance(positionWorld,cameraPosition);
    const weight=strength.mul(smoothstep(850,4300,d).oneMinus());
    const out=vec4(0).toVar();
    // Explicit footprint levels allow both backends to bypass the texture
    // reads in distant fragments and in Original mode.
    If(weight.greaterThan(0),()=>{
      const broad=vec2(p.x.mul(.91).sub(p.z.mul(.416)).add(p.y.mul(.37)),
        p.z.mul(.91).add(p.x.mul(.416)).add(p.y.mul(.63)));
      const a=tex.sample(broad.div(684)).level(log2(pixel.mul(size/684)).max(0)).sub(.5).mul(2).toVar();
      const grain=vec3(0).toVar();
      If(detail.greaterThan(0).and(d.lessThan(1200)),()=>{
        const oblique=vec2(p.x.mul(.557).add(p.z.mul(.831)).sub(p.y.mul(.82)),
          p.z.mul(.557).sub(p.x.mul(.831)).add(p.y.mul(.32)));
        const b=tex.sample(oblique.div(83)).level(log2(pixel.mul(size/83)).max(0)).sub(.5).mul(2);
        const close=smoothstep(.28,1.55,pixel).oneMinus().mul(smoothstep(80,650,d).oneMinus());
        grain.assign(b.rgb.mul(vec3(1,close,close)).mul(detail).mul(smoothstep(310,1200,d).oneMinus()));
      });
      const luma=a.r.mul(.40).add(a.g.mul(.36)).add(a.b.mul(.21))
        .add(grain.r.mul(.34)).add(grain.g.mul(.25)).add(grain.b.mul(.17));
      const chroma=a.a.mul(.68).add(a.g.mul(.33)).add(grain.g.mul(.29));
      const rough=a.g.mul(.52).sub(a.b.mul(.35)).add(grain.r.mul(.41)).add(grain.b.mul(.27));
      const grit=aggregate(broad,pixel,grain.rg,paving.mul(weight));
      out.assign(vec4(vec3(luma,chroma,rough).clamp(-1,1).mul(weight),grit));
    });
    return out;
  })().toVar();
  const converted=new WeakMap();
  const params=Object.fromEntries(Object.entries(response).map(([family,factors])=>[
    family,{factors:new THREE.Vector4(...factors),protectPaint:family==='asphalt' ? 1 : 0,
      paving:family==='asphalt' ? .72 : family==='paving' ? 1 : 0},
  ]));
  // Use one shared program across eligible PBR finishes. In r181 standard
  // setupVariants evaluates roughness after base colour and before lighting.
  // This keeps vertex and instance colour intact and, crucially, does not
  // make the renderer re-evaluate a custom colour graph in the shadow pass.
  const factors=materialReference('naturalFinish.factors','vec4');
  const paint=materialReference('naturalFinish.protectPaint','float');
  const shade=orm=>Fn(()=>{
    const rgb=diffuseColor.rgb;
    const mask=smoothstep(.09,.34,max(max(rgb.r,rgb.g),rgb.b)).mul(paint).oneMinus().toVar();
    const variance=pattern.x.mul(factors.x).add(pattern.w).add(vec3(1,.06,-.83).mul(pattern.y.mul(factors.y)));
    const delta=pattern.z.mul(factors.z).add(strength.mul(factors.w)).add(pattern.w.mul(.34)).mul(mask);
    diffuseColor.assign(vec4(rgb.mul(variance.mul(mask).add(1)),diffuseColor.a));
    return orm.add(delta.clamp(orm.negate(),orm.oneMinus()));
  })();
  const standard=shade(materialRoughness);
  // The SDK adds a separate dielectric coating to opaque curtain walls.
  // Let its highlight vary with the same stable field, retaining map inputs.
  const coat=materialClearcoat.mul(pattern.y.mul(.10).sub(pattern.z.mul(.07)).add(1)).clamp(0,1);
  const gloss=materialClearcoatRoughness.add(pattern.z.mul(.026)).add(strength.mul(.006)).clamp(0,1);
  function enroll(node,family) {
    node.naturalFinish=params[family];
    node.roughnessNode=node.roughnessNode ? shade(node.roughnessNode) : standard;
    if (family==='glass' && node.isMeshPhysicalNodeMaterial && node.clearcoat>0) {
      node.clearcoatNode=coat;
      node.clearcoatRoughnessNode=gloss;
    }
    converted.set(node,node);
    return node;
  }
  const setLod=lod=>{detail.value=lod==='low' ? 0 : lod==='mid' ? .62 : 1;};
  setLod(initialLod);
  return {
    active, detail, strength, origin:root, zenith, horizon, aggregate, waterTexture, setLod,
    configure(enabled,theme) {
      active.value=enabled ? 1 : 0;
      const night=theme==='night', dusk=theme==='dusk';
      strength.value=enabled ? (night ? .40 : dusk ? .84 : 1) : 0;
      zenith.value.setRGB(...(night ? [.004,.011,.038] : dusk ? [.041,.122,.32] : [.032,.215,.655]));
      horizon.value.setRGB(...(night ? [.028,.075,.155] : dusk ? [1.34,.67,.39] : [.86,1.286,1.90]));
    },
    syncOrigin(group) { group.getWorldPosition(root.value); },
    classify(mesh,kind) {
      if (!mesh?.isMesh || mesh.isSkinnedMesh) return;
      for (let group=mesh;group;group=group.parent) {
        if (photographic(group.userData)) return;
      }
      return surfaceFamily(mesh.material,kind,mesh.geometry);
    },
    bind(m,family) {
      if (!family) return m;
      if (converted.has(m)) return converted.get(m);
      // Use the same standard/physical conversion r181 performs at draw time.
      // Bind once per pooled material, not once per building or animation frame.
      const node=library?.fromMaterial?.(m);
      if (!node?.isMeshStandardNodeMaterial) return m;
      // r181 treats any custom node as a per-draw animation, forcing all
      // bindings to refresh for every city mesh, including the mirror pass.
      // These plain PBR conversions have only immutable finish coefficients
      // and render-group inputs. Keep Three's usual observation of maps,
      // lights, transforms and material values. Authored node graphs retain
      // their own observer, including animated district façades.
      if (!m.isNodeMaterial) node.setupObserver=({renderer,object})=>
        new THREE.NodeMaterialObserver({renderer,object,material:m});
      enroll(node,family);
      converted.set(m,node);
      return node;
    },
    context(m) {
      if (m && !converted.has(m)) enroll(m,'context');
      return m;
    },
    dispose(){wind?.dispose();field.dispose();},
  };
}
