# 区块资产验收标准 (Acceptance Criteria & QA Gates)

为了确保全球人类开发者与 AI Agent 共同产出的行政区块能够**无缝拼接、高帧率运行、跨应用复用**，每一个提交到 TheWorld（或其 GitHub Org 子仓）的区块与地标都必须通过以下硬性验收标准。

---

## 1. 自动化硬门禁（CI 必过项：`npm run validate`）

运行 `node pipeline/validate_region.mjs <region-dir>` 必须以退出码 `0` 通过：

1. **目录与 Schema 完整性**
   - 存在合法的 `manifest.json`，通过 `schemas/region-manifest.schema.json` 校验；
   - `manifest.json` 中声明的所有 `.glb` 文件均真实存在，且文件头满足 glTF 2.0 Binary 魔数（`0x46546C67` = `glTF`，version = `2`）；
   - 若存在 `landmarks/registry.json`，必须通过 `schemas/landmark-registry.schema.json` 校验，且每个 `file` 指向有效 `.glb`。
2. **坐标与尺度精度**
   - `origin` 必须为有效 WGS84 经纬度（`lon ∈ [-180, 180]`，`lat ∈ [-90, 90]`，`altM` 为有限数值）；
   - `bounds` 必须为 `[west, south, east, north]` 且 `west < east`、`south < north`，且 `origin` 位于 `bounds` 内或边界上；
   - 所有 GLB 节点与顶点不包含 `NaN` / `Infinity`，几何包围盒合理位于区块 ENU 范围（允许 ±2 km 边缘缓冲）内，高度单位严格为 **米（m）**（1 unit = 1 m）。
3. **三档模型（Low / Mid / High）性能与体积预算**

| 资产层 | 目标场景 | 单区块文件体积上限 | 三角面数建议上限 | Draw Call 上限 |
| :--- | :--- | :--- | :--- | :--- |
| **`terrain/terrain-low.glb`** | 飞行模拟 / 远景 | ≤ 1.5 MB | ≤ 25,000 tris | 1 |
| **`terrain/terrain-mid.glb`** | 地图 / 驾车 / 无人机 / 漂流 | ≤ 6.0 MB | ≤ 120,000 tris | 1 |
| **`water/water.glb`** | 水面反射 / 漂流 | ≤ 2.0 MB | ≤ 40,000 tris | 1 |
| **`roads/roads.glb`** | 车流 / 街景 / 导航 | ≤ 4.0 MB | ≤ 80,000 tris | ≤ 2 |
| **`buildings/low.glb` (LOD1)** | 广域鸟瞰 / 飞行模拟 | ≤ 3.5 MB | ≤ 100,000 tris | 1 |
| **`buildings/mid.glb` (LOD2)** | 城市漫游 / 无人机 / VR | ≤ 14.0 MB | ≤ 350,000 tris | ≤ 18（按标准共享 PBR 材质分批） |
| **单个 `landmarks/*.glb` (LOD3 · GTA 街景级)** | 开放世界抵近步行 / 核心地标精模 | ≤ 8.0 MB（推荐 0.8–4.0 MB） | **25,000 – 160,000 tris** | ≤ 16 |
| **全局共享 PBR 材质库 (`/materials/`)** | 全城跨区块复用（Albedo+Normal+ORM+Emissive） | 全库合计 ≤ 12.0 MB | — | — |
| **单区块总计（非 Submodule 内联）** | GitHub Pages 快速首屏 | ≤ 35 MB | — | — |

> 注：若特大型城区超过 25 MB，请按 [SUBMODULE_FEDERATION.md](./SUBMODULE_FEDERATION.md) 拆分为街道/片区子区块或挂接为独立 Git Submodule。

4. **许可与溯源审查**
   - `manifest.json` 必须包含非空的 `license` 和 `attribution` 数组；
   - 不得出现 `CC-BY-NC`、`NC`、`Proprietary` 等非开源商用许可字符串。
5. **LoD3 精模覆盖率与百米/代表性建筑必精修规则**
   - **百米建筑全部精修**：新建城市范围内经可靠来源确认建筑高度达到 100 米的独立楼宇全部建模为 LoD3 精模，并通过 `replacesOsmIds` 从 `buildings/mid.glb` 精确镂空。根据 OSM 高度、楼层及公开名录筛查候选，逐栋核实真实建筑高度。城市 `tall-building-inventory.json` 记录高度及来源、独立楼体与共享裙房的足迹关系、误判排除记录；注册表的 `tallBuildingRank` 与实际精模一一对应。区块编译器输出的 `unmodeledOver100mCount` 用于识别有待复核或补建的高楼。
   - 百米楼宇精模必须达到至少 25,000 个实际三角面，以照片考证的立体窗框、分格、遮阳、屋顶设备及首层裙房细节构建。严禁使用单纯网格细分凑数。
   - **城市代表性建筑必精修硬规则**：每座城市的标志性代表建筑与核心枢纽——包括**国际机场航站楼与塔台、高铁特大站房、奥体/市级体育场馆与大会展中心、行政文化中心、大剧院/博物馆、核心商圈旗舰综合体及国家级历史文化地标**——必须全部纳入 `landmarks/registry.json` 进行考证级 LoD3 精修。
   - **数量比例门禁**：新发布的重点区块至少有 `ceil(buildingsCount × 0.05)` 个不同的、经真实照片考证的 LoD3 地标（其中杭州萧山区作为旗舰示范区执行 **≥ 30.00%** 强制门禁）。分母为该区块的完整有效去重建筑轮廓数，包含被精模替换的轮廓；分子为实际注册并通过 SHA-256 校验的精模数。
   - 同一真实建筑的不同构件不得分开计数。桥梁、船舶、雕塑等非建筑地标在清单中单列，不计入 5% 建筑精模门禁；其他非建筑类型使用注册表的 `countsTowardBuildingCoverage: false` 标记。重点桥梁按真实工程结构精修，核对近景构件及整体形态。连片地图应同时公布重点区块和全城连接层的覆盖率。
   - 上海、重庆、杭州已上线的其余历史区块按原 1% 门禁运行并列入 5% 升级计划；新增区块执行 5% 硬门禁。
6. **非水平面水力坡度江河湖泊规范**
   - 严禁以单一固定水平面高程切割或渲染全部水域。水面采用真实水体矢量边界及对应的水位或水力坡度（`water_elev(lon, lat)`），保持海潮与湖库实际水位、上下游江面高差及低洼干地地表。

---

## 2. 视觉与空间质量人工 / Agent 截屏验收清单

提交 PR 时，作者或 Agent 应在本地用 `viewer.html?region=<id>` 实拍检查并确认以下 6 项：

- [ ] **贴地无悬空、无穿模**：所有建筑底座与地标精模的底部深入地表高程至少 `1.5m–3m`（地基裙脚），在坡地/丘陵处无建筑悬空飘浮；
- [ ] **无 Z-Fighting 闪烁**：水体（`water.glb`）、路网（`roads.glb`）与地形（`terrain-mid.glb`）在远近缩放时无共面闪烁；桥梁道路正确跨水抬升；
- [ ] **LoD3 精模完美替换（无重影）**：`landmarks/registry.json` 中每个精模所覆盖位置，在 `buildings/mid.glb`（或运行时）中已正确剔除原 OSM 白模轮廓，不存在“精模与灰盒叠在一起”的重影现象；
- [ ] **真三维立面与标准共享 PBR 材质（详见 [`MATERIAL_SPEC.md`](./MATERIAL_SPEC.md)）**：LoD3 地标必须具备真 3D 内凹窗框/竖梃、首层门厅台阶、屋顶设备与广场行道树/路灯等街景小品；玻璃穹顶与 3D 窗扇必须使用高反射 `mat_glass_clear_structural`，**严禁**出现“二维码彩色小方格窗户贴图”或“粗黑线卡通砖墙”；
- [ ] **真实比例、实时软阴影与朝向正确**：地标长宽高比例、面向方位角（`yawDeg`）与周边道路/河流吻合，在开启实时方向光阴影时立面凹凸与柱廊能投射清晰的立体阴影；
- [ ] **低/中/高三档切换流畅**：在交互演示页实时切换 `Low (LOD1)` / `Mid (LOD2)` / `High (LOD3)` 时无报错、无卡死，浏览器控制台 0 Error；
- [ ] **跨模式可用性**：在 3D 地图轨道、无人机 FPV 穿越、驾车视角、水上漂流视角下均帧率流畅（桌面端 ≥ 45 FPS）。
