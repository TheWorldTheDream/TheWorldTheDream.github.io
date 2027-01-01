"""Camera observations along the elevated railway near Zhenning Road."""

from . import ganghui
from .evidence import Entry
from .feihong import FARM

GE_STOREYS = 'https://finance.sina.com.cn/roll/2018-07-28/doc-ihfxsxzf6084172.shtml'
GE_SITE = 'https://www.ganghui-zhongxin.cn/'
GE_ROOF = 'https://hangzhourentals.com/compound.aspx?id=240&lang=zh'
GE_ZH = '绿都港汇中心'
GE_EN = 'Grand Exchange Center'
OBSERVATION = (
    '李忠 2025 年 5 月 19 日航拍全景 20250519154258319.jpg。'
    '原图 1600 × 795，以左上角为原点。由原图 GPS 计算两楼中心在正西以南约 38.6° 和 40.7°，'
    '至镜头约 958 米和 1023 米。以飞虹路两小区、瑰郦和博地的相对次序核对全景，'
    '不将全景图等同单一透视投影。前后关系、横带、近塔字牌和顶高可辨，构件细节另看实景近照。'
)
GE_TOWERS = {
    ganghui.NORTH: 'hz-tall-xiaoshan-116-605017672',
    ganghui.SOUTH: 'hz-tall-xiaoshan-020-605017674',
}


def gec_tower(north):
    key = ganghui.NORTH if north else ganghui.SOUTH
    name = '北塔' if north else '南塔'
    obs = (
        '约第 386 至 417 像素，右侧近塔的两片幕墙在字牌下折转。'
        '顶边约在第 264 行，两圈深色横带约在第 300、331 行。'
        if north
        else '约第 366 至 391 像素，左侧较远的一幢，右边缘被带字的近塔挡住。'
        '屋顶约在第 270 行。密竖肋及两道深色横带在前塔左边仍然清楚，相对高度与近楼一致。'
    )
    return Entry(
        key,
        GE_TOWERS[key],
        GE_ZH + name,
        GE_EN + (' North' if north else ' South'),
        ganghui.CAP,
        33,
        143 if north else 144,
        lambda q: ganghui.build(q, north),
        '振宁路站北侧的玻璃塔楼。细竖肋贯穿三段玻璃外墙，深色百叶带在四面转折，顶端留有透空构架。',
        'A glass tower at Zhenning Road with two inset louvred belts and an open frame around the roof.',
        [
            '沿用各自略有偏斜的 OSM 轮廓。两幢塔楼分占四层商业体的东北角和西南角。',
            obs,
            '高处斜拍可见深色顶部格架、内退的机房和两侧的低设备列。南面街照可辨通高竖框、窗间带和部分开启的上悬窗。',
        ],
        [
            (
                '公开报道引述的设计高度为 149.8 米，顶部构架及平台另计 26 米。两座都按 175.8 米完成外轮廓。'
                '层数字段为资料所列地上 33 层，顶部另见立面分格，无法从外部确认内部用途或实际使用层数。'
            ),
            OBSERVATION,
            '按两处可见横带在立面中的位置估算标高。入口和屋顶设备按照片可见的形状近似，未核实现场尺寸或设备型号。',
            (
                '北塔正面采用照片可读的楼名，自绘笔画。背面招牌仅作近似，未复制商标和不确定的广告。'
                if north
                else '在主照片观察方向未辨出南塔固定字牌，保留原有幕墙节奏。'
            ),
        ],
        {'may-panorama': obs},
        [GE_STOREYS, GE_SITE, GE_ROOF, FARM],
        '分组模拟办公室亮灯和入口顶光。' + ('楼名为柔白发光字。' if north else '屋顶不另加灯带。'),
        (137 if north else 224, 16, 276),
        structure='玻璃幕墙、外露金属肋和屋顶构架，内部结构待竣工资料核对。',
        additional={
            'gec-street': '从南侧仰视，两座深色幕墙有相同位置的两道整圈深横带，玻璃竖框密，个别窗向外打开。',
            'gec-decks': (
                '右后方塔楼有白色楼名和一圈高出屋顶的竖框，中部机房内收。'
                if north
                else '左前方屋顶近处可见中央机房、周边的短排设备和透空框顶。'
            ),
            'gec-glazing': '大面积蓝灰幕墙由密竖肋分开，南塔角部可见深色开启扇和连续腰线。',
        },
    )


def gec_shops():
    return Entry(
        ganghui.BASE,
        'ganghui-retail',
        GE_ZH + '商业裙房',
        GE_EN + ' retail podium',
        float(ganghui.BASE_TOP),
        4,
        None,
        ganghui.podium,
        '四层商业裙房按原有边界扣去两座塔楼。首层内退，上部横向连续窗带在路口转折。',
        'A four-storey retail wing wrapping the tower footprints with strip windows and a recessed arcade.',
        ['项目介绍记载一至四层为商业裙房。停车入口照片可见银灰分格、通长横窗和首层商铺入口。'],
        [
            (
                '沿用商业轮廓，扣除相连两座塔楼的实际投影。层高及总高为估算值。'
                '近期全景里裙房下部被铁路挡住，入口按楼宇资料近似。仅作为配套，照片核验待补。'
            )
        ],
        {},
        [GE_SITE, GE_STOREYS, FARM],
        '沿街灯光和店铺窗光为模拟。',
        (106, 12, 137),
        category='commercial',
        independent=False,
        estimated=True,
        additional={'gec-shops': '入口旁一层后退，近处的上层有整面成排分隔细窗和银灰色实墙。'},
    )


def entries():
    return [gec_tower(True), gec_tower(False), gec_shops()]
