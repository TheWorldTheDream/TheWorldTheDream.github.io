# `<region>/building/` — 行政区块已 3D 化建筑物溯源与质量考证规范 (Per-Region 3D Building Provenance Spec)

在 TheWorld 中，每一个行政区块（`<continent>/<country>/<province>/<city>/<district>/`）都是**自包含（Self-Contained）的静态资产单元**——无论是直接内联在主仓、作为独立 **Git Submodule** 挂载，还是通过独立 GitHub Pages `baseUrl` 联邦托管，该行政区块的**所有已 3D 化建筑物溯源档案均存放在该行政区目录下的 `building/` 子目录中**。

---

## 1. 为什么将 `building/` 放在各行政区划目录下？

1. **Git Submodule 与跨站联邦天然自治**：当某个区县（如 `asia/china/zhejiang/hangzhou/xiaoshan` 或 `xihu`）拆分为独立 GitHub Org 子仓库时，其三维几何（`buildings/`、`landmarks/`）与建筑考证溯源档案（`building/`）位于同一子仓内，贡献者提 PR 时无需跨仓改主仓总表，零合并冲突。
2. **杜绝“凭想象乱建地标”的质量事故**：未查阅真实建筑方案便堆砌盒子（例如把“杭州之门”的双曲马鞍面悬链线垂幕和 22m 月洞门拱连桥画成错误的封闭连廊或外露交叉钢笼）将被硬性拦截。
3. **SHA-256 密码学级资产溯源**：`pipeline/validate_region.mjs` 核对 `building/index.json` 与 `building/<landmark-id>.json` 的 SHA-256、许可和质量分级；声称近期照片已核验的地标必须包含完整 `architecturalAudit.keyFeaturesVerified` 及近期照片证据。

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

### 3.1 近期实景照片的验收

用于当前外观考证的照片自实际拍摄日至考证日和验收日均不得超过两个自然年。优先采用高位相机和有离地高度证据、飞行高度不超过 100 米的无人机实拍。仅有上传日期、转载日期、抓取日期、网页更新时间、OSM 地图链接、建筑项目介绍或无法确认拍摄时间的照片不能通过验收。旧照片可以放入历史资料字段 `historicalPhotoReferences`，并注明时期与用途。

在 `architecturalAudit` 记录 `photoReviewDate`（ISO `YYYY-MM-DD`）及 `recentPhotoVerified`。每条用于当前考证的 `photoReferences` 写明：

- `captureDate` 为有证据的实际拍摄日。仅知道年月或年份时，以整个日期区间均落在两年内为准。
- 若两份独立资料只能将拍摄时间限定在跨月或跨年的区间，允许使用 `YYYY-MM-DD/YYYY-MM-DD`。须在 `captureInterval` 中按顺序列出相同的两个端点，`captureBoundSources` 中依次列出可核对的两份 HTTPS 资料，并在 `dateEvidence` 中解释依据。例如，已知日期的现场照片可证明另一张图中的建筑进度出现得更晚，首发日期只能限定最晚日期。两端都必须通过审核日和验收日的两年检查。不得将发稿日直接当作拍摄日。
- `dateEvidence` 为原始图片日期元数据、EXIF、明确同期拍摄报道等可核查依据；`descriptionUrl` 指向具体原始照片或含该照片的来源。
- `observation` 为该照片可辨识的建筑构件及其与模型的对应关系；`viewHeightEvidence` 记录相机视角和离地高度依据，未知时写明未知。
- `sourceType: "camera-photo"` 仅用于实际人工或 Agent 目视检查过的真实相机照片。`viewType` 为 `ground`（地面）、`elevated`（高位）、`drone`（无人机）、`aircraft`（飞机相机）、`oblique-aerial`（实际斜视航拍）、`external-camera`（确定为可见外部的相机实拍，机位类型未知）或 `interior`（室内辅助）。每座高精度地标至少需要一张可辨识该建筑外立面、建筑外壳或工程构件的真实外部照片。

卫星影像、正射影像、地图、设计效果图、AI 生成图仅可辅助定位、轮廓与粗略体量判断，不能作为实景照片验收证据，也不能据此直接生成特色高精度地标。单有室内照片不足以确认建筑外观。若没有合格的外部实拍，保留基于来源数据的程序化建筑体量，继续补充考证。

`recentPhotoVerified: true` 表示所有当前照片都通过日期核验，并能支持模型的实际形态和关键细节。记录 `photoReviewedSha256`，绑定实际目视核验的模型文件；改变模型后须复审并记录新哈希。待核验、程序化生成或仅凭地理轮廓的资产保留在登记清单，并在索引标记 `legacy-unverified` 或 `procedural`。低于 5,000 实际三角面的模型属于 `procedural`。真实通过近照与几何验收的资产标记 `verified-recent`。`building/index.json`、`manifest.stats` 分别汇报三类数量及近期核验的建筑数，长期维护时逐批复审。冻结的历史发布登记仅供已有区块的过渡门禁使用，新增考证配额以近期照片核验数量为准。SHA-256 只验证模型文件完整性，本身不证明建筑真实性。

---

## 4. 自动同步与校验命令

```bash
# 同步全仓（或指定 --region-dir）各行政区目录下的 building/ 溯源台账
npm run provenance:sync

# 执行自动化 QA 硬门禁（校验各区块 building/*.json 存在性、考证条目与 GLB SHA-256 一致性）
npm run validate
```
