# TheWorld 通用 PBR 材质与开放世界高模规范 (Universal PBR Material & GTA-Class Modeling Spec)

> **设计目标**：彻底解决程序化三维城市常见的“马赛克二维码窗户、卡通砖块线、塑料无高光质感、多引擎贴图重复膨胀”问题，制定一套跨 **Three.js / Unreal Engine 5 / Unity** 通用的**标准共享 PBR 材质库（`/materials/`）**与 **GTA 级街景开放世界几何建模规范**。

---

## 1. 为什么必须使用“全局共享标准 PBR 材质库”而非“单模型内塞随机小贴图”？

在《GTA V》《漫威蜘蛛侠》《UE5 Matrix Awakens (CitySample)》等开放世界引擎中，全城数千栋建筑与数十座地标**绝不各自携带杂乱的小尺寸颜色图**，而是共享一套**标准化物理材质槽（Canonical Material Slots）+ 建筑立面 Trim Sheet**：

1. **跨区块零冗余复用**：全球所有行政区（`xiaoshan`、`xihu`、`binjiang`、`tokyo`…）统一引用根目录 `/materials/<material_id>/` 下的高清无缝 PBR 贴图组，单套材质库（约 3–5 MB）即可支撑整座城市，浏览器与游戏引擎只需驻留一份显存。
2. **完整四通道物理质感（告别平面塑料感）**：每一种标准材质均提供完整 glTF 2.0 PBR 贴图集：
   - `albedo.png`（基础反照率，去除生硬黑线与高饱和噪点，保留自然微肌理）
   - `normal.png`（切线空间法线贴图，表现石材接缝凹槽、玻璃框压条、拉丝金属、沥青骨料、青瓦波浪与水面微涟漪）
   - `orm.png`（glTF 标准打包通道：**R = Ambient Occlusion 环境光遮蔽**，**G = Roughness 粗糙度**，**B = Metallic 金属度**）
   - `emissive.png`（可选自发光贴图：**按真实整间办公室/住宅开间成组柔和发光 + 室内百叶窗/吸顶灯纵深渐变**，**严禁**生成红蓝黄随机单格二维码棋盘！）
3. **Unreal Engine 5 / Unity 母材质一键替换（Master Material Mapping）**：
   - 由于所有 `.glb` 的材质名严格使用标准 ID（如 `mat_glass_curtain_sky`、`mat_stone_granite_warm`），同事在导入 UE5 或 Unity 时，既可直接读取 PBR 贴图，也可通过导入脚本将标准材质名 **1:1 自动映射为 UE5 Quixel Megascans / Substrate 视差室内玻璃材质（Interior Mapping）或 Unity HDRP 建筑母材质**！

---

## 2. 22 种全局通用标准 PBR 材质清单 (`/materials/catalog.json`)

所有区块与地标建模时，优先绑定以下 22 个标准材质槽，并严格遵守对应的**物理 UV 尺度（Texel Density）**：

| 标准材质 ID (`material.name`) | 适用部位 | 物理 UV 约定 (`1.0 UV` 对应真实尺寸) | 物理属性 (`Metallic / Roughness`) |
| :--- | :--- | :--- | :--- |
| **`mat_glass_curtain_sky`** | 现代写字楼 / 超高层纯玻璃幕墙（冷蓝银 Low-E） | **Trim Sheet**：`1U = 12m (3开间)`，`1V = 16m (4层×4m)` | `M: 0.82` · `R: 0.12` |
| **`mat_glass_curtain_teal`** | 地标综合体 / 总部大楼青灰钢化幕墙 | **Trim Sheet**：`1U = 12m`，`1V = 16m` | `M: 0.78` · `R: 0.15` |
| **`mat_glass_curtain_gold`** | 金融中心 / 总部大厦琥珀香槟金玻璃幕墙 | **Trim Sheet**：`1U = 12m`，`1V = 16m` | `M: 0.72` · `R: 0.14` |
| **`mat_glass_curtain_charcoal`** | 科创总部 / 数字产业园深曜黑铝板玻璃幕墙 | **Trim Sheet**：`1U = 14m`，`1V = 16m` | `M: 0.68` · `R: 0.16` |
| **`mat_facade_office_stone`** | 商务楼 / 政务办公外墙（浅米石材幕墙 + 成组横窗） | **Trim Sheet**：`1U = 16m (4开间)`，`1V = 16m (4层×4m)` | 石材 `R: 0.68` / 窗面 `R: 0.16` |
| **`mat_facade_residential_balcony`** | 现代高层商品房宽景内凹玻璃阳台与百叶立面 | **Trim Sheet**：`1U = 15m`，`1V = 12.8m (4层×3.2m)` | 阳台玻璃 `R: 0.14` / 墙面 `R: 0.68` |
| **`mat_facade_residential_modern`** | 现代高层住宅 / 公寓（暖灰真石漆 + 宽景窗带） | **Trim Sheet**：`1U = 16m`，`1V = 12.8m (4层×3.2m)` | 墙面 `R: 0.76` / 玻璃 `R: 0.18` |
| **`mat_facade_residential_warm`** | 城市社区住宅（米白/浅陶土分格） | **Trim Sheet**：`1U = 16m`，`1V = 12.8m` | 墙面 `R: 0.78` / 玻璃 `R: 0.20` |
| **`mat_facade_brick_academic`** | 中小学 / 高校 / 医院红陶砖与灰白石材腰线立面 | **Trim Sheet**：`1U = 16m`，`1V = 14.4m` | 陶砖 `R: 0.80` / 窗面 `R: 0.16` |
| **`mat_facade_industrial_metal`** | 智造厂房 / 轨交车辆段压型银灰金属与高侧窗立面 | **Trim Sheet**：`1U = 20m`，`1V = 10.0m` | 压型钢板 `M: 0.76` · `R: 0.42` |
| **`mat_facade_jiangnan_whitewall`** | 江南水乡粉墙黛瓦白灰墙、青石勒脚与花格木窗 | **Trim Sheet**：`1U = 10m`，`1V = 7.2m (2层)` | 白灰墙 `R: 0.84` / 木窗暖光内透 |
| **`mat_facade_retail_podium`** | **首层商业裙房 / 街景底商（GTA 驾车平视层）** | **Trim Sheet**：`1U = 16m`，`1V = 5.0m (单层通高橱窗)` | 深色石材门框 + 通透落地橱窗暖光 |
| **`mat_glass_clear_structural`** | **纯透反射建筑玻璃（用于立面已做真 3D 窗框凹槽的高模 & 玻璃穹顶）** | 连续平铺 `1UV = 4m × 4m`（**绝不画假格子！**） | `M: 0.88` · `R: 0.08`（纯粹物理镜面+柔和室内微光） |
| **`mat_stone_travertine_warm`** | 政务地标、柱廊、基座微缝洞石 / 花岗岩干挂板 | 无缝平铺 `1UV = 6m × 6m`（微弱细缝法线，无卡通粗黑砖线） | `M: 0.04` · `R: 0.62` |
| **`mat_stone_granite_plaza`** | 城市广场铺装、台阶踏步、河岸压顶石 | 无缝平铺 `1UV = 4m × 4m` | `M: 0.05` · `R: 0.68` |
| **`mat_concrete_architectural`** | 清水混凝土桥墩、屋顶女儿墙内侧、机房、隧道基座 | 无缝平铺 `1UV = 6m × 6m` | `M: 0.04` · `R: 0.80` |
| **`mat_metal_anodized_silver`** | 铝合金窗框竖梃、超高层斜撑外骨骼、桥梁钢箱梁 | 无缝平铺 `1UV = 4m × 4m` | `M: 0.86` · `R: 0.26` |
| **`mat_metal_champagne_bronze`** | G20 礼仪柱廊、地标檐口压顶、古建宝顶香槟金/古铜 | 无缝平铺 `1UV = 4m × 4m` | `M: 0.88` · `R: 0.24` |
| **`mat_shell_ptfe_perforated`** | 体育场馆（大/小莲花）双曲面 PTFE 膜与穿孔铝板网壳 | 无缝平铺 `1UV = 8m × 8m`（细腻法线压纹） | `M: 0.32` · `R: 0.30` |
| **`mat_asphalt_road_lanes`** | 城市主干道 / 跨江大桥沥青路面（含细骨料法线与标线） | `U = 路面横向 [0,1]`，`1V = 20m 纵向` | `M: 0.04` · `R: 0.82` |
| **`mat_roof_clay_tile_jiangnan`** | 江南古建小青瓦筒瓦屋面（带立体瓦垄法线与 AO） | `1U = 2.4m 横向瓦垄`，`1V = 2.4m 顺水坡向` | `M: 0.12` · `R: 0.52` |
| **`mat_foliage_canopy_lush`** | 街景行道树、广场绿化灌木与公园植被树冠 | `1UV = 2m × 2m` | `M: 0.02` · `R: 0.84` |

---

## 3. 面向 GTA 开放世界的三级几何细节新标准 (Upgraded LoD1 / LoD2 / LoD3)

为了满足**第一/第三人称街景驾车、步行靠近、低空 FPV 无人机贴楼穿越**的视觉要求，严禁把几百个三角面的“贴图方盒子”充作高模！

### LoD1 — 远景与高空飞行体块 (`buildings/low.glb`，视距 > 1,500 m)
- **几何**：真实多边形底面拉伸 + OSM/DSM 反推真实高度，整区合批（1–2 Draw Calls）。
- **材质**：按建筑高度与功能赋予柔和低饱和顶点色与屋顶暗色压顶。

### LoD2 — 城市街区中模 (`buildings/mid.glb`，视距 150 m – 1,500 m)
- **多风格材质分流（拒绝全城千篇一律）**：按建筑类别与确定性哈希自动分配 **5 种独立标准立面材质**（冷蓝玻璃写字楼、青灰现代幕墙、石材商务办公、现代暖灰公寓、暖米住宅）+ **独立首层商业底商裙房材质 (`mat_facade_retail_podium`)**。
- **真实三维体量转折**：
  - 首层 4.5m–12m 商业裙房底座；
  - 高层塔楼标准层退台；
  - **三维立体屋顶女儿墙（Raised Parapet Rim，内凹 0.8m 屋面）+ 电梯机房/冷却塔体块**，低空俯瞰不再是一张死板平顶纸片！

### LoD3 — GTA 开放世界级英雄地标高模 (`landmarks/*.glb`，视距 0 m – 500 m，可抵近步行观察)
- **面数指标**：单座地标推荐 **25,000 – 120,000 三角面**（硬上限 160,000 tris，单文件 ≤ 8 MB）。
- **五大强制三维几何要素（禁止用平面贴图糊弄！）**：
  1. **真三维内凹窗龛与立面构件（3D Recessed Window Bays）**：所有近景建筑立面的玻璃窗必须向内真实退进 **`0.35m – 0.65m`**，具有独立的三维石材/金属竖向壁柱（Piers）、横向层间梁（Spandrels）与金属窗梃（Mullions），玻璃本身仅使用纯透高反射 `mat_glass_clear_structural`（**严禁在穹顶、斜屋面或已有 3D 窗框的玻璃上再贴二维窗户格子贴图！**）。
  2. **平视层入口与台阶（GTA Street-Level Grounding）**：必须建模真实的多级踏步台阶、无障碍坡道/平台护栏、挑出雨篷（含底部暖色筒灯条）、首层玻璃门厅与门框。
  3. **结构骨架真实三维化**：体育场馆必须具备内外双层空间钢桁架环梁与花瓣主次龙骨；超高层具备外露三维斜撑/横向避难层百叶槽；桥梁具备桥塔横梁、索鞍、双排护栏、路灯杆与桥腹钢桁架；古建具备真实镂空拱桥券洞、斗拱挑檐、圆柱柱础与飞檐翼角脊兽。
  4. **屋顶第五立面（5th Facade Rooftop Props）**：无人机低空飞越时可见的屋顶女儿墙压顶、空调冷却机组（HVAC Chillers）、采光天窗、擦窗机轨道或停机坪标识。
  5. **周边广场街道环境小品（Plaza & Streetscape Props）**：在地标红线基座内配套三维行道树池与立体树冠、广场景观庭院灯/高杆灯、水池石材压顶护岸与旗杆，让驾车经过时具备鲜活的开放世界街道尺度感！
