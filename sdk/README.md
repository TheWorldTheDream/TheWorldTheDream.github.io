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

## 城市渐进加载

`loadMetroCluster` 可以先返回基础场景。调用端在第一帧渲染后启动后续加载，并将视点的位置传给调度器。下面的例子适用于有 `metro.json` 的城市。

```js
const city = await client.loadMetroCluster([], {
  clusterId: 'asia/china/chongqing/chongqing',
  contextManifest: 'metro.json',
  progressive: true,
  lod: 'high',
  onStream({stage, done, total, failed, lod, target}) {
    // stage 为 buildings、landmarks、water、ready 或 partial。失败计数另见 failed。
    console.log(stage, done, total, failed, lod, target);
  },
  onLandmarkIndex(district) {
    if (!district) console.log('City index complete');
  },
});
scene.add(city.group);
renderer.render(scene, camera);
requestAnimationFrame(() => city.beginStreaming());
```

无 `metro.json` 的城市传入该城市已发布的区域 ID 数组，并设置 `clusterId` 和首个区域的 `worldAnchor`。宿主在动画循环中调用 `city.setViewCenter({x,z})`、`city.update(dt)` 和渲染器。`city.lod` 表示当前精度，`city.pendingLod` 表示正在准备的目标精度。切换时调用 `city.setLod('low' | 'mid' | 'high')`，卸载时调用 `city.dispose()`。仅在需要浏览器内建体验时使用 [Viewer 插件接口](../docs/VIEWER_PLUGINS.md)。

传入 `city.setViewCenter(focus, camera, performance.now(), canvas.height)` 后，实体的屏幕大小、视野方向和速度预测也会参与排序。水面会在首帧之后单独加载。需要实测水面时可调用 `await city.ensureBaseWater?.(onProgress, signal)`，它会复用当前请求。返回 `false` 表示水面加载失败。

客户端可用 `previewIndex` 指定主站首屏和地标远景索引地址，用 `materialAtlas` 指定共享材质图集索引地址。独立 SDK 客户端销毁时调用 `client.materialAtlas?.dispose()`。详见[预览文件生成与回退](../docs/VIEWER_STREAMING.md)。
