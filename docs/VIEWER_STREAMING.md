# Viewer 如何逐步加载一座城市

首页、分享链接和 Viewer 都以城市为入口。行政区仍是资产的存储和调度单位。主站读取城市各自发布的 GitHub Pages，开发服务器默认使用本地子模块。可以用 `?source=pages` 验证独立站点，用 `?geometry=off` 关掉首屏包和地标远景预览，用 `?atlas=off` 直接读取原 PNG。

## 从第一帧到地标精模

1. [Viewer](../assets/viewer.js) 先取城市目录，再把同一份目录交给 SDK。优先显示起点附近的地形和建筑。水面、道路和驾驶车模都可以晚到，江轮需要等实测水面就绪才会启航。首帧完成后标记 `theworld:interactive`，此时可以移动和切换模式。
2. [城市调度器](../sdk/theworld-stream.mjs) 在后续帧补充道路、街区、地标索引与模型。Viewer 限制同时下载的 GLB 数为 6。右下角显示「可操作」「已就绪」或「部分资源不可用」。`theworld:view-ready` 表示当前视野完成，移动后可以再次触发。
3. [视野估算](../sdk/theworld-view.mjs) 结合镜头朝向、垂直视角、屏幕高度和建筑尺寸排队。连续移动时最多预测前方 1.5 秒、300 米。跳转时直接优先目标。地标推荐条单独开关，收起后停止附近地标排序，仍然按视野加载城市。
4. [精模队列](../sdk/theworld-landmark-queue.mjs) 优先用户选中的地标，首批最多 4 个，后续每批最多 24 个，通常不超过 4 MB。单个大模型可以独占一批。有轮廓可回退的密集城区默认每个详细区域选取最多 96 个地标。离开视野后按合并批次回收，目标为每区 48 MB 编码体积和两倍候选数。当前画面所需的资源优先，实际显存占用可能更大。没有可靠轮廓时保留完整加载。
5. 切换精度会取消失效的模型请求。资源缺失时保留已绘制的内容。城市请求没有增加下载超时或自动重试。外部插件的 Worker 执行预算独立计算。

SDK 入口见[渐进加载示例](../sdk/README.md#城市渐进加载)。调用方应在动画循环中传入 `city.setViewCenter(focus, camera, performance.now(), canvas.height)`，以便镜头变焦和转向参与调度。步行和驾驶控制器通过 `city.setStreetView(true)` 保留当前位置的道路，切换到其他模式后关闭。即使建筑只显示远景，也可以单独加载这份道路。杭州旧地形存在交叠，Viewer 在近处按可见地面校正轻微穿插的沥青路面，离开时还原。校正不写入城市数据。

## 哪些内容合并下载

- **公共脚本**。发布时把 Viewer、内置插件和依赖合并到一个带内容摘要的入口，Three.js 的 core、webgpu、tsl 保持独立缓存。首页在浏览器空闲或用户指向城市链接时发出低优先级预取提示。开启省流量、连接类型为 3G 或更慢、后台页面均跳过。浏览器有权忽略提示。首页不会启动 Viewer 或预先下载城市和插件模型。
- **城市首屏**。没有城市分块清单 `metro.json` 的 8 座城市使用[首屏生成器](../pipeline/virtual-geometry/entry.mjs)，从已发布模型选取起点附近的完整楼体和地表三角形，保留道路及立面的贴图坐标。每座城市发出一次 `.bin` 请求。浏览器通过 `DecompressionStream` 逐段解压，先把地形和建筑交给 Three.js，再解码同一条流里的道路和水面。正式图层就绪后释放临时网格。上海、重庆、旧金山和悉尼沿用自己的城市分块。缺少解压支持、清单版本不匹配或首段错误时，使用原有城市图层。尾段出错时保留首段，继续正常加载。
- **共享材质**。22 套材质的 80 张 PNG 合计 3,683,750 字节。按用途和尺寸打包后，7 张无损 WebP 共 2,162,036 字节。按需下载整张图集，解码后再切成独立纹理，保留 UV 重复、颜色空间和各自的 mipmap。缺图集可回退到对应 PNG。这样减少传输请求，GPU 仍按原材质采样。两份索引随发布脚本提供，SDK 和源码模式也可以单独读取索引。
- **独立模型**。运行 `npm run audit:viewer` 可按城市 Pages 发布清单复查。本次 12 座城市的 20,982 个 GLB 合计 6.27 GB，没有跨城完全相同的文件。只比较二进制块时有 9 组跨城重复，合计最多可省 527,952 字节。场景变换与材质仍可能不同。主站统一提供车辆和示例飞机，城市地标保留独立 URL，便于切换视角时取消未完成的请求。单个完整城市 GLB 仍需接收完毕后解析。
- **插件**。主站把宿主的 Worker 脚本打包进 Viewer。用户确认启用后，宿主启动工作线程，同时读取外部模块和模型。详见[进度、取消与跨站部署](VIEWER_PLUGINS.md#查看进度与取消加载)。

### 构建与校验

修改原始材质后运行 `npm run build:atlases`，需要 Python 和 Pillow。构建器逐像素对比解码结果。提交图集与索引，`npm run test:viewer` 会校验输入和输出摘要。重新生成后删除不再由索引引用的旧图集。

主站按 [Pages 工作流](../.github/workflows/pages.yml) 先把静态站点复制到暂存目录，生成远景模型后依次运行以下命令。将 `SITE` 设为包含 `index.html`、`viewer.html` 和 `assets/` 的暂存目录。命令只写入暂存目录，不改城市仓库。

```sh
npm run build:entries -- "$SITE/assets/geometry"
npm ci --ignore-scripts --prefix pipeline/viewer-web
npm run build:viewer -- "$SITE"
```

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

在同一台本地静态服务器上，使用无头 Chromium、1360 × 800、DPR 1、深圳高精度、快速光影。对上一版 `ea5732e` 与新版交替新建浏览器上下文，各测 5 次取中位数。首次渲染提交时读取 `theworld:interactive` 标记，并累加当时已完成请求的 `encodedBodySize`。本地服务器未启用 HTTP 压缩，尚在传输的字节没有计入。

| 指标 | 上一版 | 本次发布 |
| --- | ---: | ---: |
| 首帧提交时间 | 178.2 ms | 141.0 ms |
| 已完成的资源请求 | 39 | 11 |
| 已完成的资源体积 | 17.59 MB | 4.54 MB |
| 首屏几何请求 | 3 个 GLB | 1 个流式包 |

在杭州驾驶测试中，把首屏包最后 41,000 字节延迟 3.5 秒发送，同时拦住城市站的大模型请求。尾段到达前可操作、车辆移动、滚轮变焦，尾段到达后道路和水面补齐。在杭州和深圳的精模夜景分别用 `atlas=off` 与默认配置对照，材质请求从 86 和 91 次降到各 7 次。图集需要解码与裁切，本地高速连接下，全部精模就绪时间未必缩短。

这些数据用于衡量首帧工作量。真实等待时间取决于网络、城市和设备。高精度模式继续下载视野中的地标，完整流量仍可达数百 MB。
