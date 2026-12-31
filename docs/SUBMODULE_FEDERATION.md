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

### GitHub Pages 自动合流部署
主仓的 `.github/workflows/pages.yml` 已默认启用：
```yaml
- uses: actions/checkout@v4
  with:
    submodules: recursive
```
因此只要各子仓为公开仓库，推送到主仓 `main` 时，GitHub Actions 会自动拉取所有 Submodule 并将它们一起发布到主站 GitHub Pages，任何 Three.js 应用无需关心某个区是内联目录还是 Submodule！

---

## 3. 模式 C：超越 1 GB 限制的联邦 `baseUrl` 架构

GitHub Pages 对单个站点的发布体积有 1 GB 软上限。当全网总数据量超过 1 GB 时，**无需重构任何业务代码**：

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

对于同时含多个区块和连续瓦片的城市，可将整座城市作为主仓的 Git Submodule 挂载，并在城市子仓启用独立 Pages。主目录 `regions` 和 `metros` 记录由子模块提交版本解析出的 `rawBaseUrl`，也支持通过 `baseUrl` 指定独立 Pages 地址。主仓 Actions 校验全部已挂载资产，主站只发布门户及共享材质，城市数据从指定地址流式加载，保留 SHA-256 校验及版本钉住。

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
