# GitHub Org 与 Git Submodule 联邦扩容指南

随着社区共同把全球更多行政区块加入 TheWorld，仓库体积与协作人数都会快速增长。本文档提供从**单仓起步 → GitHub Org + Git Submodule 分区 → 独立联邦 GitHub Pages / CDN** 的完整操作手册。

---

## 1. 仓库命名规范（面向未来 GitHub Organization）

假设你创建了 GitHub 组织 `theworld-3d`（可按实际组织名替换）：

| 仓库类型 | 推荐仓库名 | 说明 |
| :--- | :--- | :--- |
| **主门户 & SDK & 规范仓** | `theworld-3d/theworld` | 首页演示、Three.js SDK、构建/质检脚本、Agent Skills、`catalog.json` |
| **区县/城市资产子仓** | `theworld-3d/region-<country>-<city>-<district>`<br>例：`region-cn-hangzhou-xihu`<br>例：`region-cn-hangzhou-binjiang`<br>例：`region-jp-tokyo-shibuya` | 每个子仓仅维护该行政区（或该市）的 `manifest.json`、地表与低/中/高模型，独立发版与 PR 审核 |

---

## 2. 模式 B：使用 Git Submodule 挂载行政区块

当一个区块（例如西湖区 `asia/china/zhejiang/hangzhou/xihu`）达到几十 MB 或由独立维护团队负责时：

```bash
# 1. 在主仓库根目录，将子仓挂载到对应的行政区划路径
git submodule add \
  https://github.com/theworld-3d/region-cn-hangzhou-xihu.git \
  asia/china/zhejiang/hangzhou/xihu

# 2. 自动同步更新全局目录 catalog.json 与杭州市索引
node pipeline/sync_catalog.mjs

# 3. 运行全仓验收检查
node pipeline/validate_region.mjs asia/china/zhejiang/hangzhou/xihu

# 4. 提交 .gitmodules 与索引更新
git add .gitmodules asia/china/zhejiang/hangzhou/xihu catalog.json asia/china/zhejiang/hangzhou/index.json
git commit -m "feat(region): mount hangzhou/xihu via git submodule"
```

### GitHub Pages 自动校验和独立城市部署
主仓的 `.github/workflows/pages.yml` 已默认启用：
```yaml
- uses: actions/checkout@v4
  with:
    submodules: recursive
```
主仓 GitHub Actions 拉取并校验所有已挂载子模块。主站只发布门户、Viewer 与共享材质，各城市子仓拥有独立的 Pages 发布产物。

---

## 3. 模式 C：超越 1 GB 限制的联邦 `baseUrl` 架构

GitHub Pages 对单个站点的发布体积有 [1 GB 上限](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)。同一组织的城市子仓各自拥有项目 Pages 站点，主仓按城市地址流式加载：

1. 让独立子仓（例如 `theworld-3d/region-cn-hangzhou-xihu`）**自行启用 GitHub Pages**（并放置 `.nojekyll`），获得独立 HTTPS 地址：
   `https://theworld-3d.github.io/region-cn-hangzhou-xihu/`
2. 在主仓 `catalog.json` 中，为该区块设置 `mount: "federated"` 和 `baseUrl`：
   ```json
   {
     "id": "asia/china/zhejiang/hangzhou/xihu",
     "name": "西湖区",
     "nameEn": "Xihu District",
     "adcode": "330106",
     "status": "ready",
     "mount": "federated",
     "baseUrl": "https://theworld-3d.github.io/region-cn-hangzhou-xihu/",
     "manifest": "manifest.json"
   }
   ```
3. `sdk/theworld-three.mjs` 看到 `baseUrl` 后，自动以该外部根地址解析 `manifest.json` 及其内部所有 `.glb` 路径。GitHub Pages 默认返回 `Access-Control-Allow-Origin: *`，Three.js 跨站加载开箱即用。

对于同时含多个详细区段和连续瓦片的城市，采用整座城市的 Git Submodule。子仓在 Settings → Pages → Source 选择 GitHub Actions，添加 `.github/workflows/city-pages.yml`：

```yaml
name: Deploy city assets to GitHub Pages
on:
  push:
    branches: [main]
  workflow_dispatch:
permissions:
  contents: read
  pages: write
  id-token: write
jobs:
  publish:
    uses: TheWorldTheDream/TheWorldTheDream.github.io/.github/workflows/city-pages.yml@main
```

共享工作流通过 `pipeline/stage_city_pages.mjs` 读取 `metro.json`、地标清单和各场景图层，精确打包城市 Viewer 需要的文件。已有全城连续瓦片的城市只发布详细区段所需的建筑覆盖层、地标和精简清单；独立区级地形、道路、水域、引擎导出与建筑考证资料保留在源仓库中。杭州的全城场景目前仍需要四个详细区域的图层，打包器会保留其依赖。

```bash
node pipeline/stage_city_pages.mjs --city-root asia/china/zhejiang/hangzhou --report
```

发布成功后，主仓更新该子模块提交并同步目录。`catalog.json` 的 `pagesBaseUrl` 默认用于线上 Viewer，`rawBaseUrl` 保留供显式 `?source=raw` 诊断。`pipeline/verify_city_pages.mjs` 确认城市 Pages 的 `release.json` 已对应主仓固定提交，才允许主站部署。旧区级 Viewer 链接会自动定位到所属城市。

---

## 4. 贡献者本地浅拉取（避免拉取全球几十 GB 数据）

由于使用了行政区划子模块，开发者或 AI Agent 想只给“萧山”或“滨江”贡献一个地标时，不需要下载全球模型：

```bash
# 仅拉主仓框架（不含其他地区 submodule）
git clone https://github.com/theworld-3d/theworld.git
cd theworld

# 仅按需初始化你要参与的那个行政区块
git submodule update --init asia/china/zhejiang/hangzhou/xihu
```
