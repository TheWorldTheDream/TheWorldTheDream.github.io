"""Camera checks at the Shixin North Road / Lihua Road junction."""

from . import mingcheng as m
from .evidence import Entry
from .zhenning import AG_SOUTH, JI_GALLERY, JI_PHOTO_NOTE

STOREYS = "https://house.leju.com/hz/102005/xinxi/"
MINGCHENG = "https://m.focus.cn/xtopic/TURBd09URTVPRE0w?anchor=xiangqing"
STREET = "https://hz.jiwu.com/loupan/192878.html"
ESTATE = "https://mfang.58.com/hz/xinfang/xq100464161/"
DATE = "2027-01-02"

NORTH_VIEW = (
    "2025 年 7 月 23 日向南的原图 5260 × 3939。用港汇中心北塔和农业大厦两座高楼的可见顶角、"
    "基座及沿街次序校核透视。局部东、南坐标原点取 120.25°E、30.18°N，"
    "近似视点 (1402, −5026) 米，视线自东向南约 93.4°，等效画面焦距约 2912 像素。"
    "只用于判别遮挡和数量级。对照点误差可达约 60 像素，不将投影坐标作为测绘成果。"
)


def gold():
    outline = "振宁路方向看，农业大厦右缘后方可见浅色顶框和西北角玻璃槽，顶层横带下为多组竖向双窗。"
    return Entry(
        m.GOLD,
        m.GOLD_ID,
        "江南明城金座",
        "Jiangnan Mingcheng Gold Tower",
        m.TOP,
        29,
        153,
        m.gold,
        "市心北路和利华路交叉口东南侧。圆角石柱夹住斜向玻璃转角，上方有金属弧檐。",
        "Chamfered entrance, glazed recess between radiused stone piers and a deep cornice over the upper offices.",
        [
            outline,
            "沿西立面可数到七组双窗，顶部另有一圈大开间，裙房与主体的材质和窗宽不同。",
            "西北入口朝向路口，金属挑檐由斜拉杆悬吊，两翼沿原有外墙折转。",
        ],
        [
            (
                "项目资料将金座列为 1 号楼，总计 29 层。按外观分为 3 层商业立面、23 排标准窗和上部 3 层大窗。"
                "屋顶轮廓在航拍约第 1894 行。综合邻楼投影与层高，含屋面竖井估算约 111 米，未采纳未经证实的 150 米标注。"
            ),
            NORTH_VIEW,
            JI_PHOTO_NOTE,
            (
                "以原底图西北角内退构成转角入口。大窗、石材分缝、空调、檐口及小屋面宽深按照片估算。"
                "没有把销售时期的巨幅招租条幅、临时广告或历史楼顶字牌放入现状模型。未核实主体承重结构、设计单位和竣工总高。"
            ),
        ],
        {
            "july-avenue": outline
            + "第 1780 至 2040 列。右端有一列短红光，北排较矮的浅色楼遮住其下部，楼顶有高低不同的机房。"
        },
        [STOREYS, MINGCHENG, STREET, JI_GALLERY],
        "窗组分开亮灯。西北槽上部有短红光和弧檐暖光，强弱与亮灯时间为模拟。",
        (225, 12, 181),
        structure="浅色外墙分格，深色窗间板，转角竖向玻璃幕墙与外包石材圆角墙垛。主体结构体系待核。",
        additional={
            "ming-pier": "路口仰看，转角玻璃前缘有暖色金属弧檐和通高圆角柱身，石材立缝连续。",
            "ming-west": "临街正面上方有四个大框，标准层为成对的七跨窗格，局部窗扇向外开启。",
            "ming-wing": "另一面中间有深色窄窗槽，端墙开间小于主立面，短边退后。",
            "ming-doors": "售楼期正面照片可核对转角店面、两侧石柱、广告框与玻璃雨棚。",
        },
        estimated=True,
        photo_review_date=DATE,
    )


def north_row(key):
    west = key == m.WEST
    name, floors, height = m.SLABS[key]
    office = (
        "市心北路一侧的西端墙有两纵列空调室外机，中间是横窗，北面有阳台和分段突出的玻璃窗。"
        if west
        else ("靠街高楼左后方的第二座长楼低一截，临巷一面可见多组竖向窗格、凸出的端间和退后的屋顶层。")
    )
    current = {
        "july-junction": (
            "右边缘，约第 4750 至 5263 列。" + office + "最底部商铺上方的阳台和第一层窗从基座退后。"
            if west
            else "画面约第 4480 至 4750 列。" + office + "可辨上部和北面一段，西端和底层部分被挡。"
        )
    }
    if west:
        current["july-avenue"] = (
            "农业大厦右侧近处，约第 1810 至 1990 列可见西端。北立面有窄小横窗和竖向突出窗间墙，最高处退到开敞平台后方。"
        )
    return Entry(
        key,
        name,
        "江南明城北排" + ("西楼" if west else "中楼"),
        "Jiangnan Mingcheng north row " + ("west" if west else "centre"),
        height,
        floors,
        None,
        lambda q: m.slab(q, key),
        "利华路北侧，两层外观的商业基座之上为浅色楼身。" + office,
        "A stepped light masonry slab with grouped windows, balcony returns and separate rooftop enclosures.",
        [office, "早期的东南方向高位照片可辨前后两栋的层差、外凸的角部窗和错落楼梯间。"],
        [
            (
                "综合 7 月两幅照片，西端墙窗列的节距分别约为 78 及 26 像素。按两层商业和约 15 层连续上部窗格，估算总高约 64 米。"
                if west
                else "以 7 月航拍右边第二栋的起伏顶边和约 42 像素的窗列节距，对照东南斜拍中的高度差，估算约 15 层、屋顶约 54 米。"
            ),
            (
                "项目资料列五幢高楼，方位名仅标识沿街位置，未指定门牌号。125 米旧图层标注与两张照片的比例不符。"
                "沿用各自占地，没有将分隔开的楼合成整体。室外机、栏杆、商业分间、屋面小间及未能看清的背面按可见构造近似。"
            ),
            JI_PHOTO_NOTE,
            *([NORTH_VIEW] if west else []),
        ],
        current,
        [JI_GALLERY, STOREYS, ESTATE, AG_SOUTH],
        "临街檐底暖灯，楼上按窗组分散点亮。照片未能核实屋面泛光。",
        (315, 15, 127) if west else (205, 16, 111),
        structure="可见浅灰墙面、局部凸窗、内凹阳台与金属护栏。内部结构体系待核。",
        additional={
            "agriculture-southeast": (
                "画面左下楼身较高，东端短边有一列窗、屋面阶梯式退台，南面端部有开敞顶架。"
                if west
                else "紧邻前方高楼的第二栋较低，平顶有多组小间和局部透明盖板，南角有突出的金属格栅。"
            ),
            **(
                {
                    "ming-bases": "隔街可见角部两层商业和上部灰色墙肢。",
                    "ming-gate": "入口侧面可见带状二层店面和退后的出入口。",
                }
                if west
                else {}
            ),
        },
        estimated=True,
        category="residential",
        photo_review_date=DATE,
    )


def entries():
    return [gold(), *map(north_row, m.SLABS)]
