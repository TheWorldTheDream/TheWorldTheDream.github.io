---
name: craft-landmark-lod3
description: Craft, orient, ground-clamp, and register a High-Detail (LOD3) hero landmark GLB in TheWorld, with automatic background footprint replacement and license attribution. Ideal for contributors and AI Agents claiming a single iconic building, bridge, stadium, or tower.
---

# Skill: Craft High-Detail Landmark (`craft-landmark-lod3`)

## Purpose
This skill enables any contributor or AI Agent to sculpt, orient, ground-clamp, and register **LOD3 `.glb` landmarks** in TheWorld without touching bulk city geometry.

**Mandatory Refinement Scope (Project Rule)**:
1. **All Confirmed ≥100 m Buildings**: Verify height candidates from OSM, floor estimates and reliable architectural sources. Every confirmed independent building at least 100 m tall must be refined as a registered LoD3 `.glb`. Use the actual tower part and height, and target 25,000–160,000 triangles through meaningful three-dimensional facade, roof, and podium geometry supported by photographs.
2. **All City-Representative Buildings & Hubs**: International airports & ATC control towers, high-speed rail hubs, Olympic/municipal stadiums & convention centers, signature CBD towers, major museums/theatres, flagship commercial complexes, and iconic heritage monuments (e.g., Hangzhou Gate, Big Lotus, Xiaoshan International Airport, Leifeng Pagoda) MUST all be refined into LoD3 `.glb` landmarks.

## Strict Geometry & Coordinate Contract

Before treating an asset as photo-verified LoD3, confirm the actual footprint, independent building parts, orientation, architectural height, and current appearance. Use photographs captured within the previous two calendar years, with verifiable capture dates. A model without adequate recent evidence remains provisional. Any model with fewer than 5,000 actual triangles is procedural detail, irrespective of the registration label. Use the current-photo evidence fields documented in `docs/BUILDING_PROVENANCE.md`.

Do not begin distinctive LoD3 façade/roof/engineering sculpting based only on satellite imagery, aerial orthophotos, plans, renderings or estimated building tags. Inspect an actual exterior-visible camera photograph of the real building and capture date first. Satellite and mapping data supply the footprint/site context; where exterior photographic evidence is unavailable, use a source-backed procedural volume, a provisional record and a research task. Interior photographs can supplement exterior photographs.
1. **Format**: Standard glTF 2.0 Binary (`.glb`), Y-up, right-handed.
2. **Units & Pivot**:
   - `1.0 unit = 1.0 meter`.
   - Local origin `(0, 0, 0)` MUST be at the **horizontal footprint center and ground level (`Y = 0`)** of the landmark.
   - Include a **`2.0m–4.0m` foundation skirt extending below `Y = 0`** (`Y ∈ [-3, 0]`) so uneven terrain never leaves a gap beneath the building.
   - Forward orientation: `+X` East, `-Z` North at `yawDeg = 0` (use `yawDeg` in `registry.json` for fine rotational alignment with surrounding streets).
3. **Budget & GTA Open-World Fidelity (per `docs/ACCEPTANCE_CRITERIA.md` & `docs/MATERIAL_SPEC.md`)**:
   - File size: **≤ 8 MB** (recommended **0.8 – 4.0 MB**).
   - Triangles: **25,000 – 160,000 tris** for major civic/stadium/skyscraper/bridge complexes (never submit < 5,000-tri blockouts as LoD3!).
   - Draw calls / primitives: **≤ 16**, referencing canonical material IDs from `/materials/catalog.json` (`mat_glass_clear_structural`, `mat_stone_travertine_warm`, `mat_metal_anodized_silver`, etc.).
   - **Mandatory 3D Architectural Relief**: Model real 3D recessed window reveals (`0.35m–0.6m` deep), 3D mullions/piers/cornices, grand entrance steps & canopies, rooftop HVAC/parapets, and plaza streetscape props (trees, planters, streetlamps, pool curbs). **NEVER** wrap flat window-grid checkerboard textures onto domes, curved shells, or unarticulated boxes!
   - Watertight normals: Ensure consistent outward winding and valid vertex normals (no inside-out walls, no `NaN` positions).

## Recommended Authoring Workflows
Choose the best tool available in your environment:
1. **Parametric / Procedural CAD (Fastest for Agents)**:
   - Use **Sculta** (if installed), **Blender headless Python (`blender --background --python ...`)**, or deterministic **Python + NumPy glTF writer** (see `pipeline/build_hangzhou_landmarks.py` as reference) to model architectural facades, structural ribs, cable-stayed towers, domes, glass curtain walls, and rooftop crowns.
2. **Blender Interactive Modeling**:
   - Model in meters, Apply Scale & Rotation (`Ctrl+A`), set Origin to footprint base center, export as `.glb` (`+Y Up`, `Apply Modifiers`, `Tangents/Normals`).
3. **Open-Licensed 3D Assets (`CC0-1.0` / `CC-BY-4.0` ONLY)**:
   - Re-scale to true meters, fix pivot to ground center, decimate under budget, and record exact original author + license URL in `registry.json`.

## Registration & Footprint Cutout (Mandatory)
1. Save the GLB to `<region-dir>/landmarks/<landmark-id>.glb`.
2. Add an entry to `<region-dir>/landmarks/registry.json`:
   ```json
   {
     "id": "my-landmark-id",
     "name": "地标中文名",
     "nameEn": "Landmark English Name",
     "category": "tower | stadium | bridge | civic | pagoda | hub",
     "file": "landmarks/my-landmark-id.glb",
     "lon": 120.2335,
     "lat": 30.2312,
     "baseAltM": 7.0,
     "yawDeg": 0,
     "scale": 1.0,
     "cutoutRadiusM": 85,
     "replacesOsmIds": [513198013],
     "heightM": 302.0,
     "author": "your-github-handle",
     "generator": "Blender Python / Sculta / Procedural",
     "license": "CC-BY-4.0"
   }
   ```
3. Re-run `pipeline/build_region.py` (if raw sources are available) so `buildings/mid.glb` cuts out `replacesOsmIds` / `cutoutRadiusM` cleanly; note that `sdk/theworld-three.mjs` also positions landmarks cleanly at `baseAltM`.
4. Record architectural prototype verification in `<region-dir>/building/<landmark-id>.json` and run `npm run provenance:sync` to update `<region-dir>/building/index.json` with the exact `.glb` SHA-256 digest.
5. Run `node pipeline/validate_region.mjs <region-dir>` and visually inspect in `viewer.html?region=<region-id>&lod=high`.
