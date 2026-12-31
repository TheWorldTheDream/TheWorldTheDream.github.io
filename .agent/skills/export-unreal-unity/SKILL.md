---
name: export-unreal-unity
description: Package and validate any TheWorld administrative region for Unreal Engine 5 (Interchange + Nanite + Cesium for Unreal) and Unity (glTFast + URP/HDRP + Cesium for Unity), generating OGC 3D Tiles 1.1 tileset.json and engine-manifest.json.
---

# Skill: Export Region for Unreal Engine 5 & Unity (`export-unreal-unity`)

## When to Use
Use this skill whenever preparing a newly created or updated administrative region (or LoD3 landmark) so colleagues and downstream teams can load it seamlessly in **Unreal Engine 5**, **Unity (URP/HDRP)**, **Cesium**, and **Three.js**.

## Multi-Engine PBR & Geometry Requirements
To guarantee identical look & zero broken shaders across Three.js, UE5, and Unity:
1. **Embed PNG PBR Textures inside `.glb`**:
   - Use standard glTF 2.0 `pbrMetallicRoughness` (`baseColorTexture`, `metallicRoughnessTexture`) and `emissiveTexture` embedded as `image/png` bufferViews (see `encode_png_rgba` in `pipeline/gltf_util.py`).
   - Never rely exclusively on WebGL-only custom GLSL shaders for hero landmarks — UE5 Interchange and Unity `glTFast` read standard glTF 2.0 PBR textures natively!
2. **Collision-Safe Normals & Scale**:
   - Keep `1.0 glTF unit = 1.0 meter`, Y-up right-handed (`+X` East, `+Y` Up, `-Z` North).
   - Ensure consistent CCW outward triangle winding so Unity `MeshCollider` and UE5 Chaos Physics / Nanite generate clean collision hulls without backface holes.

## Build & Export Procedure

```bash
# 1. Generate OGC 3D Tiles 1.1 (tileset.json) + Unity/UE5 transform descriptor (engine-manifest.json)
python3 pipeline/export_engine_package.py \
  --region-dir asia/china/zhejiang/hangzhou/xiaoshan

# 2. (Optional) Produce a self-contained offline .zip bundle for UE5/Unity colleagues
python3 pipeline/export_engine_package.py \
  --region-dir asia/china/zhejiang/hangzhou/xiaoshan \
  --zip raw-sources/xiaoshan-unreal-unity-pack.zip

# 3. Validate all GLB budgets, headers, and manifests
node pipeline/validate_region.mjs asia/china/zhejiang/hangzhou/xiaoshan
```

## Generated Artifacts Checked into Region Directory
- `<region-dir>/tileset.json` — OGC 3D Tiles 1.1 root with WGS84 ECEF 4×4 matrix and HLOD `REPLACE` refinement (`buildings/low.glb` → `buildings/mid.glb` + `landmarks/*.glb`). Directly streamable over HTTPS from GitHub Pages in **Cesium for Unreal** and **Cesium for Unity**.
- `<region-dir>/engine-manifest.json` — Pre-computed transforms for Three.js (`meters`), Unity (`Left-Handed Y-Up meters`), and UE5 (`Left-Handed Z-Up centimeters`).
