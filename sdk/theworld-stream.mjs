import { createViewSampler } from './theworld-view.mjs?v=15';

// Keep only one plan in flight. Changing focus/quality supersedes work between
// small batches without tearing down the last usable frame or duplicating GLBs.
const yieldFrame = () => new Promise(resolve => {
  if (typeof requestAnimationFrame === 'function') requestAnimationFrame(resolve);
  else setTimeout(resolve, 0);
});

export async function mapLimited(items, limit, fn) {
  const results = [];
  let cursor = 0;
  async function next() {
    while (cursor < items.length) {
      const i = cursor++;
      results[i] = await fn(items[i], i);
    }
  }
  await Promise.all(Array.from({length: Math.min(limit, items.length)}, next));
  return results;
}

export function createCityStream({ enu, city, tiles, districts, initialFocus, initialLod, discover,
  select, onChange, onStatus, onIndex, onFocus, isDisposed, landmark }) {
  let focus = initialFocus, target = initialLod, active = 'low', revision = 0;
  let busy = true, started = false, pending, discovery, failedMetadata = 0;
  let baseRegion, baseWater, waterPending = false, streetView = false;
  let priority = landmark, view, refreshing = false;
  const sampleView = createViewSampler(enu);
  const transfers = new Set();
  function cancelModels() {
    for (const transfer of transfers) transfer.abort();
  }
  const failures = new Set();
  const report = (stage, done = 0, total = 0, modelsFailed = 0) =>
    onStatus?.({stage, done, total, lod: active, target, failed: failedMetadata + failures.size + modelsFailed});
  const distance = sr => {
    const {lon, lat} = sr.manifest.origin;
    const p = enu.wgs84ToLocal(lon, lat);
    return (p.x - focus.x)**2 + (p.z - focus.z)**2;
  };
  const byDistance = (a,b) => distance(a) - distance(b);

  // The first region's water can be considerably slower than its terrain.
  // Keep that transfer independent of every subsequent LOD change too.
  const prepare = (sr, lod, includeRoads = false) => sr.prepareLod(lod, {deferWater: sr === baseRegion, includeRoads});
  async function bootstrap(onPart) {
    // A tile includes massing for every cutout. No overlays or landmark
    // registries are needed to render it. Legacy cities start at the spawn.
    const base = city ? [...select(focus, 'low').keys()].filter(sr => tiles.includes(sr)) : [districts[0]];
    if (!base.length) base.push(tiles.slice().sort(byDistance)[0]);
    baseRegion = base[0];
    if (!baseRegion) throw new Error('Empty city');
    if (!city && await baseRegion.showEntry?.()) return;
    const show = await baseRegion.prepareLod('low', {deferWater:true, onPart});
    show();
  }

  const waterObservers = new Set();
  let waterProgress;
  function ensureBaseWater(observer, signal) {
    if (!baseRegion?.ensureWater || isDisposed()) return;
    if (observer && !signal?.aborted && (waterPending || !baseWater)) {
      waterObservers.add(observer);
      signal?.addEventListener('abort',()=>waterObservers.delete(observer),{once:true});
      if (waterProgress) observer(waterProgress);
    }
    if (baseWater) return baseWater;
    waterPending = true;
    return baseWater = (async () => {
      try {
        await baseRegion.ensureWater(({loaded,total})=>{
          waterProgress = {stage:'water',loaded,total:total && loaded<=total ? total : null};
          for (const update of waterObservers) update(waterProgress);
        });
        if (!isDisposed()) onChange(active);
        return true;
      } catch (error) {
        failures.add(baseRegion.id + '/water');
        console.warn('Water unavailable', baseRegion.id, error);
        return false;
      }
    })().finally(() => {
      waterPending = false;
      waterObservers.clear();
      if (!busy && !isDisposed()) reportCompletion();
    });
  }

  async function prepareCatalog() {
    failedMetadata = await metadata;
    if (isDisposed()) return;
    // The renderer is interactive already. Registry requests run independently
    // of building/road downloads, with a per-district shared promise.
    const order = districts.slice().sort(byDistance);
    await mapLimited(order, 3, async sr => {
      if (isDisposed()) return;
      const registry = Promise.resolve().then(() => sr.ensureLandmarkRegistry()).catch(error => {
        failures.add(sr.id + '/index');
        console.warn('Landmark index unavailable', sr.id, error);
      });
      const airfield = Promise.resolve().then(() => sr.ensureAirfield?.()).catch(error => {
        failures.add(sr.id + '/airfield');
        console.warn('Runway overlay unavailable', sr.id, error);
      });
      await Promise.all([registry,airfield]);
      if (!isDisposed()) onIndex?.(sr);
    });
    if (!isDisposed()) onIndex?.(null);
  }

  async function pass(version) {
    const stale = () => isDisposed() || version !== revision;
    const high = target === 'high';
    const plan = select(focus, target);
    const frame = view;
    refreshing = false;
    const focusGps = enu.localToWgs84(focus.x, 0, focus.z);
    // A sampled route can be on the edge of a large district. Its roads are
    // needed even if two nearby district centres win the building LOD budget.
    const covers = sr => {
      const bounds = sr.manifest.bounds;
      if (!sr.hasRoads || !plan.has(sr) || plan.get(sr)==='surface' || !bounds) return false;
      const [w,s,e,n] = bounds;
      return w<=focusGps.lon && focusGps.lon<=e && s<=focusGps.lat && focusGps.lat<=n;
    };
    const roadOwner = streetView && (covers(baseRegion) ? baseRegion :
      [...plan.keys()].filter(covers).sort(byDistance)[0]);
    const preferred = priority && districts.find(sr => sr.landmarks.some(lm => lm.id === priority));
    // A selected landmark can sit near a boundary, outside the nearest origins.
    if (high && preferred && plan.has(preferred) && plan.get(preferred) !== 'surface') plan.set(preferred, 'high');
    const detailed = districts.filter(sr => plan.get(sr) === 'high')
      .sort((a,b) => Number(b === preferred) - Number(a === preferred) || byDistance(a,b));
    const stage = new Map();
    for (const [sr, level] of plan) {
      const next = level === 'high' && districts.includes(sr)
        ? sr.lod === 'high' ? 'high' : city && sr.hasLowBuildings ? 'low' : 'mid'
        : level;
      const changeRoads = next === 'low' && sr.hasRoads && !!sr.layers.roads?.visible !== (sr === roadOwner);
      if (sr.lod !== next || changeRoads) stage.set(sr, next);
    }
    // Replacing a district requires its parent tile to change in the same
    // frame. Distant terrain without any buildings can arrive later.
    const rest = [...tiles, ...districts].filter(sr => !plan.has(sr) && sr.lod !== 'surface');
    const changes = [...stage.keys()].sort((a,b)=>Number(b===roadOwner)-Number(a===roadOwner) || byDistance(a,b));
    let done = 0;
    const total = changes.length + rest.length;
    const load = async sr => {
      if (stale()) return;
      const level = stage.get(sr) || 'surface';
      try {
        const commit = await prepare(sr, level, sr === roadOwner && level === 'low');
        if (!stale()) return () => {
          commit();
          if (level === 'surface') sr.releaseDetail();
          failures.delete(sr.id);
        };
      } catch (error) {
        if (stale()) return;
        failures.add(sr.id);
        console.warn('Retaining previous city detail', sr.id, error);
      } finally {
        if (!stale()) report('buildings', ++done, total);
      }
    };
    const independent = async sr => {
      const commit = await load(sr);
      if (stale() || !commit) return;
      commit();
      onChange(active);
    };
    if (total) report('buildings', 0, total);
    if (city) {
      const leaving = rest.filter(sr => districts.includes(sr));
      const commits = await mapLimited([...changes, ...leaving], 4, load);
      if (stale() || commits.some(c => !c)) return;
      for (const commit of commits) commit();
      if (commits.length) {
        active = target === 'low' ? 'low' : 'mid';
        onChange(active);
      }
    } else {
      // Load the focus district before spending bandwidth on distant roads.
      // A focus which is already detailed skips the intermediate downgrade.
      if (target === 'low') active = 'low';
      await mapLimited(changes.filter(sr => sr === roadOwner || detailed.includes(sr)), 2, independent);
      if (stale()) return;
      if (detailed.some(sr => sr.lod === 'mid')) active = 'mid';
    }

    const modelStatus = () => {
      let loaded = 0, count = 0, failed = 0;
      for (const sr of detailed) {
        loaded += sr.landmarkProgress.done;
        failed += sr.landmarkProgress.failed;
        count += sr.landmarkProgress.total;
      }
      report('landmarks', loaded, count, failed);
    };
    const available = sr => !failures.has(sr.id) && !failures.has(sr.id + '/index');
    const next = async (sr, first = false) => {
      if (stale() || !available(sr)) return;
      try {
        const commit = sr.lod !== 'high' ? await prepare(sr, 'high') : null;
        if (stale()) return;
        if (first) {
          sr.planLandmarks(focusGps, priority, frame);
          modelStatus();
        }
        const progress = sr.landmarkProgress;
        if (progress.done < progress.total) {
          const transfer = new AbortController();
          transfers.add(transfer);
          try { await sr.loadLandmarkBatch(transfer.signal); }
          finally { transfers.delete(transfer); }
        }
        else if (!commit) return;
        if (stale()) return;
        commit?.();
        active = 'high';
        onChange(active);
        modelStatus();
      } catch (error) {
        failures.add(sr.id);
        console.warn('Landmark detail unavailable', sr.id, error);
      }
    };
    if (high) {
      // Show the first nearby or explicitly requested models without waiting
      // for the rest of the city's surface layers.
      await mapLimited(detailed, 2, sr => next(sr, true));
      if (stale()) return;
    }

    const backgrounds = city ? rest.filter(sr => !districts.includes(sr))
      : changes.filter(sr => sr !== roadOwner && !detailed.includes(sr));
    await mapLimited(backgrounds, 2, independent);
    if (stale()) return;
    if (!high) {
      if (!failures.size || changes.some(sr => sr.lod === target)) active = target;
      return;
    }
    if (!detailed.length || detailed.some(sr => sr.lod === 'high')) active = 'high';
    while (!stale() && !refreshing) {
      const more = detailed.filter(sr => available(sr) && sr.landmarkProgress.done < sr.landmarkProgress.total);
      if (!more.length) break;
      for (const sr of more) {
        await yieldFrame();
        if (stale()) return;
        await next(sr);
      }
    }
  }

  function reportCompletion() {
    const failed = districts.reduce((sum, sr) => sum + (sr.lod === 'high' ? sr.landmarkProgress.failed : 0), 0);
    report(waterPending ? 'water' : 'ready', 0, 0, failed);
  }

  function schedule() {
    revision++;
    if (!started || (pending && busy) || isDisposed()) return pending;
    busy = true;
    const task = (async () => {
      report('buildings');
      // Do not wait for the city-wide index before preparing nearby geometry.
      discovery ??= prepareCatalog();
      await metadata;
      let version;
      do {
        version = revision;
        await pass(version);
        if (version === revision) await discovery;
      } while (!isDisposed() && (version !== revision || refreshing));
      if (isDisposed()) return;
      busy = false;
      reportCompletion();
      onChange(active);
    })().catch(error => {
      busy = false;
      if (!isDisposed()) {
        failures.add('stream');
        report('partial');
        console.warn('City streaming stopped', error);
      }
    }).finally(() => { if (pending === task) pending = null; });
    pending = task;
    return task;
  }

  let metadata;
  return {
    bootstrap,
    ensureBaseWater,
    cancelModels,
    setStreetView(enabled) {
      if (streetView === enabled) return pending;
      streetView = enabled;
      return schedule();
    },
    get lod() { return active; },
    get pendingLod() { return busy || waterPending ? target : null; },
    beginStreaming() {
      if (started || isDisposed()) return pending;
      started = true;
      const water = ensureBaseWater();
      metadata = discover();
      return Promise.all([schedule(), water]);
    },
    setLod(lod) {
      if (lod === target && !failures.size) return pending;
      target = lod;
      if (lod !== 'high') cancelModels();
      return schedule();
    },
    prioritize(id) {
      if (id !== priority) cancelModels();
      priority = id;
      if (target === 'high') return schedule();
    },
    setViewCenter(point, camera, now, height, traveling) {
      if (isDisposed()) return;
      const {x,z} = point;
      const distance = Math.hypot(x - focus.x, z - focus.z);
      const next = sampleView(point, camera, now, height, traveling);
      if (next) view = next;
      if (distance < 300 && !(next && target === 'high' && distance >= 85)) {
        if (!next || target !== 'high' || !started) return;
        // Let the current batch commit. Panning shouldn't starve downloads.
        if (pending) { refreshing = true; return pending; }
        return schedule();
      }
      if (distance > 2500) cancelModels();
      focus = {x,z};
      onFocus(x,z);
      return schedule();
    },
  };
}
