# 杭州统一制作与验收

杭州以 `asia/china/zhejiang/hangzhou/metro.json` 为统一场景入口。余杭、萧山、西湖及相邻城区共享地形、水系、路网和建筑所有权；已有行政区目录用于保存资产及考证档案，不再作为制作边界。

## 来源与范围

输入是杭州十区的完整 OSM detail 提取文件及其 `index.json`，不是每区最多约 700 栋的 overview。当前源为 Geofabrik Zhejiang 的 2026-12-01 快照。先按带类型的 OSM ID 合并跨界副本，再保留有效地面建筑轮廓，拆分多多边形的独立外壳；地下建筑、不能确认地面体量的交通轮廓、重复记录和退化小轮廓保留逐项过滤记录。

场景矩形为 `[119.67, 29.84, 120.70, 30.57]`，涵盖余杭、萧山、西湖的全部源建筑中心及相邻城区。它不代表杭州市整个行政域；范围外记录单列，不以本场景的完成度代指临安、富阳等外围地区已全部完成。OSM 自身未收录的建筑也不在完整性保证中。

地形来自公开 Terrarium 高程瓦片，保留来源、文件哈希、地表推算方法和垂直基准不确定性。水面根据真实边界与同一套全城水位模型生成，不使用覆盖全城的水平水面。

## 重建

Python 环境需要 NumPy、Pillow、Shapely ≥ 2.1，以及既有编译器依赖。还须恢复 `raw-sources/hangzhou/` 中原有四片详细覆盖层的源 ZIP、配置和样式输入，用于核对旧模型的替换足迹；原始源不随资产仓库分发。命令使用当前环境的 Python。十区输入默认位于 `~/Downloads/cn-drive-lab/maps/hangzhou`。更换目录时同时给准备命令传入 `--source-dir`，给精修审计传入 `--source-root`。

```bash
npm run prepare:hangzhou -- --source-dir /path/to/hangzhou
npm run build:hangzhou:landmarks
npm run build:hangzhou:context -- --jobs 3 --compact-context-colors
npm run provenance:sync
python3 pipeline/build_hangzhou_metro_context.py --refresh-metadata
npm run catalog:sync
npm run export:engines
npm run audit:hangzhou:coverage
npm run plan:hangzhou:yuhang
npm run audit:hangzhou:refinement
npm run verify:hangzhou:context
npm run verify:hangzhou:landmarks
npm run plan:hangzhou:yuhang -- --verify
npm run audit:hangzhou:coverage -- --check
npm run audit:hangzhou:refinement -- --verify
node --test tests/city-landmark-overlays.test.mjs
npm run test:viewer
npm run validate
```

覆盖审计必须确认城市瓦片中的建筑轮廓总量与筛选后的完整源清单相等。地形、水岸及高低精度切换边界另作几何接缝校验。`building-coverage-report.json` 记录覆盖，`refinement-backlog.json` 记录精修缺口，两者存放在杭州资产仓库根目录。

## 精修

余杭的本轮目标提高到 **10%**，以完整有效源清单 7,895 个建筑轮廓部分为分母，至少需要 790 栋通过近期实拍验收的独立建筑。文一西路两侧 500 米作为优先制作走廊，不能把走廊缩小成配额分母。`yuhang-refinement-plan.json` 保存逐栋优先级、百米楼候选、当前合格数量及剩余缺口。

本轮指定项目为瓶窑良渚古城遗址、仓前万达（原奥克斯）、阿里巴巴西溪园区，以及天元公学的钱学森路、西站、和睦三个校区。遗址土台、城墙剖面和雕塑单列，不计建筑精修配额；校园和园区按真实独立楼栋核对。历史照片、效果图、未知拍摄日以及部分可见但关键结构未核实的模型均不能算作近期验收完成。

`yuhang/overlay.json` 是统一城市里的精修工作层，不是新的 ready 行政区。它接管完整源建筑的普通体块和 LoD2 表现，通过 `metro.landmarkOverlays` 加载逐栋地标，并沿用原有精模挖洞和高低精度切换。目录只服务存储和溯源。工作层的 `in-progress` 状态及未完成配额必须如实保留，不能把普通背景中模或高面数工作模型算进 10%。首次添加工作层必须全量重建城市所有权，不能只刷新清单。

本轮余杭优先制作文一西路天际线，杭州其他片区继续按既有规则维护。OSM 的百米高度标签或楼层估算只构成研究候选，须继续核对独立塔楼、真实高度、裙房关系及替换足迹。已有登记、程序化体量和近期实拍核验数量分别统计；不能用登记比例宣称精修达标。

每座精模仍须先目视核对近两年真实外景照片，并记录拍摄日期、证据、可辨构件、相机高度依据及模型哈希。缺证据的项目保留待核验状态。新增连续城区底图不等于发布新的详细精修范围，不能免除 5% 覆盖、萧山旗舰要求以及全部已确认百米楼和代表建筑的精修规则。

本地浏览可打开 `/viewer.html?region=asia/china/zhejiang/hangzhou&source=local&lod=high`。

## 西站与欧美金融城

`pipeline/refine_yuhang_corridor_2027.py` 读取 `raw-sources/hangzhou/metro/osm.zip` 中的高架道路中心线，调用 `pipeline/hangzhou_west/` 生成 18 个独立 GLB。14 栋建筑计入核验清单，站场、高架落客平台、南广场裙楼和欧美广场连廊为配套结构。站场轨道保留独立来源和署名。首次生成请在已检出杭州资产子仓的环境执行。

不加参数时，候选模型留在 `raw-sources/hangzhou/yuhang/west-hub-2027/stage/release/`。安装命令先核对 `visual-review.json` 中的审看记录和文件哈希。修改几何后，应对照当前实拍重新检查外观，再更新相应哈希。验证命令还会逐栋比对子仓文件、登记信息和建筑档案，检查光伏板数量、门洞与拱顶的贯通性、景兴路两向车道在连廊下的净空以及远景模型覆盖情况。这些检查只用于三维场景。

- 杭州西站按站房、站台及站侧落客区分别建模。南侧云门中心 A、B、C、D 塔使用带尺寸的总平面和独立编号，保留配准误差。OSM 尚无对应独立建筑时，不能把整块用地当成楼栋挖掉。塔冠按 2026 年可核验的施工阶段表达。
- 欧美金融城按分栋总平面和项目资料核对英国中心 T2、T6、美国中心 T4、T5 和万创国际 T1、T3。后两栋公寓的楼顶字牌和窗带由西南、东南两组实拍交叉辨认，遮挡处参照幕墙设计方实景。澳洲中心北楼 T8 以创景路站 B2 口两次实拍、后方大楼的两个楼角和独立塔身轮廓复核，33 层与 OSM 的 44 层有冲突。澳洲中心南楼 T7 取 175.5 米，北楼 T8 取 150 米，均为估算值，暂不参与高度排名。现场照片按原图拍摄日期和可辨部位登记。照片像素不随模型分发。
- 远景替代模型分别绑定地标 ID。低精度场景保留天际线，切入中精度时沿用这些轮廓，高精度模型到达时逐个替换。登记数量、近期实拍核验数和 OSM 覆盖率分别统计。每个图元最多 65,535 个顶点时可按 glTF 标准写入 16 位索引，其余图元保留 32 位。
- 本地打开统一场景时可在网址后加 `&landmark=hangzhou-west-station`、`&landmark=yunmen-centre-tower-a`、`&landmark=efc-british-centre-source-tower`、`&landmark=efc-wecan-t1`、`&landmark=efc-australia-centre-t8` 或 `&landmark=efc-live-galleries` 分别查看站房、双塔、金融城、万创国际、澳洲中心北楼或景兴路连廊。
