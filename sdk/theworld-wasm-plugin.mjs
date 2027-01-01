import * as THREE from '../vendor/three/three.webgpu.js';
import { GLTFLoader } from '../vendor/three/addons/loaders/GLTFLoader.js';
import { fetchBytes } from './theworld-plugin-manifest.mjs';
import { withFollowCamera } from './theworld-follow-camera.mjs';
import { builtins } from '../plugins/builtin/catalog.js';

import { validateModel, LIMIT } from './theworld-plugin-model.mjs';
const MB = 1024 * 1024;
const KEYS = [
  ['KeyW', 'ArrowUp'], ['KeyS', 'ArrowDown'], ['KeyA', 'ArrowLeft'], ['KeyD', 'ArrowRight'],
  ['KeyE', 'PageUp'], ['KeyQ', 'PageDown'], ['Space'], ['ShiftLeft', 'ShiftRight'], ['KeyC'],
];

export function disposeModel(root) {
  const resources = new Set();
  root?.traverse(obj => {
    if (obj.isInstancedMesh) resources.add(obj);
    if (obj.geometry) resources.add(obj.geometry);
    for (const mat of [obj.material].flat()) {
      if (!mat) continue;
      resources.add(mat);
      for (const tex of Object.values(mat)) if (tex?.isTexture) resources.add(tex);
    }
  });
  for (const resource of resources) resource.dispose();
}

async function loadModel(url, signal) {
  if (url.startsWith('builtin:')) {
    const plugin = builtins.find(p => p.id === url.slice(8));
    const mod = await plugin.load();
    return mod.createModel(signal);
  }
  const bytes = await fetchBytes(url, LIMIT, signal);
  validateModel(bytes);
  const manager = new THREE.LoadingManager();
  manager.setURLModifier(address => {
    if (!address.startsWith('blob:')) throw Error('External GLB reference');
    return address;
  });
  const {scene} = await new GLTFLoader(manager).parseAsync(bytes, '');
  return scene;
}

export function createModelPool() {
  const cache = new Map();
  return function acquire(url) {
    if (!cache.has(url)) {
      const aborter = new AbortController();
      const promise = loadModel(url, aborter.signal);
      cache.set(url, {promise, aborter, refs: 0});
    }
    const record = cache.get(url);
    record.refs++;
    let released = false;
    return {
      scene: record.promise.then(model => model.clone(true)),
      release() {
        if (released) return;
        released = true;
        if (--record.refs) return;
        cache.delete(url);
        record.aborter.abort();
        record.promise.then(disposeModel, () => {});
      },
    };
  };
}

export async function createWasmPlugin(spec, ctx, acquire, signal) {
  const controller = spec.kind === 'controller';
  const {camera, region, keys} = ctx;
  const root = new THREE.Group();
  const focus = ctx.currentFocus().clone();
  const leases = [];
  const previous = new THREE.Vector3(), intended = new THREE.Vector3(), forward = new THREE.Vector3();
  let first = true;
  let worker, timer, stopped = false, ready = false, waiting = false;
  let models, dt = 0, elapsed = 0, latest, speed = 0, dx = 0, dy = 0, wheel = 0;
  let ground = NaN, sampledX = Infinity, sampledZ = Infinity, sampledAt = -1;
  let initResolve, initReject;
  const initialized = new Promise((resolve,reject) => { initResolve = resolve; initReject = reject; });
  function dispose() {
    if (stopped) return;
    stopped = true;
    signal.removeEventListener('abort', cancel);
    clearTimeout(timer);
    worker?.terminate();
    for (const lease of leases) lease.release();
    root.removeFromParent();
  }
  function fail(error) {
    if (stopped) return;
    dispose();
    if (ready) ctx.onFault(error);
    else initReject(error);
  }
  function cancel() { fail(new DOMException('Plugin stopped', 'AbortError')); }
  function send(data, transfer, budget) {
    waiting = true;
    // CPU watchdog for external code only. Never retries or times out a city download.
    timer = setTimeout(() => fail(Error('WASM execution exceeded budget')), budget);
    worker.postMessage(data, transfer);
  }
  function frame(delta) {
    elapsed += delta;
    dt = Math.min(0.12, dt + delta);
    if (waiting || stopped) return;
    const p = controller ? focus : ctx.currentFocus();
    const mask = KEYS.reduce((m, group, i) => group.some(code => keys.has(code)) ? m | (1 << i) : m, 0);
    if (Math.hypot(p.x - sampledX, p.z - sampledZ) > 12 || sampledAt !== ctx.surfaceVersion()) {
      ground = ctx.sampleElevation(p.x, p.z, false) ?? NaN;
      sampledX = p.x;
      sampledZ = p.z;
      sampledAt = ctx.surfaceVersion();
    }
    const gps = region.localToWgs84(p.x, p.y, p.z);
    send([dt, elapsed, p.x,p.y,p.z, camera.rotation.y,camera.rotation.x, mask, dx,dy,wheel,
      ground, region.sampleWaterHeight?.(p.x,p.z) ?? NaN, gps.lon,gps.lat,gps.altM], [], 1500);
    dt = dx = dy = wheel = 0;
  }
  try {
    signal.throwIfAborted();
    const bytes = await fetchBytes(spec.wasm, 4*MB, signal);
    for (const url of spec.models) leases.push(acquire(url));
    signal.addEventListener('abort', cancel, {once: true});
    worker = new Worker(new URL('./theworld-plugin-worker.mjs', import.meta.url), {type:'module', name: spec.id});
    worker.onerror = event => { event.preventDefault(); fail(Error(event.message || 'WASM worker stopped')); };
    worker.onmessage = ({data}) => {
      clearTimeout(timer);
      waiting = false;
      if (stopped) return;
      if (data.error) return fail(Error(data.error));
      if (data.ready) return frame(0);
      latest = data;
      initResolve();
    };
    send({bytes, controller, slots: leases.length}, [bytes], 5000);
    [models] = await Promise.all([Promise.all(leases.map(l => l.scene)), initialized]);
    signal.throwIfAborted();
    ready = true;
    for (const model of models) {
      const pivot = new THREE.Group();
      pivot.visible = false;
      pivot.add(model);
      root.add(pivot);
    }
  } catch (error) {
    dispose();
    throw error;
  }
  let lens = latest.camera?.[6] || 46;
  const follow = controller && spec.cameraControls === 'follow';
  const instance = {
    root, focus, dispose, ownsModels: true,
    get fov() { return lens; },
    get speed() { return speed; },
    drag(x,y) { dx += x; dy += y; },
    wheel(value) { wheel += value; },
    step(delta) {
      if (stopped) return;
      // Pose outputs can arrive a frame later than the controller. Local
      // formations use THIS render frame's heading and focus, even when the
      // worker isn't ready. Extract heading from the camera's forward axis.
      if (!controller && spec.frame === 'leader') {
        root.position.copy(ctx.currentFocus());
        forward.set(0,0,-1).applyQuaternion(camera.quaternion);
        root.rotation.y = ctx.currentHeading?.() ?? Math.atan2(-forward.x,-forward.z);
      }
      if (latest) {
        latest.poses.forEach((pose,i) => {
          const [x,y,z,yaw,pitch,roll,scale] = pose;
          const pivot = root.children[i];
          pivot.visible = scale > 0;
          pivot.position.set(x,y,z);
          pivot.rotation.set(pitch,yaw,roll,'YXZ');
          pivot.scale.setScalar(scale);
        });
        if (controller) {
          const [x,y,z,yaw,pitch,roll,fov] = latest.camera;
          camera.position.set(x,y,z);
          camera.rotation.set(pitch,yaw,roll,'YXZ');
          lens = fov;
          if (!follow && camera.fov !== fov) { camera.fov = fov; camera.updateProjectionMatrix(); }
          const values = latest.focus || [x,y,z,0];
          previous.copy(focus);
          focus.fromArray(values);
          root.position.set(0,0,0);
          if (!first) {
            intended.copy(focus);
            if (ctx.collision.resolve(previous,focus,2)) {
              root.position.subVectors(focus,intended);
              camera.position.add(root.position);
            }
          }
          first = false;
          speed = values[3];
        }
        latest = null;
      }
      frame(delta);
    },
  };
  return follow ? withFollowCamera(instance, ctx, {airborne:true}) : instance;
}
