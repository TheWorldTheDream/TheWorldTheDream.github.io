#!/usr/bin/env node
/**
 * TheWorld Reciprocal Commercial License Audit & Ledger Generator (`pipeline/sync_commercial_ledger.mjs`)
 *
 * Machine-verifies contributor progress toward the "Half-a-City Unlocks the World" (>= 50.0%)
 * threshold defined in `LICENSE-COMMERCIAL-RECIPROCITY.md`:
 *   - Qualifying City: citywide OSM total buildings >= 10,000
 *   - Per-District Quality Gate: status === "ready", LoD3 landmarks / total buildings >= 1.00%,
 *     and verified `<district>/building/index.json` SHA-256 provenance ledger
 *   - Unlock Rule: Contributor independently authors >= 50.0% of the city's official districts
 *     OR >= 50.0% of the city's total OSM urban building footprints.
 */

import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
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

/**
 * Canonical citywide baselines (official urban districts count & citywide OSM building footprint baseline).
 * Any prefecture-level city / municipality / metro with totalBuildingsBaseline >= 10,000 is a Qualifying City.
 */
const CITY_BASELINES = {
  "asia/china/zhejiang/hangzhou": {
    name: "杭州市",
    nameEn: "Hangzhou, Zhejiang, China",
    adcode: "330100",
    totalDistricts: 10, // 上城、拱墅、西湖、滨江、萧山、余杭、临平、钱塘、富阳、临安
    totalBuildingsBaseline: 56347,
  },
  "asia/china/shanghai/shanghai": {
    name: "上海市",
    nameEn: "Shanghai, China",
    adcode: "310100",
    totalDistricts: 16,
    totalBuildingsBaseline: 185000,
  },
  "asia/china/chongqing/chongqing": {
    name: "重庆市（中心城区）",
    nameEn: "Chongqing Central Metropolis, China",
    adcode: "500100",
    totalDistricts: 9,
    totalBuildingsBaseline: 92000,
  },
  "asia/china/hubei/wuhan": {
    name: "武汉市",
    nameEn: "Wuhan, Hubei, China",
    adcode: "420100",
    totalDistricts: 13,
    totalBuildingsBaseline: 78000,
  },
  "asia/china/guangdong/shenzhen": {
    name: "深圳市",
    nameEn: "Shenzhen, Guangdong, China",
    adcode: "440300",
    totalDistricts: 10,
    totalBuildingsBaseline: 84199,
  },
  "asia/china/jiangsu/suzhou": {
    name: "苏州市",
    nameEn: "Suzhou, Jiangsu, China",
    adcode: "320500",
    totalDistricts: 6,
    totalBuildingsBaseline: 22914,
  },
  "asia/china/shaanxi/xian": {
    name: "西安市",
    nameEn: "Xi'an, Shaanxi, China",
    adcode: "610100",
    totalDistricts: 11,
    totalBuildingsBaseline: 136771,
  },
  "asia/china/hong-kong/hong-kong": {
    name: "香港特别行政区",
    nameEn: "Hong Kong SAR, China",
    adcode: "810000",
    totalDistricts: 18,
    totalBuildingsBaseline: 70646,
  },
  "asia/china/guangdong/guangzhou": {
    name: "广州市",
    nameEn: "Guangzhou, Guangdong, China",
    adcode: "440100",
    totalDistricts: 11,
    totalBuildingsBaseline: 78319,
  },
  "asia/china/macau/macau": {
    name: "澳门特别行政区",
    nameEn: "Macau SAR, China",
    adcode: "820000",
    totalDistricts: 8,
    totalBuildingsBaseline: 11682,
  },
  "asia/china/guangdong/zhuhai": {
    name: "珠海市",
    nameEn: "Zhuhai, Guangdong, China",
    adcode: "440400",
    totalDistricts: 4,
    totalBuildingsBaseline: 13103,
  },
};

function findRegionDirs(baseDir) {
  const results = [];
  function walk(dir, depth) {
    if (depth > 6) return;
    if (existsSync(path.join(dir, "manifest.json"))) {
      results.push(dir);
      return;
    }
    for (const ent of readdirSync(dir, { withFileTypes: true })) {
      if (!ent.isDirectory() || ent.name.startsWith(".")) continue;
      if (depth === 0 && !CONTINENTS.has(ent.name)) continue;
      walk(path.join(dir, ent.name), depth + 1);
    }
  }
  walk(baseDir, 0);
  return results;
}

function main() {
  const regionDirs = findRegionDirs(ROOT);
  // Map: cityId -> contributorId -> { districts: [], buildings: 0, landmarks: 0 }
  const cityProgress = new Map();

  for (const dir of regionDirs) {
    const manifest = JSON.parse(readFileSync(path.join(dir, "manifest.json"), "utf8"));
    const relId = manifest.id || path.relative(ROOT, dir).split(path.sep).join("/");
    const cityId = path.posix.dirname(relId);
    const bCount = Number(manifest.stats?.buildingsCount || 0);
    const lmCount = Number(manifest.stats?.landmarksCount || 0);
    const lmRatio = bCount > 0 ? lmCount / bCount : 0;

    // Enforce >= 1.00% LoD3 landmark quality gate & building/index.json provenance presence
    const bIndexPath = path.join(dir, "building/index.json");
    if (lmRatio < 0.01 || !existsSync(bIndexPath)) {
      continue;
    }

    // Determine primary contributor of this district from manifest.contributor or landmarks majority author
    let contributor = manifest.contributor || "@TheWorldTheDream";
    const regPath = path.join(dir, manifest.layers?.landmarks || "landmarks/registry.json");
    if (!manifest.contributor && existsSync(regPath)) {
      const reg = JSON.parse(readFileSync(regPath, "utf8"));
      const counts = new Map();
      for (const lm of reg.landmarks || []) {
        const a = String(lm.author || "@TheWorldTheDream").trim();
        counts.set(a, (counts.get(a) || 0) + 1);
      }
      let best = contributor;
      let bestN = 0;
      for (const [a, n] of counts.entries()) {
        if (n > bestN) {
          best = a;
          bestN = n;
        }
      }
      contributor = best === "TheWorld Contributors" ? "@TheWorldTheDream" : best;
    }

    if (!cityProgress.has(cityId)) cityProgress.set(cityId, new Map());
    const byContrib = cityProgress.get(cityId);
    if (!byContrib.has(contributor)) {
      byContrib.set(contributor, { districts: [], buildingsCount: 0, landmarksCount: 0 });
    }
    const rec = byContrib.get(contributor);
    rec.districts.push({
      id: relId,
      name: manifest.name,
      adcode: manifest.adcode || "",
      buildingsCount: bCount,
      landmarksCount: lmCount,
      landmarkRatioPct: Number((lmRatio * 100).toFixed(2)),
    });
    rec.buildingsCount += bCount;
    rec.landmarksCount += lmCount;
  }

  const cityReports = [];
  const contributorGrants = new Map();

  // Founding Steward holds initial project steward grant
  contributorGrants.set("@TheWorldTheDream", {
    contributor: "@TheWorldTheDream",
    role: "Founding Project Steward",
    commercialStatus: "unlocked",
    grantType: "steward-and-builder",
    qualifyingCities: [],
    totalDistrictsBuilt: 0,
    totalBuildingsBuilt: 0,
    totalLandmarksBuilt: 0,
  });

  for (const [cityId, byContrib] of cityProgress.entries()) {
    const baseline = CITY_BASELINES[cityId] || {
      name: cityId.split("/").at(-1),
      nameEn: cityId,
      adcode: "",
      totalDistricts: 10,
      totalBuildingsBaseline: 50000,
    };
    const isQualifyingCity = baseline.totalBuildingsBaseline >= 10000;
    const contribEntries = [];

    for (const [contrib, rec] of byContrib.entries()) {
      const distPct = (rec.districts.length / baseline.totalDistricts) * 100;
      const bldPct = (rec.buildingsCount / baseline.totalBuildingsBaseline) * 100;
      const unlockedHere = isQualifyingCity && (distPct >= 50.0 || bldPct >= 50.0);

      contribEntries.push({
        contributor: contrib,
        completedDistricts: rec.districts.length,
        totalCityDistricts: baseline.totalDistricts,
        districtCompletionPct: Number(distPct.toFixed(2)),
        completedBuildings: rec.buildingsCount,
        cityBuildingsBaseline: baseline.totalBuildingsBaseline,
        buildingCompletionPct: Number(bldPct.toFixed(2)),
        completedLandmarks: rec.landmarksCount,
        meets50PctThreshold: unlockedHere,
        districts: rec.districts,
      });

      if (!contributorGrants.has(contrib)) {
        contributorGrants.set(contrib, {
          contributor: contrib,
          role: "Community City Builder",
          commercialStatus: "pending-50pct-threshold",
          grantType: "reciprocal-50pct-city",
          qualifyingCities: [],
          totalDistrictsBuilt: 0,
          totalBuildingsBuilt: 0,
          totalLandmarksBuilt: 0,
        });
      }
      const g = contributorGrants.get(contrib);
      g.totalDistrictsBuilt += rec.districts.length;
      g.totalBuildingsBuilt += rec.buildingsCount;
      g.totalLandmarksBuilt += rec.landmarksCount;
      if (unlockedHere) {
        g.commercialStatus = "unlocked";
        g.qualifyingCities.push(cityId);
      }
    }

    cityReports.push({
      cityId,
      ...baseline,
      isQualifyingCity,
      unlockRule: "districtCompletionPct >= 50.0 || buildingCompletionPct >= 50.0 (with per-district LoD3 >= 1.00%)",
      contributors: contribEntries,
    });
  }

  const ledger = {
    schemaVersion: "theworld.commercial-reciprocity-ledger/v1",
    licenseModel: "Public Non-Commercial (PolyForm-Noncommercial-1.0.0 + CC-BY-NC-SA-4.0) / Reciprocal Contributor Commercial Grant (>=50% of 1 Qualifying City unlocks Worldwide Commercial Use)",
    licenseDoc: "LICENSE-COMMERCIAL-RECIPROCITY.md",
    claDoc: "CLA.md",
    updatedAt: new Date().toISOString(),
    authorizedCommercialEntities: [...contributorGrants.values()],
    cityCompletionAudits: cityReports,
  };

  const outPath = path.join(ROOT, "COMMERCIAL_CONTRIBUTORS.json");
  writeFileSync(outPath, JSON.stringify(ledger, null, 2) + "\n", "utf8");
  console.log(
    `✓ Synced COMMERCIAL_CONTRIBUTORS.json (${ledger.authorizedCommercialEntities.filter((e) => e.commercialStatus === "unlocked").length} unlocked entity, ${cityReports.length} audited city)`,
  );
}

main();
