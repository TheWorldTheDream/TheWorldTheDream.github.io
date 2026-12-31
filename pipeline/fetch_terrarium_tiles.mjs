#!/usr/bin/env node
/**
 * Fetch AWS Open Data Mapzen Terrarium elevation PNG tiles (zoom 13, ~16.5m resolution)
 * covering the greater Hangzhou metropolitan basin [119.90, 29.98, 120.48, 30.46].
 */

import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

const OUT_DIR = path.resolve(process.cwd(), "raw-sources/terrarium-z13");
mkdirSync(OUT_DIR, { recursive: true });

const zoom = 13;
const n = 2 ** zoom;
const bounds = [119.90, 29.86, 120.68, 30.46]; // [west, south, east, north] covering full Hangzhou & Xiaoshan Airport/Estuary

function lonToTileX(lon) {
  return Math.floor(((lon + 180) / 360) * n);
}
function latToTileY(lat) {
  const rad = (lat * Math.PI) / 180;
  return Math.floor(((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * n);
}

const tx0 = lonToTileX(bounds[0]);
const tx1 = lonToTileX(bounds[2]);
const ty0 = latToTileY(bounds[3]); // north has smaller y
const ty1 = latToTileY(bounds[1]);

const jobs = [];
for (let x = tx0; x <= tx1; x++) {
  for (let y = ty0; y <= ty1; y++) {
    jobs.push({ x, y });
  }
}

console.log(`Fetching ${jobs.length} zoom-${zoom} Terrarium DEM tiles (x=${tx0}..${tx1}, y=${ty0}..${ty1})…`);

let idx = 0;
let fetched = 0;
let cached = 0;

async function worker() {
  while (idx < jobs.length) {
    const job = jobs[idx++];
    const dest = path.join(OUT_DIR, `${zoom}-${job.x}-${job.y}.png`);
    if (existsSync(dest)) {
      cached++;
      continue;
    }
    const url = `https://s3.amazonaws.com/elevation-tiles-prod/terrarium/${zoom}/${job.x}/${job.y}.png`;
    let ok = false;
    for (let attempt = 0; attempt < 3; attempt++) {
      try {
        const res = await fetch(url, { signal: AbortSignal.timeout(15000) });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = Buffer.from(await res.arrayBuffer());
        if (buf.byteLength < 100) throw new Error("Empty PNG");
        writeFileSync(dest, buf);
        fetched++;
        ok = true;
        break;
      } catch (err) {
        if (attempt === 2) throw new Error(`Failed ${url}: ${err.message}`);
        await new Promise((r) => setTimeout(r, 400 * (attempt + 1)));
      }
    }
    if (!ok) throw new Error(`Unreachable tile ${job.x},${job.y}`);
  }
}

await Promise.all(Array.from({ length: 12 }, () => worker()));
console.log(`✓ Terrarium zoom-${zoom} cache ready: ${fetched} fetched, ${cached} cached in ${OUT_DIR}`);
