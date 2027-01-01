# TheWorld Viewer 插件开发规范 v1

[首页提示词](../index.html#plugins) · [打开插件面板](../viewer.html?panel=plugins) · [清单格式](../schemas/plugin.schema.json) · [Agent 技能](../.agent/skills/build-viewer-plugin/SKILL.md)

## 先试一次编队飞行

在仓库根目录运行 `npm run dev`，打开 [本地 Viewer](http://localhost:8090/viewer.html?panel=plugins)。显示「可操作」后，启用「云端飞行」，再打开「插件」启用「编队伴飞」。W / S 调速，A / D 转向，Q / E 俯仰。右键拖动可以环视，滚轮调节视野，双击恢复初始镜头。切回沙盘后，伴飞机仍会跟随焦点。单独停用伴飞即可移除它们。预编译示例随仓库提供。

| 类型 | 用途 | 可调用的宿主函数 | 可运行示例 |
| --- | --- | --- | --- |
| `controller` | 独占镜头，决定玩家位置和速度 | `camera`、`focus`、`pose` | [飞行清单](../plugins/examples/flight/plugin.json) · [Rust 源码](../plugins/examples/flight/flight.rs) |
| `overlay` | 在焦点附近添加对象，最多同时启用 6 个 | `pose` | [编队清单](../plugins/examples/wingman/plugin.json) · [Rust 源码](../plugins/examples/wingman/wingman.rs) |
| `library` | 供其他清单引用或转发模型，无可执行入口 | 无 | [共享机库](../plugins/examples/hangar/plugin.json) |

一个控制器可以与多个叠加层同时运行。引用另一份清单只读取它公开的素材，提供方的 WASM 不会自动执行。v1 不提供插件间任意函数调用、共享内存或 DOM 访问。

## 选择交互方式

清单里的 `category` 决定面板分组，默认值为 `simulation`。可选值还有 `game` 和 `environment`。控制权由 `kind` 决定。设备和天气能同时使用，例如驾驶时切到环境页打开雪景。

| 模式 | 交互方式 | 参考实现 |
| --- | --- | --- |
| 城市驾驶 | W 加速，S 先减速再倒车，A / D 转向，Q / E 变道，空格刹车 | [驾驶](../plugins/builtin/drive.js) · [CC0 车辆来源](../plugins/models/README.md) |
| 无人机 | WASD 飞行，Q 下降，E 上升。滚轮只调视野 | [无人机](../plugins/builtin/drone.js) |
| 江轮观景 | 在甲板上拖动环视，WASD 操舵 | [江轮](../plugins/builtin/cruise.js) |
| 城市漫步 | WASD 移动，Shift 奔跑，空格跳跃 | [步行](../plugins/builtin/walk.js) |
| 高空摆荡 | Q 起跳，按住空格或鼠标挂绳，松开脱钩，A / D 摆向，W / S 收放绳，P 暂停，R 重来 | [摆荡](../plugins/builtin/swing.js) · [穿环计时](../plugins/builtin/rings.js) |
| 天气 | 雨、雪可分别开关，强度在环境页调节 | [天气](../plugins/builtin/weather.js) · [体验雪景](../viewer.html?region=asia/china/zhejiang/hangzhou&mode=walk&weather=snow) |

- 自动巡演需要城市提供路线。右键环视、滚轮变焦和双击恢复视角保留巡演状态与当前位置。使用驾驶键或手动转向可接管。系统开启“减少动态效果”时，默认关闭自动巡演。
- 追踪镜头的外部控制器可声明 `"cameraControls":"follow"`。宿主把右键环视和变焦叠加到每帧的基础镜头上，`tw.camera` 仍须每帧提交。位移使用 `tw.focus`，避免从环视后的朝向推算航向。内置镜头允许 24° 到 88° 的垂直视野。切换模式会重置视野。沙盘保留右键平移和滚轮调距。
- 建筑碰撞在全局「场景设置」中开关，默认开启并在本机记住选择。手动行驶和飞行按已加载的建筑几何检测，自动巡演使用预设路线。外部控制器应读取宿主下一帧反馈的焦点，避免反复写回碰撞前的位置。
- 分享链接可用 `weather=snow`、`weather=rain` 或 `weather=snow,rain`。URL 只能启用内置天气。打开外站清单仍需手动确认。

## 最小可运行的 Rust 控制器

在仓库内新建 `my-orbit/`，将以下内容保存为 `my-orbit/orbit.rs`。它绕当前焦点旋转，无需模型。完整参数见下文。

```rust
#[link(wasm_import_module = "tw")]
extern "C" {
    fn camera(x: f64, y: f64, z: f64, yaw: f64, pitch: f64, roll: f64, fov: f64);
    fn focus(x: f64, y: f64, z: f64, speed: f64);
}

#[no_mangle]
pub extern "C" fn tw_version() -> i32 { 1 }

#[no_mangle]
pub unsafe extern "C" fn tw_tick(_dt: f64, t: f64, x: f64, y: f64, z: f64) {
    let yaw = t * 0.1;
    camera(x + 450.0 * yaw.sin(), y + 260.0, z + 450.0 * yaw.cos(),
           yaw, -0.524, 0.0, 50.0);
    focus(x, y, z, 0.0);
}
```

在仓库根目录执行以下命令。已安装目标平台时可以跳过第一行。

```sh
rustup target add wasm32-unknown-unknown
rustc my-orbit/orbit.rs --edition=2021 --crate-type=cdylib \
  --target=wasm32-unknown-unknown -Copt-level=3 -Cpanic=abort \
  -Cstrip=symbols -Clink-arg=--max-memory=16777216 -o my-orbit/orbit.wasm
```

将以下内容保存为 `my-orbit/plugin.json`。在插件面板填写 `http://localhost:8090/my-orbit/plugin.json`，点「读取插件」，确认名称、类型和来源后点「启用」。

```json
{
  "schemaVersion": "theworld.plugin/v1",
  "id": "my-orbit",
  "name": "环城观景",
  "kind": "controller",
  "wasm": "./orbit.wasm"
}
```

也可以直接填写以 `.wasm` 结尾的地址并选择类型。此时没有素材槽位，适合上面的环绕镜头。需要飞机、车辆等模型时请使用清单。普通 WASI 或依赖 JavaScript 胶水代码的模块需要先适配 v1 接口。

## 复用另一个站点的飞机

假设飞行插件位于 `https://pilot.example/flight/plugin.json`，其 `assets` 为 `{"plane":"./trainer.glb"}`。把下方清单与 [wingman.wasm](../plugins/examples/wingman/wingman.wasm) 放在另一站点的同一目录。将示例域名换成实际的清单地址。

```json
{
  "schemaVersion": "theworld.plugin/v1",
  "id": "my-formation",
  "name": "双机伴飞",
  "kind": "overlay",
  "category": "simulation",
  "frame": "leader",
  "wasm": "./wingman.wasm",
  "imports": { "hangar": "https://pilot.example/flight/plugin.json" },
  "models": ["hangar/plane", "hangar/plane"]
}
```

- 仅叠加层可声明 `frame`。默认 `world` 直接使用城市局部坐标。`leader` 让 `tw.pose` 输出相对于当前控制器的偏移，+X 向右、+Y 向上、−Z 向前，单位为米。宿主在当前渲染帧使用焦点和环视前的航向定位编队，即使 Worker 延后一帧也能跟随。沙盘按当前观察方向对齐。`tw_tick` 输入的焦点始终是城市局部坐标。
- 相对路径按**声明该路径的清单**解析。此例会从 `https://pilot.example/flight/trainer.glb` 读取飞机。两个槽位有独立姿态，共用底层几何和材质。最后一个使用者停用后释放。
- `assets` 字典声明公开资源。值可用 URL 字符串、`{"url":"./plane.glb"}` 或 `{"ref":"hangar/plane"}`。转发本地别名时先声明被引用的项。可直接使用 `builtin:walk`、`builtin:cruise`、`builtin:drone`、`builtin:drive`。例如 `"assets":{"car":"builtin:drive"},"models":["car"]` 会按需载入车模。第三方 WASM 只能控制整个槽位的姿态，单独驱动车轮需要单独的模型槽或本地控制器。
- `imports` 将别名映射到另一份清单。只导入模型时无需先在面板安装素材库。禁止循环引用。最多 4 层依赖、含自身共 12 份不同清单。每份最多 11 个导入别名、32 个素材。
- `models` 按数组位置分配槽位，从 0 开始，最多 16 个。每项写本地素材名或 `导入别名/素材名`。按需加载被引用的文件。
- `id`、导入别名与素材名须匹配 `^[a-z][a-z0-9._-]{0,63}$`。避免占用 `map`、`walk`、`cruise`、`drone`、`drive` 与其他已安装 ID。展示名 `name` 可选，最多 64 个字符。通过 [JSON Schema](../schemas/plugin.schema.json) 检查字段，跨站引用与运行行为另做测试。

## WASM 接口

宿主给每个外部实例分配独立 Worker。导出 `tw_version() -> i32`，返回 `1`，再导出如下函数。未使用的**尾部**参数可以省略，请保留其余参数的位置与类型。

```text
tw_tick(dt:f64, t:f64, x:f64, y:f64, z:f64, yaw:f64, pitch:f64, keys:i32,
        dx:f64, dy:f64, wheel:f64, ground:f64, water:f64,
        lon:f64, lat:f64, alt:f64, slots:i32) -> void
```

| 参数 | 约定 |
| --- | --- |
| `dt, t` | 秒。首次激活试运行时均为 0。使用 `dt` 积分，累计步长最大 0.12 秒，渲染与 Worker 更新频率可能不同 |
| `x, y, z` | 城市局部坐标中的焦点，单位米。+X 东、+Y 上、−Z 北。控制器读取自己上次提交的焦点，叠加层跟随当前控制器 |
| `yaw, pitch` | 镜头偏航和俯仰，弧度。朝北时偏航为 0。模型与镜头按 Three.js 的 YXZ 顺序旋转 |
| `keys` | 位掩码。W/↑ 1，S/↓ 2，A/← 4，D/→ 8，E/PageUp 16，Q/PageDown 32，空格 64，Shift 128，C 256 |
| `dx, dy, wheel` | 控制器收到的累计拖动与滚动量，单位为像素。开启 `follow` 后仅转交左键拖动，滚动量为 0。叠加层的三项均为 0 |
| `ground, water` | 焦点附近地表和水面在同一局部坐标系中的 Y 值。缺失可能为 NaN，先检查有限性。采样不含建筑碰撞 |
| `lon, lat, alt` | 焦点的 WGS84 经度、纬度（度）和按城市原点换算的高度（米），与用户设备定位无关 |
| `slots` | 当前插件的模型实例数 |

仅可从命名空间 `tw` 导入下列函数。除槽号为 `i32` 外，所有参数都是 `f64`，返回值均为空。

```text
tw.camera(x, y, z, yaw, pitch, roll, fov)
tw.focus(x, y, z, speed)
tw.pose(slot, x, y, z, yaw, pitch, roll, scale)
```

- 控制器每次更新都必须提交镜头，垂直视场角 `fov` 为 15–110 度。建议提交追踪焦点和米/秒速度，驱动城市加载与地标推荐。未提交时取镜头位置，速度为 0。
- 模型初始隐藏。用 `pose` 更新槽位姿态和统一缩放，0 隐藏，最大 1000。省略该槽位时保留上次姿态。输出需为有限数，绝对值不超过一百万。
- 不支持 WASI、网络导入、共享内存或访问页面。模块如用内存，需声明最大值，最多 64 MiB。每个 Worker 同时只处理一次更新。初始化和单帧执行预算分别为 5 秒、1.5 秒，用于停止失去响应的外部代码。城市资源下载不使用这两个计时器。
- 新控制器通过初始化和首帧检查后才替换旧控制器。运行中控制器出错会恢复沙盘，叠加层出错只停用自身。停用会销毁实例，下次启用重新初始化。最多登记 24 个外部插件，刷新页面或换城后需要重新添加。

## 查看进度与取消加载

粘贴地址后，先点「读取插件」核对清单和来源。直接粘贴 WASM 地址时，选择控制器或叠加层。点「启用」后，Viewer 并行启动工作线程、下载 WASM 和模型。关闭面板后仍能在右上角查看进度或取消。取消新控制器会保留当前模式，取消叠加层也不会停掉其他插件。

- 下载量来自实际读取到的字节。总大小可靠时显示已下载量、总量和百分比。长度未知、浏览器可见的响应使用压缩编码，或已收到的字节数超过声明长度时，只显示已收到的量。跨站压缩响应可通过 `Access-Control-Expose-Headers: Content-Encoding` 让浏览器识别压缩方式。
- WASM 和模型分别计量。模型按来源 URL 去重，两个伴飞机共用同一份模型。多个插件同时使用时，最后一个使用者释放模型才会中止尚未完成的下载。下载完成后单独显示编译、模型解析或初始化状态。
- 成功启用后，插件列表保留本次实际读取的 WASM 大小，停用后仍可查看。这个数字不包含模型，也不代表压缩后的网络流量。首次启用前不会额外请求外站探测文件大小。
- 失败提示会指出清单、WASM 或模型及其来源站点。如果已经接收了部分文件，提示会列出中断前读到的大小。浏览器没有提供可用响应时，可在网络面板中查看连接状态和跨域错误。宿主不会自动重试。
- 主站发布包内置宿主的工作线程脚本，每个插件仍在独立 Worker 中运行。自建站点如果使用该发布包，需要允许 `worker-src blob:`。直接使用源码版 SDK 时，从同源加载 `sdk/theworld-plugin-worker.mjs`。
- 进度由宿主读取，外部插件无需改清单或导出新函数。Worker 脚本就绪且 WASM 收齐后才开始计算执行预算。检查体积上限时，既检查声明的长度，也检查浏览器实际读取的字节数。

## 素材与跨站发布

使用已授权的静态 GLB 2.0，记录模型作者、来源、许可与署名方式。嵌入单个二进制缓冲区及贴图，支持 PNG、JPEG、WebP。模型以米为单位，建议机头朝 −Z，在建模阶段应用旋转和缩放。

| 文件或对象 | v1 预算 |
| --- | --- |
| 单份清单、模块、模型 | 分别为 64 KiB、4 MiB、16 MiB |
| 单个模型 | JSON 块 ≤ 1 MiB，512 个节点，树深 ≤ 48，128 个网格，128 个材质，16 张贴图 |
| 贴图尺寸 | 每条边最多 4096 像素。每个 GLB 的解码图像总计最多 16,777,216 像素 |
| 绘制 | 至多 256 个图元，绘制索引或顶点总数 ≤ 150 万，访问器元素总数 ≤ 300 万 |
| 特性 | 不支持外部 URI、蒙皮、动画、稀疏访问器。可用扩展为 `KHR_materials_unlit`、`KHR_texture_transform` 和 `EXT_texture_webp`。WebP 扩展必须指向 GLB 内嵌的 WebP 图片 |

1. 把运行用清单、WASM、GLB 放到 GitHub Pages 或其他 HTTPS 静态站点。使用最终文件 URL，保留项目子路径。建议分别返回 `application/json`、`application/wasm`、`model/gltf-binary`。
2. 每个跨站响应都要允许 Viewer 所在来源读取。公共资源可使用 `Access-Control-Allow-Origin: *`，或只允许具体 Viewer 来源。参见 [MDN CORS 指南](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS)。插件请求不带凭据、Referer，也不自动跟随重定向。
3. 本地联调允许本机页面加载 `localhost`、`127.0.0.1` 或 `[::1]` 的 HTTP 地址。不同端口仍要满足 CORS。在线页面只接受 HTTPS，不允许回环地址。
4. 填写 URL 后先核对域名与类型。只启用可信插件，插件会收到场景位置和操作键状态。URL 参数不能自动运行外站代码。调试时检查 Network 是否只下载声明并使用的素材，再验证禁用、移除和损坏资源下的行为。

## 维护项目内置模式

内置模式使用受版本控制的本地 ES 模块，在 [catalog.js](../plugins/builtin/catalog.js) 登记并按需加载。参考 [map.js](../plugins/builtin/map.js) 与 [journey.js](../plugins/builtin/journey.js)。同步或异步的 `create(ctx)` 返回含 `focus`、`step(dt, now)` 的实例，可提供 `root`、`activate`、`drag`、`wheel`、`key`、`dispose`。宿主管理渲染循环、输入派发、相机和实例释放。外站扩展应使用上面的 WASM 接口。

异步载入时检查 `ctx.signal`，切换过程中收到中止信号就释放尚未交给宿主的资源。用 `const lease = ctx.acquireModel('builtin:drive')` 申请共享模型，随后等待 `lease.scene`。共享模型实例设置 `ownsModels: true`，在 `dispose()` 或初始化失败时调用 `lease.release()`。单独释放自己创建的材质，避免销毁其他实例使用的纹理和几何体。参见 [drive.js](../plugins/builtin/drive.js)。

运行 `npm run build:viewer-wasm` 重建仓库内的空间计算与两个示例模块。`node pipeline/build_plugin_plane.mjs` 重建示例飞机。`npm run test:viewer` 检查接口与加载行为，`npm run benchmark:viewer` 比较空间计算内核。自建模块使用各自的构建命令。
