# 技术方案选型 (Technology Stack & Rationale)

本文档说明 TheWorld 在渲染引擎、三维资产格式、离线构建管线与 Web 分发层面的核心选型依据及权衡。

---

## 1. 运行时渲染与 SDK：`Three.js r181 WebGPU + TSL (Node Shaders)`

- **原生 WebGPU + TSL 着色器与物理级光影管线（自动回退 WebGL2-TSL）**：
  - **渲染后端**：基于自托管 `vendor/three/three.webgpu.js` (`0.181.2`) 的 `THREE.WebGPURenderer`，自动编译 TSL（Three.js Shading Language）节点着色器为原生 **WGSL**（不支持 WebGPU 的环境零报错回退至 GLSL 300 es）。
  - **大气散射天空与高对比 HDR PMREM 环境反射**：晴空与蓝调日落采用 Preetham Rayleigh/Mie 物理大气散射模型（`SkyMesh`），夜晚切换程序化星穹（`nightSkyDome`）；配合 42 组高动态体积积云 + 太阳辐射源 + 城市地平线灯带实时烘焙 `PMREMGenerator` IBL 环境贴图，让玻璃幕墙与金属具备真实天空/云层 Fresnel 反射。
  - **TSL 实时平面镜面反射水体（`sdk/theworld-tsl-shaders.mjs`）**：钱塘江与湘湖采用 `TSL.reflector()` 实时平面反射 + 4 层微尺度河面波纹法线扰动 + Beer-Lambert 水体次表面散射 + Schlick Fresnel + 太阳/霓虹波光高光。
  - **TSL 世界空间多生态程序化地形着色器**：基于世界坐标多尺度 FBM 噪声混合城市板岩街区、滨水绿地草坪、湘湖山林植被、陡坡岩壁与湿润水岸带，彻底消除低分辨率格网感。
  - **MRT 多目标后处理（GTAO + HDR Bloom）与动态阴影**：通过 `THREE.PostProcessing` 输出颜色 + 视图法线（MRT），叠加 **GTAO（Ground-Truth Ambient Occlusion）环境光遮蔽**、**多级 HDR 泛光（`BloomNode`）**、**`AgXToneMapping` 电影级色调映射**、**自适应视距 `2048×2048` 软阴影**以及 `MeshPhysicalMaterial`（`clearcoat` + `ior: 1.52`）超白建筑玻璃（HUD 支持一键切换 `光追级着色 ON/OFF`）。
- **为什么优先选 Three.js WebGPU 而非强制绑定重型 GIS 引擎？**
  - **面向游戏与创意应用**：开放世界驾车、FPV 无人机穿越、飞行模拟、WebXR 虚拟现实、河道漂流等场景，都需要自由接入物理引擎、角色控制器与自定义 TSL 着色器；同时底层交付标准 **glTF 2.0 (`.glb`) + OGC 3D Tiles 1.1 (`tileset.json`) + `engine-manifest.json`**，可零成本导入 Cesium、Unreal Engine 5 与 Unity。
- **零构建依赖 SDK（`sdk/theworld-three.mjs` & `sdk/theworld-tsl-shaders.mjs`）**：
  - 纯原生 ES Module，不绑定 Webpack / Vite，直接通过 `<script type="importmap">` 即可在任意静态网页或 WebGPU 应用中调用。
  - GitHub Pages 演示站内置自托管 `vendor/three/`（MIT 许可），确保全球与国内网络环境都能零外部 CDN 故障直连加载。

---

## 2. 三维资产格式：`glTF 2.0 Binary (.glb)` 为唯一标准交换格式

| 维度 | 选型 | 理由 |
| :--- | :--- | :--- |
| **静态模型格式** | **glTF 2.0 (`.glb`)** | WebGL/Three.js/Blender/Unity/Unreal/Godot 全生态原生一等公民，单文件二进制、零多文件碎片、加载极快。 |
| **坐标系约定** | **右手 Y-Up 局部 ENU（米）** | `+X` 东、`+Y` 上、`-Z` 北，与 Three.js 和 glTF 2.0 规范 100% 原生一致，无需运行时翻转轴向，消除 Float32 抖动。 |
| **几何合并策略** | **按层级合批（Merged BufferGeometry）** | `low.glb` / `mid.glb` 整区合并为 1–3 个 Mesh，将 4,000+ 栋建筑的 Draw Call 从 4,000 压到 **1–3 次**，保证手机与核显都能跑 60 FPS。 |
| **高精地标格式** | **独立 PBR `.glb`（可含 Draco / Meshopt）** | 每栋 LoD3 地标独立成文件放在 `landmarks/`，便于多人/多 Agent 并行提交 PR 互不冲突。 |
| **纹理与材质策略** | **顶点色 + 程序化 PBR Shader（LoD1/2）+ 压缩贴图（LoD3）** | 常规建筑不在包里塞几百 MB 贴图，而是通过顶点属性与 UV 驱动 Three.js 程序化幕墙/窗格/夜景灯效；仅 LoD3 核心地标使用轻量 PBR 材质或 ≤1024px 贴图。 |
| **清单与索引格式** | **JSON + JSON Schema** | `catalog.json` / `manifest.json` / `landmarks/registry.json` 纯文本可读、Git Diff 友好、支持自动化 CI Schema 强校验。 |

---

## 3. 离线资产生产管线：双轨零浪费方案

```text
轨 1：区域基础资产（95% 面积：地表 + 水系 + 路网 + LoD1 + LoD2）
  输入：OSM / Overture GeoJSON + Copernicus 30m DSM + ESA WorldCover
  工具：pipeline/build_region.py（纯 Python 3 + NumPy，零 Blender/商业软件硬依赖）
  成本：0 LLM Token，本地 CPU 数秒完成一个行政区

轨 2：英雄地标精模（5% 视觉焦点：LoD3）
  输入：地标建筑公开参数、实景参考、WGS84 锚点与要替代的 OSM ID
  工具：
    - 参数化 CAD/网格：Sculta / Blender Python (`bpy`) / Python 几何脚本
    - 人工精修：Blender 手工建模或开源 CC0/CC-BY 资产重拓扑对齐
    - AI 辅助（可选）：单栋地标图生 3D 初模 → Blender 减面/贴地/校准朝向
  成本：按地标按需投入，通过 GitHub Issue 众包认领（众人拾柴火焰高）
```

### 高度补全算法（彻底消灭“3m 矮平房”）
真实 OSM 数据往往只有 20%–35% 的建筑标注了 `height` 或 `building:levels`。`pipeline/build_region.py` 采用三级瀑布推断：
1. **一级（最高置信）**：直接采用 OSM / Overture `height` 标签（米）；
2. **二级**：采用 `building:levels × 3.2m`（商业/写字楼按 `3.8m`）；
3. **三级（DSM 反推 + 语义先验）**：在建筑底面内采样 Copernicus DSM 85 分位高程，减去周边 120m 缓冲区地面 15 分位高程得到 `dsmDelta`；若 `dsmDelta >= 4.5m` 则采用平滑后的 DSM 高差，否则按建筑类别（`apartments` 18–36m、`commercial/office` 16–28m、`industrial/school` 10–14m、`house` 6–9m）与底面积确定性估算，杜绝千篇一律的 3m 贴地扁盒。

---

## 4. 静态托管与分发：GitHub Pages + Submodule 联邦

- **零服务器运维成本**：纯静态文件（`.html` / `.mjs` / `.json` / `.glb`），GitHub Pages 免费提供 HTTPS、全球 CDN 与默认 CORS 头（外部域名 Three.js 应用可直接 `fetch`）。
- **`.nojekyll` 强制启用**：跳过 Jekyll 构建，确保 `.agent/`、JSON Schema 与任意目录结构原样分发。
- **单文件体积护栏**：严格控制单 `.glb` 文件 **< 25 MB**（远低于 GitHub 100 MB 硬限制），无需强制配置 Git LFS 即可让全球贡献者零阻力 `git clone` 与直链访问 GitHub Pages。
