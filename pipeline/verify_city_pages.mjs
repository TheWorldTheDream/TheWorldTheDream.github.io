#!/usr/bin/env node
// The main portal switches to a new submodule pin only after the matching
// project's static Pages publication can actually be fetched.
import fs from 'node:fs';

const catalog = JSON.parse(fs.readFileSync('catalog.json', 'utf8'));
const pending = new Map(Object.entries(catalog.submodules || {}));
const deadline = Date.now() + 5 * 60_000;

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
