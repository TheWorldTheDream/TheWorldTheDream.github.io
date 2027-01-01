"""Buildings along the Pinglan–Minhe approach to the metro station."""
from .evidence import Entry
from . import zhaolong

ZL = 'https://www.zlhui.cn/'
PARK = 'https://chinadaja.com/ProjectDetail.aspx?cid=22&kid=138&tid=9'
OPENING = 'https://www.qjcbd.com/contents/331/24130.html'
GUOBANG = 'https://www.gbgcn.com/fgs10.html'


def twin(south):
    return Entry(
        920617150 if south else 920617151,
        'hz-tall-xiaoshan-145-920617150' if south else 'hz-tall-xiaoshan-146-920617151',
        '奥体朝龙汇'+('南塔' if south else '北塔'),
        'Zhaolonghui '+('South Tower' if south else 'North Tower'),
        zhaolong.CAP,35,125 if south else 126,
        lambda q: zhaolong.build(q,'south' if south else 'north'),
        ('沿民和路的办公塔，国邦医药字样位于白色门形顶框内。' if south else
         '靠近市心北路的塔楼。两道深色设备层从连续浅色竖梃后经过，浅蓝色玻璃角柱退进顶框。'),
        'White aluminium ribs, deep mechanical bands, a recessed top sign panel and blue glass corners.',
        ['项目资料载五层商业和两栋地上 35 层的塔楼，外墙采用铝复合板、低辐射中空玻璃。办公楼 12 层、24 层为设备层。',
         '现场仰拍可见宽门形框、其内密排的窄竖梃和两道暗横槽。顶框后方有内凹玻璃，转角两侧玻璃超出竖肋范围。',
         ('企业官网列明运营中心在民和路 886 号朝龙汇 1 号楼 34、35 层。右塔上部可读出企业名称。' if south else
          '近处左塔的顶框内未见同样的字样，玻璃间散布较暗的外开窗。')],
        ['根据项目介绍采用两塔各约 150 米的设计高度。OSM 为 156 米，未取得竣工标高，屋面设备布置和停机坪未核实。',
         '以西侧商场转角向内看，左塔靠北、右塔靠南。按标牌和注册地址推断办公塔在南，未以楼号代替实际方位。',
         '横向按短边约 13 个、长边约 15 个开间，角柱和设备层结合项目近照近似。两座塔分别从独立源轮廓定位。'],
        {'zhaolong-close':('画面右上方的金属框内可见国邦医药字样，下方白色竖肋较细，沿墙面下行穿过暗带。' if south else
                           '画面正中顶框颜色明亮，玻璃顶格后退，蓝色玻璃角部略低。竖肋在顶格下方横梁处收止。'),
         'zhaolong-twins':('从檐口向上看，右侧塔楼外框延伸到下段，七八层附近有玻璃转角，设备层显深色。' if south else
                           '左塔与右侧办公塔错开，两道暗色机房横带之间可见部分打开的窄窗。')},
        [ZL,GUOBANG,PARK,OPENING],
        '参考开发商夜景，顶框为蓝白色，竖肋设细窄的低亮度漫射光带。未复原动态媒体秀。',
        (57,18,205) if south else (99,19,199),
        structure='幕墙为铝复合板及低辐射中空玻璃，承重结构待结构资料核实。')


def pinglan_entries():
    return [twin(True), twin(False),
            Entry(1085498447,'zhaolonghui-d-park','朝龙汇 D+PARK 商业裙房','Zhaolonghui D+PARK',
                  zhaolong.PARK,5,None,zhaolong.podium,
                  '通往地铁钱江世纪城站的五层商业。入口转角向里折，檐口白色带状构件沿弧线升降。',
                  'A shared retail podium with curved bands and two openings for the independent towers.',
                  ['开发商列明商场与钱江世纪城站相接，楼宇资料载地上五层商业，裙房西北侧为曲线檐口。'],
                  ['按五层商业估高约 23 米。近期镜头中仅有局部檐口，曲带与幕墙参考开发方图录和 2022 年开业历史记录。尚缺能覆盖完整裙房的近期相机照片，不单列核验数量。'],
                  {},[ZL,PARK,OPENING],
                  '按项目图录模拟檐边细线照明。',(68,16,129),
                  additional={'zhaolong-twins':'仰拍画面下沿能看到浅色圆弧收边，未覆盖首层和转角全貌。'},
                  independent=False,category='commercial')]
