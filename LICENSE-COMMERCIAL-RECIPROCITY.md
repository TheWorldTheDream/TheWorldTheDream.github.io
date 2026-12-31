# TheWorld Reciprocal Commercial License v1.0
# 「献半城，享全库」共建者互惠商用授权协议 (v1.0)

> **核心原则（One-Line Summary）**：
>
> **任何使用本站资源（含非商业及商用场景）均须显著备注引用本站；非贡献者严禁商用；任何个人、团队或企业，只需独立完成并合入任意 1 座合格城市 ≥ 50% 的三维区块（每区 LoD3 地标占比 ≥ 1%），即自动获得 TheWorld 全球所有已点亮及未来新增城市的终身免版税商用授权。**
>
> *Mandatory attribution applies to ALL uses of any resource from this project. Non-contributors are prohibited from commercial use. Any individual, studio, or enterprise that independently completes and merges **≥ 50.0% of at least one Qualifying City** (with **≥ 1.00% LoD3 landmarks** per district) automatically unlocks a worldwide, royalty-free Commercial License across the **entire** `@TheWorldTheDream` global 3D commons.*

---

## 第一条 为什么采用「双轨互惠商用协议」？ (Why Reciprocal Commercial Licensing?)

构建覆盖全球真实地形与精细建筑的开放世界 3D 数字地球，需要消耗可观的算力、AI Agent Token 与建筑考证心血：
- 如果采用无条件 `MIT / CC0`，大量商业公司只会“只取不予（Free-Riding）”，没人愿意贡献算力点亮新城市；
- 如果采用纯闭源收费，又违背了“众人拾柴火焰高、共筑全人类三维世界”的开源初心。

因此，`@TheWorldTheDream` 确立 **「非贡献者非商用 + 献半城享全库」** 的互惠飞轮：一家深圳的游戏工作室或数字孪生企业，只需在周末跑起 AI Agent 点亮半座深圳并开源回馈社区，即可零成本合法商用杭州、上海、重庆、东京、纽约等全球所有共建城市资产！

---

## 第二条 商用解锁的精确量化标准 (Machine-Verifiable 50% Unlock Criteria)

为杜绝争议与“拿袖珍小镇刷全库商用权”的漏洞，所有商用资格均由仓库质检与台账脚本（`pipeline/sync_commercial_ledger.mjs` + `pipeline/validate_region.mjs`）根据 SHA-256 建筑溯源台账**客观自动核算**。

贡献者（自然人、开发团队或企业法人，`Qualified Contributor`）必须同时满足以下 **3 项条件**：

### 1. 签署贡献者许可协议 (`CLA.md`)
提交的 PR 或城市 Git Submodule 已同意遵守 [`CLA.md`](./CLA.md)，确保所提交资产不存在第三方 `CC BY-NC` / 盗版 / 涉密测绘污染，从而可合法纳入全球共建者互惠商用池。

### 2. 目标城市属于「合格城市单元」(`Qualifying City`)
所认领贡献的城市须为**地级市、直辖市、省会或国际同等规模都会区**（对应目录层级 `<continent>/<country>/<province>/<city>/`），且该城市全域 OpenStreetMap 建筑基底总数 **`≥ 10,000` 栋**。
- *注：若某历史名城或海岛城市全域建筑不足 10,000 栋，可合并相邻城市累计满 `≥ 10,000` 栋且各自完成 `≥ 50%` 后达标。*

### 3. 独立完成该城市 `≥ 50.0%` 且每区通过 `≥ 1.00%` 精模门禁
同一贡献主体（以各区 `building/index.json` 及 `landmarks/registry.json` 中的 `author` / `contributorId` 为准）在该合格城市名下已合入 `@TheWorldTheDream` 主分支的达标行政区块，满足以下 **任一维度 `≥ 50.0%`**：
- **维度 A（按行政区划数量）**：`已独立点亮并合入的市辖区/县数量 ÷ 该市官方行政区县总数 ≥ 50.0%`（例如杭州市共 10 个区，独立完成 `≥ 5` 个区即达标 `50.0%`）；**或**
- **维度 B（按城市建筑体量）**：`已独立点亮并合入区块的建筑总数 ÷ 该市全域 OSM 建筑基底总数 ≥ 50.0%`；

**且每一个计入核算的行政区块必须 100% 通过 `npm run validate` 硬门禁：**
1. 包含完整 `terrain`、`water`、`roads`、`buildings/low.glb (LoD1)`、`buildings/mid.glb (LoD2)`、`tileset.json` 与 `engine-manifest.json`；
2. **地标精模密度硬指标**：`landmarksCount / buildingsCount >= 1.00%`（即每 100 栋城市建筑至少包含 1 座基于真实坐标、真三维构件、自动裁切底图重影并具备四模式夜景灯效的 LoD3 独立 `.glb` 地标精模）；
3. 自包含 `<district>/building/index.json` 及单栋 `building/<slug>.json` SHA-256 原型考证台账。

---

## 第三条 授予的全球商用权利范围 (Scope of Worldwide Commercial Grant)

一旦贡献者在 [`COMMERCIAL_CONTRIBUTORS.json`](./COMMERCIAL_CONTRIBUTORS.json) 中的状态核定为 `"commercialStatus": "unlocked"`，即自动获得以下**全球性、免版税（Royalty-Free）、非独占、不可转让（仅限贡献主体及其控股子公司）**的商业许可：

1. **全库跨城市商用权**：可在商业电子游戏（Steam / 主机 / 手游 / 小游戏，允许闭源发行）、商业数字孪生系统、自动驾驶与低空 eVTOL 商业仿真平台、影视制作、VR/XR 文旅产品及政企商业交付项目中，自由使用、修改、打包分发 `@TheWorldTheDream` 旗下**所有已点亮及未来新增城市**的：
   - 三维地表、水系、路网、LoD1/LoD2 城市建筑与全部 LoD3 地标精模（`.glb` / `3D Tiles`）；
   - 22 套全局共享四通道 PBR 建筑材质库（`/materials/`）；
   - Three.js WebGPU SDK、TSL 着色器及 Unreal Engine 5 / Unity 跨引擎加载代码。
2. **商业闭源产品豁免（No Copyleft Infection on End Products）**：达标贡献者将本库三维资产编译打包进其自身的商业游戏或商业软件可执行程序时，**无需**开源其自身的专有游戏代码或专有业务数据（免除默认轨道 `CC BY-NC-SA` 的非商用与传染性限制）。

---

## 第四条 全场景强制署名引用与持续互惠义务 (Mandatory Attribution & Good-Standing Conditions)

**凡使用本站或旗下任何城市子仓资源者（无论非商业研究、演示录屏、自媒体视频，还是达标解锁商用产品），均必须履行显著备注引用义务**，达标贡献者在行使商用权时还须遵守以下持续互惠条款：
1. **强制备注引用本站与上游开放数据（Mandatory Citation & Credit）**：在网页页脚、软件/游戏“致谢 / 关于 / 版权声明（Credits / About）”、视频简介或学术论文致谢处显著保留以下引用声明（中英文任选其一或并列）：
   > `三维城市与地形资产引用自 TheWorld 开源三维世界 (@TheWorldTheDream, https://theworldthedream.github.io) · 基础地理数据 © OpenStreetMap contributors (ODbL 1.0), Copernicus DEM, ESA WorldCover (CC BY 4.0).`
   > `3D World Assets powered by TheWorld (@TheWorldTheDream, https://theworldthedream.github.io). Produced Work incorporating data © OpenStreetMap contributors (ODbL 1.0), Copernicus DEM / Mapzen Terrain Tiles, and ESA WorldCover 2021 (CC BY 4.0).`
2. **禁止直接转卖裸资产包**：你可以将资产用于任何商业游戏、SaaS 服务或客户交付项目，但不得将 `@TheWorldTheDream` 仓库原样打包上架到 Fab / Unity Asset Store / TurboSquid 等素材商店作为“纯裸三维模型素材包”直接倒卖。
3. **贡献资产持续开放**：贡献者用以下锁商用权的城市区块须保持在 `@TheWorldTheDream` 公共仓库中持续公开可用（不得在获取商用权后恶意撤回或发起版权追索）。

---

## 第五条 商业直购通道（针对暂未贡献半城的企业）

若商业公司急需在商业项目中使用 `@TheWorldTheDream` 资产，但暂时无法投入人力/算力完成一座城市 50% 的共建，可通过向 `@TheWorldTheDream` 组织提交 Issue 申请**定向赞助算力建城（Sponsored City Bounty）**：由社区贡献者代为点亮指定城市 ≥ 50% 并开源合入主库，赞助企业同获正式商用授权席位。
