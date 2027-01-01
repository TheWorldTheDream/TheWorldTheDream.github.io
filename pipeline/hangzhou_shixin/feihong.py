"""An east-to-west photographic traverse of the Feihong Road estates.

Use the calibrated *visible* elevations. Occluded or nearly coincident
buildings have no claim on the foreground building's photograph.
"""

from . import hemeijia, lijin, minshang, yunzhen
from .evidence import Entry

FARM = 'https://apiv4.cst123.cn/cst/news/shareDetail?id=1109144347359576064'
LIJIN = 'https://m.kan3721.com/show-321.html'
HANDOVER = 'https://hznews.hangzhou.com.cn/chengshi/content/2014-12/04/content_5553606_2.htm'
REGISTRATION = (
    '以李忠拍摄的 1599 × 1066 原图 202505191543213605.jpg 为主，'
    '从左上角计像素。使用原片相机位置和 70 毫米等效焦距，'
    '以瑰郦双塔、博亚和博地 C 及前排屋顶校正朝向。'
    '横向投影约有十余像素误差。高架铁路以下的细节和背面按同一小区的其他实景近似。'
)

# Descriptions identify locations relative to each other. The OSM ways
# do not carry authoritative door numbers or detailed floor counts.
LIJIN_VIEWS = {
    10: (
        '南排中段',
        'Middle south row',
        336,
        '从左数第二个完整端面，顶部略低于右侧紧邻的两座。可见交错小阳台和深色转角窗。',
        '左边两座轮廓断开，右边一座从第一个白色远楼右侧伸起，浅墙上每隔一层有凸出的窄板。',
    ),
    11: (
        '南排东段',
        'Inner east row',
        476,
        '较窄的高楼压住左侧相邻楼的北半面。可见挑檐、窗间竖向分格和向右突出的服务墙。',
        '窄楼顶高于左侧露出的半个端面，低于右侧轮廓再高一级的近楼。',
    ),
    12: (
        '沿街南楼',
        'South street frontage',
        649,
        '灰色小区里屋顶投影最高的一座。深凹的阳台与细窗交错，浅色顶板高出窗顶，北侧竖向服务墙外凸。',
        '高架桥上方，白色墙端右邻的一排近楼中有清晰的双层挑檐与角窗。',
    ),
    13: (
        '中庭北侧',
        'North of the court',
        567,
        '两座前楼之间可见一列完整的端面。阳台隔层伸出，斜向屋檐在顶部浅墙前止住。',
        '近拍时位于窄楼与被画幅裁切的最高楼之间，南边是弧形阳台，另一边是突出的实墙。',
    ),
    14: (
        '中庭西侧',
        'West of the court',
        428,
        '在第二座完整端面右边的间隔之后，露出半个较矮的东端面与斜向檐口，右边被近楼遮挡。',
        '横过白色远楼再往右，能看到前楼左边露出的半片楼墙和顺着端面转角的金属腰线。',
    ),
    16: (
        '南端',
        'Southern end',
        180,
        '最左边独立可见的浅灰塔楼。深色窗分段，阳台突出，外墙下方被高架和树梢遮住。',
        '画面左侧第一座清楚的塔楼，顶部由低斜板、竖向端头两部分构成。',
    ),
    17: (
        '沿街北楼',
        'North street frontage',
        791,
        '灰色塔群最右边、白色板楼前的一座。可见完整的斜檐、连续深窗列和浅色纵向肋。',
        '靠白色板楼的灰色端墙露出弧角，阳台与窗下水平板错开。',
    ),
}


# Ground under the entrance plinth, sampled on r2c4/terrain/terrain-mid.
# District and city have different DEM filtering and triangulation.
CITY_GRADE = {10: 10.5, 11: 10.49, 12: 10.49, 13: 10.48, 14: 10.50, 16: 10.52, 17: 10.51}


def lijin_entry(k):
    zh, en, x, east, second = LIJIN_VIEWS[k]
    h, floors = lijin.height(k), lijin.FLOORS[k]
    return Entry(
        581848000 + k,
        'jiangnan-lijin-' + str(k),
        f'顺发江南丽锦 · {zh}',
        f'Jiangnan Lijin · {en}',
        h,
        floors,
        {12: 134, 13: 135, 17: 136}.get(k),
        lambda q: lijin.build(q, k),
        '飞虹路站东南侧的银灰色住宅。阳台从两层一组的金属腰线间挑出，南角为弧形，北侧为凹入的窗和服务墙。',
        'Silver residential tower with staggered balconies, curved corners and a recessed service face.',
        [
            '杭州网交付报道记录八幢高层住宅、外墙铝板干挂，住宅平面位于 OSM 地块 590040426。',
            east,
            '小区实景可见隔层出挑的小阳台、角部转折窗和分成两翼的背面。',
        ],
        [
            (
                f'按约 {floors} 层估高 {h:g} 米。小区资料列有 24、29、30、33 层。用窗带周期和楼顶透视分配层数，'
                '首层约 4.18 米、标准层约 2.95 米，屋顶局部高约 2.61 米。没有实测建筑高度，误差可达数米，百米临界值待核。'
            ),
            REGISTRATION,
            '楼名后缀只描述相对位置，不作为门牌号。屋面仅按外轮廓保留短墙和檐架，不推断设备布置。',
        ],
        {'may-east': f'端面约在横向第 {x} 像素。' + east, 'may-return': second},
        [LIJIN, HANDOVER, FARM, 'https://www.openstreetmap.org/way/590040426'],
        '不同住户独立亮灯，入口有暖色檐灯。照明为模拟，未核实实际开灯时序。',
        (115, 13, round(h * 1.55)),
        category='residential',
        estimated=True,
        city_grade=CITY_GRADE[k],
        structure='金属板外墙、隔层挑板和凹入的玻璃栏杆，内部承重结构未核实。',
        additional={
            'lijin-corner': '历史实景。短面中央的小阳台隔层出现，两侧为横向窗、窄窗及深色百叶。角部有两面玻璃。',
            'lijin-steps': '小区街角的凸墙上有成对细横缝，旁边是分开的凹槽、窗扇和低层商铺。',
            'lijin-front': '从入口看，长面有明亮的竖向金属分格，窗下压着深色横向百叶。',
        },
    )


HE_PLAN = 'https://www.kfw001.com/house/details/46.html'
HE_STOREYS = 'https://house.hangzhou.com.cn/lsxw/bbyw/content/2009-11/27/content_2929105.htm'
HE_DUPLEX = 'https://house.hangzhou.com.cn/20090629/ca1757972.htm'
HE_STEP = 'https://www.sohu.com/a/764705767_121106832'
HE_GRADE = {18: 10.29, 19: 10.49, 20: 10.26, 21: 10.68, 22: 10.43, 23: 9.89, 24: 10.56, 25: 9.72, 26: 10.79}
HE_VIEWS = {
    18: (
        '白色板楼中最靠近镜头的一幢，端墙在第 934 至 961 像素附近。小横窗与窄竖窗交替，深色图案位于窗列顶端。',
        '靠右侧第一幢完整的白色板楼。大面被浅墙分组，窄面上的横档两层一道。',
    ),
    21: (
        '在最近一幢白色住宅右后方，约第 965 至 1060 像素。上有一排短竖缝及端墙图案，下方密窗每两组之间有通高实墙。',
        '最右边还能看到完整东端墙的板楼，右边另有一幢被画幅截断。侧墙的竖窗及幕间短窗交错。',
    ),
    22: (
        '在两幢深灰色住宅之间露出浅色东端和一小段南墙，约第 510 至 540 像素。屋顶边横平，南侧低一点，窗在凹墙里上下成列。',
        '靠前一排灰色楼中间露出的一段浅墙约在第 935 至 955 像素。可辨窗带一侧垂直实墙与另一侧的宽挑檐。',
    ),
    23: (
        '约第 690 至 707 像素，夹在灰色高楼和中庭白楼之间。仅露出东侧上半面，顶沿退台，竖向小窗和横向深槽成对重复。',
        '约第 1124 至 1148 像素，近楼右面是一列深窗和一列较小的高低窗，顶部浅色矮墙与旁边的斜屋檐分开。',
    ),
    20: (
        '在最高灰色楼右侧，约第 710 至 749 像素，白色长墙下有等距窗格，宽的通高浅色墙面之间还有较细的竖线。',
        '在露出端墙的 7 幢右边，约第 1153 至 1191 像素的立面向右升高，在近处的灰色住宅处被遮断。',
    ),
    26: (
        '右侧第三幢白楼正好挡在瑰郦塔楼下方，约第 1065 至 1165 像素。东端浅墙有深色三角形装饰轮廓，浅色压顶平直，南墙按窗组分段。',
        '画面右缘还能看到第三幢白色板楼的南墙开头，窄竖线之间有连排的深窗。西翼被前排遮住。',
    ),
}


def he_entry(k):
    number = hemeijia.BLOCK[k]
    h, floors = hemeijia.height(k), hemeijia.LEVELS[number]
    verified = k in HE_VIEWS
    photos = {}
    notes = [
        (
            f'按 {floors} 层估高约 {h:g} 米。'
            + (
                '杭州网明确记载此楼层数。'
                if number in (2, 3, 8)
                else '层数暂按同类复式住宅与可见屋顶的相对高度推算。'
            )
            + (
                '首层约 3.82 米，平层约 2.92 米。'
                if number == 8
                else '首层约 3.82 米，复式每两层按约 5.6 米估计。'
            )
            + '另计屋顶约 2.86 米。无实测总高，接近百米，误差可能跨过百米线。'
        ),
        '以项目总平面图核对 OSM 地块 590040427 内各栋的方位和相对位置。楼号沿用项目图编号。',
    ]
    facts = ['项目资料为九幢板楼。2、3 幢为 36 层复式，8 幢为 34 层标准层住宅。']
    if k == 26:
        notes.append(
            '总平面图上西北角 1 幢是一栋折线形长楼。保留两段 OSM 轴线，中间短折点按总平面图衔接。'
            '可见实景在东翼。西翼和转折处按图上相同的开间延续，未单独核实西端，不再登记第二座楼。'
        )
    if verified:
        east, other = HE_VIEWS[k]
        photos = {'may-east': east, 'may-return': other}
        facts.append(east)
        notes.extend(
            [
                REGISTRATION,
                '按小区近景估算窗扇、浅色窗间墙及凹廊尺寸。背面和首层细部参考同小区实景，未逐户核实。',
            ]
        )
        if k in (22, 23):
            notes.append(
                '前楼遮挡了较多立面。近期照片仅可核对东端轮廓和部分窗带，其余面按同项目的典型复式开间近似。'
            )
    else:
        notes.append(
            '铁路东侧的两幅近期照片均有严重遮挡，无法独立确认该楼的外墙细节。仅保留原始轮廓、简化窗带和估计高度，不计入精修。'
        )
    zh, en = (
        (
            '沿中庭布置的平层住宅，窄窗与等间距的浅色墙柱相接。',
            'Courtyard flats with a regular rhythm of shallow reveals.',
        )
        if k == 20
        else (
            '北侧弧形住宅，两翼在中段转向，外墙为复式窗组和浅色竖向墙柱。',
            'One apartment building with a shallow bend and two wings.',
        )
        if k == 26
        else (
            '浅色板式住宅，复式窗组下有内凹的阳台，端墙的窄窗和小窗交替出现。',
            'Paired openings, inset balconies and alternating end lights.',
        )
        if verified
        else (
            '按项目图校核位置和层数的简化板楼，待补充独立近照。',
            'Provisional slab massing pending an independent photograph.',
        )
    )
    return Entry(
        581848000 + k,
        hemeijia.identity(k),
        f'顺发和美家 {number} 幢',
        f'Shunfa Hemeijia, Building {number}',
        h,
        floors,
        hemeijia.RANK.get(k),
        lambda q: hemeijia.build(q, k),
        zh,
        en,
        facts,
        notes,
        photos,
        [HE_STOREYS, HE_PLAN, HE_STEP, HE_DUPLEX, FARM, 'https://www.openstreetmap.org/way/590040427'],
        '住宅窗组暖光，非实测亮灯。' if verified else '未核对该栋夜景，不单独配置灯光。',
        (151, 14, 205 if k == 26 else 165),
        category='residential',
        estimated=True,
        city_grade=HE_GRADE[k],
        structure='板式高层，窗间墙、深窗洞、挑板，承重结构待核。',
        parts=(hemeijia.WEST_WING,) if k == 26 else (),
        part_heights={hemeijia.WEST_WING: h} if k == 26 else {},
        additional={
            'hemeijia-south': '小区历史近照。浅色宽墙分开两组深窗，窗头有短百叶，细框成对重复。',
            'hemeijia-bays': '临街商铺后面的浅墙从低层通到高层，上下窗间有深色横带。',
            'hemeijia-inner': '院落里的住宅立面分为两种通高竖肋，宽窗旁边是内退的窄深槽。',
            'hemeijia-court': '小区水景边可见浅色凸墙、背面的窄窗和不同进深的窗带。',
        }
        if verified
        else {},
    )


def minshang_entry():
    return Entry(
        minshang.SOURCE,
        minshang.SLUG,
        '亨德利闽商大厦',
        'Hengdeli Minshang Tower',
        minshang.CAP,
        25,
        145,
        minshang.build,
        '临利丰路的深色玻璃塔楼。院内一侧有两种宽度的竖梃，中间穿插一列可开启窗。',
        'Recessed glass lobby, hanging canopy and flanking shop wings below an asymmetric finned office tower.',
        [
            '结顶记录和楼宇资料均载明地上 25 层、建筑高 100 米。原轮廓标注的 60 米偏低。',
            '院内近照可见细窗框、深肋和中部开窗。入口玻璃门两边为暖色石材，天篷有外挑横梁及拉杆。',
            '从稻田望去，塔顶仅有周边格架高过中部，短边接深色竖带。东面近旁另有较浅的双楼。',
        ],
        [
            '原 OSM 四边形同时包住主楼、商铺和入口前的院子。保留原定位和北侧轴向，以历史斜拍中两幢立泰塔楼、钱江电气和路口校正，主楼屋面约 42 × 39 米。',
            REGISTRATION,
            '第二机位按瑰郦双塔、博亚、博地、望朝和山水时代校准，区分前方浅色楼与后方的深色塔楼。',
            '楼顶两侧板列以深色斜板概括，未核实用途。低层商业、设备间和院口无测绘尺寸。标牌按可读尾字和项目名称自绘，未复制标志，朝向与字距有误差。',
        ],
        {
            'paddy': '收割机上方瑰郦南塔前，白字“亨德利”可辨。短面上部整排深色密肋，下端有一道前后错台。',
            'harvest-east': (
                '1920 × 1080 原图最左侧、瑰郦双塔以左约第 12 至 96 像素。横向压顶下可见透空段，'
                '深色窗间带隔开竖肋与玻璃面，较短的侧面伸向左侧。'
            ),
            'may-east': (
                '右侧瑰郦北塔左缘，第 1275 至 1308 像素。两道浅灰建筑轮廓后面露出深色建筑的上部，'
                '白字末字“利”可辨。仅据此核对方位和高区，不将前面两幢的浅色墙面算作闽商大厦。'
            ),
        },
        [
            'https://www.sohu.com/a/166601577_675920',
            'https://www.minshangdasha.cn/index.html',
            FARM,
            'https://m.weibo.cn/2/detail/5362527375726571',
        ],
        '模拟门厅照明、楼名和局部办公室亮灯。',
        (-32, 8, 108),
        structure='办公塔楼与两段沿院商业，玻璃幕墙和金属格架。主体受力体系待核。',
        additional={
            'litai-roofs': '上空看去，闽商屋顶近方形。中间为狭长机房，两端各有小平台，两侧的深色板列长度不同。',
            'litai-pano': '全景中塔楼南端内收。屋顶中央有两块浅色矩形，旁边有错开的深色板列。院口及低翼位于前面。',
            'guili-crop': '双子楼前深色楼顶角有浅色亨德利三字，短面顶部一整段包以通高竖片。',
            'msh-court': '仰视塔顶，右侧通高黑色竖梃与左侧密窗分区。底部商铺从塔楼右侧向镜头延伸。',
            'msh-entrance': '入口有双侧竖向饰面、玻璃横雨篷和悬挂件。上部玻璃面略向前挑出。',
        },
    )



def yunzhen_entry(west):
    zh, en = ('西北塔', 'Northwest') if west else ('东南塔', 'Southeast')
    first = (
        '第 1245 至 1278 像素之间，在前塔和深色闽商大厦之间可见窄面右侧约四列玻璃和外转的蓝灰色长面。横带在转角处延续。'
        if west else
        '第 1171 至 1246 像素。前排深蓝楼上有密排银灰色竖肋，短面的浅灰带止于最上部整段玻璃之下。顶角露出两级浅色压顶。'
    )
    second = (
        '左缘第 24 至 112 像素。短面左右各五列窄窗包住四列浅色格栅，腰线横贯转角，右侧是整片深蓝色玻璃。'
        if west else
        '左边缘第 0 至 18 像素。只露出一段通高深蓝色玻璃和屋顶轮廓，可借此与靠近闽商的另一幢区分。'
    )
    return Entry(
        yunzhen.NW if west else yunzhen.SE,
        'yunzhen-' + en.lower(),
        f'云臻铭座（立泰中心）{zh}',
        f'Yunzhen · Litai Centre {en} Tower',
        yunzhen.CAP,
        22,
        146 if west else 147,
        lambda q: yunzhen.build(q, west),
        '飞虹路口并排的两幢玻璃塔楼。银色竖肋穿过约三层一道的腰线，短面中央的浅色格栅在顶层下方收住。',
        'Deep blue curtain wall, silver fins, a recessed end screen and a two-storey retail base by Feihong Road.',
        [
            '楼盘资料载两幢地上 22 层，商业在一、二层，标准层高 4.2 米。',
            first, second,
            '早期斜拍显示两座塔楼屋顶各有狭长凸起，两侧有成排深色矩形，低层商业连通。',
        ],
        [
            '按 22 层、标准层 4.2 米估算。以同一画面中的 100 米闽商大厦校正两处实拍的屋顶投影，'
            '高度约 103 米。无竣工实测数据，可能相差数米，暂列入百米盘点。商业两层共约 12 米，屋顶围护按约 6.5 米处理。',
            REGISTRATION,
            '各自保留原 OSM 轴线和四角控制范围。西北塔文件独占两塔之间的低层商业，避免重复绘制。'
            '两座的入口、不可见的端面、背面、转角半径和设备平台只按可见构造近似，不推断顶层招牌内容。'
            '两层商业的开间及挑檐比例参考楼盘设计示意和旧时斜拍，未取得近期近景。',
        ],
        {'may-east': first, 'paddy': second},
        [
            'https://www.kan3721.com/newhouse/xinxi.php?itemid=2222',
            'https://www.kan3721.com/newhouse/show-2130.html',
            'https://m.kan3721.com/show-2222.html',
            FARM,
            'https://tidenews.com.cn/news.html?id=3595507',
            'https://house.hangzhou.com.cn/content/2025-07/08/content_9034453.html',
        ],
        '按分户模拟局部亮灯，首层门厅有暖色檐灯。没有据以判断灯光时序的近期夜景。',
        (72, 11, 156),
        structure='玻璃幕墙，银灰色金属竖向构件。主体结构和机房标高待核。',
        additional={
            'litai-roofs': '两幢塔楼各有独立完整的屋顶，短边可见竖向分格，中央低层屋面与塔身分开。',
            'litai-pano': '近闽商大厦的一幢为西北塔，近路口圆形地面设施的一幢为东南塔，低层部分向内退让。',
            'guili-crop': '瑰郦左边，西北塔的短面中央有四列连续浅色格栅，东南塔的蓝色长立面只在左侧露出一角。',
        },
        estimated=True,
        district_grade=7.01 if west else 8.33,
        city_grade=11.26 if west else 11.16,
    )


def entries():
    return [
        *(lijin_entry(k) for k in LIJIN_VIEWS),
        *(he_entry(k) for k in sorted(hemeijia.BLOCK) if k != 27),
        minshang_entry(),
        yunzhen_entry(True),
        yunzhen_entry(False),
    ]
