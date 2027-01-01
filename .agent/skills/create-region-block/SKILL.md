---
name: create-region-block
description: Claim and scaffold a new administrative region block (continent/country/province/city/district) in TheWorld with compliant manifest, coordinate anchor, spawn points, and catalog entry. Use when adding a new city or district (e.g., Xihu, Binjiang, Shangcheng, Pudong, Shibuya) to TheWorld.
---

# Skill: Create Administrative Region Block (`create-region-block`)

## When to Use
Use this skill whenever you or a contributor want to create a **new administrative division block** in TheWorld (for example `asia/china/zhejiang/hangzhou/xihu` or `asia/japan/tokyo/shibuya`).

## Pre-Flight Checks
1. Read `docs/ARCHITECTURE.md`, `docs/DATA_SOURCES.md`, and `docs/ACCEPTANCE_CRITERIA.md`.
2. Inspect `catalog.json` to ensure the target region ID is not already `ready` or claimed by another contributor.
3. Confirm the administrative path convention:
   - Lowercase ASCII kebab-case slugs: `<continent>/<country>/<province-or-state>/<city>/<district>`
   - Chinese districts SHOULD include the official 6-digit GB/T 2260 `adcode` in `manifest.json` (e.g., `"330106"` for 西湖区).

## Step-by-Step Procedure

### 1. Define Region Metadata & Coordinate Anchor
Determine:
- **WGS84 Bounding Box (`bounds`)**: `[west, south, east, north]` in decimal degrees (`EPSG:4326`).
  - Keep a single inline block within ~10 km × 15 km so total GLB size stays under the **25 MB** GitHub Pages budget; split larger cities by district.
- **ENU Local Origin (`origin`)**: `{ "lon": <centerLon>, "lat": <centerLat>, "altM": 0 }`.
  - Every `.glb` file in this block MUST use right-handed Y-up meters relative to `origin` (`+X` East, `+Y` Up, `-Z` North).
- **Gameplay Spawn Points (`spawnPoints`)**: Define at least 4 scenario anchors in `manifest.json`:
  - `overview`: Scenic high-altitude 3D map camera viewpoint
  - `drone`: Urban skyline corridor suitable for FPV drone flight
  - `drive`: Arterial avenue intersection for street/open-world driving
  - `rafting`: Major river, lake, or canal starting point for boat/kayak navigation

### 2. Create Standard Directory Tree
Create:
```text
<region-path>/
├── manifest.json
├── terrain/
├── water/
├── roads/
├── buildings/
├── landmarks/
│   └── registry.json
└── building/
    └── index.json
```

### 3. Populate Base Geometry (Zero-Token Pipeline)
Follow the **`build-terrain-and-lod2`** skill (`.agent/skills/build-terrain-and-lod2/SKILL.md`) to compile:
- `terrain/terrain-low.glb` and `terrain/terrain-mid.glb`
- `water/water.glb`
- `roads/roads.glb`
- `buildings/low.glb` (LOD1) and `buildings/mid.glb` (LOD2)

### 4. Register Hero Landmarks (≥100 m + City-Representative Buildings + 5% Release Gate)
Follow **`craft-landmark-lod3`** (`.agent/skills/craft-landmark-lod3/SKILL.md`) to build and register in `landmarks/registry.json`:
1. **100% of Confirmed ≥100 m High-Rise Buildings**: Screen OSM heights and floors, verify each candidate against reliable height sources and physical tower geometry, and build each confirmed tower as a dedicated photo-verified LoD3 `.glb`. Exclude its source footprint from `buildings/mid.glb` via `replacesOsmIds`.
2. **100% of City-Representative Buildings & Hubs**: International airports & ATC towers, high-speed rail stations, Olympic/municipal stadiums & convention centers, signature supertall CBD towers, major museums/theatres, flagship commercial complexes, and national/world heritage monuments MUST all be refined into LoD3 landmarks.
3. **Minimum Density Ratio**: At least `ceil(buildingsCount * 0.05)` distinct, photo-verified landmarks (and `>= 30%` for flagship showcase districts such as Hangzhou Xiaoshan). Calculate the target from the complete deduplicated footprint inventory before modeling. Preserve all valid footprints and report the city's context-layer coverage separately. New regions must meet all three requirements before publication.

Each current photo must be captured within the preceding two calendar years, using date evidence and a concrete observation as specified in `docs/BUILDING_PROVENANCE.md`. Prioritize elevated cameras and documented drone photography at or below 100 m AGL. Procedural enhancements and unverified landmark registrations do not count toward the new-region photo-verified density quota.

Record the verified height source and footprint/part for every tower across the city in `tall-building-inventory.json`; assign its unique `tallBuildingRank` in the landmark registry. Each tower receives a detailed model even when the region has already exceeded its 5% quota. Target the documented 25,000–160,000 triangle range with real, photo-supported architectural detail. Distinguish shared podiums and actual separate towers; model signature bridges separately with real engineering geometry and close-up photo verification.

### 5. Sync Catalog & Run Automated QA
```bash
node pipeline/sync_catalog.mjs
node pipeline/validate_region.mjs <region-path>
```
If the region is hosted in a separate GitHub Org repository, follow `docs/SUBMODULE_FEDERATION.md` to mount it as a Git Submodule or federated `baseUrl`.

## Output Expectations
- Passing `node pipeline/validate_region.mjs <region-path>` (exit code `0`)
- Updated `catalog.json` and parent city `index.json`
- Full `license` & `attribution` fields with **zero NC / proprietary data**.
