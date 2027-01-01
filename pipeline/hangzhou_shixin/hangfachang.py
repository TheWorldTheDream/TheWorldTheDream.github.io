"""Street-photo reconstructions at Hangfachang, separate from OSM counts."""

from . import inlong, wangjiaocheng
from .evidence import Entry
from .sites import SITES

MALL = 'https://www.sina.cn/news/detail/5348943362002992.html'
NIGHT = 'https://www.sohu.com/a/689332496_121117480'
GOLD = 'https://www.5sw.com/agent/html/19892_18709x62373.html'
HSA = 'https://www.huasen.com.cn/project/projectInner.aspx?Id=10000531'
WEST = 'https://commons.wikimedia.org/wiki/File:Inlong_Department_Store_11.jpg'
NORTH = 'https://commons.wikimedia.org/wiki/File:Inlong_Department_Store_01.jpg'
SOUTH = 'https://commons.wikimedia.org/wiki/File:Inlong_Department_Store_08.jpg'
SW = 'https://commons.wikimedia.org/wiki/File:Inlong_Department_Store_09.jpg'


def inlong_entry(slug):
    first = slug == inlong.A
    side = 'A' if first else 'B'
    h = inlong.TOWER[slug][-1]
    photos = {
        'inlong-sw': '市心中路西南斜看，两座高楼分列商场两端。北侧方塔背后是格栅，南端楼体比下方的三面橱窗向东退。',
        'inlong-avenue': '中间通道北侧有大幅横屏，南侧为上下两行立体字。照片拍摄时还有广告围挡，后来的中庭另见改建报道。',
    }
    if first:
        photos.update(
            {
                'inlong-front': '方塔正面九个深色双列玻璃开间，浅色竖墩上端各有一道深槽。深色透空格栅托起汇德隆集团红字。',
                'inlong-paving': '横向双语楼名与墙板间的金属节点清晰。底层店面后退，露出连续檐下空间。',
                'inlong-slot': '南侧红色银隆百货字牌，裙房山墙的横屏和上层围合玻璃。',
            }
        )
    else:
        photos.update(
            {
                'inlong-north': '从北侧看，长板塔楼露出深色玻璃、窄竖框和高出屋顶的浅色凸肋。西端短立面只有数个开间。',
                'inlong-end': '南面浅石竖肋凸出，底部可见多扇上悬窗；转角石墙有一列窄玻璃缝。街角方框转向南面包住双层橱窗。',
                'inlong-door': 'C 口后面是商场入口。连续外墙下缘在南端上抬，露出有竖梃的深进玻璃橱窗。',
            }
        )
    return Entry(
        None,
        slug,
        f'汇德隆银隆百货 {side} 座',
        f'Inlong Department Store {side}',
        h,
        18,
        None,
        lambda q: inlong.build(q, slug),
        (
            '杭发厂站东侧的北座，方形石材塔楼顶部有透空格栅和两面红字。'
            if first
            else '杭发厂站东侧的南座，东西向长楼以密排石肋收顶。沿街橱窗转到南面。'
        ),
        (
            'Northern square tower with stone piers, paired glazing and an open sign screen.'
            if first
            else 'Long southern bar with projecting fins, opening lights and a raised corner showcase.'
        ),
        (
            [
                '方塔西面九开间，塔冠使用独立框架、水平百叶及西、南两组中文立体字。',
                '西向大板墙面有分格和金属方节点。首层内退，顶部玻璃带与高楼分开。',
                '据改建报道，A、B 两座间增设玻璃拱形中庭。',
            ]
            if first
            else [
                '东西向长塔与北侧方塔相互独立，西端短窗列旁有宽实墙和窄槽。',
                '南面外挑石肋夹两列玻璃，部分窗扇底端外开。没有 A 座式的红字格栅。',
                '裙房西面分上下两排楼名，南端石墙抬高并包裹回转橱窗。',
            ]
        ),
        [
            f'估计总高约 {h:g} 米。按商场与楼上约十三层窗带对照街景透视，约十八层。没有竣工测量数据。',
            SITES[slug].note,
            '遮蔽的屋面和背街面简化。广告位仅做框体和深色屏面。中庭形状依据改建资料近似，未纳入跨街天桥或新建的 C 座。',
        ],
        photos,
        [WEST if first else NORTH, SW, SOUTH, MALL],
        ('两面红字、商场入口及分散办公室亮灯。' if first else '保留长向窗列的局部亮灯，南端橱窗单独照明。'),
        (292, 16, 161) if first else (233, 16, 158),
        category='commercial',
        additional={
            'inlong-new': '新建中庭的拱顶连接两翼，南端玻璃窗后方可见 B 座竖肋。',
            **(
                {'inlong-flank': '侧看西向立面的九组双窗，侧墙一直下落至入口，楼顶格栅独立。'}
                if first
                else {}
            ),
        },
    )


def wangj_entry():
    return Entry(
        None,
        wangjiaocheng.NAME,
        '旺角城新天地金座',
        'Wangjiaocheng Xintiandi Gold Tower',
        wangjiaocheng.TOP,
        22,
        None,
        wangjiaocheng.build,
        '市心中路西侧。石材裙房上是蓝玻璃影院层，后退的塔楼一端转弧，一端折角抬高。',
        'Stepped glass tower behind a stone shopping block with a glazed cinema level.',
        [
            '东立面石材窗套与三组抬高的檐口。中央拱门上方为跨层屏框，影院玻璃层退在檐口之后。',
            '办公楼东面玻璃分成十二列，弧面与折角转向不同，折角在顶部多出一层围护。',
            '街内一侧有连续深色外挑栏板，石材部分的低层窗带和腰线延续至侧墙。',
        ],
        [
            '楼宇资料列地上 22 层、标准层高 3.3 米。根据街景消失点、影院檐口和顶部高差估算总高约 78 米。'
            '玻璃幕墙横向分格未必与室内楼板一一对应。建筑师给出全盘约 10 至 100 米的范围，未给单栋竣工高度。',
            SITES[wangjiaocheng.NAME].note,
            '后场和被遮住的屋顶按可见层带简化。屏幕只做边框和面板，省略具体广告、商户招贴和临时活动设施。',
        ],
        {
            'wangj-front': '2025 年 4 月的东向街面照。底层拱门、三组抬高的石材门楣、右半幅屏框和上方影院楼名可见。'
            '更高的蓝玻璃塔身偏向画面右侧，左侧弧形转面，右侧折角、双列开启扇、屋顶两处小型设备可辨。'
        },
        [GOLD, HSA, NIGHT],
        '按夜市街拍留出暖色窗边照明，楼上仅点亮部分内窗。',
        (84, 13, 135),
        architect='华森设计，合作单位浙江南方建筑设计院（旺角城项目）',
        additional={
            'wangj-street': '从商业街向上看，石材窗框大约八层，玻璃层一侧可以看见反复外挑的深色横板。',
            'wangj-heritage': '2023 年夜市照片可见腰线、石材窗套、拱门和沿墙暖光。',
        },
    )


def entries():
    return [inlong_entry(inlong.A), inlong_entry(inlong.B), wangj_entry()]


def skyline(m, slug, site, *, metro):
    # The standalone district's coarser terrain lies several metres
    # below its mid surface. Only extend the plinth: one proxy serves
    # both levels, and the roof must stay aligned with the hero.
    bottom = -2.64 if metro else min(-2.64, site.low_grade - site.grade - 0.5)
    if slug == wangjiaocheng.NAME:
        wangjiaocheng.skyline(m, slug, site, bottom)
    else:
        inlong.skyline(m, slug, site, bottom)
