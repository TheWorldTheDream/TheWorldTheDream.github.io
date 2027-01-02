"""Camera checks at the Shixin North Road / Lihua Road junction."""

from . import jiajing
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


LOFT = "https://news.lianjia.com/hz/xiaoqu/1815525619446575.html"
FLOOR = "https://m.fang.com/esf/hz/8_1004077681.html?source_page=13"
HOUSE = "https://m.fang.com/xiaoqu/hz/2010087934.html"
VIEWS = (
    "最北端。约第 2990 至 3385 列。东北角两跨大窗向右折入长立面，十道双层窗下是较暗的商业部分。窗下可辨出零散室外机。",
    "北侧第二栋。约第 2950 至 2996 列的竖边露在最近一栋左侧。顶边向右上斜走，能辨转折的白框和深色竖隔，右下被挡。",
    "南侧第二栋。第 2810 至 2950 列的主体外缘、东端白框和斜向窗带可从上看到下，右端大部分被更近的两座遮挡。",
    "最南端。约第 2790 至 3010 列，左边可见窄端的白色竖框，后排白色折檐沿第 2140 至 2155 行上升。仅露出最高一排的部分深色窗、竖肋和端角，上部结构可辨，往下被前楼挡住。",
)
FOCUS = ((116, 12, 120), (72, 12, 120), (111, 13, 124), (78, 14, 121))


def loft(key):
    i = jiajing.ORDER.index(key)
    position = ("北端", "北侧第二栋", "南侧第二栋", "南端")[i]
    en = ("north end", "second from north", "second from south", "south end")[i]
    slope = "东南" if i % 2 == 0 else "东北"
    name = "佳境天城临街复式楼"
    return Entry(
        key,
        jiajing.HOUSES[key],
        f"{name}（{position}）",
        f"Jiajing Tiancheng lofts, {en}",
        jiajing.TOP,
        11,
        None,
        lambda q: jiajing.build(q, key),
        f"市心北路西侧，{position}。中段从西向{slope}斜接两端，浅色外框跨过两排窗，底部为灰色商业门面。",
        "A diagonal residential wing joins two offset ends. Tall windows, inset balconies and terracotta-coloured recesses above a dark shopfront.",
        [
            VIEWS[i],
            "同组早期实景可见双层通高窗、红褐色凹带、外框内的阳台和上部局部内退，底部为石材分隔的商铺。",
        ],
        [
            NORTH_VIEW,
            JI_PHOTO_NOTE,
            (
                "由北向南四个独立折线轮廓依次投影。按当前尺寸推算，四个檐口约在原图第 2228–2256、2196–2210、2163–2183、2143–2152 行。末排仅用露出的屋檐和端部交叉辨认。"
                "楼名中的方位只用来区分四个模型，不代表正式幢号。"
            ),
            (
                "沿街一排与境合苑常见复式户型相符。公开资料有 11 层、层高 5.4 和 5.6 米两种说法。最北栋可数到十排复式窗。"
                "按十排各约 5.55 米，下部双层外观的商业基座约 8.3 米，加檐口和浅出屋面构件估约 65 米。旧图层的 120 或 150 米与沿街实拍不符。"
                "没有核实竣工高度、内部结构、各户有无夹层或每幢的层数差异。"
            ),
            "折角保留各楼原轮廓。照片遮挡处按可见同组立面推算，特别是背街窗位、屋面小构件、室外机数量、底层开间及阳台进深。",
        ],
        {"july-avenue": VIEWS[i]},
        [JI_GALLERY, HOUSE, LOFT, FLOOR],
        "七月暮景中可见零散亮窗和明亮商铺。各户及商铺按窗组模拟，未加楼顶灯带。",
        FOCUS[i],
        structure="白色水平分层构件、金属窗框和部分通高开口。承重体系待核。",
        additional={
            "jj-yard": "院内水景两旁沿街复式楼的斜面有成组落地窗、窄竖槽和双横缝。临下方商铺有黑色水平百叶。",
            "jj-court": "从内院可见相对的错位端部，长窗旁为凹入的阳台和通高窄色带。",
            "jj-deck": "平台上观察，顶层框架处局部退后，短边和长边的封闭墙面比例不同。",
        },
        category="residential",
        estimated=True,
        photo_review_date=DATE,
    )


def entries():
    return [gold(), *map(north_row, m.SLABS), *map(loft, jiajing.ORDER)]
