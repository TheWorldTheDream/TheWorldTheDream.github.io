"""Camera observations along the elevated railway near Zhenning Road."""

from . import agriculture, ganghui
from .evidence import Entry
from .feihong import FARM

GE_STOREYS = "https://finance.sina.com.cn/roll/2018-07-28/doc-ihfxsxzf6084172.shtml"
GE_SITE = "https://www.ganghui-zhongxin.cn/"
GE_ROOF = "https://hangzhourentals.com/compound.aspx?id=240&lang=zh"
GE_ZH = "绿都港汇中心"
GE_EN = "Grand Exchange Center"
OBSERVATION = (
    "李忠 2025 年 5 月 19 日航拍全景 20250519154258319.jpg。"
    "原图 1600 × 795，以左上角为原点。由原图 GPS 计算两楼中心在正西以南约 38.6° 和 40.7°，"
    "至镜头约 958 米和 1023 米。以飞虹路两小区、瑰郦和博地的相对次序核对全景，"
    "不将全景图等同单一透视投影。前后关系、横带、近塔字牌和顶高可辨，构件细节另看实景近照。"
)
GE_TOWERS = {
    ganghui.NORTH: "hz-tall-xiaoshan-116-605017672",
    ganghui.SOUTH: "hz-tall-xiaoshan-020-605017674",
}


def gec_tower(north):
    key = ganghui.NORTH if north else ganghui.SOUTH
    name = "北塔" if north else "南塔"
    obs = (
        "约第 386 至 417 像素，右侧近塔的两片幕墙在字牌下折转。"
        "顶边约在第 264 行，两圈深色横带约在第 300、331 行。"
        if north
        else "约第 366 至 391 像素，左侧较远的一幢，右边缘被带字的近塔挡住。"
        "屋顶约在第 270 行。密竖肋及两道深色横带在前塔左边仍然清楚，相对高度与近楼一致。"
    )
    return Entry(
        key,
        GE_TOWERS[key],
        GE_ZH + name,
        GE_EN + (" North" if north else " South"),
        ganghui.CAP,
        33,
        143 if north else 144,
        lambda q: ganghui.build(q, north),
        "振宁路站北侧的玻璃塔楼。细竖肋贯穿三段玻璃外墙，深色百叶带在四面转折，顶端留有透空构架。",
        "A glass tower at Zhenning Road with two inset louvred belts and an open frame around the roof.",
        [
            "沿用各自略有偏斜的 OSM 轮廓。两幢塔楼分占四层商业体的东北角和西南角。",
            obs,
            "高处斜拍可见深色顶部格架、内退的机房和两侧的低设备列。南面街照可辨通高竖框、窗间带和部分开启的上悬窗。",
        ],
        [
            (
                "公开报道引述的设计高度为 149.8 米，顶部构架及平台另计 26 米。两座都按 175.8 米完成外轮廓。"
                "层数字段为资料所列地上 33 层，顶部另见立面分格，无法从外部确认内部用途或实际使用层数。"
            ),
            OBSERVATION,
            "按两处可见横带在立面中的位置估算标高。入口和屋顶设备按照片可见的形状近似，未核实现场尺寸或设备型号。",
            (
                "北塔正面采用照片可读的楼名，自绘笔画。背面招牌仅作近似，未复制商标和不确定的广告。"
                if north
                else "在主照片观察方向未辨出南塔固定字牌，保留原有幕墙节奏。"
            ),
        ],
        {"may-panorama": obs},
        [GE_STOREYS, GE_SITE, GE_ROOF, FARM],
        "分组模拟办公室亮灯和入口顶光。" + ("楼名为柔白发光字。" if north else "屋顶不另加灯带。"),
        (137 if north else 224, 16, 276),
        structure="玻璃幕墙、外露金属肋和屋顶构架，内部结构待竣工资料核对。",
        additional={
            "gec-street": "从南侧仰视，两座深色幕墙有相同位置的两道整圈深横带，玻璃竖框密，个别窗向外打开。",
            "gec-decks": (
                "右后方塔楼有白色楼名和一圈高出屋顶的竖框，中部机房内收。"
                if north
                else "左前方屋顶近处可见中央机房、周边的短排设备和透空框顶。"
            ),
            "gec-glazing": "大面积蓝灰幕墙由密竖肋分开，南塔角部可见深色开启扇和连续腰线。",
        },
    )


def gec_shops():
    return Entry(
        ganghui.BASE,
        "ganghui-retail",
        GE_ZH + "商业裙房",
        GE_EN + " retail podium",
        float(ganghui.BASE_TOP),
        4,
        None,
        ganghui.podium,
        "四层商业裙房按原有边界扣去两座塔楼。首层内退，上部横向连续窗带在路口转折。",
        "A four-storey retail wing wrapping the tower footprints with strip windows and a recessed arcade.",
        ["项目介绍记载一至四层为商业裙房。停车入口照片可见银灰分格、通长横窗和首层商铺入口。"],
        [
            (
                "沿用商业轮廓，扣除相连两座塔楼的实际投影。层高及总高为估算值。"
                "近期全景里裙房下部被铁路挡住，入口按楼宇资料近似。仅作为配套，照片核验待补。"
            )
        ],
        {},
        [GE_SITE, GE_STOREYS, FARM],
        "沿街灯光和店铺窗光为模拟。",
        (106, 12, 137),
        category="commercial",
        independent=False,
        estimated=True,
        additional={"gec-shops": "入口旁一层后退，近处的上层有整面成排分隔细窗和银灰色实墙。"},
    )


def entries():
    return [gec_tower(True), gec_tower(False), gec_shops(), *agriculture_entries()]


AG_SITE = "https://www.xiaoshannongye.cn/"
AG_ROOM = "https://hz.sydc.anjuke.com/shangban/loupan/l3455207687094788/"
AG_SOUTH = "https://www.bxh8.com/show.php?id=2352"
AG_ROOF = "https://hz.fang.anjuke.com/loupan/518451.html"
AG = "萧山农业大厦"
AG_EN = "Xiaoshan Agriculture Building"
AG_DATE = "2027-01-02"


def agriculture_tower(key):
    a = agriculture
    index = a.WINGS.index(key)
    cn = ("西北塔", "东塔", "南塔")[index]
    en = ("Northwest", "East", "South")[index]
    obs = (
        "第 296 至 326 列，西北塔从中间的高肋逐级降到两端较低的玻璃转角。最高点约在第 294 行，右侧约在第 303 行。",
        "第 264 至 293 列，东塔北面顶边约在第 293 行，左侧可见蓝色大窗转角，右半为褐色窄肋。与右侧西北塔之间有一线天空。",
        "仅第 254 至 263 列露出南塔上部。第 320 行左右的平顶下有多条深褐色竖带。左侧被浅色住宅，右侧被东塔挡住。近期这张只能确认局部外墙、退后的位置及较低的轮廓。",
    )[index]
    note = (
        "楼宇资料列 29 层，标准层约 3.4 米，未分栋列竣工高度。根据全景顶边和格架高度，"
        f"模型按地上 29 层、含顶框约 {a.TOP[key]:g} 米估算。"
        if key != a.SOUTH
        else "未将项目的 29 层套用给南楼。按南面窗格、东南侧俯视与北面顶边交会估为约 18 层含底座，顶框约 73 米。无实测层表。"
    )
    street = (
        "临街左塔两面依次错开的石框在西南角汇合，窗槽里有向外上悬的开启扇。右侧深蓝玻璃直接折转。",
        "中间较远的一幢，外角蓝色幕墙直达棕色檐口下方，另侧由一列窄窗和竖向墙肢构成。",
        "近景右塔的西南转角有双向高墙肢，南面可数到五组相邻窗框，接向东南角的整片玻璃。",
    )[index]
    historic = (
        "左后靠市心路的高楼，两侧大窗夹在红褐墙带之间。",
        "右后塔楼面对高铁一侧可见连续窄窗和由高至低的台阶状屋面，底层入口伸出。",
        "临江南明城的矮塔，近端两侧有玻璃包角，楼顶斜交格架覆盖设备层，低于后排二塔。",
    )[index]
    extra = {"agriculture-street": street, "agriculture-southeast": historic}
    if key == a.NW:
        extra["agriculture-west"] = "人行道上方的石肋分段升高，末端大窗顶有平直压檐。"
    else:
        extra["agriculture-grille"] = (
            "施工地块西北侧的高楼，朝向东面的窄窗位于外凸的竖框内。"
            if key == a.EAST
            else "近处可从斜交的屋顶横梁之间看到深色平台，墙肢向上延长遮住设备。"
        )
    return Entry(
        key,
        a.NAMES[key],
        AG + cn,
        AG_EN + " " + en,
        a.TOP[key],
        a.FLOORS[key],
        (151, 152, None)[index],
        lambda q: a.build(q, key),
        cn + "的红褐色石框包住窄窗和内退玻璃，端部转为宽玻璃窗。楼顶格架下保留检修平台。",
        en
        + " wing with staggered stone piers, inset metal casements and glazed returns below an open roof screen.",
        [street, obs, historic],
        [
            note,
            (
                "李忠 2025 年 5 月 19 日航拍全景 20250519154258319.jpg，原图 1600 × 795。以原图 GPS 和港汇双塔校核，"
                "西北、东、南三塔在镜头正西以南约 48、52、53 度，距镜头约 876、861、928 米。按轮廓投影区分前后排。"
                "高度估算受全景拼接、遮挡、地坪及相机起飞点误差影响。"
            ),
            (
                "保留各自 OSM 外轮廓，方位名用于找楼，不指认门牌幢号。上悬窗分布、石材分缝、格架间距和机电细部为近似。"
                "构造参考街景和早期到访照片，未据历史照片认证现状。"
            ),
        ],
        {"may-panorama": obs},
        [AG_SITE, AG_ROOM, FARM, AG_SOUTH, AG_ROOF],
        "模拟局部办公室和底层店面亮灯，无证据的楼顶不设泛光。",
        ((222, 18, 187), (65, 22, 195), (145, 18, 157))[index],
        additional=extra,
        estimated=True,
        structure="外墙可见石材分格、玻璃幕墙、退台顶框及遮蔽格架。主体结构体系待核。",
        city_grade=10.25,
        district_grade=10.25,
        photo_review_date=AG_DATE,
    )


def agriculture_entries():
    a = agriculture
    podium = Entry(
        a.BASE,
        a.PODIUM,
        AG + "商业裙房",
        AG_EN + " shops",
        a.MALL,
        3,
        None,
        a.podium,
        "市心北路一侧的低层商业，金色楼名下方有两道通长横窗。裙房按三座塔楼的实际占地留空。",
        "Street-level shops with two ribbon windows and an inset rooftop sign.",
        ["临街照片显示低层棕色墙面、楼名、带窗和退入的店面，三座塔各有独立外墙。"],
        [
            "街道层被高架遮挡。三层及女儿墙高度按补充照片推定，回转门按配图近似置于沿街入口，未核门位及机型。只作配套，不计独立楼栋。"
        ],
        {},
        [AG_SITE, AG_ROOM, FARM],
        "模拟商铺暖光和楼名金色光泽。",
        (269, 13, 136),
        category="commercial",
        independent=False,
        estimated=True,
        additional={
            "agriculture-west": "金色立体字位于两道横窗的上方，店面在外墙内侧。",
            "agriculture-street": "三座楼以宽墙裙和商业入口衔接。",
            "agriculture-name": "屋面以下为方形石材分块，四个金字紧挨上方带窗，可见隔扇下部的小窗。",
            "agriculture-lobby": "玻璃门厅中央为圆弧回转门，浅色檐底有多片横梁和嵌灯，门两侧有金属边框。",
        },
        photo_review_date=AG_DATE,
    )
    return [podium, *map(agriculture_tower, a.WINGS)]
