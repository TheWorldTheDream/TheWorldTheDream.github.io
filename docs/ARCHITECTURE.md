# TheWorld — 架构设计 (Architecture Design)

> **目标**：按全球行政区划组织开源、标准、可按区块按需加载的 3D 地表与低/中/高三级（LOD1 / LOD2 / LOD3）城市建筑资产，通过 **GitHub Pages + Git Submodule 联邦架构** 直接面向 Three.js WebApp、开放世界游戏（GTA）、飞行模拟、无人机 FPV 穿越、WebXR 虚拟现实与水上漂流等实时三维场景提供零后端静态分发。

---

## 1. 核心设计原则

1. **行政区划即命名空间（Admin Hierarchy as URL Namespace）**
   - 目录路径直接映射全球自然地理与行政层级：`<continent>/<country>/<province-or-state>/<city>/<district>/`。
   - 示例：杭州萧山区 → `asia/china/zhejiang/hangzhou/xiaoshan/`。
   - 每个行政区块是一个**自包含（Self-Contained）的静态资产包**，包含完整的 `manifest.json`、3D 地表、水系、路网、低/中/高建筑模型与地标注册表。
2. **局部 ENU 米制坐标系 + WGS84 锚点（Zero Float32 Jitter）**
   - 浏览器 WebGL / Three.js 的顶点精度为 32 位浮点（`Float32`），直接使用地心 ECEF 坐标（~6.37×10⁶ m）会导致数米级抖动（Jitter）。
   - **规范**：每个行政区块在 `manifest.json` 中定义唯一的 `origin: { lon, lat, altM }`，以 WGS84 经纬度定位并记录实际采用的高程来源、垂直基准及不确定性。区块内所有 `.glb` 几何均以该锚点为原点的 **右手 Y-up 局部 ENU 坐标系（单位：米）** 存储：
     - `+X` = 东（East，米）
     - `+Y` = 上（Up，海拔/高程，米）
     - `-Z` = 北（North，米，即 `+Z` = 南，完全契合 Three.js 右手系！）
   - 跨区块无缝拼接时，SDK 自动按各区块 `origin` 的 WGS84 差值计算相对 ENU 偏移矩阵，支持**任意相邻行政区无接缝动态流式加载**（例如同时加载 `xiaoshan` + `binjiang` + `xihu` + `shangcheng`）。
3. **三层模型分层（Low / Mid / High）与“95% 零 Token + 5% 地标精模”生产方法论**
   - 避免对海量常规建筑消耗 LLM Token 或昂贵人工建模：
     - **Low（LOD1 · 远景/飞行体块）**：合并批次（Merged Mesh）+ 真实/DSM 反推高度 + 顶点着色，极少 Draw Call（≤ 2），专为飞行模拟、大范围鸟瞰和远距离 LOD 剔除优化。
     - **Mid（LOD2 · 城市街景程序化模型）**：纯离线确定性脚本（0 LLM Token）按建筑类型（高层公寓、写字楼、商业综合体、工业厂房、公共建筑）生成裙房、屋顶女儿墙/坡顶、分层立面 UV / 顶点属性，供 Three.js 程序化玻璃幕墙/夜景灯窗 Shader 实时渲染，并**自动剔除已有 High 精模的底面轮廓**（防重影与 Z-fighting）。
     - **High（LOD3 · 英雄地标精模）**：由人类贡献者或 AI Agent（配合 Blender / Sculta / 参数化脚本 / 开源精模）重点精雕的城市地标（如杭州奥体“大莲花”、杭州之门、萧山行政中心、跨江大桥、湘湖水利枢纽），以独立 `.glb` 存放在 `landmarks/`，由 `landmarks/registry.json` 按 WGS84/ENU 精确锚定并声明所替代的 OSM `osm_id` 列表。
4. **3D 地表分层解耦（Terrain + Water + Roads）**
   - 摒弃“27m 低清像素马赛克直接贴图”的传统 GIS 丑陋做法：
     - `terrain/terrain-low.glb` & `terrain/terrain-mid.glb`：依据可核验的 DEM/DSM、局部地表控制高程构建起伏三角网，保留来源分辨率、基准、裸地推算和接缝说明。
     - `water/water.glb`：独立水体多边形 3D 网格（钱塘江、湘湖、运河河道），让 Three.js/游戏引擎直接挂接动态波纹法线、镜面反射和浮力/漂流物理碰撞面。
     - `roads/roads.glb`：分级道路 3D 带状几何（高速/高架/主干道/次干道/桥梁抬升），供开放世界车流寻路、街景驾车（GTA）与夜间流光 Shader 复用。
     - `roads/network.json`（可选）：交通枢纽经过拓扑审核的机动车道路图，保留真实层级、单行与通行限制，以及需要保持各自高程的立交交叉关系。
     - `airfield/airfield.glb` 与 `airfield/network.json`（可选）：机场跑道、滑行道、机坪和航空地表细节的独立 GLB，以及真实公开地理数据派生的航空拓扑、运行/规划状态和几何 SHA-256。航空地表保持所有 LOD 可见，与车路导航网络分开，机场详细覆盖层通过 `metro.districtLayers` 与城市上下文共享地形和道路所有权。

---

## 2. 仓库与目录结构

```text
theworld/
├── index.html                        # GitHub Pages 首页（交互地球、城市、Agent Skills 与插件指南）
├── viewer.html                       # 全屏 3D 地图/游戏沙盒（支持 ?region=...&lod=...&mode=...）
├── catalog.json                      # 全球区块总目录（支持内联目录、Git Submodule 与外部联邦 baseUrl）
├── plugins/                          # 本地控制器、WASM 示例和可复用的模型清单
├── sdk/
│   └── theworld-three.mjs            # 零依赖 Three.js 区块按需加载 SDK
├── schemas/                          # JSON Schema 规范（catalog / region-manifest / landmark-registry）
├── pipeline/                         # 零 Token 离线构建与自动质检流水线（Python + Node）
├── .agent/skills/                    # 面向全球贡献者与多 AI Agent 协作的标准 Skill 库
├── docs/                             # 架构 / 技术选型 / 数据源与合规 / 验收标准 / Submodule 联邦指南
└── <continent>/<country>/<province>/<city>/<district>/
    ├── manifest.json                 # 区块元数据、WGS84 锚点、包围盒、三档 LOD 清单、许可溯源
    ├── terrain/
    │   ├── terrain-low.glb
    │   └── terrain-mid.glb
    ├── water/water.glb
    ├── roads/roads.glb
    ├── airfield/                     # 可选，真实机场运行地表及独立航空网络
    │   ├── airfield.glb
    │   └── network.json
    ├── buildings/
    │   ├── low.glb                   # LOD1（全区建筑体块）
    │   └── mid.glb                   # LOD2（程序化建筑细节 + 地标挖洞）
    ├── landmarks/
    │   ├── registry.json             # LOD3 精模坐标、朝向、缩放、替换的 OSM ID 与作者署名
    │   └── <landmark-id>.glb         # 独立高精地标模型
    └── building/                     # 本行政区已 3D 化建筑溯源与质量考证台账（随区块/Submodule 自包含）
        ├── index.json                # 本行政区已 3D 化建筑总索引
        ├── <landmark-id>.json        # 单栋 LoD3 原型考证、材质槽、夜景灯效与 GLB SHA-256
        └── batch-lod2-buildings.json # 本区块批量建筑数据源与高度推断溯源档案
```

---

## 3. GitHub Org + Git Submodule 联邦扩容架构

当项目从“杭州萧山”扩展到“全杭州 → 长三角 → 全国 → 全球”时，单一 Git 仓库与单个 GitHub Pages 站点（官方建议 ≤ 1 GB，单文件 ≤ 100 MB）必然触达上限。**TheWorld 从第一天就原生支持三级平滑扩容**：

```mermaid
flowchart TD
    Root["GitHub Org: theworld-3d / theworld (主仓库 + GitHub Pages 门户)"]
    Catalog["catalog.json (统一区块索引与路由表)"]
    Inline["模式 A: 内联区块\n小型示范区直接存于主仓\nasia/china/zhejiang/hangzhou/xiaoshan"]
    Submod["模式 B: Git Submodule 挂载\n独立区县子仓作为 submodule 挂载\nGitHub Actions checkout submodules: recursive"]
    Fed["模式 C: 联邦独立 Pages / CDN\n超大城市子仓独立发布 GitHub Pages 或 R2\ncatalog.json 配置外部 baseUrl 跨域直连"]
    SDK["sdk/theworld-three.mjs\n透明解析相对路径与联邦 baseUrl"]

    Root --> Catalog
    Catalog --> Inline
    Catalog --> Submod
    Catalog --> Fed
    Inline --> SDK
    Submod --> SDK
    Fed --> SDK
```

- **模式 A（起步期）**：示范区块直接放在主仓（如当前 `asia/china/zhejiang/hangzhou/xiaoshan`）。
- **模式 B（城市级 Git Submodule）**：按城市在 GitHub Org 下建独立仓库，通过 `git submodule add` 挂载到主仓对应行政路径。各城市独立发布精简 Pages 站点，主仓 GitHub Actions 拉取并校验固定版本，通过 `pagesBaseUrl` 分发同一组织域名下的城市资源。
- **模式 C（全球规模 · 联邦分发）**：当总资产超过 GitHub Pages 单站 1 GB 上限时，子仓各自开启独立的 GitHub Pages（天然支持 HTTPS + CORS `Access-Control-Allow-Origin: *`）或对象存储镜像，主仓 `catalog.json` 只需为该区块声明 `"baseUrl": "https://<org>.github.io/region-cn-330106-xihu/"`。业务方的 `loadRegion()` 代码**一行都不用改**！

详尽操作手册见 [SUBMODULE_FEDERATION.md](./SUBMODULE_FEDERATION.md)。

---

## 4. 面向六大三维应用场景的数据契约

| 应用场景 | 推荐加载组合 | 关键数据能力 |
| :--- | :--- | :--- |
| **Web 3D 地图 / 数字孪生** | `terrain:mid` + `water` + `roads` + `buildings:mid` + `landmarks:high` | WGS84 ↔ ENU 双向坐标转换、点击拾取、动态主题（日间/暗夜科技） |
| **开放世界游戏（GTA 类）** | 近区 `buildings:mid` + `landmarks:high` + `roads`，远区 `buildings:low` | `roads.glb` 道路网格碰撞与寻路骨架、建筑包围盒物理碰撞、按区块流式卸载 |
| **飞行模拟（Flight Sim）** | 全区 `terrain:low` + `buildings:low` + `airfield`，机场/城市核心 `landmarks:high` | 广域视野（10+ km）、有来源的地形高程、完整机场跑道与滑行道可视化 |
| **无人机穿越（FPV Drone）** | `terrain:mid` + `buildings:mid` + `landmarks:high` + `roads` | 真实建筑净空/楼间距、跨江大桥桥洞与塔架穿行空间、真实楼高遮挡 |
| **虚拟现实（WebXR / VR）** | `terrain:mid` + `buildings:mid` + `landmarks:high`（按视距裁剪） | 1:1 真实米制单位（1 Three.js unit = 1 meter）、稳定 72/90 FPS 预算控制 |
| **水上漂流 / 航运模拟** | `terrain:mid` + `water` + 沿岸 `buildings:mid` + 桥梁 `landmarks:high` | `water.glb` 独立水域表面（钱塘江、湘湖、内河运河）与沿岸地形高程衔接 |

## 5. Viewer 的运行与扩展

- **入口**。首页和独立 Viewer 共享 `assets/city-catalog.js`。界面、URL 与跳转按城市组织。旧的区级链接会定位到所属城市，地标 ID 继续有效。行政区仍用于静态文件存储和加载调度。
- **渲染与加载**。`assets/world-demo.js` 持有相机、渲染循环、光照和输入。`sdk/theworld-stream.mjs` 先提交出生点附近的低精度地形、水面和建筑，再读城市清单、道路、街区和地标。地图镜头目标变化时优先装配新视点。切换精度取消不再需要的地标请求。右下角区分可操作、当前视野已就绪和部分资源不可用。
- **精模范围**。有建筑占位轮廓的密集城区按距离、高度与选中目标排序，每个详细区域默认选取最多 96 个模型。普通建筑保持街区级精度，远处地标保留基础轮廓。临时轮廓由街区网格中缺少的有向墙边识别，再按登记坐标关联，复杂建筑群的过渡形态可能有偏差。没有占位轮廓的区域在详细视野中加载完整清单。城市瓦片与对应覆盖层一起切换，避免同时绘制两套建筑。
- **计算**。Rust 空间模块执行附近地标筛选、网格合并时的顶点与法线变换，以及楼体墙边匹配。模块加载不阻塞基础场景，不可用时走 JavaScript。增强光影按需导入。离线城市数据生产仍由原有流水线负责。
- **插件**。`plugins/builtin/catalog.js` 注册随站点发布的本地模式。外站使用单独的 WASM Worker，由宿主验证清单、加载模型并应用有限的相机与姿态命令。一个控制器和多个叠加层可以组合，同一模型可通过 URL 在不同插件间复用。详见[插件开发规范](./VIEWER_PLUGINS.md)。
- **远景模型**。主站发布阶段可用 ThreeRT 的离线构建器生成独立的远景 GLB。靠近或点击时换回城市原件。详见[渐进加载、构建步骤与性能测量](./VIEWER_STREAMING.md)。
