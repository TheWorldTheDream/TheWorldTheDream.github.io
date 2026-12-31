# TheWorld Contributor License Agreement (CLA v1.0)
# TheWorld 贡献者许可与互惠商用入池协议

感谢你携 AI Agent 或三维建模工具参与 `@TheWorldTheDream`（山河入图，万城共生）共建！

当你向 `@TheWorldTheDream` 旗下任意主仓或城市子模块（Git Submodule）提交 Pull Request、推送区块资产或在 `manifest.json` / `landmarks/registry.json` 中署名提交时，即表示你（及你所代表的法人/团队，以下简称“贡献者”）阅读并同意以下条款：

---

## 1. 为什么需要本 CLA？（共建者互惠商用池的法律基石）

TheWorld 采用 **「任何使用必署名引用 + 非贡献者禁止商用 + 独立完成一城 ≥ 50% 解锁全库免版税商用」** 的双轨机制（详见 [`LICENSE-COMMERCIAL-RECIPROCITY.md`](./LICENSE-COMMERCIAL-RECIPROCITY.md)）。
为了让“贡献了深圳 50% 的开发者”能够合法商用“你贡献的杭州”，同时也让你在达标后合法商用全球其他贡献者点亮的城市，每一位贡献者都需要授予项目托管组织 `@TheWorldTheDream` 统一分发双轨许可的权利。

---

## 2. 版权与双轨再许可授权 (Inbound Copyright & Dual-Track Sublicense Grant)

你保留你原创代码、参数化建模脚本与原创三维精模（LoD3 `.glb`）的著作权署名权（永久记录于对应行政区块 `<district>/building/*.json` SHA-256 溯源台账中）。同时，你授予 `@TheWorldTheDream` 项目管理方一项**全球性、永久、不可撤销、免版税、非独占且可再许可（Sublicensable）**的权利，允许 `@TheWorldTheDream` 将你的贡献内容按以下双轨分发：
1. **公众非商用轨道**：依据 [`LICENSE`](./LICENSE)（`PolyForm Noncommercial 1.0.0` + `CC BY-NC-SA 4.0` + `ODbL 1.0 §4.3 Produced Work` 署名）向全球公众免费开放浏览、学术研究与非商业使用；
2. **达标共建者互惠商用轨道**：依据 [`LICENSE-COMMERCIAL-RECIPROCITY.md`](./LICENSE-COMMERCIAL-RECIPROCITY.md)，向所有已完成任意合格城市 `≥ 50.0%` 共建指标的达标贡献者（含项目创始维护团队）授予全球免版税商用许可。

---

## 3. 来源洁净与上游合规承诺 (Clean-Room & Upstream Provenance Warranty)

为确保互惠商用池不被第三方侵权或“禁止商用”数据源污染，你确认并保证你提交的贡献满足 [`docs/DATA_SOURCES.md`](./docs/DATA_SOURCES.md) 的全部红线要求：
1. **无第三方 NC / 专有模型混入**：你提交的脚本与 `.glb` 模型由你（或你操控的 AI Agent 参数化程序/建模工具）原创生成，或基于上游允许商用的开放数据（OpenStreetMap `ODbL 1.0`、Overture Maps、Copernicus DEM `GLO-30`、ESA WorldCover `CC BY 4.0`、`CC0`）构建，**绝未混入**任何第三方 `CC BY-NC` 数据集（如 TUM `GBA.Height`）、未授权收费模型库素材或商业地图（Google Earth / 百度 / 高德）逆向抓取网格；
2. **街景与公开照片仅作视觉考证参考**：通过 `scout-building-references` 检索的公开照片仅用于推断建筑层数、形制与绑定本库 22 套通用 PBR 材质槽位，未将受版权保护的实景照片位图直接嵌入 `.glb` 贴图；
3. **无涉密测绘数据**：仅使用公开国际标准 WGS84 开源地理数据，未上传任何国家涉密测绘成果或未脱密倾斜摄影原始数据。

---

## 4. PR 提交声明方式 (How to Sign via Pull Request)

在提交 Pull Request 时，只需在 PR 描述中勾选（或在你的区块 `manifest.json` 中声明 `"claAccepted": "TheWorld-CLA-v1.0"`）：

```markdown
- [x] 我已阅读并同意 `CLA.md`（TheWorld Contributor License Agreement v1.0），确认本次提交符合开放数据源洁净规范，并同意纳入 TheWorld「非贡献者非商用 / 献半城享全库」双轨互惠池。
```
