// Display-only treatment for generated district and city buildings.
// No source geometry, landmark identity, dimensions or survey status is changed.
import * as TSL from '../vendor/three/three.tsl.js';
import { createInfillMask } from './theworld-infill.mjs';
import { matchWallEdges } from './theworld-spatial.mjs';
const legacyDistrict = /^asia\/china\/[^/]+\/(hangzhou|shenzhen|guangzhou|zhuhai|suzhou|xian|hong-kong|macau)\/[^/]+$/;
const urbanDistrict = /^asia\/china\/(?:shanghai\/shanghai|chongqing\/chongqing)\/[^/]+$/;
const wallSheet = /^mat_(?:glass_curtain_|facade_(?:residential_|office_|retail_))/;
const generated = /(?:city_builder_common|enrich_hangzhou_tall_and_mega_landmarks)\.py/;
const sharedSheets = new WeakMap();
const overlaySheets = new WeakMap();
const presets = [
  ['mat_concrete_architectural', 6, 6],
  ['mat_facade_residential_modern', 16, 12.8],
  ['mat_glass_curtain_sky', 12, 16],
  ['mat_facade_office_stone', 16, 16],
];

async function sheets(client, compact) {
  const cache = compact ? overlaySheets : sharedSheets;
  if (!cache.has(client)) {
    const T = client.THREE;
    const base = new URL(client.baseUrl, globalThis.location?.href);
    const loader = client.materialAtlas ?? new T.TextureLoader();
    const load = async ([name], family) => {
      const channels = compact ? ['albedo'] : ['albedo', 'normal', 'orm'];
      if (family) channels.push('emissive');
      const textures = await Promise.all(
        channels.map(async (channel) => {
          const url = new URL('materials/' + name + '/' + channel + '.png', base);
          const tex = await loader.loadAsync(url.href);
          tex.userData.sharedSheet = true;
          tex.flipY = false;
          tex.wrapS = tex.wrapT = T.RepeatWrapping;
          tex.anisotropy = Math.min(4, client.maxAnisotropy || 1);
          if (channel === 'albedo' || channel === 'emissive') tex.colorSpace = T.SRGBColorSpace;
          return tex;
        }),
      );
      if (compact) return { map: textures[0], emissiveMap: textures[1] };
      const [map, normalMap, orm, emissiveMap] = textures;
      return { name, map, normalMap, aoMap: orm, metalnessMap: orm, roughnessMap: orm, emissiveMap: emissiveMap || null };
    };
    const pending = Promise.all(presets.map(load));
    cache.set(client, pending);
    pending.catch(() => cache.delete(client));
  }
  return cache.get(client);
}

// build_region._extrude_prism writes each wall as four private vertices,
// then roof triangles. Only those vertical quads are eligible for windows.
function facadeClass(p, color, a, c) {
  const height = p.getY(c) - p.getY(a);
  if (height < 10.6) return 0; // 8m above the 2.6m foundation
  const r = Math.round(color.getX(a) * 100);
  const g = Math.round(color.getY(a) * 100);
  // Leave industrial, civic, Jiangnan, brick, and house palettes intact.
  if ([5660, 5864, 6676, 8685, 6439, 7668, 7874].includes(100 * r + g)) return 0;
  if (g > r || (r === 72 && g === 60)) return height > 44 && r < 57 ? 2 : 3;
  return 1;
}

// Coastal metro tiles leave holes for *all* district overlays. Most of these
// overlays are still low.glb, even with High selected. Keep one draw per
// overlay and use the same metric UVs and shared sheets as split meshes.
function overlayMaterial(T, maps, side) {
  const family = TSL.attribute('facadeClass', 'float');
  const wall = TSL.step(0.5, family);
  const glass = TSL.step(1.5, family).sub(TSL.step(2.5, family));
  const sample = key => TSL.mix(
    TSL.mix(TSL.texture(maps[1][key]).rgb, TSL.texture(maps[3][key]).rgb, TSL.step(2.5, family)),
    TSL.texture(maps[2][key]).rgb, glass);
  const mat = new T.MeshStandardNodeMaterial({name:'mat_facade_district', vertexColors:true, side});
  mat.colorNode = TSL.mix(TSL.texture(maps[0].map).rgb, sample('map'), wall);
  mat.roughnessNode = TSL.mix(0.72, 0.24, glass);
  mat.metalnessNode = TSL.mix(0.06, 0.46, glass);
  mat.emissiveNode = sample('emissiveMap').mul(TSL.materialEmissive).mul(wall);
  mat.userData.contextGain = 0.46;
  return mat;
}

// The Oriental Pearl is authored inside Pudong's massing mesh. Its ruby and
// limestone profiles are unique to build_region._broadcast_tower. Keep the
// entire run (including vertical cylinder panels) on its original material.
function splitPearl(g) {
  const { color } = g.attributes;
  const ids = g.index.array;
  let start = -1, end = 0, ruby = false;
  for (let i = 0; i < ids.length; i += 3) {
    const a = ids[i];
    const rgb = Math.round(color.getX(a) * 100) * 1e4 + Math.round(color.getY(a) * 100) * 100 + Math.round(color.getZ(a) * 100);
    if (rgb !== 747266 && rgb !== 601628) continue;
    if (start < 0) start = i;
    else if (i !== end) return null;
    if (rgb === 601628) ruby = true;
    end = i + 3;
  }
  if (!ruby) return null;
  const rest = new ids.constructor(ids.length - (end - start));
  rest.set(ids.subarray(0, start));
  rest.set(ids.subarray(end), start);
  return { original: ids.slice(start, end), rest };
}

function partition(low, seen, pieces) {
  const { geometry: g, ids, families } = low;
  const { position: p, normal: n } = g.attributes;
  const sets = presets.map(() => []);
  let start = 0, matched = false, count = 0, shelter = false, shelterMatched = false;
  for (let i = 0; i < ids.length; i += 3) {
    const a = ids[i];
    if (Math.abs(n.getY(a)) < 0.001) {
      if (seen?.[i / 3]) matched = true;
      continue;
    }
    if (i + 3 < ids.length && Math.abs(n.getY(ids[i + 3])) >= 0.001) continue;
    // build_region._shelter emits a 28cm slab followed by closed 22cm
    // square support posts. The supports belong to the same footprint and
    // must follow the slab across LODs, without acquiring window textures.
    const a0 = ids[start], b0 = ids[start + 1];
    const post = shelter && i + 3 - start === 36 && n.getY(a) < -0.99 &&
      Math.abs(Math.hypot(p.getX(b0) - p.getX(a0), p.getZ(b0) - p.getZ(a0)) - 0.22) < 0.005;
    if (post) {
      matched = shelterMatched;
      families.fill(0, start / 3, i / 3 + 1);
    } else {
      shelter = n.getY(a) < -0.99 && Math.abs(p.getY(ids[start + 2]) - p.getY(a0) - 0.28) < 0.005;
      shelterMatched = matched;
    }
    if (!matched) {
      if (!post) count++;
      if (pieces && !post) pieces.push({start, from: sets.map(set => set.length)});
      for (let j = start; j <= i; j += 3) sets[families[j / 3]].push(ids[j], ids[j + 1], ids[j + 2]);
      if (pieces?.length) {
        const piece = pieces[pieces.length - 1];
        piece.end = i + 3;
        piece.to = sets.map(set => set.length);
      }
    }
    start = i + 3;
    matched = false;
  }
  return { sets, count, complete: start === ids.length };
}

// Share the vertex/normal/UV buffers and allocate only the selected indices.
function subset(T, source, indices, material) {
  const g = new T.BufferGeometry();
  for (const [name, attr] of Object.entries(source.geometry.attributes)) g.setAttribute(name, attr);
  g.setIndex(indices);
  const mesh = new T.Mesh(g, material);
  mesh.castShadow = source.castShadow;
  mesh.receiveShadow = source.receiveShadow;
  return mesh;
}

export function createBuildingDetail(client, manifest, root, options) {
  const context = Boolean(options.contextCity);
  const district = context ? options.contextCity + '/' + manifest.id : manifest.id;
  const legacy = !context && legacyDistrict.test(district);
  const coastal = options.buildingsOnly && options.coastalContext;
  if (options.buildingDetail === false || !(coastal || legacy || urbanDistrict.test(district))) return null;
  const T = client.THREE;
  const stats = options.districtLayers?.stats || manifest.stats;
  const cutouts = stats?.landmarkCutouts || 0;
  let low = null, infill = null, mask = null;
  const silhouetteCount = stats?.silhouetteSourceCount || 0;
  const authored = new Map(), midCopies = new Map();
  const prefix = 'landmark_proxy__';
  const relief = createRelief(T, root, options);
  const rooms = legacy ? createRoomLights(T, root, options, stats?.landmarksCount) : null;

  async function prepareLow(scene, partial = false) {
    let source;
    scene.traverse((mesh) => {
      if (mesh.material?.name === 'buildings_lod1_massing') source = mesh;
      if (!context && !partial && silhouetteCount && mesh.material?.name?.startsWith(prefix)) {
        authored.set(mesh.material.name.slice(prefix.length), mesh);
      }
    });
    if (!source?.geometry.index) return;
    const g = source.geometry;
    const { position: p, normal: n, color, uv } = g.attributes;
    if (!color || !uv || !n) return;
    const pearl = district.startsWith('asia/china/shanghai/') && splitPearl(g);
    const ids = pearl ? pearl.rest : g.index.array, families = new Uint8Array(ids.length / 3);
    const state = { geometry: g, source, ids, families, meshes: [source] };
    // Validate the layout before changing any buffer. Unknown generators
    // retain their imported material.
    let start = 0;
    for (let i = 0; i < ids.length; i += 3) {
      if (Math.abs(n.getY(ids[i])) >= 0.001) continue;
      const a = ids[i], b = ids[i + 1], c = ids[i + 2];
      if (a !== ids[i + 3] || c !== ids[i + 4] || p.getY(a) !== p.getY(b)) return;
      if (!i || Math.abs(n.getY(ids[i - 3])) >= 0.001) start = i;
      families[i / 3] = families[i / 3 + 1] = facadeClass(p, color, a, c);
      // Very wide low halls, e.g. convention centres, are not office towers.
      if (i + 6 < ids.length && n.getY(ids[i + 6]) > 0.99 &&
          uv.getX(b) * 12 > 540 && p.getY(c) - p.getY(a) < 80) families.fill(0, start / 3, i / 3 + 2);
      i += 3;
    }
    const { sets, count, complete } = partition(state);
    const expected = stats?.buildingsCount ?? stats?.buildingsMidCount + cutouts;
    if (!complete || (!partial && !context && count + (pearl ? 1 : 0) + silhouetteCount !== expected)) return;
    // A disposable view has whole buildings but not every footprint. It
    // must never be used to compute infill or cutouts for the full district.
    if (cutouts && !partial) low = state;
    const compact = coastal && client.useNodeShaders;
    let maps;
    try {
      maps = await sheets(client, compact);
    } catch {
      // Offline SDK clients can omit the shared image library.
      families.fill(0);
      return;
    }
    const classes = compact ? new Float32Array(p.count) : null;
    for (let i = 0; i < ids.length; i += 3) {
      if (Math.abs(n.getY(ids[i])) >= 0.001) continue;
      const family = families[i / 3];
      for (const v of [ids[i], ids[i + 1], ids[i + 2], ids[i + 5]]) {
        if (classes) classes[v] = family;
        const ao = uv.getY(v) > 0 ? 0.65 : 1;
        const neutral = family ? 0.29 : 0.26;
        const tint = family ? 1.06 : 1;
        color.setXYZ(v, Math.min(1, (neutral + tint * color.getX(v)) * ao),
          Math.min(1, (neutral + tint * color.getY(v)) * ao), Math.min(1, (neutral + tint * color.getZ(v)) * ao));
        uv.setXY(v, uv.getX(v) * 12 / presets[family][1], uv.getY(v) * 12 / presets[family][2]);
      }
      i += 3;
    }
    if (classes) {
      g.setAttribute('facadeClass', new T.BufferAttribute(classes, 1));
      source.material = overlayMaterial(T, maps, source.material.side);
      // Infill shares this vertex attribute and needs a single index buffer.
      families.fill(0);
      return;
    }
    if (pearl) source.add(subset(T, source, new T.BufferAttribute(pearl.original, 1), source.material));
    g.setIndex(sets[0]);
    for (let family = 0; family < sets.length; family++) {
      if (!sets[family].length) continue;
      const mat = new T.MeshStandardMaterial({
        ...maps[family], vertexColors: true, roughness: 0.92, metalness: family === 2 ? 0.65 : 0.18,
        side: source.material.side,
      });
      if (family === 0) {
        source.material = mat;
        continue;
      }
      const mesh = subset(T, source, sets[family], mat);
      source.add(mesh);
      state.meshes[family] = mesh;
    }
  }

  function fillMid(scene, reference = scene) {
    if (!scene) return;
    // Triangle strips and arched crowns do not use the prism layout.
    // Each fallback belongs to exactly one file, including podiums,
    // so several assets can share one site and stream independently.
    for (const [id, mesh] of authored) {
      if (midCopies.has(id)) continue;
      const copy = mesh.clone(false);
      copy.visible = false;
      midCopies.set(id, copy);
      scene.add(copy);
    }
    if (!low || infill || !cutouts) return;
    const pieces = options.progressive && legacy ? [] : null;
    const { sets, complete, count } = partition(low, matchWallEdges(client.spatial, low, reference), pieces);
    // Identical source footprints occasionally collapse to the same edge.
    // Never restore more footprints than the district manifest removed.
    if (!complete || !count || count > cutouts) return;
    infill = new T.Group();
    infill.name = 'mid-landmark-silhouettes';
    infill.userData.footprints = count;
    infill.visible = false;
    const buffers = [];
    for (let family = 0; family < sets.length; family++) {
      if (!sets[family].length) continue;
      const mat = low.meshes[family].material;
      buffers[family] = subset(T, low.source, sets[family], mat);
      infill.add(buffers[family]);
    }
    if (pieces?.length) mask = createInfillMask(infill, pieces, low, buffers);
    scene.add(infill);
  }

  function prepareLandmark(scene, lm) {
    if (!legacy) return false;
    if (lm.photoVerified === true) return false;
    if (lm.qualityTier ? lm.qualityTier !== 'procedural-footprint' : !generated.test(lm.generator)) return false;
    scene.updateMatrixWorld(true);
    const meshes = [];
    scene.traverse((mesh) => { if (mesh.isMesh) meshes.push(mesh); });
    if (lm.qualityTier === 'procedural-footprint' && !/industrial/.test(lm.generator)) rooms.collect(meshes, lm);
    for (const mesh of meshes) {
      const name = mesh.material.name;
      if (!wallSheet.test(name) && !/^mat_led_accent_/.test(name)) continue;
      const g = mesh.geometry;
      if (!g.index || !g.attributes.normal) continue;
      const { position: p, normal: n } = g.attributes;
      const ids = g.index.array;
      const walls = [], caps = [];
      let broadWall = false;
      for (let i = 0; i < ids.length; i += 3) {
        const a = ids[i], b = ids[i + 1], c = ids[i + 2];
        if (Math.abs(n.getY(a)) > 0.98) {
          caps.push(a, b, c);
        } else {
          walls.push(a, b, c);
          const h = Math.max(p.getY(a), p.getY(b), p.getY(c)) - Math.min(p.getY(a), p.getY(b), p.getY(c));
          if (h > 3 && Math.hypot(p.getX(c) - p.getX(a), p.getZ(c) - p.getZ(a)) > 2.4) broadWall = true;
        }
      }
      // Some legacy models use a window trim sheet even on the thin mullions
      // and cornices enclosing genuine clear glass. Render these as matte trim.
      if (!walls.length || (!broadWall && wallSheet.test(name))) {
        mesh.material = finish(T, mesh.material, false);
        continue;
      }
      if (caps.length) {
        const cap = subset(T, mesh, caps, finish(T, mesh.material, true));
        g.setIndex(walls);
        mesh.add(cap);
      }
      if (wallSheet.test(name) && !/cylindrical|arena|stadium|heritage/.test(lm.generator)) relief.collect(mesh, lm.id);
    }
    return true;
  }

  return {
    context, legacy, prepareLow, fillMid, prepareLandmark,
    hasSilhouettes: !context && silhouetteCount > 0,
    prepareMid(scene) {
      if (!legacy) return;
      scene.updateMatrixWorld(true);
      scene.traverse((mesh) => {
        if (mesh.isMesh && wallSheet.test(mesh.material.name)) relief.collect(mesh, false);
      });
    },
    light(lod, factor) { rooms?.light(lod, factor); },
    planSilhouettes(landmarks, enu) {
      mask?.match(landmarks, enu);
      return !!mask;
    },
    show(lod, completed) {
      for (const [id, mesh] of midCopies) {
        mesh.visible = lod === 'mid' || (lod === 'high' && !!completed && !completed.has(id));
      }
      if (mask && lod === 'mid') mask.show(false);
      else if (mask && lod === 'high' && completed) mask.show(true, completed);
      else if (infill) infill.visible = lod === 'mid';
    },
    bind: relief.bind, update: relief.update,
    forget(ids) { relief.forget(ids); rooms?.forget(ids); },
    reset() {
      low = infill = mask = null;
      authored.clear();
      midCopies.clear();
      relief.reset();
      rooms?.reset();
    },
  };
}

function finish(T, original, roof) {
  return new T.MeshStandardMaterial({
    name: roof ? 'mat_render_roof' : 'mat_render_trim',
    color: roof ? 0x858e91 : original.name.startsWith('mat_glass') ? 0x506577 : 0x978f82,
    side: original.side, metalness: roof ? 0.13 : 0.32, roughness: roof ? 0.77 : 0.48,
  });
}

// Only near the camera, project cornices, fins and plinths out of large
// rectangular trim-sheet walls. Do not decorate domes, ridges, mullioned
// structural glass or existing thin decorative members. One instanced draw
// per visible district, bounded independently of the number of buildings.
function createRelief(T, root, options) {
  const cells = new Map(), span = 240, limit = options.worldAnchor ? 2600 : 6200;
  const from = new T.Vector3(), to = new T.Vector3(), eye = new T.Vector3(), last = new T.Vector3();
  const transform = new T.Object3D(), paint = new T.Color();
  let camera, batch, changed = false, lastLod;
  function collect(mesh, landmark) {
    const g = mesh.geometry;
    if (!g.index) return;
    const { position: p, normal: n, uv } = g.attributes;
    if (!n || !uv) return;
    const ids = g.index.array;
    const retail = mesh.material.name.includes('retail');
    const glass = mesh.material.name.includes('curtain');
    for (let i = 0; i + 5 < ids.length; i += 3) {
      const a = ids[i], b = ids[i + 1], c = ids[i + 2], d = ids[i + 5];
      if (a !== ids[i + 3] || c !== ids[i + 4] || Math.abs(n.getY(a)) > 0.001) continue;
      i += 3;
      const h = p.getY(c) - p.getY(a);
      if (h < (retail ? 4 : 8) || p.getY(a) !== p.getY(b) || p.getY(c) !== p.getY(d) ||
          p.getX(b) !== p.getX(c) || p.getZ(b) !== p.getZ(c) || p.getX(a) !== p.getX(d) || p.getZ(a) !== p.getZ(d)) continue;
      from.fromBufferAttribute(p, a).applyMatrix4(mesh.matrixWorld);
      to.fromBufferAttribute(p, b).applyMatrix4(mesh.matrixWorld);
      const width = from.distanceTo(to);
      if (width < 5 || width > 160) continue;
      const x = (from.x + to.x) / 2, z = (from.z + to.z) / 2;
      const key = Math.floor(x / span) + ':' + Math.floor(z / span);
      if (!cells.has(key)) cells.set(key, []);
      cells.get(key).push({ x, z, y: from.y, width, h: h * mesh.matrixWorld.getMaxScaleOnAxis(),
        dx: (to.x - from.x) / width, dz: (to.z - from.z) / width,
        rows: Math.abs(uv.getY(c) - uv.getY(a)), retail, glass, landmark });
      changed = true;
    }
  }
  function update(lod) {
    if (!camera || (lod !== 'mid' && lod !== 'high') || !root.visible) {
      if (batch) batch.visible = false;
      lastLod = null;
      return;
    }
    root.worldToLocal(camera.getWorldPosition(eye));
    if (!changed && lod === lastLod && eye.distanceToSquared(last) < 24 ** 2) return;
    last.copy(eye);
    lastLod = lod;
    changed = false;
    const col = Math.floor(eye.x / span), row = Math.floor(eye.z / span);
    const nearby = [];
    for (let i = col - 2; i <= col + 2; i++) {
      for (let j = row - 2; j <= row + 2; j++) {
        const bay = cells.get(i + ':' + j);
        if (!bay) continue;
        for (const face of bay) {
          if (face.landmark && lod !== 'high') continue;
          const dy = Math.max(0, face.y - eye.y, eye.y - face.y - face.h);
          const dist = (eye.x - face.x) ** 2 + (eye.z - face.z) ** 2 + dy ** 2;
          if (dist < 330 ** 2) nearby.push({ face, dist });
        }
      }
    }
    if (!nearby.length) {
      if (batch) batch.visible = false;
      return;
    }
    if (!batch) {
      const mat = new T.MeshStandardMaterial({ metalness: 0.24, roughness: 0.63 });
      batch = new T.InstancedMesh(new T.BoxGeometry(), mat, limit);
      batch.name = 'procedural-near-facade-trim';
      batch.instanceMatrix.setUsage(T.DynamicDrawUsage);
      batch.layers.set(1);
      batch.frustumCulled = false;
      batch.receiveShadow = true;
      root.add(batch);
    }
    batch.count = 0;
    for (const { face, dist } of nearby.sort((a, b) => a.dist - b.dist)) {
      const { x, z, y, dx, dz, width, h, retail, glass, rows } = face;
      const trim = glass ? 0x59717c : retail ? 0x655d54 : 0xb0aaa2;
      const near = dist < 180 ** 2;
      transform.rotation.y = -Math.atan2(dz, dx);
      const put = (along, height, w, rise, depth, color) => {
        transform.position.set(x + along * dx - dz * depth * 0.35, y + height, z + along * dz + dx * depth * 0.35);
        transform.scale.set(w, rise, depth);
        transform.updateMatrix();
        batch.setMatrixAt(batch.count, transform.matrix);
        batch.setColorAt(batch.count++, paint.setHex(color));
      };
      const bays = Math.max(2, Math.round(width / (retail ? 4 : glass ? 3.2 : 6.4)));
      const pitch = rows > 0 ? h / rows / (glass ? 4 : 2) : 0;
      const bands = !retail && near && pitch > 3 && pitch < 8 ? Math.floor((h - 1) / pitch) : 0;
      if (batch.count + bays + bands + 2 > limit) break;
      put(0, h - 0.15, width, 0.3, retail ? 0.56 : 0.32, trim);
      put(0, 0.20, width, 0.4, 0.26, 0x555b5d);
      if (near || retail) {
        for (let k = 1; k < bays; k++) {
          put((k / bays - 0.5) * width, h * 0.5, glass ? 0.09 : 0.22, h - 0.06, retail ? 0.34 : 0.19, trim);
        }
      }
      for (let k = 1; k <= bands; k++) put(0, h - k * pitch, width, 0.15, 0.21, trim);
    }
    batch.instanceMatrix.needsUpdate = true;
    if (batch.instanceColor) batch.instanceColor.needsUpdate = true;
    batch.visible = batch.count > 0;
  }
  return {
    collect, update, bind(main) { camera = main; },
    forget(ids) {
      for (const [key, faces] of cells) {
        if (!faces.some(face => ids.has(face.landmark))) continue;
        const keep = faces.filter(face => !ids.has(face.landmark));
        if (keep.length) cells.set(key, keep);
        else cells.delete(key);
        changed = true;
      }
    },
    reset() {
      cells.clear();
      lastLod = null;
      if (batch) {
        batch.removeFromParent();
        batch.geometry.dispose();
        batch.material.dispose();
        batch.dispose();
        batch = null;
      }
    },
  };
}

// The footprint generator uses opaque, recessed structural glass. Find the
// *actual* gaps between the spandrels and piers, and insert occasional light
// planes just inside the reveals. No change to glass UVs or window textures.
// This is a deterministic occupancy simulation, not an observation of usage.
function createRoomLights(T, root, options, buildings = 1) {
  const limit = options.worldAnchor ? 8500 : 22000;
  const perBuilding = Math.max(1, Math.floor(limit / Math.max(1, buildings)));
  const owners = [];
  let batch;
  const model = new T.Object3D(), paint = new T.Color();
  function collect(meshes, lm) {
    const glass = meshes.find((m) => m.material.name === 'mat_glass_clear_structural');
    const body = meshes[0]?.geometry;
    if (!glass?.geometry.index || !body?.index || glass.geometry === body) return;
    const pos = body.attributes.position, ids = body.index.array;
    const panes = glass.geometry.attributes.position, indices = glass.geometry.index.array;
    const runs = new Map(), piers = [];
    const key = (x, z) => Math.round(x * 100) + ':' + Math.round(z * 100);
    for (let i = 0; i + 5 < ids.length; i += 3) {
      const a = ids[i], b = ids[i + 1], c = ids[i + 2];
      if (a !== ids[i + 3] || c !== ids[i + 4] || pos.getY(a) !== pos.getY(b)) continue;
      i += 3;
      const low = pos.getY(a), high = pos.getY(c);
      if (high <= low || low < 0) continue;
      const x = pos.getX(a), z = pos.getZ(a);
      const length = Math.hypot(pos.getX(b) - x, pos.getZ(b) - z);
      if (length < 1) {
        if (low === 0) piers.push({ x, z, high, bx: pos.getX(b), bz: pos.getZ(b) });
      } else {
        const id = key(x, z);
        if (!runs.has(id)) runs.set(id, []);
        runs.get(id).push({ low, high, length });
      }
    }
    let seed = Math.round(lm.lon * 1e6) ^ Math.imul(Math.round(lm.lat * 1e6), 31);
    const random = () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296);
    const lights = [];
    for (let i = 0; i + 5 < indices.length; i += 6) {
      const a = indices[i], b = indices[i + 1], c = indices[i + 2];
      const x = panes.getX(a), z = panes.getZ(a), top = panes.getY(c);
      const length = Math.hypot(panes.getX(b) - x, panes.getZ(b) - z);
      if (length < 4 || top < 5 || panes.getY(a) !== 0) continue;
      const dx = (panes.getX(b) - x) / length, dz = (panes.getZ(b) - z) / length;
      // Offsets in pipeline/procedural_footprint_landmark.py: for long faces
      // the glazing is 0.85 * 0.34m behind the piers, the rails are 0.025m in.
      const rows = runs.get(key(x - dz * 0.264, z + dx * 0.264));
      if (!rows || rows.some((r) => Math.abs(r.length - length) > 0.01)) continue;
      const depth = (px, pz) => (pz - z) * dx - (px - x) * dz;
      const along = (px, pz) => (px - x) * dx + (pz - z) * dz;
      const columns = piers.filter((p) => p.high === top && Math.abs(depth(p.x, p.z) - 0.289) < 0.002 &&
        Math.abs(depth(p.bx, p.bz) - 0.289) < 0.002).map((p) => [along(p.x, p.z), along(p.bx, p.bz)])
        .filter(([u, v]) => u >= -0.01 && v <= length + 0.01).sort((l, r) => l[0] - r[0]);
      for (let j = 1; j < columns.length; j++) {
        const left = columns[j - 1][1], right = columns[j][0], width = right - left;
        if (width < 0.8 || width > 16) continue;
        for (let k = 0; k < rows.length; k++) {
          const low = rows[k].high, high = rows[k + 1]?.low ?? top;
          if (high - low < 0.8 || high - low > 5 || random() > 0.24) continue;
          const mid = (left + right) / 2;
          lights.push({ x: x + dx * mid - dz * 0.018, y: (low + high) / 2, z: z + dz * mid + dx * 0.018,
            yaw: -Math.atan2(dz, dx), width: width - 0.11, rise: high - low - 0.09 });
        }
      }
    }
    if (!lights.length) return;
    if (!batch) {
      batch = new T.InstancedMesh(new T.PlaneGeometry(),
        new T.MeshBasicMaterial({ polygonOffset: true, polygonOffsetFactor: -1 }), limit);
      batch.count = 0;
      batch.name = 'procedural-room-lights';
      batch.frustumCulled = batch.visible = false;
      batch.layers.set(1);
      root.add(batch);
    }
    const count = Math.min(perBuilding, lights.length, limit - batch.count);
    for (let i = 0; i < count; i++) {
      const index = Math.floor(random() * lights.length), light = lights[index];
      lights[index] = lights[lights.length - 1];
      lights.pop();
      model.position.set(light.x, light.y, light.z);
      model.rotation.y = light.yaw;
      model.scale.set(light.width, light.rise, 1);
      model.updateMatrix();
      batch.setMatrixAt(batch.count, model.matrix.premultiply(glass.matrixWorld));
      paint.setHex(random() < 0.7 ? 0xffd49d : 0xe5f2ff).multiplyScalar(0.16 + random() * 0.45);
      owners[batch.count] = lm.id;
      batch.setColorAt(batch.count++, paint);
    }
    batch.instanceMatrix.needsUpdate = batch.instanceColor.needsUpdate = true;
  }
  return {
    collect,
    forget(ids) {
      if (!batch) return;
      let n = 0;
      for (let i = 0; i < batch.count; i++) {
        if (ids.has(owners[i])) continue;
        if (n !== i) {
          batch.instanceMatrix.array.copyWithin(n*16, i*16, i*16+16);
          batch.instanceColor.array.copyWithin(n*3, i*3, i*3+3);
          owners[n] = owners[i];
        }
        n++;
      }
      if (n !== batch.count) {
        batch.count = owners.length = n;
        batch.instanceMatrix.needsUpdate = batch.instanceColor.needsUpdate = true;
      }
    },
    light(lod, factor) {
      if (!batch) return;
      batch.visible = lod === 'high' && factor > 0;
      batch.material.color.setScalar(factor);
    },
    reset() {
      owners.length = 0;
      if (!batch) return;
      batch.removeFromParent();
      batch.geometry.dispose();
      batch.material.dispose();
      batch.dispose();
      batch = null;
    },
  };
}
