# Unreal Engine 5 & Unity 跨引擎接入指南 (Cross-Engine Integration Guide)

TheWorld 的所有行政区块不仅面向 **Three.js / WebXR**，同时原生输出标准 **嵌入式 PBR 纹理 glTF 2.0 (`.glb`)**、**OGC 3D Tiles 1.1 (`tileset.json`)** 与预计算的 **跨引擎坐标清单 (`engine-manifest.json`)**，可零手工修模直接导入 **Unreal Engine 5** 与 **Unity**。

---

## 1. 跨引擎坐标系与尺度对照表

`pipeline/export_engine_package.py` 会为每个区块自动生成精确到毫米/厘米的三套坐标参数：

| 引擎 / 标准 | 手系与上轴 | 长度单位 | 轴向定义（相对区块 `origin`） | 接入方式 |
| :--- | :--- | :--- | :--- | :--- |
| **glTF 2.0 / Three.js** | 右手系 · **Y-Up** | **1 unit = 1 m** | `+X` 东 · `+Y` 上 · `-Z` 北 | `sdk/theworld-three.mjs` |
| **OGC 3D Tiles 1.1** | 右手系 · **ECEF / Z-Up** | **1 unit = 1 m** | 标准 WGS84 地心 ECEF `4×4` 矩阵 | `tileset.json`（Cesium 全生态直连） |
| **Unreal Engine 5** | 左手系 · **Z-Up** | **1 unit = 1 cm** | `+X` 北 · `+Y` 东 · `+Z` 上（100 cm/m） | **方式 A**：Cesium for Unreal 直连 URL<br>**方式 B**：`import_theworld_region.py`（Interchange + Nanite） |
| **Unity (2022 LTS / Unity 6)** | 左手系 · **Y-Up** | **1 unit = 1 m** | 兼容 `glTFast` 标准轴翻转 + 自动碰撞体 | **方式 A**：Cesium for Unity 直连 URL<br>**方式 B**：`TheWorldRegionLoader.cs` |

---

## 2. Unreal Engine 5 接入（两种零门槛路径）

### 路径 A：Cesium for Unreal 一键直连 GitHub Pages（最快，支持全球多区块流式加载）
1. 在 UE5 中启用免费插件 **Cesium for Unreal**，放置 `CesiumGeoreference`（设置 Origin Longitude = `120.26`, Latitude = `30.185`）。
2. 添加 **Blank 3D Tiles Tileset** Actor，将 `Source` 设为 `From Url`，粘贴 GitHub Pages 地址：
   ```text
   https://<your-org>.github.io/theworld/asia/china/zhejiang/hangzhou/xiaoshan/tileset.json
   ```
3. 区块内置了完整的 HLOD 树（远景自动加载 `buildings/low.glb`，拉近自动替换为 `buildings/mid.glb` + 7 座带内嵌 PBR 贴图的 LoD3 英雄地标）！

### 路径 B：UE5 原生静态网格导入（Interchange + Nanite + World Partition）
适合需要在 UE5 编辑器内烘焙 Lumen 全局光照、挂载 Chaos 车辆碰撞、水面流体（UE Water System）的离线大型项目：
1. 在终端生成/更新跨引擎清单（或打包离线 ZIP）：
   ```bash
   npm run export:engines
   # 可选输出独立离线包给同事：
   python3 pipeline/export_engine_package.py --region-dir asia/china/zhejiang/hangzhou/xiaoshan --zip dist/xiaoshan-engine-pack.zip
   ```
2. 打开 UE5 编辑器（启用内置 `Python Editor Script Plugin` 与 `Interchange`），运行 [`integrations/unreal/import_theworld_region.py`](../integrations/unreal/import_theworld_region.py)：
   ```python
   import sys
   sys.path.append("/path/to/theworld/integrations/unreal")
   import import_theworld_region

   import_theworld_region.import_region(
       region_dir="/path/to/theworld/asia/china/zhejiang/hangzhou/xiaoshan",
       content_dest="/Game/TheWorld/Hangzhou/Xiaoshan",
       lod="high",
       enable_nanite=True,
   )
   ```
3. 脚本会自动将所有 `.glb`（含内嵌 PNG 贴图与自发光材质槽）导入为 `StaticMesh`，自动开启 **Nanite**，并按厘米级坐标拼装进关卡大纲目录。

---

## 3. Unity (URP / HDRP) 接入（两种零门槛路径）

### 路径 A：Cesium for Unity 直连 `tileset.json`
在场景中添加 `CesiumGeoreference` 与 `Cesium3DTileset`，将 URL 指向：
```text
https://<your-org>.github.io/theworld/asia/china/zhejiang/hangzhou/xiaoshan/tileset.json
```

### 路径 B：原生 `glTFast` + `TheWorldRegionLoader.cs`（适合开放世界游戏、FPV 模拟、VR 头显）
1. 在 Unity Package Manager 中通过名称添加官方包：`com.unity.cloud.gltfast`。
2. 将 [`integrations/unity/TheWorldRegionLoader.cs`](../integrations/unity/TheWorldRegionLoader.cs) 拖入你的 Unity 工程 `Assets/Scripts/`。
3. 挂载到空物体上，填写 `Base Url`（GitHub Pages 地址或本地 `StreamingAssets`）与 `Region Id`（如 `asia/china/zhejiang/hangzhou/xiaoshan`），选择 `Low / Mid / High` 档位。
4. 运行游戏即可自动拉取地表、水面、路网、建筑及 7 座 LoD3 地标，并自动为路面、地形、建筑生成 `MeshCollider` 供 WheelCollider / 刚体无人机直接碰撞交互！
