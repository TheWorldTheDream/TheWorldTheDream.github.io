# Viewer 如何逐步加载一座城市

首页、分享链接和 Viewer 都以城市为入口。行政区仍是资产的存储和调度单位。主站读取城市各自发布的 GitHub Pages，开发服务器默认使用本地子模块。可以用 `?source=pages` 验证独立站点，用 `?geometry=off` 单独关掉地标远景预览。

## 从第一帧到地标精模

1. [Viewer](../assets/viewer.js) 先取城市目录，再把同一份目录交给 SDK。优先显示出生点附近的低精度地形、水面和建筑。首帧完成后标记 `theworld:interactive`，此时可以移动和切换模式。
2. [城市调度器](../sdk/theworld-stream.mjs) 在后续帧补充道路、街区、地标索引与模型。Viewer 限制同时下载的 GLB 数为 6。右下角显示「可操作」「已就绪」或「部分资源不可用」。`theworld:view-ready` 表示当前视野完成，移动后可以再次触发。
3. [视野估算](../sdk/theworld-view.mjs) 结合镜头朝向、垂直视角、屏幕高度和建筑尺寸排队。连续移动时最多预测前方 1.5 秒、300 米。跳转时直接优先目标。地标推荐条单独开关，收起后停止附近地标排序，仍然按视野加载城市。
4. [精模队列](../sdk/theworld-landmark-queue.mjs) 优先用户选中的地标，首批最多 4 个，后续每批最多 24 个，通常不超过 4 MB。单个大模型可以独占一批。有轮廓可回退的密集城区默认每个详细区域选取最多 96 个地标。离开视野后按合并批次回收，目标为每区 48 MB 编码体积和两倍候选数。当前画面所需的资源优先，实际显存占用可能更大。没有可靠轮廓时保留完整加载。
5. 切换精度会取消失效的模型请求。资源缺失时保留已绘制的内容。城市请求没有增加下载超时或自动重试。外部插件的 Worker 执行预算独立计算。

SDK 入口见[渐进加载示例](../sdk/README.md#城市渐进加载)。调用方应在动画循环中传入 `city.setViewCenter(focus, camera, performance.now(), canvas.height)`，以便镜头变焦和转向参与调度。

## ThreeRT 的使用范围

发布主站时，离线构建流程调用 [ThreeRT 的 buildDag](https://github.com/meshy-dev/ThreeRT/blob/71e8ef7f751287d87e21aea7bfa46349435034be/packages/three/src/virtual/build.ts) 生成分层几何，并选择误差阈值为 2 米的网格。生成的远景文件采用标准 GLB，保留源材质、法线和浮点 UV。浏览器继续使用项目的 Three.js 渲染器。这里没有部署 ThreeRT 的 GPU 网格簇剔除、逐簇驻留或完整的虚拟几何渲染管线。

[准备脚本](https://github.com/TheWorldTheDream/TheWorldTheDream.github.io/blob/main/pipeline/virtual-geometry/prepare.mjs) 固定 ThreeRT 版本，校验 MIT 许可与四份源码的 SHA-256。构建依赖独立安装。脚本和源码缓存在本机及 CI 的构建目录，不打包进网页。使用 Node.js 22.18 或更高版本，在已挂载城市的仓库根目录执行以下命令。

```sh
npm run prepare:geometry
npm run benchmark:geometry
npm run build:geometry -- .cache/geometry
```

已有同一版本的源码时，第一条可改用 `npm run prepare:geometry -- /path/to/ThreeRT`。正式发布只写入主站暂存目录的 `assets/geometry/`。本地验证可把生成目录放到测试站点的同一路径。源城市、地标登记表和引擎导出均保持原样。

- 各城市轮流选择 2 MB 以上的候选。脚本只接受兼容的静态三角网格，校验原文件摘要和生成结果。预览体积超过原件 65% 时跳过。全站预览文件预算为 32 MiB。
- 索引以原模型的 SHA-256 为键，生成文件以自己的摘要命名。缺少匹配项直接使用原件。预览的估计屏幕误差不超过 2.5 像素时才采用。靠近或选中后以原件替换，避免同一栋建筑重复绘制。若预览文件损坏或丢失，直接读取城市的原始 GLB。
- 杭州之门的原文件为 7,998,856 字节，远景 GLB 为 2,442,820 字节。测试完整 ThreeRT 格式时，源几何有 1,536 对 UV 坐标超出 [打包范围](https://github.com/meshy-dev/ThreeRT/blob/71e8ef7f751287d87e21aea7bfa46349435034be/packages/three/src/virtual/format.ts)。保留浮点 UV 可以继续使用原建筑材质的重复贴图。

## 性能与画面

- Rust/WASM 负责地标筛选、网格顶点与法线变换、建筑轮廓墙边匹配。加载或初始化失败时使用 JavaScript。用 `npm run build:viewer-wasm` 重建，`npm run test:viewer` 检查结果一致性，`npm run benchmark:viewer` 比较本机耗时。离线建城继续使用 Python 流水线。
- 增强光影按需加载，包含大气、接触阴影、抗锯齿、辉光与近景灯光。WebGPU 还会在屏幕空间追踪反射。屏外物体不能完全还原，缺失信息由环境贴图补充。WebGL2 保留环境反射。首次启用效果可能需要等待着色器编译。
- 城市驾驶按需加载 [CC0 混动车](../plugins/models/README.md)。背景车流使用独立的 6,812 字节简模并复用几何。加载车流不会提前下载驾驶舱、车身贴图和轮组。

### 本地对照

在本地静态服务器、1360 × 800、DPR 1、深圳高精度、快速光影下，交替使用全新无头 Chromium 上下文各测 5 次。对比本轮改动前保留的 Viewer 和新版，使用相同的城市数据。在第一次 `renderer.render` 返回时读取 `performance.now()`，对已完成资源的 `encodedBodySize` 求和，分别取中位数。导航文档、仍在下载的资源和首帧之后的精模未计入。

| 指标 | 原 Viewer | 新 Viewer |
| --- | ---: | ---: |
| 首帧提交时间 | 1,419.5 ms | 176.0 ms |
| 首帧前完成的资源 | 305.32 MB | 17.58 MB |
| 其中 GLB 数 | 141 | 3 |

这组数据用于对比首帧工作量。真实网络延迟、城市规模和设备性能会影响用户实际等待时间。高精模式继续下载当前视野内的地标，完整流量可达数百 MB。
