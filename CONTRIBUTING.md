# 参与共建 TheWorld（人类开发者 & AI Agent 协作指南）

> **众人拾柴火焰高 · 献半城，享全库！** 靠一个人或一台机器把全世界每一座城市的 3D 精模建完是不现实的；TheWorld 采用 **「非贡献者禁止商用 + 独立点亮任意一座合格城市 ≥ 50% 即解锁全球全库终身免版税商用权」** 的双轨互惠协议（详见 [`LICENSE-COMMERCIAL-RECIPROCITY.md`](./LICENSE-COMMERCIAL-RECIPROCITY.md) 与 [`CLA.md`](./CLA.md)）。无论你是独立开发者、游戏工作室还是数字孪生团队，只需用 AI Agent 点亮半座城，即可合法商用全世界的共建三维城市！

---

## 你可以用 4 种方式参与贡献

### 方式 1：认领一个尚未建设的行政区块（零 Token 流水线，15 分钟即可产出）
1. 在 GitHub Issues 使用 **「认领行政区块 (Claim Region)」** 模板发一个 Issue（例如认领 `asia/china/zhejiang/hangzhou/xihu` 西湖区、或你的家乡区县），避免重复劳动。
2. 准备合规的开源地理源数据（OSM / Overture Maps + Copernicus 30m DSM，详见 `docs/DATA_SOURCES.md`）。
3. 直接让你的 AI Agent（Antigravity / Codex / Claude Code / Cursor）阅读 `.agent/skills/create-region-block/SKILL.md` 与 `build-terrain-and-lod2/SKILL.md`，一键编译出该区完整的 3D 地表、水系、路网、低/中模（LoD1/LoD2）。
4. 运行 `npm run catalog:sync && npm run validate`，截屏验证后提 PR！

### 方式 2：认领一座高精地标建筑（LoD3 精模赏金）
1. 查看区域下的 `landmarks/registry.json` 或 Issues 中的 **「高精地标认领」**（例如：雷峰塔、杭州市民中心、西湖断桥、钱江新城日月同辉、你所在城市的地标塔楼/桥梁/体育馆）。
2. 用 Blender / Sculta / 参数化脚本制作轻量化 `.glb` 精模（推荐 ≤ 2 MB、5k–30k 三角面、米制单位、底部带 2–3m 地基裙脚）。
3. 遵循 `.agent/skills/craft-landmark-lod3/SKILL.md` 写入 `landmarks/registry.json`（填好 WGS84 坐标、`yawDeg`、要替换的 `replacesOsmIds` 与你的作者署名）。
4. 验证通过后提 PR，你的名字将永久记录在对应地标与首页展示信息中！

### 方式 3：托管独立的区域 Submodule 仓库（适合城市/高校/开源小队）
如果你想维护一整个城市（例如上海全区、东京 23 区、湾区），可以新建独立仓库遵循本项目的 `manifest.json` 规范并按 `docs/SUBMODULE_FEDERATION.md` 挂载为 Git Submodule 或联邦 GitHub Pages 节点，把你们的成果并入全球目录 `catalog.json`。

### 方式 4：贡献 Three.js 场景与游戏玩法 Demo
基于 `sdk/theworld-three.mjs` 开发新的 WebGL / WebXR 场景（例如赛车竞速、FPV 穿越赛道、热气球观光、天气/四季系统、多人联机漫游），详见 `.agent/skills/build-threejs-experience/SKILL.md`。

---

## 用 AI Agent 一键参与的标准提示词模板

把本仓库克隆到本地后，你可以直接把下面任意一句丢给你的 AI Coding Agent：

- **认领一个新行政区**：
  > 请阅读 `AGENTS.md` 和 `.agent/skills/create-region-block/SKILL.md`，帮我构建 `asia/china/zhejiang/hangzhou/binjiang`（杭州市滨江区）的 3D 地表、水系、路网和 LoD1/LoD2 建筑资产，并运行 `npm run validate` 验收通过。
- **为萧山或杭州新增一个 LoD3 地标精模**：
  > 请阅读 `.agent/skills/craft-landmark-lod3/SKILL.md`，帮我在 `asia/china/zhejiang/hangzhou/xiaoshan/landmarks/` 下用参数化 3D 脚本构建「杭州国际博览中心」的 LoD3 精模 GLB，按真实 WGS84 坐标登记到 `registry.json`，并运行验收与本地浏览器实拍检查。

---

## 提交前必检清单
- [ ] 已阅读并同意 [`CLA.md`](./CLA.md)（加入 TheWorld 双轨互惠商用授权池）
- [ ] 每个提交的行政区均满足 **`LoD3 地标数 / 总建筑数 ≥ 1.00%`** 硬指标，且已运行 `npm run provenance:sync && npm run catalog:sync && npm run license:sync`
- [ ] 已运行 `npm run validate` 且全部检查 **0 Error**
- [ ] 确认未混入第三方 `CC BY-NC` 非商用数据集、无涉密测绘数据、无未授权抓取的商业地图网格
- [ ] 在 PR 描述中附上本地浏览器打开 `viewer.html` 的 3D 实拍截图
