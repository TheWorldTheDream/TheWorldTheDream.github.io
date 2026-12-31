---
name: build-terrain-and-lod2
description: Zero-LLM-token deterministic pipeline to compile open geospatial data (OSM / Overture Maps + Copernicus 30m DSM + ESA WorldCover) into TheWorld 3D terrain, water, roads, and Low (LOD1) / Mid (LOD2) GLB building layers with DSM height inference and landmark cutouts.
---

# Skill: Deterministic Terrain & LoD1/LoD2 Compilation (`build-terrain-and-lod2`)

## Core Principle: Zero LLM Tokens for Bulk Urban Massing
**NEVER** ask an LLM to hand-author hundreds of background buildings. Use deterministic Python/Node scripts (`pipeline/build_region.py`) so an entire district compiles in seconds with reproducible geometry and commercial-safe attribution.

## Permitted Input Sources (Strictly Commercial-Safe)
Check `docs/DATA_SOURCES.md` before downloading data:
- **Footprints, Roads, Water**: OpenStreetMap (ODbL) or Overture Maps GeoParquet (`CC BY 4.0` / `ODbL`).
- **Elevation**: Copernicus DEM GLO-30 (`COP-DEM-GLO-30-F`, EGM2008 orthometric meters).
- **Higher-resolution bare-earth and height sources**: Public-domain USGS 3DEP, other explicitly commercially reusable official DEM/DTM/LiDAR products (e.g. Geoscience Australia CC BY 4.0 datasets), and official PDDL / CC0 / CC BY 4.0 / ODbL building-footprint datasets. Record dataset-level licenses, vertical datum, collection date, source hashes, and any DTM-versus-DSM limits.
- **Landcover (optional tinting)**: ESA WorldCover 2021 (`CC BY 4.0`).
- **FORBIDDEN**: Never ingest `CC BY-NC` datasets (e.g., `GBA.Height` / `GBA.LoD1`), Google 3D Tiles, or unaligned GCJ-02/BD-09 coordinates.

## Running the Built-In Pipeline

```bash
python3 pipeline/build_region.py \
  --region-dir asia/china/zhejiang/hangzhou/xiaoshan \
  --osm-zip /path/to/district-osm.zip \
  --dem-json /path/to/dem.json \
  --landcover-json /path/to/landcover.json
```

### What the Compiler Generates Automatically
1. **3D Terrain (`terrain/terrain-low.glb`, `terrain/terrain-mid.glb`)**
   - Converts WGS84 DSM grid into ENU meters (`+X` East, `+Y` Up, `-Z` North).
   - Smooths harsh stair-stepping on flat urban plains while preserving true hill/mountain ridges (e.g., Xianghu hills).
   - Applies continuous elevation + slope + biome vertex shading (eliminating raw 27m pixel-mosaic artifacts).
2. **3D Water (`water/water.glb`)**
   - Triangulates lakes, rivers, and wide canals into dedicated surface meshes slightly above carved riverbeds so Three.js can bind animated specular water shaders and rafting/buoyancy physics.
3. **3D Roads (`roads/roads.glb`)**
   - Extrudes road ribbons grouped by hierarchy (`motorway`, `trunk`, `primary`, `secondary`, `tertiary`) with real vertical lift for `bridge=yes` / `layer >= 1` overpasses so roads never Z-fight with terrain or rivers.
4. **Buildings Low (`buildings/low.glb` — LOD1) & Mid (`buildings/mid.glb` — LOD2)**
   - **3-tier Height Inference**:
     1. Explicit OSM/Overture `height` tag
     2. `building:levels * 3.2m` (3.8m for commercial/office)
     3. DSM local delta (`DSM_building_p85 - DSM_ground_p15`) + semantic typology prior (`apartments`, `commercial`, `industrial`, `school`, `house`).
   - **Ground Skirt Clamping**: Every building foundation extends `2.5m` below local terrain elevation so hillside structures never float.
   - **LOD2 Architectural Detail (`mid.glb`)**: Adds rooftop mechanical penthouses / parapets, podium setbacks for tall towers (`>= 36m`), pitched gable/hip roofs for low-rise villas/houses, and clean world-space facade UV scaling for procedural window & glass-curtain shaders.
   - **Landmark Cutouts**: Reads `landmarks/registry.json` (`replacesOsmIds` + `cutoutRadiusM`) and automatically skips overlapping background footprints in `mid.glb` so LoD3 hero landmarks never clip with generic boxes.

## Acceptance Verification
After building, ALWAYS run:
```bash
node pipeline/validate_region.mjs <region-dir>
```
Check that all file sizes and triangle counts stay within the budgets defined in `docs/ACCEPTANCE_CRITERIA.md`.
