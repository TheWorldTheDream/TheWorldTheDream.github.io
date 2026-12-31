# TheWorld Three.js SDK (`sdk/theworld-three.mjs`)

零依赖原生 ES Module，直接从 GitHub Pages 或本地目录按行政区划加载 3D 地表、水系、路网和低/中/高三级建筑模型。

## 快速上手（5 行代码接入任意 Three.js 应用）

```javascript
import * as THREE from 'https://unpkg.com/three@0.172.0/build/three.module.js';
import { GLTFLoader } from 'https://unpkg.com/three@0.172.0/examples/jsm/loaders/GLTFLoader.js';
import { TheWorldClient } from 'https://<your-org>.github.io/theworld/sdk/theworld-three.mjs';

const client = new TheWorldClient({
  baseUrl: 'https://<your-org>.github.io/theworld/',
  THREE,
  GLTFLoader,
});

const xiaoshan = await client.loadRegion('asia/china/zhejiang/hangzhou/xiaoshan', {
  lod: 'high',   // 'low' (飞行/远景) | 'mid' (LoD2 街景) | 'high' (LoD2 + LoD3 英雄地标)
  theme: 'night',
});
scene.add(xiaoshan.group);

// 动画循环中驱动水面波纹动画
function animate(dt) {
  xiaoshan.update(dt);
}
```

## 常用 API
- `await client.loadCatalog()` — 获取全球/城市所有行政区块（含内联、Git Submodule 与联邦外部 `baseUrl`）。
- `await region.setLod('low' | 'mid' | 'high')` — 运行时无缝切换低/中/高模型，按需懒加载并自动缓存。
- `region.applyTheme('day' | 'night')` — 切换日间实景与暗夜城市灯窗/流光道路风格。
- `region.wgs84ToLocal(lon, lat, altM)` / `region.localToWgs84(x, y, z)` — 精准 WGS84 ↔ ENU 米制互转。
- 多区块拼接：加载相邻行政区时传入 `worldAnchor: xiaoshan.manifest.origin`，SDK 自动对齐至同一局部米制坐标系。
