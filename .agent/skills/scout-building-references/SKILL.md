---
name: scout-building-references
description: Search the web, Wikimedia Commons, Wikidata, open street-level imagery (Mapillary / KartaView), and aerial/satellite cues for real-world building facades, roof shapes, heights, and night lighting so both LoD2 district buildings and LoD3 hero landmarks match real-world photography while staying 100% open-license compliant.
---

# Skill: Scout Real-World Street-View & Photo References (`scout-building-references`)

## When to Use
Use this skill whenever:
1. You want bulk city buildings (`buildings/mid.glb`) in an administrative block to **reflect real-world streetscape diversity & satellite imagery** (distinguishing champagne-gold financial towers, dark-glass tech headquarters, recessed-balcony apartment towers, red-brick schools, ribbed-metal industrial depots, large civic arenas, and Jiangnan whitewashed-wall/clay-tile heritage buildings).
2. You are about to sculpt or audit a **LoD3 Hero Landmark** (`craft-landmark-lod3`) and need real street-level photographs, architectural elevations, roof/skybridge geometry, and nighttime lighting photos first so you **never hallucinate inaccurate building shapes**.

---

## Step-by-Step Reference Scouting Workflow

### 1. Run the Automated Open Photo & Street-View Scout CLI
Execute `pipeline/scout_building_references.py` against your target region:

```bash
python3 pipeline/scout_building_references.py \
  --region-dir asia/china/zhejiang/hangzhou/xiaoshan \
  --osm-zip /path/to/district-osm.zip \
  --online
```

What this script generates inside `<region-dir>/building/references/`:
- **`scouted-references.json`**:
  - Queries **Wikimedia Commons GeoSearch & Keyword APIs** for open-licensed (`CC0` / `CC-BY` / `CC-BY-SA`) architectural & street photographs around each landmark's `(lon, lat)` and official name.
  - Computes 4 cardinal street-level camera vantage coordinates (`85m` N/S/E/W offset + exact compass `headingDeg` pointing at the facade) and queries **Mapillary API v4** automatically if `MAPILLARY_ACCESS_TOKEN` is set in the environment.
- **`style-overrides.json`**:
  - Maps named/tagged buildings in the district onto TheWorld's **22 canonical 4-channel PBR material slots** (`/materials/catalog.json`) across **9 distinct urban archetypes** (`financial_gold_tower`, `tech_headquarters`, `modern_curtain_tower`, `commercial_mall`, `civic_arena_hub`, `residential_balcony_tower`, `academic_campus`, `industrial_depot`, `jiangnan_heritage`).

### 2. Multimodal Agent Visual Inspection (Web Search + Vision Read)

**Capture-date gate:** Every photograph used to verify the current model must have been captured within two calendar years of the review. Record the actual `captureDate` (ISO year/month/day or a conservative date interval), the `dateEvidence` from EXIF, the original photo file's date metadata, or a clearly dated contemporaneous on-site report. Upload, publication, crawl and retrieval dates alone do not qualify. If the date is unknown or outside the window, retain it only as historical or unresolved material, without claiming recent verification. The automated scout filters Wikimedia `DateTimeOriginal` and Mapillary `captured_at`; visual inspection still must confirm that the photo depicts the correct structure.

**Real exterior camera photo gate:** At least one actual photograph of the identified building from an exterior-visible camera viewpoint must show its façade/structure before any LoD3 sculpting. Mark reviewed references `sourceType: camera-photo`, with `viewType` such as `ground`, `elevated`, `drone`, `aircraft`, `oblique-aerial`, `external-camera`, or `interior` (supplementary). Satellite imagery, orthophotos, maps and architectural renders only inform approximate footprint, roof plan and placement, and cannot be used as the sole source of a high-detail model. Wikimedia search results remain unreviewed candidates until actually inspected.
For hero landmarks or signature avenues (`市心中路`, `奔竞大道`, `博奥路`, `湘湖路`, etc.):
1. **Search architectural monographs & night photography**:
   - Use your agent's `search_web` tool for `<建筑官方名> 建筑设计 立面 夜景 高度 层数` / `<Building Name> architect CTBUH facade night lighting`.
   - Prioritize elevated camera views and low-altitude drone photos with documented flight height at or below 100 m above ground. Look for roof plans, cardinal viewpoints, slope and street relationships, and twilight/night views. Record altitude evidence and distinguish GPS elevation above sea level from height above ground. Mark unknown heights explicitly.
   - Set `architecturalAudit.photoReviewDate`, and set `recentPhotoVerified: true` only when all active photo references are current and the observations substantiate the model. Every active reference needs `descriptionUrl`, `captureDate`, `dateEvidence`, `viewHeightEvidence`, and `observation`. If coverage or current appearance is unresolved, record `recentPhotoVerified: false` and the outstanding evidence.
   - Download open-licensed reference thumbnails from `scouted-references.json` (`thumbUrl`) into a temporary scratch folder (excluded from Git!) and inspect them with your multimodal `read_file` vision tool.
2. **Extract 5 concrete visual parameters** (never guess!):
   - **Facade Material Slot**: Pick the closest match from `/materials/catalog.json` (e.g. `mat_glass_curtain_gold`, `mat_glass_curtain_charcoal`, `mat_glass_curtain_sky`, `mat_facade_residential_balcony`, `mat_facade_brick_academic`, `mat_facade_jiangnan_whitewall`, `mat_stone_travertine_warm`).
   - **Massing & Crown Silhouette**: Slanted winged crown? Stepped setback? Geodesic dome? Pitched clay-tile flying eaves? Open ground-level archway?
   - **Roof Material & 5th-Facade Color** (matching satellite/aerial orthoimagery): White PTFE membrane (`mat_shell_ptfe_perforated`), grey concrete with parapet (`mat_concrete_architectural`), standing-seam silver metal (`mat_metal_anodized_silver`), or dark Jiangnan clay tiles (`mat_roof_clay_tile_jiangnan`).
   - **Ground-Level Street Interface**: Retail glass arcade (`mat_facade_retail_podium`), colonnade portico, open plaza steps, or waterfront stone arches.
   - **Nighttime Lighting Signature**: Vertical mullion linear LEDs, crown halo, floodlit white petals, or warm interior room suites.

### 3. Feed Verified Styles Back into the 3D Compiler
1. Update `<region-dir>/building/references/style-overrides.json` (for district LoD2 buildings) and `<region-dir>/building/<landmark-id>.json` (`architecturalAudit` for LoD3 landmarks).
2. Re-compile the district (`pipeline/build_region.py` automatically reads `<region-dir>/building/references/style-overrides.json`!) and sync SHA-256 provenance:
   ```bash
   npm run build:materials
   python3 pipeline/build_region.py --region-dir <region-dir> ...
   npm run provenance:sync
   npm run validate
   ```

---

## Non-Negotiable Copyright & Privacy Red Line (`docs/DATA_SOURCES.md`)
- **Visual Reference & Parameter Extraction ONLY**: Studying public photographs or street-view frames to determine that *"Building X is a 42-story champagne-gold curtain-wall tower with a 2-story granite retail podium"* is 100% clean factual/parametric observation, rendered using TheWorld's own **CC0 `/materials/` procedural PBR textures**.
- **NEVER Scrape Proprietary Street-View Bitmaps into `.glb` Assets**: Never project, crop, or embed copyrighted imagery from Google Street View, Baidu Panorama, Amap, Tencent Maps, or commercial drone stock sites as texture maps inside any committed file.
