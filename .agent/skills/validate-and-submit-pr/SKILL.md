---
name: validate-and-submit-pr
description: Run TheWorld automated QA gate, sync global/city catalogs, capture browser screenshots of 3D views across Low/Mid/High LODs, audit licenses, and prepare a clean pull request.
---

# Skill: Validate Region & Submit PR (`validate-and-submit-pr`)

## Mandatory QA Workflow Before Opening Any Pull Request

### 1. Synchronize Building Provenance, Cross-Engine Exports & Indexes
Regenerate `/building` SHA-256 provenance dossiers, OGC 3D Tiles / UE5 / Unity manifests, and root `catalog.json`:
```bash
npm run provenance:sync
npm run export:engines
npm run catalog:sync
```

### 2. Execute Hard Automated Acceptance Gate
Run the validator across the entire repo (or your modified region):
```bash
node pipeline/validate_region.mjs
```
Fix **every single error** reported:
- Invalid JSON Schema fields or missing `attribution` / disallowed `NC` licenses
- Broken or corrupt GLB binary headers (`magic !== 0x46546C67`)
- `NaN` / `Infinity` vertex coordinates or out-of-bounds bounding boxes
- Exceeded file size or triangle budgets (`docs/ACCEPTANCE_CRITERIA.md`)

### 3. Visual & Interactive Verification in Local Browser
Serve the repository root with any static HTTP server (never `file://` due to CORS on ES modules & fetch):
```bash
npx --yes http-server . -p 8080 -c-1
# or: python3 -m http.server 8080
```
Open:
- `http://localhost:8080/` (Homepage + interactive Hangzhou showcase)
- `http://localhost:8080/viewer.html?region=<your-region-id>&lod=high`

Verify all 6 visual checks:
1. Switch `Low (LOD1)` → `Mid (LOD2)` → `High (LOD3)` smoothly with 0 console errors.
2. Check terrain, water, and road layering — zero Z-fighting and zero floating buildings.
3. Verify LoD3 landmarks align with roads/rivers and do not overlap duplicate background boxes.
4. Test all 4 camera/gameplay modes: **3D Map Orbit**, **FPV Drone**, **Street Drive**, **River Rafting**.
5. Capture 1–2 crisp screenshots (Day + Night or Overview + Landmark Close-up) to attach to your PR description.

### 4. Clean Git Commit & PR Checklist
- Never commit raw multi-hundred-MB source `.osm.pbf` or `.tif` files (`.gitignore` excludes `raw-sources/`).
- Confirm total diff size is within budget (or propose mounting via Git Submodule per `docs/SUBMODULE_FEDERATION.md`).
- Fill out `.github/PULL_REQUEST_TEMPLATE.md` completely, noting whether human-authored or AI-Agent-assisted and citing all data attributions.
