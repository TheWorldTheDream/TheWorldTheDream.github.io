# 开源数据来源与双轨互惠许可合规指南 (Data Sources & Reciprocal License Compliance)

TheWorld 采用 **「非贡献者禁止商用（PolyForm Noncommercial 1.0.0 + CC BY-NC-SA 4.0） + 达标贡献者互惠商用（独立完成任意合格城市 ≥ 50% 解锁全球全库免版税商用）」** 的双轨许可模式（详见 [`LICENSE`](../LICENSE)、[`LICENSE-COMMERCIAL-RECIPROCITY.md`](../LICENSE-COMMERCIAL-RECIPROCITY.md) 与 [`CLA.md`](../CLA.md)）。

为了确保每一位达标的共建者（`≥ 50%` 城市完成度）都能**毫无版权隐患地将全库用于商业游戏、数字孪生与仿真产品**，**所有向本仓库提交的上游数据源与模型必须 100% 来源洁净、不含任何第三方非商用（NC）传染污染。**

---

## 1. 推荐的商业友好 / 开放许可数据源（白名单）

| 数据层 | 推荐数据源 | 覆盖范围 | 许可协议 | 商用是否允许 | 获取方式与说明 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **建筑轮廓 / 路网 / 水系 / 行政边界** | **OpenStreetMap (OSM)** | 全球 | **ODbL 1.0** | 允许（须署名并遵循 ODbL 衍生库条款） | Geofabrik 区域 `.osm.pbf`、Overpass API |
| **全球建筑轮廓与高度融合** | **Overture Maps Foundation (`buildings` / `transportation` / `water`)** | 全球 | **CC BY 4.0**（OSM 衍生子集遵 ODbL） | 允许（须署名） | DuckDB / `overturemaps-py` 按经纬度 bbox 直接查询 GeoParquet |
| **30m 全球数字表面模型 (DSM)** | **Copernicus DEM GLO-30** | 全球 | **COP-DEM-GLO-30-F（Full, Free & Open）** | 允许（须保留 ESA/DLR/Airbus 署名） | AWS Open Data S3 (`copernicus-dem-30m`)、OpenTopography |
| **高精度裸地 DEM / 激光雷达** | **USGS 3DEP**、Geoscience Australia ELVIS | 美国、澳大利亚 | USGS 公有领域、澳大利亚据数据集明确 CC BY 4.0 等许可 | 允许（逐数据集核验） | 官方原始 COG、点云或数据下载服务；保存垂直基准、源日期和采样说明 |
| **地方开放建筑轮廓** | DataSF 等官方开放门户 | 特定城市 | PDDL 等明确公有领域许可或 CC BY 4.0 / ODbL | 允许（逐数据集核验） | 保存精确许可和数据日期，以当前 OSM/Overture 交叉比对旧轮廓 |
| **10m 全球地表覆盖分类** | **ESA WorldCover 2021 (v200)** | 全球 | **CC BY 4.0** | 允许（须署名） | AWS Open Data S3 (`esa-worldcover`) |
| **高精度地方开放数据（海外城市）** | 各地政府 Open Data（如日本 PLATEAU CityGML、纽约/荷兰 3D BAG、瑞士 swissBUILDINGS3D） | 特定国家/城市 | 多数为 CC BY 4.0 / CC0 / 政府开放许可 | 视各国具体许可 | 极高质量 LoD2 建筑源，强烈欢迎社区认领并转译为 TheWorld 标准格式 |
| **地标 3D 模型素材** | 自研参数化模型（Blender / Sculta / Python）、**CC0 / CC BY 4.0** 开源模型 | 单个地标 | **MIT / CC0 / CC BY 4.0** | 允许（CC BY 须在 `registry.json` 署名） | 禁止无授权搬运收费素材库或带 NC/ND 限制的 Sketchfab 模型 |

---

## 2. 许可红线与禁止合入的数据（黑名单）

> [!CAUTION]
> 以下数据源**严禁**直接打包提交到 TheWorld 主仓或子模块中：

1. **非商用许可（CC BY-NC / Academic-Only）数据集**：
   - 例如 TUM **GlobalBuildingAtlas (`GBA.Height` / `GBA.LoD1`)**（其高度预测与 LoD1 产物为 **CC BY-NC 4.0**，仅限非商用科研，**不得混入本仓库的可商用资产**；仅其单独分离的 `GBA.ODbLPolygon` 遵循 ODbL）。
   - 各类仅限学术研究的论文附带高度栅格（如未明确开放商用授权的科研数据集）。
2. **禁止抓取的商业地图私有数据**：
   - 严禁逆向抓取高德、百度、腾讯、Google Earth / Google Photorealistic 3D Tiles、Apple Maps 的加密矢量、影像或倾斜摄影网格提交至公开仓库。
3. **中国大陆涉密测绘与未授权实景三维数据**：
   - 严禁上传任何涉密级高精度测绘成果、未经脱密审图或未获授权的政府实景三维 / 商业倾斜摄影（OSGB/B3DM）原始文件。
   - **坐标系声明**：本仓库统一采用公开国际标准 **WGS84 (`EPSG:4326`)** 开源矢量（OSM / Overture / Copernicus），严禁混入未配准的 GCJ-02 / BD-09 偏移坐标导致相邻区块错位。

---

## 3. 数据溯源与双轨分发要求 (`provenance` / `attribution`)

每个行政区块的 `manifest.json` 与 `landmarks/registry.json` 必须包含完整 `attribution` 字段与 `building/` SHA-256 溯源台账：
- 列出所用的 OSM 截取时间（依据 ODbL 1.0 第 4.3 条声明为 Produced Work）、Copernicus / Terrarium DEM 来源与 ESA WorldCover 许可证链接；
- 新发布区块必须满足 **`landmarkBuildingsCount / buildingsCount >= 5.00%`**（每 100 栋建筑至少 5 座考证级 LoD3 建筑精模，桥梁等非建筑地标单列）。已发布的 20 个区块按原 1% 门禁运行，逐步补建至 5%；商用授权资格仍遵循已发布的互惠许可协议；
- 贡献者提交资产入库遵循 [`CLA.md`](../CLA.md)，对外按 `TheWorld-Dual-Track (NonCommercial / Reciprocal-50Pct-City)` 双轨分发，并由 `npm run license:sync` 自动更新 [`COMMERCIAL_CONTRIBUTORS.json`](../COMMERCIAL_CONTRIBUTORS.json) 商用授权名录。
