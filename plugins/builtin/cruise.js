import * as THREE from '../../vendor/three/three.webgpu.js';
import { tours } from './tours.js';
import { createJourney, lerp } from './journey.js';

// Keep the source waypoint order and select a real wet run near the desired
// departure. Open water is checked against the loaded GLB, including the
// midpoint between consecutive mapped river waypoints.
function mappedCruisePoint(region, point) {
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

export function createModel() {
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

export async function create(ctx) {
  const { region } = ctx;
  // Only the boat needs to wait for the initial district's measured water.
  ctx.onProgress?.({stage:'water'});
  const water = await region.ensureBaseWater?.(ctx.onProgress,ctx.signal);
  ctx.signal?.throwIfAborted();
  if (water === false) throw Error('Water unavailable');
  const points = region.manifest.spawnPoints || {};
  const a = tours[region.id]?.cruise?.a;
  const start = points.cruise || points.rafting || (a && {lon:a[0],lat:a[1],altM:a[2],headingDeg:0});
  const sources = region.contextTiles?.length ? region.contextTiles : region.subRegions || [region];
  if (start && !mappedCruisePoint(region,start)) {
    await Promise.all(sources.filter(sr=>sr.layers?.water?.visible).map(sr=>sr.loadAmbientPaths?.()));
    ctx.signal?.throwIfAborted();
  }
  return createJourney(ctx, {
    id: 'cruise', collider:[2.4,1.5], model: createModel, fov: 52, speed: 11.5, maxSpeed: 16, turnRate: 0.45,
    lookAround: true, refreshRoute: true,
    spawn() { return mappedCruisePoint(region, start) || start; },
    adjust(p, pos) {
      const stage = region.sampleWaterHeight?.(pos.x, pos.z);
      if (Number.isFinite(stage)) pos.y = stage;
    },
    start(p) {
      if (!p.preset) return;
      const start = p.local(p.preset.a), end = p.local(p.preset.b);
      p.pos.copy(start);
      p.yaw = Math.atan2(start.x - end.x, start.z - end.z);
      p.pitch = p.lookPitchOffset = 0.02;
    },
    ready(p) {
      p.lookYawOffset = p.preset?.lookYaw ?? p.lookYawOffset;
      const stage = region.sampleWaterHeight?.(p.pos.x, p.pos.z);
      if (Number.isFinite(stage)) p.pos.y = p.groundY = stage;
    },
    tour(p, time) {
      p.pos.lerpVectors(p.local(p.preset.a), p.local(p.preset.b), (time * 0.016) % 1);
      p.speed = 12.5;
    },
    move(p, dt) { p.pos.addScaledVector(p.back, -p.speed * dt); },
    constrain(p, dt, auto) {
      const stage = region.sampleWaterHeight?.(p.pos.x, p.pos.z);
      if (!Number.isFinite(stage)) {
        p.pos.copy(p.previous);
        p.speed = 0;
        if (region.sampleWaterHeight) p.setAuto(false);
        return;
      }
      region.setWaterReflectionStage?.(stage);
      p.pos.y = p.groundY = auto ? stage : lerp(p.previous.y, stage, 1 - Math.exp(-dt * 2.4));
    },
    camera(p, dt, now) {
      p.rig.position.y = Math.sin(now * 0.0013) * 0.05;
      p.rig.rotation.z = Math.sin(now * 0.0011) * 0.006;
      p.rig.rotation.x = Math.cos(now * 0.0014) * 0.004;
      p.rig.userData.radar.rotation.y += dt * 2.4;
      p.camYaw += Math.atan2(Math.sin(p.yaw - p.camYaw), Math.cos(p.yaw - p.camYaw)) * (1 - Math.exp(-dt * 3));
      p.camera.position.x -= Math.sin(p.camYaw) * 21.6;
      p.camera.position.z -= Math.cos(p.camYaw) * 21.6;
      p.camera.position.y += 16.45;
      p.camera.rotation.set(p.pitch + p.lookPitchOffset, p.camYaw + p.lookYawOffset, 0, 'YXZ');
    },
  });
}
