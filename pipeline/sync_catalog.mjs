#!/usr/bin/env node
/**
 * Auto-scans administrative directory trees (inline + git submodules)
 * and updates root `catalog.json` and city-level `index.json` while preserving
 * open-bounty / federated entries.
 */

import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import path from "node:path";
import process from "node:process";

const ROOT = process.cwd();
const CONTINENTS = new Set([
  "asia",
  "europe",
  "north-america",
  "south-america",
  "africa",
  "oceania",
  "antarctica",
]);

function detectMountType(regionDir) {
  let cur = path.resolve(regionDir);
  const rootAbs = path.resolve(ROOT);
  while (cur.startsWith(rootAbs) && cur !== rootAbs) {
    const gitMarker = path.join(cur, ".git");
    if (existsSync(gitMarker)) {
      const st = statSync(gitMarker);
      if (st.isFile() || st.isDirectory()) return "submodule";
    }
    const parent = path.dirname(cur);
    if (parent === cur) break;
    cur = parent;
  }
  return "inline";
}

function scanReadyRegions() {
  const found = [];
  function walk(dir, depth) {
    if (depth > 6) return;
    const manifestPath = path.join(dir, "manifest.json");
    if (existsSync(manifestPath)) {
      const m = JSON.parse(readFileSync(manifestPath, "utf8"));
      const relPath = path.relative(ROOT, dir).split(path.sep).join("/");
      const parts = relPath.split("/");
      const lods = [];
      if (m.layers?.buildings?.low) lods.push("low");
      if (m.layers?.buildings?.mid) lods.push("mid");
      if (m.layers?.landmarks) lods.push("high");

      found.push({
        id: m.id || relPath,
        name: m.name,
        nameEn: m.nameEn,
        adcode: m.adcode || "",
        continent: parts[0] || "",
        country: parts[1] || "",
        province: parts[2] || "",
        city: parts[3] || "",
        district: parts[4] || parts.at(-1) || "",
        status: "ready",
        mount: detectMountType(dir),
        path: relPath,
        manifest: "manifest.json",
        bounds: m.bounds,
        origin: m.origin,
        lods,
        stats: m.stats || {},
        tags: ["threejs", "glb", "terrain", "lod1", "lod2", ...(lods.includes("high") ? ["lod3-landmarks"] : [])],
      });
      return;
    }
    for (const ent of readdirSync(dir, { withFileTypes: true })) {
      if (!ent.isDirectory() || ent.name.startsWith(".")) continue;
      if (depth === 0 && !CONTINENTS.has(ent.name)) continue;
      walk(path.join(dir, ent.name), depth + 1);
    }
  }
  walk(ROOT, 0);
  return found;
}

const DEFAULT_BOUNTIES = [
  {
    id: "asia/china/chongqing/chongqing/yuzhong",
    name: "重庆市渝中区（长江嘉陵江两江交汇 · 朝天门）",
    nameEn: "Yuzhong Peninsula, Chongqing (Yangtze Two-Rivers Confluence)",
    adcode: "500103",
    continent: "asia",
    country: "china",
    province: "chongqing",
    city: "chongqing",
    district: "yuzhong",
    status: "open-bounty",
    mount: "submodule",
    path: "asia/china/chongqing/chongqing/yuzhong",
    manifest: "manifest.json",
    bounds: [106.48, 29.53, 106.60, 29.59],
    origin: { lon: 106.582, lat: 29.566, altM: 0 },
    lods: ["low", "mid", "high"],
    tags: ["bounty", "yangtze-cruise", "cyberpunk-cliff-city"],
  },
  {
    id: "asia/china/shanghai/shanghai/pudong",
    name: "上海市浦东新区（陆家嘴 · 黄浦江岸）",
    nameEn: "Pudong Lujiazui, Shanghai (Huangpu Riverfront)",
    adcode: "310115",
    continent: "asia",
    country: "china",
    province: "shanghai",
    city: "shanghai",
    district: "pudong",
    status: "open-bounty",
    mount: "submodule",
    path: "asia/china/shanghai/shanghai/pudong",
    manifest: "manifest.json",
    bounds: [121.48, 31.21, 121.56, 31.26],
    origin: { lon: 121.505, lat: 31.239, altM: 0 },
    lods: ["low", "mid", "high"],
    tags: ["bounty", "supertall-trio", "river-cruise"],
  },
  {
    id: "asia/china/hubei/wuhan/wuchang",
    name: "武汉市武昌区（长江大桥 · 黄鹤楼江岸）",
    nameEn: "Wuchang District, Wuhan (Yangtze Bridge & Yellow Crane Tower)",
    adcode: "420106",
    continent: "asia",
    country: "china",
    province: "hubei",
    city: "wuhan",
    district: "wuchang",
    status: "open-bounty",
    mount: "submodule",
    path: "asia/china/hubei/wuhan/wuchang",
    manifest: "manifest.json",
    bounds: [114.27, 30.50, 114.38, 30.60],
    origin: { lon: 114.302, lat: 30.545, altM: 0 },
    lods: ["low", "mid", "high"],
    tags: ["bounty", "yangtze-river", "heritage-tower"],
  },
  {
    id: "asia/china/guangdong/shenzhen/nanshan",
    name: "深圳市南山区（深圳湾超级总部 · 后海）",
    nameEn: "Nanshan District, Shenzhen (Shenzhen Bay Super HQ & Houhai)",
    adcode: "440305",
    continent: "asia",
    country: "china",
    province: "guangdong",
    city: "shenzhen",
    district: "nanshan",
    status: "open-bounty",
    mount: "submodule",
    path: "asia/china/guangdong/shenzhen/nanshan",
    manifest: "manifest.json",
    bounds: [113.88, 22.48, 114.01, 22.58],
    origin: { lon: 113.948, lat: 22.518, altM: 0 },
    lods: ["low", "mid", "high"],
    tags: ["bounty", "harbor-skyline", "tech-bay"],
  },
];

function main() {
  const ready = scanReadyRegions();
  const catalogPath = path.join(ROOT, "catalog.json");
  const existing = existsSync(catalogPath)
    ? JSON.parse(readFileSync(catalogPath, "utf8"))
    : { regions: [] };

  const byId = new Map();
  for (const r of DEFAULT_BOUNTIES) byId.set(r.id, r);
  for (const r of existing.regions || []) {
    if (r.mount === "federated" || r.status !== "ready") byId.set(r.id, r);
  }
  for (const r of ready) byId.set(r.id, r);

  const regions = [...byId.values()].sort((a, b) => {
    if (a.status === "ready" && b.status !== "ready") return -1;
    if (a.status !== "ready" && b.status === "ready") return 1;
    return a.id.localeCompare(b.id);
  });

  const catalog = {
    schemaVersion: "theworld.catalog/v1",
    name: "TheWorld — Open-Source 3D Earth by Administrative Divisions",
    description:
      "Public, commercial-safe 3D terrain & Low/Mid/High city models indexed by administrative hierarchy for GitHub Pages + Three.js.",
    updatedAt: new Date().toISOString(),
    defaultRegion: ready.find((r) => r.id === existing.defaultRegion)?.id || ready[0]?.id || "asia/china/zhejiang/hangzhou/xiaoshan",
    regions,
  };

  writeFileSync(catalogPath, JSON.stringify(catalog, null, 2) + "\n", "utf8");

  // Match the full parent path. A city slug alone need not be globally unique.
  for (const city of [
    { id: "asia/china/zhejiang/hangzhou", name: "杭州市", nameEn: "Hangzhou, Zhejiang, China", adcode: "330100" },
    { id: "asia/china/shanghai/shanghai", name: "上海市", nameEn: "Shanghai, China", adcode: "310100" },
    { id: "asia/china/chongqing/chongqing", name: "重庆市", nameEn: "Chongqing, China", adcode: "500000" },
  ]) {
    const districts = regions.filter((r) => path.posix.dirname(r.id) === city.id);
    if (!districts.some((r) => r.status === "ready") || !existsSync(city.id)) continue;
    const file = path.join(ROOT, city.id, "index.json");
    const prev = existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : {};
    const cityIndex = { schemaVersion: "theworld.city-index/v1", ...city, updatedAt: prev.updatedAt, districts };
    if (JSON.stringify(prev) === JSON.stringify(cityIndex)) continue;
    cityIndex.updatedAt = catalog.updatedAt;
    writeFileSync(file, JSON.stringify(cityIndex, null, 2) + "\n", "utf8");
  }

  console.log(
    `✓ Synced catalog.json (${ready.length} ready region(s), ${regions.length - ready.length} open bounty / federated entries)`,
  );
}

main();
