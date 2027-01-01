import { distanceMeters } from './theworld-spatial.mjs';

// Keep completed models in the ranking. Otherwise returning to the same
// viewpoint could fetch the whole registry one "nearest" batch at a time.
export function createLandmarkQueue(landmarks, limit = Infinity) {
  const loaded = new Set(), failed = new Set(), desired = new Set();
  const progress = { done: 0, total: 0, failed: 0 };
  const previews = new Map(), coarse = new Set();
  const batches = new Map();
  let queue = [], lastFocus, lastPriority, lastView, stamp = 0;
  function plan(focus, priority, view, index) {
    if (lastFocus && lastPriority === priority && view === lastView && distanceMeters(focus, lastFocus) < 250) return;
    lastFocus = focus;
    lastPriority = priority;
    lastView = view;
    const ranked = [];
    for (const lm of landmarks) {
      const distance = distanceMeters(focus, lm);
      const base = distance - Math.min(1600, (lm.heightM || 0) * 4);
      if (Number.isFinite(limit) && base > 1800 && lm.id !== priority) continue;
      const screen = view?.(lm);
      const score = lm.id === priority ? -Infinity : base - (screen?.priority || 0);
      ranked.push({lm, score, screen});
    }
    ranked.sort((a,b) => a.score - b.score);
    queue = [];
    previews.clear();
    desired.clear();
    stamp++;
    progress.done = progress.total = progress.failed = 0;
    for (const {lm,screen} of ranked) {
      if (progress.total >= limit) break;
      desired.add(lm.id);
      const preview = index?.get(lm.stats?.sha256);
      if (lm.id !== priority && preview && screen &&
          screen.pixelsPerMeter * preview.maxErrorM * (lm.scale || 1) <= 2.5) previews.set(lm.id,preview);
      progress.total++;
      if (failed.has(lm.id)) { progress.failed++; progress.done++; }
      else if (loaded.has(lm.id) && (!coarse.has(lm.id) || previews.has(lm.id))) progress.done++;
      else queue.push(lm);
    }
    for (const record of batches.values()) if (record.ids.some(id => desired.has(id))) record.last = stamp;
  }
  const weight = lm => previews.get(lm.id)?.bytes || lm.stats?.bytes || lm.bytes || 250000;
  function take() {
    const first = !progress.done || queue[0]?.id === lastPriority;
    const batch = [];
    let bytes = 0;
    while (queue.length && batch.length < (first ? 4 : 24)) {
      const next = queue[0];
      const single = previews.has(next.id) || coarse.has(next.id);
      if (batch.length && (single || bytes + weight(next) > 4_000_000)) break;
      bytes += weight(next);
      batch.push(queue.shift());
      if (single) break;
    }
    return {batch, first};
  }
  function complete(batch, failures, cancelled) {
    for (const lm of batch) {
      if (cancelled?.has(lm.id)) { lastFocus = null; continue; }
      if (failures.has(lm.id)) { failed.add(lm.id); progress.failed++; }
      else loaded.add(lm.id);
      progress.done++;
    }
  }
  function retain(object, items, preview = false) {
    const ids = items.map(lm => lm.id);
    if (!ids.length) return;
    if (preview) coarse.add(ids[0]);
    const bytes = items.reduce((n,lm) => n + (preview ? weight(lm) : lm.stats?.bytes || lm.bytes || 250000), 0);
    batches.set(object, {ids,bytes,last:stamp});
  }
  // Evict whole merged groups only. The current view always wins, even if
  // one of its models exceeds the soft cache budget on its own.
  function trim(dispose) {
    if (!Number.isFinite(limit)) return;
    let bytes = 0;
    const old = [];
    for (const [object, record] of batches) {
      bytes += record.bytes;
      if (record.last < stamp) old.push({object,record});
    }
    for (const {object, record} of old.sort((a,b) => a.record.last-b.record.last)) {
      if (bytes <= 48_000_000 && loaded.size <= limit * 2) break;
      bytes -= record.bytes;
      batches.delete(object);
      for (const id of record.ids) { loaded.delete(id); coarse.delete(id); }
      dispose(object, record.ids);
    }
  }
  function replacePreview(id, dispose) {
    if (!coarse.delete(id)) return;
    for (const [object,record] of batches) if (record.ids[0] === id) {
      batches.delete(object);
      dispose(object, record.ids, true);
      return;
    }
  }
  return {plan, progress, take, complete, loaded, previews, retain, replacePreview, trim};
}
