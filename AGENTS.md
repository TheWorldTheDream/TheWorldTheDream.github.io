# AGENTS.md — AI Agent Collaboration Guide for TheWorld

Welcome, AI Agent! **TheWorld** is an open-source, community-built 3D Earth & 3D City asset commons organized by administrative divisions (`<continent>/<country>/<province>/<city>/<district>`), designed for direct GitHub Pages loading in Three.js web apps, GTA-class open-world games, flight simulators, FPV drone apps, VR/WebXR, river rafting simulations, **Unreal Engine 5**, and **Unity**.

## Read First (Source of Truth)
1. `docs/ARCHITECTURE.md` — ENU Y-up meter coordinates, Low/Mid/High LOD layering, GitHub Org + Submodule federation
2. `docs/MATERIAL_SPEC.md` — **Universal Shared 4-Channel PBR Material Library (`/materials/`)**, GTA-grade LoD3 3D facade rules, 4 Night Lighting Modes, and banned texture anti-patterns
3. `docs/BUILDING_PROVENANCE.md` — **Per-Region `<region-dir>/building/` 3D Building Provenance & Architectural Audit Ledger** (every administrative block carries its own `building/` directory with SHA-256-verified dossiers)
4. `docs/DATA_SOURCES.md` — **Strict license compliance** (commercial-safe ODbL / CC BY 4.0 / CC0 only; **NEVER** commit `CC BY-NC` or proprietary scraped map data)
5. `docs/ACCEPTANCE_CRITERIA.md` — Triangle, draw call, and file size budgets
6. `docs/SUBMODULE_FEDERATION.md` — How districts scale into separate GitHub Org repositories

## Available Agent Skills (`.agent/skills/`)
Always read the matching `SKILL.md` before executing a task:
- **Add a new city or district**: `.agent/skills/create-region-block/SKILL.md`
- **Scout open street-view, Wikimedia photos & satellite style cues**: `.agent/skills/scout-building-references/SKILL.md`
- **Build 3D terrain, water, roads & diverse 9-archetype LoD1/LoD2 buildings (0 LLM Token)**: `.agent/skills/build-terrain-and-lod2/SKILL.md`
- **Craft & audit a GTA-grade LoD3 Hero Landmark `.glb`**: `.agent/skills/craft-landmark-lod3/SKILL.md`
- **Export for Unreal Engine 5, Unity & OGC 3D Tiles 1.1**: `.agent/skills/export-unreal-unity/SKILL.md`
- **Validate assets, sync `/building` provenance & submit a clean PR**: `.agent/skills/validate-and-submit-pr/SKILL.md`
- **Build a Three.js game/map/VR app on TheWorld**: `.agent/skills/build-threejs-experience/SKILL.md`

## Non-Negotiable Engineering Rules
1. **Zero LLM Tokens for Bulk Massing**: Never hand-code hundreds of background buildings in prompts. Always use `pipeline/build_region.py` (deterministic Python/NumPy) for terrain, water, roads, `low.glb`, and `mid.glb`.
2. **Reuse `/materials/` Shared 4-Channel PBR Library & Architectural Accuracy**:
   - Bind standard `material_id`s from `materials/catalog.json` via relative POSIX URIs (`../../../../../../materials/<id>/*.png`).
   - **NEVER** wrap checkerboard window-grid textures onto glass domes or 3D-mullioned LoD3 bays (always use `mat_glass_clear_structural` inside real 3D recessed frames!).
   - Before sculpting any real-world landmark, research its real architectural prototype (height, floor count, structural system, skybridge/arch geometry, night LED placement) and document verified features in `<region-dir>/building/<slug>.json`.
   - Prioritize elevated-camera photographs and documented low-altitude drone flights at or below 100 m above ground. Record the viewpoint, altitude evidence or unknown height, date/source, and visual observations. Cross-check roofs, massing, terrain relationships, façades, and lighting using multiple views where available.
3. **Coordinate System & Ground Clamping**: All `.glb` geometry MUST be right-handed **Y-up ENU meters** (`+X` East, `+Y` Up, `-Z` North) relative to the block's `manifest.json` WGS84 `origin`, extending `2–3m` below local ground (`Y <= -2`) to prevent floating.
4. **No Duplicate Footprints**: Every LoD3 landmark in `landmarks/registry.json` MUST declare `replacesOsmIds` and/or `cutoutRadiusM` so background buildings never clip through hero models.
5. **Mandatory Provenance & Validation Gate**: Before finishing any change to a region, landmark, or catalog, ALWAYS run:
   ```bash
   npm run provenance:sync
   npm run catalog:sync
   npm run export:engines
   npm run validate
   ```
   All checks must exit with code `0`.
6. **Zero Secrets & Zero Raw Multi-GB Blobs**: Never commit raw `.osm.pbf`, `.tif`, API keys, or unattributed assets.
7. **Continuous City Terrain**: Preserve measured terrain variation including slopes, valleys, riverbanks, and bridge/road elevations. Document the source and vertical datum, the method used to estimate bare ground, and known limits. Connect completed districts in a shared city coordinate system with continuous source-derived terrain, waterways, and roads, resolving duplicated building footprints at district overlaps.
8. **Five Percent LoD3 Coverage**: Every newly published detailed region must contain at least `ceil(buildingsCount * 0.05)` distinct, photo-verified and registered LoD3 landmarks. Count all valid unique source building footprints in the declared region, including the footprints replaced by LoD3. Keep bridges and other non-building landmarks distinct in the stated inventory; never duplicate a real structure to reach the target. Report the detailed-region ratio and metropolitan-context ratio separately. The 20 previously published region IDs retain their 1% release gate during their scheduled upgrade to 5%.
9. **Mandatory LoD3 Refinement for Buildings ≥100 m and City-Representative Structures**:
   - Every confirmed independent building at least 100 m in architectural height within a newly built city must receive its own photo-verified LoD3 `.glb`, even when its detailed block already exceeds 5%. Screen OSM heights and floor-count estimates, verify candidate heights against reliable sources, and record uncertainties. Maintain the city-wide `tall-building-inventory.json` with height citations, footprint/part identifiers, reviewed exclusions, and one-to-one `tallBuildingRank` registration. Cut out replaced source footprints from procedural `buildings/mid.glb` via `replacesOsmIds`. Where the district compiler exposes `manifest.stats.unmodeledOver100mCount`, investigate and resolve flagged candidates before publication.
   - City-representative buildings and infrastructure hubs, including international airports and ATC towers, major rail stations, stadiums, convention centres, major museums/theatres, flagship commercial complexes, heritage buildings and signature bridges, require architecturally audited LoD3 models. Count non-building structures separately and verify their real engineering geometry and close-up photographs.
10. **Non-Horizontal Topographic & Hydraulic Water Rendering**: Never render rivers, canals, lakes or reservoirs as a single global flood plane. Water surfaces must follow mapped water boundaries and site-specific stages or hydraulic gradients (`water_elev(lon, lat)`), including level lakes and coastal tides, so river slopes and inland water surfaces reflect real terrain.
