#!/usr/bin/env node
// The main portal switches to a new submodule pin only after the matching
// project's static Pages publication can actually be fetched.
import fs from 'node:fs';
import path from 'node:path';

const catalog = JSON.parse(fs.readFileSync('catalog.json', 'utf8'));
const pending = new Map(Object.entries(catalog.submodules || {}));
const deadline = Date.now() + 5 * 60_000;

const transportChecks = new Map();
for (const region of catalog.regions || []) {
  if (region.status !== 'ready' || !region.path) continue;
  const manifestPath = path.join(region.path, 'manifest.json');
  if (!fs.existsSync(manifestPath)) continue;
  const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
  if (!manifest.layers?.airfield) continue;
  const cityId = path.posix.dirname(region.id);
  const relative = region.id.slice(cityId.length + 1);
  const metroPath = path.join(cityId, 'metro.json');
  const metro = fs.existsSync(metroPath) ? JSON.parse(fs.readFileSync(metroPath, 'utf8')) : null;
  const override = metro?.districtLayers?.[region.id] || metro?.districtLayers?.[relative] || {};
  const layers = {};
  for (const key of ['airfield', 'airfieldNetwork']) {
    const ref = override[key] || manifest.layers[key];
    if (ref) layers[key] = ref;
  }
  for (const key of ['roads', 'roadNetwork', 'ambientPaths']) {
    const ref = metro ? override[key] : manifest.layers[key];
    if (ref) layers[key] = ref;
  }
  const checks = transportChecks.get(cityId) || [];
  checks.push({ relative, layers });
  transportChecks.set(cityId, checks);
}

async function verifyTransportAssets(cityId, info) {
  for (const { relative, layers } of transportChecks.get(cityId) || []) {
    const root = `${info.pagesRootUrl}/${relative}/`;
    const query = `?commit=${encodeURIComponent(info.commit)}&check=${Date.now()}`;
    const options = { cache: 'no-store', signal: AbortSignal.timeout(12_000) };
    const response = await fetch(`${root}manifest.json${query}`, options);
    if (!response.ok) throw new Error(`Airport manifest HTTP ${response.status}`);
    const published = await response.json();
    for (const [key, reference] of Object.entries(layers)) {
      if (published.layers?.[key] !== reference) throw new Error(`Airport Pages missing ${relative}/${key}; rebuild city Pages with current staging rules`);
      const asset = await fetch(`${root}${reference}${query}`, { ...options, method: 'HEAD', signal: AbortSignal.timeout(12_000) });
      if (!asset.ok) throw new Error(`Airport asset ${relative}/${reference}: HTTP ${asset.status}`);
    }
  }
}

while (pending.size) {
  await Promise.all([...pending].map(async ([cityId, info]) => {
    if (!info.pagesRootUrl) throw new Error(`Missing Pages URL for ${cityId}`);
    try {
      const url = `${info.pagesRootUrl}/release.json?commit=${encodeURIComponent(info.commit)}&check=${Date.now()}`;
      const response = await fetch(url, { cache: 'no-store', signal: AbortSignal.timeout(12_000) });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const release = await response.json();
      if (release.schemaVersion !== 'theworld.city-pages/v1' || release.cityId !== cityId ||
          release.sourceCommit !== info.commit || !release.cityLevelOnly) {
        throw new Error(`published commit ${release.sourceCommit || 'unknown'}; expected ${info.commit}`);
      }
      if (!Number.isFinite(release.assetBytes) || release.assetBytes > 1_000_000_000) throw new Error('Invalid city asset size');
      await verifyTransportAssets(cityId, info);
      console.log(`✓ ${cityId}: ${info.commit.slice(0, 8)} · ${(release.assetBytes / 1e6).toFixed(1)} MB`);
      pending.delete(cityId);
    } catch (error) {
      console.log(`Waiting for ${cityId}: ${error.message}`);
    }
  }));
  if (!pending.size) break;
  if (Date.now() >= deadline) throw new Error(`City Pages publication not ready: ${[...pending.keys()].join(', ')}`);
  await new Promise(resolve => setTimeout(resolve, 15_000));
}
