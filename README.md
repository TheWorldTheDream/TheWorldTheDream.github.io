# TheWorld 🌍 — 山河入图，万城共生 (Open 3D World Commons)

> **在线门户 (GitHub Pages)**：<https://theworldthedream.github.io/>  
> **组织主页**：<https://github.com/TheWorldTheDream> · **城市子仓 (Submodule)**：[杭州](https://github.com/TheWorldTheDream/asia-china-zhejiang-hangzhou) · [上海](https://github.com/TheWorldTheDream/asia-china-shanghai-shanghai) · [重庆](https://github.com/TheWorldTheDream/asia-china-chongqing-chongqing)

依循行政区划与 Git Submodule 城市联邦共建的开源三维数字世界：融合 **Three.js r181 WebGPU + TSL 物理级光影与平面水面反射**、**22 套世界米制四通道通用 PBR 材质母库**、**开放世界街头漫步 / 江轮甲板观景 / 低空穿越多场景交互**，并原生直出 **Unreal Engine 5**、**Unity** 与 **OGC 3D Tiles 1.1**。

---

## 核心特性 (Highlights)

- **行政区划即 URL（按区块按需加载）**：目录层级直映全球地理区划 `<continent>/<country>/<province>/<city>/<district>/`（首发示范区：`asia/china/zhejiang/hangzhou/xiaoshan` 杭州萧山）。
- **16 套全局共享 4 通道 PBR 建筑材质库 (`/materials/` + `docs/MATERIAL_SPEC.md`)**：
  - 全部采用物理米制 Trim Sheet（`albedo.png` + `normal.png` + `orm.png` + 夜景 `emissive.png`，全库仅 `2.83 MB`，CC0 许可），跨区块相对 URI 零拷贝共享，导入 UE5 / Unity 可一键替换为 Quixel Megascans 母材质。
  - **严禁高饱和“二维码彩色小方格窗户贴图”**：高模（LoD3）真三维窗扇与玻璃穹顶统一绑定纯反射 `mat_glass_clear_structural`，立面凹凸由真 3D 几何（0.5m 内凹窗龛、竖梃、柱廊、台阶）配合实时软阴影呈现。
- **日 / 暮 / 夜三态光照 + 4 种动态城市夜景灯效**：
  - 原生支持 **晴空实景 (`day`)**、**蓝调暮色 (`dusk`)**、**璀璨夜景 (`night`)**；
  - 夜景下内置 **钱江灯光秀 (`asian_games`)**、**日常内透 (`daily`)**、**盛典流金 (`golden_gala`)**、**赛博脉冲 (`cyber_pulse`)** 四种实时灯效切换。
- **各行政区块自包含 `building/` 建筑 3D 化溯源与原型质量审计台账**：
  - 每个行政区划目录下的 `building/`（如 [`asia/china/zhejiang/hangzhou/xiaoshan/building/index.json`](./asia/china/zhejiang/hangzhou/xiaoshan/building/index.json) 与 `building/*.json`）随区块自包含记录每座 LoD3 地标及每批 LoD2 建筑的真实坐标、建筑设计原型考证清单（如 SOM 310m 杭州之门结构特征核验）、三角面数、引用材质 ID、夜景灯效、开源许可与 **GLB SHA-256 哈希**，拆分为 Git Submodule 时天然随子仓自治，由 `npm run validate` 强制比对。
- **低 / 中 / 高三级模型（LoD1 / LoD2 / LoD3）+ 随地形水力坡度水系与全量百米精修规范**：
  - **零 LLM Token 确定性批量构建 + `>100m` 建筑与城市代表性建筑 100% LoD3 精修硬规则**：区块内所有高于 `100m` 的高层建筑及城市代表性建筑（国际机场、高铁枢纽、奥体与会展中心、CBD 地标、博物馆剧院、历史名胜）强制纳入 LoD3 精模并自动镂空防重影（首发示范区杭州萧山全域精修率 >31.8%）；江河湖泊严格按真实水体边界与上下游水力坡度高程渲染，绝不采用单一水平面误淹低洼平原。
- **GitHub Org + 城市级 Git Submodule 与独立 Pages 分发**：主站托管 Viewer、共享 PBR 材质和贡献指南，每座城市子仓独立发布全城 Viewer 实际依赖的地形、路网、水域、建筑与地标 GLB。主站通过同一 `theworldthedream.github.io` 域名解析子仓 Pages 地址，每个城市的发布产物需保持在 1 GB 以内；本地开发自动读取已拉取的子模块。
- **双轨互惠商用与强制引用许可（`LICENSE` + `LICENSE-COMMERCIAL-RECIPROCITY.md`）**：**任何使用本站资源（含非商业及商用场景）均须显著备注引用 `TheWorld (@TheWorldTheDream, https://theworldthedream.github.io)`**；非贡献者禁止商用，独立完成任意合格城市 ≥ 50% 即可解锁全球全库免版税商用权。

---

## 首发示范区：杭州 · 萧山 (`asia/china/zhejiang/hangzhou/xiaoshan`)

| 资产层 | 文件路径 | 说明 |
| :--- | :--- | :--- |
| **通用 PBR 材质库** | `materials/<material_id>/*.png` | **22 套 4 通道共享 PBR 材质**（3.51 MB，含冷蓝/青灰/香槟金/深曜黑四大幕墙、石材办公、宽景阳台商品房、暖灰/米白公寓、红砖学府、压型金属厂房、江南粉墙黛瓦、底商橱窗、纯透建筑玻璃、PTFE 膜、小青瓦等） |
| **3D 地表（低 / 中）** | `terrain/terrain-low.glb` · `terrain/terrain-mid.glb` | 11.5 km × 12.2 km Copernicus 30m DSM 真实地形（含湘湖群山，最高 217.9m）与平滑地貌着色 |
| **3D 水系** | `water/water.glb` | 钱塘江主江面、湘湖及 141 片实景水体/河道，支持动态波纹、夜景倒影与水上漂流 |
| **3D 路网** | `roads/roads.glb` | 2,277 条高速/高架/主干道与跨江桥面沥青标线带状几何 |
| **建筑低模 (LoD1)** | `buildings/low.glb` | 2,096 栋全区建筑合并批次（34.5k 面，1 Draw Call），专为飞行模拟与远景流式优化 |
| **建筑中模 (LoD2 · 9 大实景风貌)** | `buildings/mid.glb` | 2,068 栋多元化城市建筑（17 个共享 PBR 批次：结合 `scout-building-references` 街景/语义映射与 WorldCover 地类，自动生成香槟金金融塔+夜景发光塔冠、科创深黑总部、大跨度白色场馆罩棚、商场采光天窗、阳台公寓、红砖学府、金属工业场段与江南粉墙黛瓦坡顶） |
| **建筑高模 (LoD3 · GTA 街景级)** | `landmarks/*.glb` + `registry.json` | **7 座原型考证级精模地标（合计 221,462 三角面）**：<br>1. **杭州之门 · 世纪中心双塔**（51.4k 面，SOM 原型考证：64F 282m→310m 斜切展翅双塔、60m 中轴净空广场、22m 月洞门拱连桥、双曲马鞍面悬链线玻璃垂幕、竖向窗框线性 LED）<br>2. **萧山区行政中心与人民广场**（40.6k 面，全四周 0.5m 真内凹洞石窗龛、24 肋纯透玻璃穹顶、12 柱门厅旋转门、20 棵樟树与高杆灯）<br>3. **杭州奥体中心“大莲花”**（38.0k 面，55 片双曲面 PTFE 花瓣 + 完整三维管桁架、三层看台与 24 棵行道树）<br>4. **G20 杭州国际博览中心**（37.3k 面，真 3D 内凹玻璃展厅、42 根香槟金巨柱、外露钢梁波浪屋面与 44m 球形空中花园）<br>5. **湘湖城山阁与跨湖桥古建群**（23.7k 面，五孔镂空石拱桥、三重立体青瓦飞檐斗拱与宫灯）<br>6. **奥体网球中心“小莲花”**（17.3k 面，24+8 片螺旋开合桁架花瓣与环场步道树）<br>7. **钱塘江双层跨江斜拉大桥**（13.2k 面，126m 钻石双塔、80 根斜拉索、64 节双层钢桁梁与路灯） |
| **本区建筑溯源台账** | `building/index.json` · `building/*.json` | 随行政区目录自包含：7 座 LoD3 建筑原型核验卡 + 2,096 栋批量建筑溯源档案（含 SHA-256 校验） |
| **跨引擎直连清单** | `tileset.json` · `engine-manifest.json` | 标准 **OGC 3D Tiles 1.1**（Cesium for Unreal / Unity 直连 URL）与 Unity 米制 / UE5 厘米制变换矩阵 |

---

## 本地运行与预览（GitHub Pages 根站点）

在查看器右上角打开「场景设置 → 画面风格」，可随时切换「原始」和「自然写实」。默认使用原始画面。分享链接加上 `look=natural` 即可保留写实效果。详见[通用写实渲染与对照测试](docs/VIEWER_NATURAL_LOOK.md)。

左上角点击城市名，在「城市视角」里可打开已收录的机场跑道全景。底部的「附近地标」按当前视野中心到地标的距离排序，机场航站楼和塔台与其他地标按同一规则显示。

由于浏览器安全策略禁止 `file://` 加载 ES Modules 与 `.glb`，请在项目根目录启动任意静态服务器：

```bash
npm run dev
# 或 python3 -m http.server 8090

# 浏览器访问：
# 首页 + 实时日夜灯效 3D 展示： http://localhost:8090/
# 全屏夜景 FPV 沙盒：          http://localhost:8090/viewer.html?region=asia/china/zhejiang/hangzhou/xiaoshan&lod=high&mode=drone&theme=night&light=asian_games
```

---

## Three.js 6 行代码快速接入（含动态夜景灯光秀）

```javascript
import { TheWorldClient } from './sdk/theworld-three.mjs';

const client = new TheWorldClient({ baseUrl: 'https://theworldthedream.github.io/' });
const xiaoshan = await client.loadRegion('asia/china/zhejiang/hangzhou/xiaoshan', {
  lod: 'high',              // 'low' | 'mid' | 'high'
  theme: 'night',           // 'night' | 'dusk' | 'day'
  lightMode: 'asian_games', // 'asian_games' | 'daily' | 'golden_gala' | 'cyber_pulse'
});
scene.add(xiaoshan.group);
// 在 requestAnimationFrame 循环中调用 xiaoshan.update(dt) 驱动水面波纹与钱江灯光秀色彩波浪
```

详见 [sdk/README.md](./sdk/README.md)。

---

## 文档索引 (Architecture & Governance)

- [架构设计 (Architecture)](./docs/ARCHITECTURE.md) — 行政层级、ENU Y-up 米制坐标、低中高模型规范与六大应用场景契约
- [通用共享 PBR 材质与开放世界高模规范 (Material Spec)](./docs/MATERIAL_SPEC.md) — 16 套 4 通道 PBR 材质标准、真三维立面规范、夜景灯效与反模式红线
- [行政区块 `building/` 建筑溯源与审计规范](./docs/BUILDING_PROVENANCE.md) — 各行政区自包含单栋考证卡结构、原型核验清单与 SHA-256 一致性规则（示范区台账见 [`xiaoshan/building/`](./asia/china/zhejiang/hangzhou/xiaoshan/building/README.md)）
- [Unreal Engine 5 & Unity 跨引擎接入指南](./docs/UNREAL_UNITY_EXPORT.md) — UE5 Nanite Python 导入器、Unity `TheWorldRegionLoader.cs` 与 Cesium 3D Tiles 1.1 URL 直连
- [技术方案选型 (Tech Stack)](./docs/TECH_STACK.md) — Three.js + 共享 PBR glTF 2.0/GLB + 零 Token 离线流水线与 DSM 高度反推
- [开源数据来源与许可红线 (Data Sources)](./docs/DATA_SOURCES.md) — OSM/Overture/Copernicus 合规白名单与禁止 `CC BY-NC` / 涉密数据红线
- [资产验收标准 (Acceptance Criteria)](./docs/ACCEPTANCE_CRITERIA.md) — 文件体积、三角面数、Draw Call、真 3D 细节与溯源硬门禁
- [GitHub Org 与 Submodule 联邦扩容指南](./docs/SUBMODULE_FEDERATION.md) — 当数据超过 GB 级时的分仓、子模块挂载与跨站联邦 `baseUrl` 实战

---

## 常用开发与质检命令

城市分块、真实照片考证、交通枢纽和多层级质量控制，见 [城市三维建模方法论](docs/CITY_MODELING_METHOD.md)。

```bash
# 重新生成 16 套通用共享 4 通道 PBR 建筑材质库 (/materials)
npm run build:materials

# 在已安装 NumPy 与 Shapely 的 Python 环境中，由本地 raw-sources 杭州 GIS 数据及已审核构件参数复建重点地标
# 大、小莲花已按实际行政位置归入滨江。复建产生登记候选补丁，改动形态或位置需重新复核。
# 萧山机场由最新生成器单独产生候选 GLB，保留已核验发布版本；实际复核后按 --reviewed-sha 发布。
npm run build:xiaoshan:landmarks
npm run export:engines

# 同步 /building 建筑溯源总账与全局行政区块 catalog.json
npm run provenance:sync
npm run catalog:sync

# 运行全仓自动化 QA 验收门禁（GLB 头校验、面数/体积预算、/building SHA-256 溯源、许可合规）
npm run validate

# 独立回读水面/地形几何（需安装 NumPy 与 Shapely ≥ 2.1）
npm run audit:water
```

## 双轨互惠许可协议 (Dual-Track Reciprocal License: 献半城，享全库)

- **非贡献者（默认公众轨道 — 严禁商用）**：
  - 代码、WebGPU/跨引擎 SDK、构建与质检管线遵循 **PolyForm Noncommercial License 1.0.0**（见 [LICENSE](./LICENSE)）；
  - 原创 LoD3 精模、编译生成的三维城市作品（Produced Works）及 22 套通用 PBR 材质母库遵循 **CC BY-NC-SA 4.0**（并完整保留 OpenStreetMap `ODbL 1.0 §4.3`、Copernicus DEM 与 ESA WorldCover `CC BY 4.0` 上游署名）。非贡献者可免费浏览、教学科研与个人非盈利体验，**严禁用于任何商业用途**。
- **达标贡献者（「献半城，享全库」全球免版税商用轨道）**：
  - 任何个人、工作室或企业签署 [CLA.md](./CLA.md) 并**独立完成且合入任意 1 座合格城市（全市建筑基底 ≥ 10,000 栋）≥ 50.0% 的行政区县或 ≥ 50.0% 的城市建筑体量**（且每区满足 **LoD3 地标占比 ≥ 1.00%** 质检门禁），即依据 [LICENSE-COMMERCIAL-RECIPROCITY.md](./LICENSE-COMMERCIAL-RECIPROCITY.md) 自动解锁 **`@TheWorldTheDream` 全球所有城市的免版税商用授权**（允许用于闭源商业游戏、商业数字孪生与仿真交付），由 `npm run license:sync` 自动核定并公示于 [COMMERCIAL_CONTRIBUTORS.json](./COMMERCIAL_CONTRIBUTORS.json)。
