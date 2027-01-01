#!/usr/bin/env node
/**
 * Auto-scans administrative directory trees (inline + git submodules)
 * and updates root `catalog.json` and city-level `index.json` while preserving
 * open-bounty / federated entries.
 */

import { execFileSync } from "node:child_process";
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

const QUALITY_FIELDS = ['recentPhotoVerifiedLandmarksCount', 'recentPhotoVerifiedBuildingCount', 'legacyPhotoAuditPendingCount', 'proceduralLandmarksCount'];

function qualityTotals(districts) {
  const ready = districts.filter(district => district.status === 'ready');
  if (!ready.length || !ready.every(district => QUALITY_FIELDS.every(key => Number.isInteger(district.stats?.[key])))) return {};
  return Object.fromEntries(QUALITY_FIELDS.map(key => [key, ready.reduce((sum, district) => sum + district.stats[key], 0)]));
}

function parseGitSubmodules() {
  const gmPath = path.join(ROOT, ".gitmodules");
  const submodules = {};
  if (!existsSync(gmPath)) return submodules;
  const lines = readFileSync(gmPath, "utf8").split(/\r?\n/);
  let current = null;
  for (const raw of lines) {
    const line = raw.trim();
    const sec = line.match(/^\[submodule\s+"([^"]+)"\]$/);
    if (sec) {
      current = { name: sec[1], path: sec[1], url: "", branch: "main" };
      continue;
    }
    if (!current) continue;
    const kv = line.match(/^([a-zA-Z0-9_-]+)\s*=\s*(.+)$/);
    if (kv) {
      current[kv[1]] = kv[2].trim();
      submodules[current.path] = current;
    }
  }
  const resolved = {};
  for (const [subPath, info] of Object.entries(submodules)) {
    const m = (info.url || "").match(/github\.com[:/]([^/]+\/[^/.]+)(?:\.git)?$/i);
    if (!m) continue;
    const repo = m[1];
    const [owner, project] = repo.split('/');
    let commit = info.branch || "main";
    const subAbs = path.join(ROOT, subPath);
    if (existsSync(path.join(subAbs, ".git"))) {
      try {
        commit = execFileSync("git", ["-C", subAbs, "rev-parse", "HEAD"], { encoding: "utf8" }).trim() || commit;
      } catch {}
    }
    resolved[subPath] = {
      repo,
      branch: info.branch || "main",
      commit,
      rawRootUrl: `https://raw.githubusercontent.com/${repo}/${commit}`,
      pagesRootUrl: `https://${owner.toLowerCase()}.github.io/${encodeURIComponent(project)}`,
    };
  }
  return resolved;
}

function resolveSubmoduleBaseUrl(relPath, submodulesMap, key) {
  for (const [subPath, subInfo] of Object.entries(submodulesMap || {})) {
    if (!subInfo[key]) continue;
    if (relPath === subPath) return subInfo[key];
    if (relPath.startsWith(subPath + "/")) {
      return `${subInfo[key]}/${relPath.slice(subPath.length + 1)}`;
    }
  }
  return undefined;
}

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

// Locally ignored city trees can contain builds that are still being assembled.
// The root catalog publishes mounted or inline city assets only.
function isIgnoredCity(cityPath) {
  try {
    execFileSync("git", ["check-ignore", "--quiet", cityPath], { cwd: ROOT, stdio: "ignore" });
    return true;
  } catch {
    return false;
  }
}

function scanReadyRegions(submodulesMap) {
  const found = [];
  function walk(dir, depth) {
    if (depth > 6) return;
    if (depth === 4 && isIgnoredCity(path.relative(ROOT, dir))) return;
    const manifestPath = path.join(dir, "manifest.json");
    if (existsSync(manifestPath)) {
      const m = JSON.parse(readFileSync(manifestPath, "utf8"));
      const relPath = path.relative(ROOT, dir).split(path.sep).join("/");
      const parts = relPath.split("/");
      const lods = [];
      if (m.layers?.buildings?.low) lods.push("low");
      if (m.layers?.buildings?.mid) lods.push("mid");
      if (m.layers?.landmarks) lods.push("high");
      const rawBaseUrl = resolveSubmoduleBaseUrl(relPath, submodulesMap, 'rawRootUrl');
      const pagesBaseUrl = resolveSubmoduleBaseUrl(relPath, submodulesMap, 'pagesRootUrl');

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
        ...(rawBaseUrl ? { rawBaseUrl } : {}),
        ...(pagesBaseUrl ? { pagesBaseUrl } : {}),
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
  const submodules = parseGitSubmodules();
  const ready = scanReadyRegions(submodules);
  const catalogPath = path.join(ROOT, "catalog.json");
  const existing = existsSync(catalogPath)
    ? JSON.parse(readFileSync(catalogPath, "utf8"))
    : { regions: [] };

  const byId = new Map();
  for (const r of DEFAULT_BOUNTIES) byId.set(r.id, r);
  for (const r of existing.regions || []) {
    if (r.mount === "federated" || r.status !== "ready") byId.set(r.id, r);
  }
  for (const r of ready) {
    const previous = byId.get(r.id);
    byId.set(r.id, previous?.mount === "federated" && previous.baseUrl
      ? { ...r, mount: "federated", baseUrl: previous.baseUrl }
      : r);
  }

  const regions = [...byId.values()].sort((a, b) => {
    if (a.status === "ready" && b.status !== "ready") return -1;
    if (a.status !== "ready" && b.status === "ready") return 1;
    return a.id.localeCompare(b.id);
  });

  const cityDefinitions = [
    { id: "asia/china/zhejiang/hangzhou", name: "杭州市", nameEn: "Hangzhou, Zhejiang, China", adcode: "330100" },
    { id: "asia/china/shanghai/shanghai", name: "上海市", nameEn: "Shanghai, China", adcode: "310100" },
    { id: "asia/china/chongqing/chongqing", name: "重庆市", nameEn: "Chongqing, China", adcode: "500000" },
    { id: "asia/china/jiangsu/suzhou", name: "苏州市", nameEn: "Suzhou, Jiangsu, China", adcode: "320500" },
    { id: "asia/china/guangdong/shenzhen", name: "深圳市", nameEn: "Shenzhen, Guangdong, China", adcode: "440300" },
    { id: "asia/china/shaanxi/xian", name: "西安市", nameEn: "Xi'an, Shaanxi, China", adcode: "610100" },
    { id: "asia/china/hong-kong/hong-kong", name: "香港特别行政区", nameEn: "Hong Kong SAR, China", adcode: "810000" },
    { id: "asia/china/guangdong/guangzhou", name: "广州市", nameEn: "Guangzhou, Guangdong, China", adcode: "440100" },
    { id: "asia/china/macau/macau", name: "澳门特别行政区", nameEn: "Macau SAR, China", adcode: "820000" },
    { id: "asia/china/guangdong/zhuhai", name: "珠海市", nameEn: "Zhuhai, Guangdong, China", adcode: "440400" },
    { id: "north-america/united-states/california/san-francisco", name: "旧金山市", nameEn: "San Francisco, California, USA", adcode: "06075" },
    { id: "oceania/australia/new-south-wales/sydney", name: "悉尼", nameEn: "Sydney, New South Wales, Australia", adcode: "1GSYD" },
  ];
  const metros = new Map((existing.metros || []).filter(m => m.baseUrl).map(m => [m.id, m]));
  for (const city of cityDefinitions) {
    if (isIgnoredCity(city.id)) continue;
    const metroPath = path.join(ROOT, city.id, "metro.json");
    const rawBaseUrl = resolveSubmoduleBaseUrl(city.id, submodules, 'rawRootUrl');
    const pagesBaseUrl = resolveSubmoduleBaseUrl(city.id, submodules, 'pagesRootUrl');
    if (!existsSync(metroPath)) continue;
    const metro = JSON.parse(readFileSync(metroPath, "utf8"));
    const oldMetro = metros.get(city.id);
    const quality = qualityTotals(regions.filter(region => path.posix.dirname(region.id) === city.id));
    for (const overlay of metro.landmarkOverlays || []) {
      for (const key of QUALITY_FIELDS) {
        if (Number.isInteger(overlay.stats?.[key])) quality[key] = (quality[key] || 0) + overlay.stats[key];
      }
    }
    metros.set(city.id, { ...city, path: city.id, manifest: "metro.json", stats: { ...metro.stats, ...quality },
      ...(rawBaseUrl ? { rawBaseUrl } : {}),
      ...(pagesBaseUrl ? { pagesBaseUrl } : {}),
      ...(oldMetro?.baseUrl ? { baseUrl: oldMetro.baseUrl } : {}) });
  }

  const catalog = {
    schemaVersion: "theworld.catalog/v1",
    name: "TheWorld — Open-Source 3D Earth by Administrative Divisions",
    description:
      "Public, commercial-safe 3D terrain & Low/Mid/High city models indexed by administrative hierarchy for GitHub Pages + Three.js.",
    updatedAt: new Date().toISOString(),
    defaultRegion: ready.find((r) => r.id === existing.defaultRegion)?.id || ready[0]?.id || "asia/china/zhejiang/hangzhou/xiaoshan",
    submodules,
    regions,
    metros: [...metros.values()],
  };

  writeFileSync(catalogPath, JSON.stringify(catalog, null, 2) + "\n", "utf8");

  // Match the full parent path. A city slug alone need not be globally unique.
  for (const city of cityDefinitions) {
    if (isIgnoredCity(city.id)) continue;
    // A city index must not pin its own submodule commit because that commit
    // includes the index itself. The root catalog keeps the pinned CDN URL.
    const districts = regions.filter((r) => path.posix.dirname(r.id) === city.id)
      .map(({ rawBaseUrl, pagesBaseUrl, ...district }) => district);
    if (!districts.some((r) => r.status === "ready") || !existsSync(city.id)) continue;
    const file = path.join(ROOT, city.id, "index.json");
    const prev = existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : {};
    let cityIndex;
    if (prev.summary && Array.isArray(prev.districts)) {
      const readyDistricts = districts.filter(district => district.status === 'ready');
      const previousDistricts = new Map(prev.districts.map(district => [district.id, district]));
      const compactDistricts = readyDistricts.map(district => {
        const stats = district.stats || {};
        const quality = Object.fromEntries(QUALITY_FIELDS.filter(key => Number.isInteger(stats[key])).map(key => [key, stats[key]]));
        return { ...previousDistricts.get(district.id), id: district.id, district: district.district, adcode: district.adcode,
          name: district.name, nameEn: district.nameEn, bounds: district.bounds, origin: district.origin,
          buildingsCount: stats.buildingsCount, landmarksCount: stats.landmarksCount,
          landmarkBuildingsCount: stats.landmarkBuildingsCount ?? stats.landmarksCount,
          landmarkRatioPct: Number((100 * (stats.landmarkBuildingsCount ?? stats.landmarksCount ?? 0) / Math.max(1, stats.buildingsCount ?? 0)).toFixed(2)),
          unmodeledOver100mCount: stats.unmodeledOver100mCount ?? 0, ...quality };
      });
      const sum = key => compactDistricts.reduce((total, district) => total + (district[key] || 0), 0);
      cityIndex = { ...prev, summary: { ...prev.summary, districtsCount: compactDistricts.length,
        buildingsCount: sum('buildingsCount'), landmarksCount: sum('landmarksCount'),
        unmodeledOver100mCount: sum('unmodeledOver100mCount'), ...qualityTotals(readyDistricts) }, districts: compactDistricts };
    } else {
      cityIndex = { schemaVersion: "theworld.city-index/v1", ...city, updatedAt: prev.updatedAt, districts };
    }
    if (JSON.stringify(prev) === JSON.stringify(cityIndex)) continue;
    cityIndex.updatedAt = catalog.updatedAt;
    writeFileSync(file, JSON.stringify(cityIndex, null, 2) + "\n", "utf8");
  }

  console.log(
    `✓ Synced catalog.json (${ready.length} ready region(s), ${regions.length - ready.length} open bounty / federated entries)`,
  );
}

main();
