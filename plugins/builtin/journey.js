import * as THREE from '../../vendor/three/three.webgpu.js';
import { withFollowCamera } from '../../sdk/theworld-follow-camera.mjs';
import { tours } from './tours.js';

export const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
export const lerp = (a, b, t) => a + (b - a) * t;
const rad = THREE.MathUtils.degToRad;

// A route may be a path, two endpoints, or just a spawn (manual navigation).
function routeFor(point, convert, speed) {
  const route = point?.path?.length > 1 ? point.path :
    Number.isFinite(point?.endLon) && Number.isFinite(point?.endLat) ?
      [[point.lon, point.lat, point.altM], [point.endLon, point.endLat, point.endAltM ?? point.altM]] : null;
  if (!route?.every(p => Array.isArray(p) && p.length === 3 && p.every(Number.isFinite))) return;
  const points = route.map(convert);
  const offsets = [0];
  for (let i = 1; i < points.length; i++) offsets.push(offsets[i-1] + points[i-1].distanceTo(points[i]));
  const length = offsets.at(-1);
  if (!length) return;
  function sample(d, out) {
    const distance = clamp(d, 0, length);
    let i = 1;
    while (i < points.length - 1 && offsets[i] <= distance) i++;
    const span = offsets[i] - offsets[i-1];
    return out.lerpVectors(points[i-1], points[i], span ? (distance - offsets[i-1]) / span : 0);
  }
  return { points, sample, length, speed: Math.min(speed, length / 20) };
}

// Common input, ENU route interpolation and follow-camera plumbing. Each
// controller supplies its own motion, model, interactions and camera pose.
export function createJourney(ctx, spec) {
  const { region, keys, camera, reducedMotion, sampleElevation } = ctx;
  const preset = tours[region.id]?.[spec.id];
  const spawn = region.manifest.spawnPoints || {};
  const root = new THREE.Group();
  const rig = spec.model();
  root.add(rig);
  const pos = root.position;
  const previous = new THREE.Vector3(), front = new THREE.Vector3(), rear = new THREE.Vector3();
  const back = new THREE.Vector3(), right = new THREE.Vector3();
  const probe = new THREE.Vector3(Infinity, 0, Infinity);
  const local = ([lon, lat, alt]) => new THREE.Vector3().copy(region.wgs84ToLocal(lon, lat, alt));
  const down = (...codes) => codes.some(k => keys.has(k));
  let time = 0, auto = false, route, lastSurface = -1;
  const player = {
    ...ctx, rig, pos, previous, back, right, down, preset, local, speed: 0, vy: 0,
    yaw: 0, camYaw: 0, pitch: 0, groundY: 0, lookYawOffset: 0, lookPitchOffset: 0,
    setAuto(value) {
      if (auto === value) return;
      auto = value;
      ctx.onAuto(value);
    },
    ground(airborne = false) {
      if (probe.distanceToSquared(pos) < (airborne ? 16 : 0.09) && lastSurface === ctx.surfaceVersion()) return;
      const refreshed = lastSurface !== ctx.surfaceVersion();
      lastSurface = ctx.surfaceVersion();
      probe.copy(pos);
      // For a manual detour, avoid snapping to a different elevated highway.
      let height = airborne ? sampleElevation(pos.x, pos.z, true, Math.max(2200, pos.y + 120), 3200)
        : sampleElevation(pos.x, pos.z, false, player.groundY + 2.1, 9);
      // A newly arrived road can sit above the previous coarse DEM. Only
      // widen the scan on a layer change when the normal window is empty.
      if (height == null && refreshed && !airborne) {
        height = sampleElevation(pos.x, pos.z, false, player.groundY + 6, 3.9);
      }
      if (height == null) return;
      player.groundY = height + (airborne ? 0 : 0.012);
      if (!airborne && !player.vy) pos.y = player.groundY;
    },
  };
  const convert = coords => {
    const p = local(coords);
    if (spec.adjust) spec.adjust(player, p, coords[2]);
    else if (preset?.path && spec.followStreet) return p;
    else {
      const y = sampleElevation(p.x, p.z, false);
      if (y != null && (p.y < y || p.y > y + 25)) p.y = y + 0.12;
    }
    return p;
  };
  // Sample the rendered road deck at the player, not at a distant
  // waypoint. A narrow window keeps us below flyovers on multi-level roads.
  function followStreet() {
    if (!spec.followStreet) return;
    const shift = preset?.laneM ?? 0;
    pos.x += Math.cos(player.yaw)*shift;
    pos.z -= Math.sin(player.yaw)*shift;
    const y = sampleElevation(pos.x,pos.z,false,pos.y+2.1,5);
    if (y !== null) pos.y=y+0.012;
    player.groundY=pos.y;
  }
  function start() {
    probe.set(Infinity, 0, Infinity);
    time = 0;
    player.vy = player.speed = player.lookYawOffset = player.lookPitchOffset = 0;
    const point = spec.spawn?.(player, spawn) || spawn[spec.id] || spawn.drive || region.manifest.origin;
    pos.copy(convert([point.lon, point.lat, point.altM || 0]));
    player.yaw = -rad(point.headingDeg || 0);
    player.pitch = rad(point.pitchDeg || 0);
    const pathSource = preset?.path ? preset : point;
    route = routeFor(pathSource, convert, pathSource.path ? spec.speed : spec.lineSpeed || spec.speed);
    if (route) {
      pos.copy(route.points[0]);
      const b = route.points[1];
      const course = Math.atan2(pos.x - b.x, pos.z - b.z);
      if (spec.lookAround) player.lookYawOffset = player.yaw - course;
      if (pathSource.path || spec.lookAround) player.yaw = course;
    } else spec.start?.(player);
    player.groundY = pos.y;
    followStreet();
    player.camYaw = player.yaw;
    spec.ready?.(player);
  }
  start();
  const supportsAuto = () => !!(route || (preset && spec.tour));
  auto = supportsAuto() && !reducedMotion();

  function tour(dt) {
    time += dt;
    if (!route) return spec.tour?.(player, time, dt);
    const d = (time * route.speed) % route.length;
    route.sample(d, pos);
    route.sample(d + (spec.lookAround ? 48 : 14), front);
    route.sample(d - (spec.lookAround ? 16 : 4), rear);
    if (front.distanceToSquared(rear) > 1) {
      const yaw = Math.atan2(rear.x - front.x, rear.z - front.z);
      player.yaw += Math.atan2(Math.sin(yaw - player.yaw), Math.cos(yaw - player.yaw)) *
        (1 - Math.exp(-dt * (spec.lookAround ? 1.6 : 6)));
    }
    player.speed = route.speed;
    player.groundY = pos.y;
  }

  return withFollowCamera({
    root, focus: pos, fov: spec.fov, shadowSpan: spec.shadowSpan || 510, followStreet: !!spec.followStreet,
    get speed() { return player.speed; },
    get auto() { return auto; },
    get hasTour() { return supportsAuto(); },
    setAuto(value) {
      player.interacted = true;
      if (value && !auto) start();
      player.setAuto(value && supportsAuto());
    },
    onSurfacesChanged() {
      // A coarse DEM can be several metres below the finished road deck.
      // Re-sample a stationary spawn from its surveyed height, not the DEM.
      if (spec.followStreet && !auto && !player.interacted) start();
      if (spec.refreshRoute && !route && (auto || !player.interacted)) {
        start();
        player.setAuto(supportsAuto() && !reducedMotion());
      }
    },
    key(code) {
      if (!['KeyW','KeyA','KeyS','KeyD','ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(code)
          && !spec.extraKeys?.includes(code)) return;
      player.interacted = true;
      if (auto) spec.takeOver?.(player, code);
      player.setAuto(false);
      spec.key?.(player, code);
    },
    drag(dx, dy) {
      if (auto) spec.takeOver?.(player);
      player.interacted = true;
      player.setAuto(false);
      player.yaw -= dx * 0.0048;
      player.pitch = clamp(player.pitch - dy * 0.0036, -0.45, 0.68);
    },
    step(dt, now) {
      previous.copy(pos);
      if (auto) { tour(dt); followStreet(); }
      else {
        const turn = Number(down('KeyA','ArrowLeft')) - Number(down('KeyD','ArrowRight'));
        const move = Number(down('KeyW','ArrowUp')) - Number(down('KeyS','ArrowDown'));
        if (spec.controls) spec.controls(player,dt,turn,move);
        else {
          player.yaw += turn * dt * (spec.turnRate || 1.65);
          const max = spec.sprint && down('ShiftLeft','ShiftRight') ? spec.sprint : spec.maxSpeed;
          player.speed = lerp(player.speed, move * max, Math.min(1, dt * (spec.response || 4.2)));
        }
        back.set(Math.sin(player.yaw), 0, Math.cos(player.yaw));
        right.set(back.z, 0, -back.x);
        spec.move(player, dt);
      }
      spec.constrain?.(player, dt, auto);
      if (!auto && spec.collider && ctx.collision.resolve(previous, pos, ...spec.collider)) {
        player.speed *= 0.65;
      }
      root.rotation.y = player.yaw;
      back.set(Math.sin(player.yaw), 0, Math.cos(player.yaw));
      right.set(back.z, 0, -back.x);
      camera.position.copy(pos);
      camera.rotation.set(player.pitch, player.yaw, 0, 'YXZ');
      spec.camera(player, dt, now, auto);
    },
  }, ctx, { deck: spec.lookAround, pivot: spec.cameraPivot, airborne: spec.airborne });
}
