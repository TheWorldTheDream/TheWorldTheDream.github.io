---
name: build-threejs-experience
description: Build a Three.js game, simulator, WebXR scene, or 3D web map powered by TheWorld administrative region streaming SDK (sdk/theworld-three.mjs). Covers GTA open-world driving, flight sim, FPV drone racing, VR, and river rafting.
---

# Skill: Build Three.js Experience on TheWorld (`build-threejs-experience`)

## Quick Integration Pattern (Zero Backend Required)

Any Three.js web app or game can load administrative 3D blocks straight from GitHub Pages (or a local checkout) via `sdk/theworld-three.mjs`:

```javascript
import * as THREE from './vendor/three/three.module.js';
import { TheWorldClient } from './sdk/theworld-three.mjs';

const client = new TheWorldClient({
  // Point to your GitHub Pages deployment or local root '.'
  baseUrl: './',
});

// 1. Discover available regions (inline, git submodule, or federated GitHub Org repos)
const catalog = await client.loadCatalog();

// 2. Load a specific administrative block with chosen LOD ('low' | 'mid' | 'high')
const region = await client.loadRegion('asia/china/zhejiang/hangzhou/xiaoshan', {
  lod: 'high',       // loads terrain-mid + water + roads + buildings/mid + landmarks/*
  theme: 'night',    // 'day' | 'night' — drives procedural glass facade & water shaders
  onProgress: (p) => console.log(p.stage, p.percent),
});

scene.add(region.group);

// 3. Convert any real-world GPS coordinate to Three.js scene meters
const pos = region.wgs84ToLocal(120.2645, 30.1839, 45);
camera.position.set(pos.x, pos.y + 80, pos.z + 180);

// 4. Switch LOD dynamically at runtime (e.g., altitude-based flight sim LOD!)
await region.setLod('low');  // fast high-altitude massing
await region.setLod('high'); // street-level LoD2 + hero LoD3 landmarks
```

## Multi-Region Seamless Stitching (Open World / Flight Sim)
To load multiple neighboring districts (e.g., `xiaoshan` + `binjiang` + `xihu`) into the same Three.js scene with zero coordinate drift:
```javascript
const anchor = xiaoshan.manifest.origin;
const binjiang = await client.loadRegion('asia/china/zhejiang/hangzhou/binjiang', {
  lod: 'mid',
  worldAnchor: anchor, // SDK automatically translates binjiang.group to exact ENU offset!
});
scene.add(binjiang.group);
```

## Scenario Recipes
- **Flight Simulator**: Start in `lod: 'low'` above `600m` AGL; automatically promote nearby districts to `'mid'`/`'high'` when descending below `400m`. Use `region.manifest.origin` + ENU meters for accurate altimeter & heading instruments.
- **FPV Drone Traversal**: Spawn at `region.manifest.spawnPoints.drone`; raycast against `region.layers.buildings` and `region.layers.landmarks` for collision detection and gate checkpoints.
- **Open-World Driving (GTA-Style)**: Spawn at `region.manifest.spawnPoints.drive`; snap vehicle wheels to `region.layers.roads` / `region.layers.terrain` via downward raycasting (`THREE.Raycaster`).
- **River Rafting / Kayaking**: Spawn at `region.manifest.spawnPoints.rafting`; sample `region.layers.water` elevation & shoreline normals for current drift and wave bobbing.
- **WebXR / VR**: Because `1 Three.js unit = 1 real meter`, drop `WebXRButton` directly into the scene with real-world architectural scale; keep `lod: 'mid'` or distance fog enabled to hold 72–90 FPS on standalone headsets.
