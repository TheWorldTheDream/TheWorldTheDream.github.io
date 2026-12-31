# TheWorld 七城全境按区划构建与百米地标精修总清单 (`SEVEN_CITIES_BUILD_PLAN.md`)

本清单严格按照项目验收标准（`docs/ACCEPTANCE_CRITERIA.md` 与 `pipeline/validate_region.mjs`）规划 **苏州、深圳、西安、香港、广州、澳门、珠海** 七座城市的全市建筑覆盖、精确到行政区（堂区/分区）的分块编译、**100% 超过 100 米超高层精修**、**100% 城市知名代表性建筑精修**、**单区 >= 5.00% LoD3 地标覆盖率** 以及 **每城独立 GitHub Submodule 仓库**。

---

## 一、全局统一硬约束与验收门禁

1. **精确到区 + 全城建筑覆盖**：
   - 使用省级/特别行政区最新 OpenStreetMap Geofabrik `.osm.pbf` 矢量快照，提取各城市**行政区划多边形（`admin_level=6 / 8`）**对全城建筑物进行**无重叠、无遗漏分区归属**，确保相邻行政区边界零重复建筑、全市域建筑物完整覆盖。
2. **双 100% 精修铁律 + >= 5.00% 区级 LoD3 密度**：
   - **100% `> 100m` 建筑精修**：凡显式高度或折算楼层高度 `> 100.0m` 的建筑，100% 生成独立考证级 LoD3 `.glb` 精模并在 `buildings/mid.glb` 中精确挖洞（`manifest.stats.unmodeledOver100mCount === 0`）。
   - **100% 城市知名代表性建筑精修**：每座城市的标志性摩天楼、历史古建、文化场馆、跨江跨海大桥、国际机场航站楼与高铁枢纽全部定制化三维几何精修。
   - **单区 `>= 5.00%` LoD3 地标率**：所有新发布行政区满足 `registeredBuildingLandmarks / buildingsCount >= 5.00%`（桥梁/雕塑等非建筑类别不计入分子）。
3. **地形、海岸线与非水平面水动力水面**：
   - 采用 AWS Open Data Terrarium Zoom-13 (~15m) 高程瓦片融合真实山体与平原起伏（太平山、大屿山、白云山、秦岭北麓、深圳梧桐山/南山、苏州穹窿山、珠海凤凰山、澳门主教山/路环叠石塘山）。
   - **沿海与海湾真实海岸线重建**（深圳湾、大鹏湾、维多利亚港、珠江口、濠江十字门水道、珠海情侣路海湾）与**内陆河湖水动力坡度水面**（太湖、金鸡湖、京杭大运河、渭河、灞河、浐河、珠江前航道/后航道），严禁全局水平面漫灌。
4. **法线、材质、夜景与溯源台账**：
   - 所有圆柱体、旋转体、双曲面塔楼 100% 外向法线校验（`dot(normal, radial) > 0`），彻底杜绝单侧空洞。
   - 统一绑定根目录 `/materials/` 4 通道 PBR 材质库（6 级相对路径 `../../../../../../materials/<id>/*.png`），支持 4 种动态夜景灯效（`daily` / `asian_games` / `golden_gala` / `cyber_pulse`）。
   - 每个区自带 `building/index.json` + SHA-256 单栋溯源档案（含 `photoReferences` 与 `keyFeaturesVerified`）、OGC 3D Tiles 1.1 `tileset.json` 及 Unreal/Unity `engine-manifest.json`。
5. **独立 Git Submodule 与 `raw.githubusercontent.com` 直连流式加载**：
   - 每座城市对应 `@TheWorldTheDream` 下一个独立公开仓库与 `.gitmodules` 子模块，主站 GitHub Pages 保持轻量（`< 25 MB`），客户端通过精确 40 位 commit `rawBaseUrl` 流式直连加载各区与全域联载资产。

---

## 二、七座城市独立 Submodule 仓库与行政区划总表

| # | 城市 | 本地挂载路径 | 独立 GitHub Submodule 仓库 | 行政区划覆盖（精确到区） | 城市级知名地标与 >100m 精修重点 |
|---|---|---|---|---|---|
| 1 | **苏州市** (Suzhou) | `asia/china/jiangsu/suzhou` | `TheWorldTheDream/asia-china-jiangsu-suzhou` | **6 区**：姑苏区 `gusu` (320508)、虎丘区/高新区 `huqiu` (320505)、吴中区 `wuzhong` (320506)、相城区 `xiangcheng` (320507)、吴江区 `wujiang` (320509)、苏州工业园区 `sip` (320571) | 东方之门（301.8m 双塔拱门）、苏州 IFS 九龙仓国金中心（450m）、苏州中心“未来之翼”曲面采光顶、苏州博物馆（贝聿铭山水几何院落）、拙政园古建群、虎丘云岩寺塔、寒山寺、北寺塔（报恩寺塔）、金鸡湖摩天轮与文化艺术中心、苏州站/苏州北站 + 全市 100m+ 摩天群 |
| 2 | **深圳市** (Shenzhen) | `asia/china/guangdong/shenzhen` | `TheWorldTheDream/asia-china-guangdong-shenzhen` | **10 区**：福田区 `futian` (440304)、罗湖区 `luohu` (440303)、南山区 `nanshan` (440305)、盐田区 `yantian` (440308)、宝安区 `baoan` (440306)、龙岗区 `longgang` (440307)、龙华区 `longhua` (440309)、坪山区 `pingshan` (440310)、光明区 `guangming` (440311)、大鹏新区 `dapeng` (440343) | 平安金融中心（599m）、华润大厦“春笋”（392.5m 圆柱斜交网格）、京基 100（441.8m）、地王大厦（384m）、深圳市民中心大鹏展翅大屋顶、深圳湾体育中心“春茧”、腾讯滨海大厦双塔连桥、深圳湾一号、汉国城市商业中心、深业上城、宝安国际机场 T3 飞鱼航站楼与双跑道、欢乐港湾摩天轮、深圳北站 + 全市 100m+ 超高层 |
| 3 | **西安市** (Xi'an) | `asia/china/shaanxi/xian` | `TheWorldTheDream/asia-china-shaanxi-xian` | **11 区**：新城区 `xincheng` (610102)、碑林区 `beilin` (610103)、莲湖区 `lianhu` (610104)、灞桥区 `baqiao` (610111)、未央区 `weiyang` (610112)、雁塔区 `yanta` (610113)、阎良区 `yanliang` (610114)、临潼区 `lintong` (610115)、长安区 `changan` (610116)、高陵区 `gaoling` (610117)、鄠邑区 `huyi` (610118) | 西安钟楼、西安鼓楼、西安明城墙永宁门（南门箭楼与瓮城）、大雁塔与大唐不夜城中轴建筑群、小雁塔、大明宫丹凤门遗址博物馆、陕西历史博物馆、西安奥体中心“石榴花”主体育场与游泳跳水馆、长安塔（世博园）、西安国际会展中心、西安北站、秦始皇兵马俑博物馆一号坑大棚、高新锦业路国瑞西安金融中心（350m）等全市 100m+ 超高层 |
| 4 | **香港特别行政区** (Hong Kong) | `asia/china/hong-kong/hong-kong` | `TheWorldTheDream/asia-china-hong-kong-hong-kong` | **全港 18 区**：中西区 `central-and-western`、湾仔区 `wan-chai`、东区 `eastern`、南区 `southern`、油尖旺区 `yau-tsim-mong`、深水埗区 `sham-shui-po`、九龙城区 `kowloon-city`、黄大仙区 `wong-tai-sin`、观塘区 `kwun-tong`、葵青区 `kwai-tsing`、荃湾区 `tsuen-wan`、屯门区 `tuen-mun`、元朗区 `yuen-long`、北区 `north`、大埔区 `tai-po`、沙田区 `sha-tin`、西贡区 `sai-kung`、离岛区 `islands` | 中银大厦（贝聿铭 367.4m 几何棱柱）、国际金融中心二期 Two IFC（415m）、环球贸易广场 ICC（484m）、中环广场（374m）、中环中心（346m）、汇丰总行大厦、怡和大厦、长江集团中心、如心广场、港岛东中心、香港会议展览中心飞鸟曲面屋盖、西九文化区 M+ 与香港故宫文化博物馆、启德邮轮码头与主场馆、青马大桥、香港国际机场赤鱲角航站楼与跑道、天坛大佛 + 全港 18 区 100m+ 摩天群 |
| 5 | **广州市** (Guangzhou) | `asia/china/guangdong/guangzhou` | `TheWorldTheDream/asia-china-guangdong-guangzhou` | **11 区**：越秀区 `yuexiu` (440104)、海珠区 `haizhu` (440105)、荔湾区 `liwan` (440103)、天河区 `tianhe` (440106)、白云区 `baiyun` (440111)、黄埔区 `huangpu` (440112)、番禺区 `panyu` (440113)、花都区 `huadu` (440114)、南沙区 `nansha` (440115)、从化区 `conghua` (440117)、增城区 `zengcheng` (440118) | 广州塔“小蛮腰”（600m 双曲面扭转斜交网壳）、周大福金融中心东塔（530m）、广州国际金融中心西塔（438.6m）、中信广场（390m）、广晟国际大厦、珠江城大厦、广州大剧院（双砾石曲面）、广东省博物馆（月光宝盒）、海心沙与猎德大桥、琶洲广交会展馆、陈家祠、中山纪念堂、广州圆大厦、广州南站、广州白云国际机场航站楼与跑道 + 全市 100m+ 超高层 |
| 6 | **澳门特别行政区** (Macau) | `asia/china/macau/macau` | `TheWorldTheDream/asia-china-macau-macau` | **全澳 8 个堂区/分区**：花地玛堂区 `nossa-senhora-de-fatima`、圣安多尼堂区 `santo-antonio`、大堂区 `se`、望德堂区 `sao-lazaro`、风顺堂区 `sao-lourenco`、嘉模堂区（氹仔）`taipa`、路氹填海区 `cotai`、圣方济各堂区（路环）`coloane` | 澳门旅游塔（338m）、新葡京酒店（261m 金色莲花盛放造型）、大三巴牌坊（圣保禄学院天主之母教堂前壁）、东望洋灯塔、澳门科学馆（贝聿铭斜锥银壳）、澳门威尼斯人度假村、澳门巴黎人铁塔、摩珀斯酒店（扎哈自由形态外骨骼镂空双塔）、新濠影汇 8 字摩天轮、澳门银河钻石大堂与金顶群、西湾大桥、澳门国际机场海上跑道 + 全澳 100m+ 建筑 |
| 7 | **珠海市** (Zhuhai) | `asia/china/guangdong/zhuhai` | `TheWorldTheDream/asia-china-guangdong-zhuhai` | **4 区**：香洲区 `xiangzhou` (440402)、斗门区 `doumen` (440403)、金湾区 `jinwan` (440404)、横琴粤澳深度合作区 `hengqin` (440499) | 珠海大剧院“日月贝”（野狸岛一大一小双白色贝壳海岛歌剧院）、珠海中心大厦（330m）、横琴国际金融中心 IFC（337m）、横琴总部大厦与梧桐树大厦、港珠澳大桥风帆索塔与珠澳口岸人工岛、珠海渔女与爱情邮局海岬、圆明新园古建群、金湾艺术中心（扎哈蝴蝶双翼水上场馆）、珠海金湾机场航站楼与跑道 + 全市 100m+ 超高层 |

---

## 三、并行 Subagent 隔离分工规范

为实现七城高吞吐并行编译且互不冲突：
1. **每个城市启动 1 个专属 Subagent**（共 7 个城市构建 Subagent），严格遵循目录隔离：
   - 仅写入本城市输出目录：`asia/china/<province>/<city>/`
   - 仅写入本城市源数据缓存目录：`raw-sources/<city-slug>/`
   - 仅写入带本城市前缀的构建脚本：`pipeline/build_<city>_*.py`
2. **主控 Agent 统一负责**：
   - 省级 `.osm.pbf` 一次性预拉取（`raw-sources/pbf-cache/`）与通用分区提取/高程/海岸线/百米筛查公共库 `pipeline/city_builder_common.py`；
   - 各城全区 `node pipeline/validate_region.mjs` 复核、子模块 Git 提交推送、`.gitmodules` 挂载、`catalog.json` `rawBaseUrl` 同步、主站全域联载选择器接入与 Playwright 实机渲染巡检。
