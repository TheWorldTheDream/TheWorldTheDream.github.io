import { createBuildingCollision } from './theworld-collision.mjs';
import { builtins } from '../plugins/builtin/catalog.js';
import { resolvePlugin } from './theworld-plugin-manifest.mjs';
import { createWasmPlugin, createModelPool, disposeModel } from './theworld-wasm-plugin.mjs';

// Exactly one camera owner, any enabled overlays run after it. The previous
// controller survives a cancelled/invalid download or a failed first tick.
export function createPluginHost(context) {
  const { scene, camera, region, keys, hooks = {} } = context;
  const registry = new Map(builtins.map(item => [item.id, item]));
  const overlays = new Map(), starts = new Map(), installing = new Set();
  const systems = new Map();
  const acquire = createModelPool();
  const collision = createBuildingCollision(region);
  const shared = {...context, collision,
    currentFocus: () => active?.focus || context.orbit.target,
    currentHeading: () => active?.heading,
    currentController: () => active,
    controllerPending: () => [...starts.keys()].some(id => registry.get(id)?.kind === 'controller'),
    focusMap: goal => enable('map',goal),
  };
  // Source-controlled overlays can share a scene service without multiplying
  // its simulation rate or leaking state to another viewer. No WASM imports.
  function useSystem(create) {
    if (disposed) return;
    if (!systems.has(create)) {
      const system=create(shared);
      if (system.root) scene.add(system.root);
      systems.set(create,system);
    }
    return systems.get(create);
  }
  let active, disposed = false, intensity = 0.65;
  const available = spec => !spec.available || spec.available(region);
  const notify = () => {
    if (disposed) return;
    hooks.onPluginsChanged?.(Array.from(registry.values(), spec => ({
      ...spec, available: available(spec), active: spec.id === active?.id || overlays.has(spec.id),
      pending: starts.has(spec.id),
    })));
    hooks.onAutoTourChange?.(!!active?.auto, !!active?.hasTour);
  };
  const release = instance => {
    if (!instance) return;
    instance.root?.removeFromParent();
    instance.dispose?.();
    if (!instance.ownsModels) disposeModel(instance.root);
  };
  function fault(spec, error) {
    if (disposed) return;
    if (spec.kind === 'overlay') {
      release(overlays.get(spec.id));
      overlays.delete(spec.id);
    } else if (active?.id === spec.id) {
      enable('map', context.overview);
    }
    hooks.onPluginError?.(spec, error);
    notify();
  }

  function cancel(id) {
    const start = starts.get(id);
    if (start) { starts.delete(id); start.abort(); }
  }

  // Keep transfer events separate from registry changes. Rebuilding the
  // toolbar for every HTTP chunk would also steal focus from the user.
  function track(operation, spec, stop) {
    const task = {spec, cancel:stop};
    let closed = false;
    function close() {
      if (closed) return;
      closed = true;
      operation.signal.removeEventListener('abort',close);
      hooks.onPluginProgress?.(task,null);
    }
    operation.signal.addEventListener('abort',close,{once:true});
    return {close, update(event) { if (!closed) hooks.onPluginProgress?.(task,event); }};
  }

  async function enable(id, goal) {
    const spec = registry.get(id);
    if (!spec || !available(spec) || spec.kind === 'library' || disposed) return false;
    const isController = spec.kind === 'controller';
    if (isController) {
      for (const key of starts.keys()) if (registry.get(key)?.kind === 'controller') cancel(key);
      if (active?.id === id) {
        if (goal) active.flyTo?.(goal);
        notify();
        return true;
      }
    } else if (overlays.has(id) || starts.has(id)) return true;
    else if (overlays.size + [...starts.keys()].filter(k => registry.get(k)?.kind === 'overlay').length >= 6) {
      hooks.onPluginError?.(spec, Error('Maximum 6 overlays'));
      return false;
    }
    const start = new AbortController();
    const progress = track(start,spec,()=>{ if (starts.get(id)===start) { cancel(id); notify(); } });
    const ctx = { ...shared, useSystem, onProgress:progress.update, acquireModel:url=>acquire(url,progress.update),
      signal:start.signal,
      onAuto: () => notify(), onFault: error => fault(spec, error) };
    starts.set(id, start);
    notify();
    try {
      let instance;
      if (spec.builtin) {
        progress.update({stage:'module'});
        const mod = await spec.load();
        start.signal.throwIfAborted();
        progress.update({stage:'initialize'});
        instance = await mod.create(ctx);
      } else instance = await createWasmPlugin(spec, ctx, ctx.acquireModel, start.signal);
      if (disposed || start.signal.aborted) { release(instance); return false; }
      if (!spec.builtin) spec.wasmBytes = instance.wasmBytes;
      instance.id = id;
      if (isController) {
        instance.activate?.(goal);
        release(active);
        active = instance;
        keys.clear();
        camera.fov = instance.fov || 46;
        camera.updateProjectionMatrix();
      } else {
        if (spec.builtin && 'intensity' in instance) instance.intensity = intensity;
        overlays.set(id, instance);
      }
      if (instance.root) {
        instance.root.name = 'plugin:' + id;
        instance.root.traverse(node => node.layers.set(1));
        scene.add(instance.root);
      }
      if (isController) hooks.onModeChange?.(id);
      return true;
    } catch (error) {
      if (!start.signal.aborted) hooks.onPluginError?.(spec, error);
      start.abort();
      return false;
    } finally {
      progress.close();
      if (starts.get(id) === start) starts.delete(id);
      notify();
    }
  }
  async function disable(id) {
    cancel(id);
    if (active?.id === id && id !== 'map') await enable('map', context.overview);
    if (overlays.has(id)) {
      release(overlays.get(id));
      overlays.delete(id);
    }
    notify();
  }
  return {
    get active() { return active; },
    enable, disable, useSystem,
    collision,
    setWeatherIntensity(value) {
      intensity = Math.max(0.05, Math.min(1, Number(value) || 0.65));
      for (const layer of overlays.values()) if ('intensity' in layer) layer.intensity = intensity;
    },
    async install(url, kind, signal) {
      signal?.throwIfAborted();
      if (disposed) return;
      const operation = new AbortController();
      const cancelInstall = () => operation.abort();
      signal?.addEventListener('abort',cancelInstall, {once:true});
      installing.add(operation);
      const progress = track(operation,null,cancelInstall);
      try {
        const spec = await resolvePlugin(url, {signal:operation.signal, kind, onProgress:progress.update});
        operation.signal.throwIfAborted();
        if (disposed) return;
        const existing = registry.get(spec.id);
        if (existing) {
          if (!existing.builtin && existing.url === spec.url) return existing;
          throw Error('This plugin ID is already in use');
        }
        if (registry.size >= builtins.length + 24) throw Error('Maximum 24 external plugins');
        registry.set(spec.id, spec);
        notify();
        return spec;
      } finally {
        progress.close();
        signal?.removeEventListener('abort',cancelInstall);
        installing.delete(operation);
      }
    },
    async remove(id) {
      if (registry.get(id)?.builtin) return;
      await disable(id);
      registry.delete(id);
      notify();
    },
    setAuto(value) { active?.setAuto?.(value); notify(); },
    step(dt, now, elapsed = dt) {
      active.step(active.fixedStep ? elapsed : dt, now);
      for (const overlay of overlays.values()) overlay.step(dt, now);
      for (const system of systems.values()) system.step(dt,now,elapsed);
    },
    surfacesChanged() {
      active?.onSurfacesChanged?.();
      for (const system of systems.values()) system.onSurfacesChanged?.();
    },
    dispose() {
      disposed = true;
      for (const request of installing) request.abort();
      for (const key of starts.keys()) cancel(key);
      for (const overlay of overlays.values()) release(overlay);
      for (const system of systems.values()) release(system);
      systems.clear();
      release(active);
      overlays.clear();
      registry.clear();
    },
  };
}
