# `<region>/building/` — 行政区块已 3D 化建筑物溯源与质量考证规范 (Per-Region 3D Building Provenance Spec)

在 TheWorld 中，每一个行政区块（`<continent>/<country>/<province>/<city>/<district>/`）都是**自包含（Self-Contained）的静态资产单元**——无论是直接内联在主仓、作为独立 **Git Submodule** 挂载，还是通过独立 GitHub Pages `baseUrl` 联邦托管，该行政区块的**所有已 3D 化建筑物溯源档案均存放在该行政区目录下的 `building/` 子目录中**。

---

## 1. 为什么将 `building/` 放在各行政区划目录下？

1. **Git Submodule 与跨站联邦天然自治**：当某个区县（如 `asia/china/zhejiang/hangzhou/xiaoshan` 或 `xihu`）拆分为独立 GitHub Org 子仓库时，其三维几何（`buildings/`、`landmarks/`）与建筑考证溯源档案（`building/`）位于同一子仓内，贡献者提 PR 时无需跨仓改主仓总表，零合并冲突。
2. **杜绝“凭想象乱建地标”的质量事故**：未查阅真实建筑方案便堆砌盒子（例如把“杭州之门”的双曲马鞍面悬链线垂幕和 22m 月洞门拱连桥画成错误的封闭连廊或外露交叉钢笼）将被硬性拦截。
3. **SHA-256 密码学级资产溯源**：`pipeline/validate_region.mjs` 在校验任意单个区块时，自动核对该区块 `building/index.json` 与 `building/<landmark-id>.json` 中的 `sha256`、`architecturalAudit.keyFeaturesVerified` 及开源商用许可。

---

## 2. 行政区块内的 `building/` 目录结构

```text
<continent>/<country>/<province>/<city>/<district>/
├── manifest.json                         # layers.buildingProvenance -> "building/index.json"
├── buildings/                            # 运行时批量建筑网格 (low.glb, mid.glb)
├── landmarks/                            # 运行时地标高模 (*.glb + registry.json)
└── building/                             # 本行政区已 3D 化建筑物溯源与质量考证目录
    ├── README.md                         # 本行政区已 3D 化建筑清单说明
    ├── index.json                        # 本行政区建筑溯源索引（供前端与跨引擎工具按需拉取）
    ├── <landmark-id>.json                # 单栋 LoD3 地标建筑原型考证 + 材质/夜景灯效 + SHA-256 档案
    └── batch-lod2-buildings.json         # 本区块批量 LoD1/LoD2 建筑群的数据源、高度推断与哈希档案
```

首发示范区示例：[`asia/china/zhejiang/hangzhou/xiaoshan/building/`](../asia/china/zhejiang/hangzhou/xiaoshan/building/README.md)。

---

## 3. 单栋 LoD3 地标建模前必查的五要素 (`architecturalAudit`)

所有人类贡献者或 AI Agent 在运行 `craft-landmark-lod3` Skill 建模前，**必须先检索真实建筑资料**并在 `<region>/building/<landmark-id>.json` 中记录：

1. **真实尺度与层数**：冠顶总高（`architecturalHeightM`）、结构屋面高（`structuralHeightM`）、地上层数（`floors`）与裙房高度。
2. **核心结构与造型母题**：例如双塔净跨、拱桥净空、屋面形态（双曲马鞍面悬链线垂幕 / 双曲面花瓣网壳 / 重檐歇山飞檐翘角 / 双层华伦钢桁梁斜拉桥）。
3. **地面层通透性与街道关系**：底部是否有开放城市通廊、月洞门广场、镜面水池或柱廊，严禁用实心方块封死开放轴线。
4. **标准共享 PBR 材质槽**：关联 `/materials/catalog.json` 中的标准材质 ID。
5. **夜景灯效特征 (`nightLighting`)**：声明日常内透与城市灯光秀模式下的发光部位与自发光材质槽。

---

## 4. 自动同步与校验命令

```bash
# 同步全仓（或指定 --region-dir）各行政区目录下的 building/ 溯源台账
npm run provenance:sync

# 执行自动化 QA 硬门禁（校验各区块 building/*.json 存在性、考证条目与 GLB SHA-256 一致性）
npm run validate
```
