"""Independent assessments of the buildings on both sides of Haoyue Road."""
from .evidence import Entry
from . import huahong, nuode, wanhe, wanhe_residence

NORD = 'https://www.nd-cf.cn/index.html'
ZHINK = 'https://www.zhink.cc/index/industry_brand/project/cat_id/18.html'
VENUE = 'https://sdlm.cn/Exhibition/Hotel/Detail/1238/1830'
HAMPTON = 'https://www.hilton.com.cn/zh-cn/hotels/hghcchx-hampton-by-hilton-hangzhou-qianjiang-century-city-international-expo-center'


def metropolitan(east):
    return Entry(
        581869887 if east else 581869888,
        'hz-tall-xiaoshan-015-581869887' if east else 'hz-tall-xiaoshan-016-581869888',
        '华鸿都会中心'+('东南塔' if east else '西北塔'),
        'Huahong Metropolitan Center '+('SE' if east else 'NW'),
        huahong.CREST, 27, 121 if east else 122,
        lambda q: huahong.build(q,'se' if east else 'nw'),
        ('临皓月路的三叶形玻璃塔。三翼在不同高度出挑，低区与西北塔共用民和路商业裙房。' if east else
         '靠近民和路的三叶形塔楼。北侧弧形楼板与玻璃面之间留有阳台，另一侧为错层种植槽和圆弧型玻璃转角。'),
        'Three curved wings, staggered garden terraces, shallow balcony bands and a scalloped glass parapet.',
        ['原万禹国际项目保留双塔结构，外立面更新由墨度建筑与帝奥栖合设计。原设备平台改造为立体花园。',
         '项目设计资料可见三叶平面、三层裙楼、连续圆弧玻璃和各翼不同高度的悬挑平台。高层弧顶向连接处收低。',
         ('东南端三翼错层，沿街商业裙房与西北塔共用。院内入口可见竖向折板、双层通高玻璃与弧形雨棚。' if east else
          '西北塔北端能从院内看到圆弧玻璃、银灰金属基座和一圈挑檐。屋顶平台、植栽与另一塔连通。')],
        ['项目资料载地上 27 层、标准层高约 3.4 米。以三层商业约 14.4 米、上部 24 层与曲面屏风估至约 102 米。未取得竣工高度，原 180 米标注偏高。',
         '近期相机证据集中在内院和两翼下段，不用于量测屋顶。上层悬挑、层间分格与屋顶花园参照设计方公开图纸和改造记录近似复原。2024 年影像不计入近期照片。',
         '按实地相对方位命名。两枚 OSM 塔身分别定位，连接部没有独立源编号，作为东南塔附属部分仅建一次。植物为固定种植槽的概括表达。'],
        ({'huahong-fold':'面对共用庭院入口，画面左上可辨东南侧接入裙房的下段外墙和金属横边。中部竖向折板从下缘泛出暖光，玻璃门廊向内弯曲。',
          'huahong-court':'向西北看的同一入口，弧形金属雨棚下缘有两道暖色光带，转角与西北侧圆弧柱面合拢。'} if east else
         {'huahong-court':'庭院入口右侧可见西北塔弧面玻璃，竖梃转过圆角。玻璃下方是错缝银灰金属板，首层为玻璃。',
          'huahong-fold':'画面右上可见弧形底部的玻璃墙，和折板入口的竖向分缝汇合。'}),
        ['https://m.focus.cn/a/1063906662_121390772',
         'https://m.kan3721.com/show-2203.html',
         'https://www.gooood.cn/huahong-metropolitan-center-by-mudo-architects-do-design-group.htm',
         'https://mydesignplus.cn/Work_detail.asp?Comid=2013&ID=3160',
         'https://hznews.hangzhou.com.cn/jingji/content/2020-10/27/content_7841297.htm'],
        '按庭院相机照片还原折板和雨棚暖色灯带。楼层开灯分布仅为模拟。',
        (-47,18,163) if east else (-26,19,127),
        architect='MUDO 墨度建筑 + 帝奥栖合（既有双塔改造）',
        structure='保留原有双塔结构主框架和设备挑台，外包弧形玻璃与金属幕墙，商业裙房局部调整。')


def wanhe_office(number):
    east = number==7
    return Entry(
        581869885 if east else 581869886,
        'hz-xs-refined-232-581869885' if east else 'hz-tall-xiaoshan-340-581869886',
        f'万和国际 {number} 幢', f'Wanhe International Office {number}',
        wanhe.H, 28, 124 if east else 123, lambda q: wanhe.build(q,number),
        ('东面偏北的办公楼。窄面窗洞每两层一组，宽面有通长石柱，顶端深色格栅退入浅石色竖框。' if east else
         '皓月路 188 号的办公楼。西侧主楼向路口接出低层沿街商业，两座办公楼之间有一列退进的深色横窗。'),
        'Buff stone piers, double-height end bays, recessed crown grilles and staggered office blocks.',
        ['楼宇资料载办公部分地上 28 层，标准层层高 3.8 米。框架结构，住宅与办公分开。',
         '短面为六列深窗，横向浅石材每两层一道。长面密排竖向通长窗，角部留有实墙。两楼顶部均收成内凹通风屏。',
         ('高处对角看两幢屋顶很接近，东塔原 29.1 米的低层估计与远景不符。' if east else
          '楼宇近照可见 188 号门牌和 6 幢标识。沿街商业顶上可见四个独立楼名字和一排低矮绿化。')],
        ['两楼取相同 106.8 米的近似高度。按 28 层与标准层高交叉估算，对照稻田相机中相邻已知高度楼宇的视高，估算约 105 米、有数米误差。未取得竣工标高。',
         '两座矩形塔按各自 OSM 轮廓定位，楼号参考西塔门牌与园区楼栋关系。塔间退进处和低层商业的进深、后立面和开窗位置为近似，附属体只随 6 幢建一次。',
         '近期稻田实拍仅能确认上段立面与屋顶轮廓。近景分格和低区参照楼宇页面中未标日期的外观照，不计入近期摄影证据。'],
        {'farm-west':('由东向西，近处白色横框楼后方可辨一排亮字、赭色浅墙和顶端深窗，靠近另一座同高的竖框塔。' if east else
                      '由东向西，画面中段偏左的亮字后侧、近处横条楼右边可见另一座直边屋顶，顶部竖向分格和浅色实墙转角清晰。')},
        ['https://www.wh-gj.cn/','https://www.wanhe-guoji.cn/index.html',
         'https://www.sohu.com/a/1039914775_121484367'],
        '近景未取得夜间布灯图，采用入口与部分窗格模拟照明。商业楼名按路口近照设置。',
        (19,16,152) if east else (-6,18,145),
        structure='楼宇资料载框架结构。外墙为浅暖色石材分格和深窗，石种与连接构造未核验。',
        additional={'paddy':'正凯圆顶前方有两段偏暖色的竖框和深色顶格，楼身较低，近处建筑遮住了基座。'})


def haoyue_entries():
    return [
        metropolitan(True), metropolitan(False),
        wanhe_office(6), wanhe_office(7),
        *(wanhe_house(k) for k in APARTMENTS),
        Entry(
            581869889, 'nuode-wealth-center', '诺德财富中心 A 座',
            'Nuode Wealth Center A', 155., 37, 120, nuode.tower,
            '皓月路的正凯办公塔。东侧弧形玻璃从两道直角肩部之间伸出，南立面深色竖框一直延伸至楼名下方。',
            'An exposed drum of glass between squared shoulders, dark piers and a curved roof screen.',
            ['正凯集团项目资料列明钱江世纪城办公楼及酒店，楼宇资料载主楼 37 层、标准层高 3.9 米、大堂高 13.5 米。',
             '东面圆弧玻璃和密排的深色窗间墙均可见。高处内退一道弧形屏风，保留办公楼名和集团名称。',
             '入口玻璃雨棚可见吊杆、纵横格栅和旋转门，未使用波浪形外挑阳台的相邻项目照片。'],
            ['按大堂跨三层分格、其上 34 层与约 9 米屋冠估算 155 米。以农场照片的视高核对，未采用地图 210 米标注。非竣工测量。',
             '首层和南侧竖框参照楼宇页面未标注日期的近照及华鸿改造项目历史街景。屋面屏风退距、非正面分格和门厅朝向近似。',
             '保留原双楼条目对主楼的链接。酒店和低连廊各有独立源轮廓与模型，主楼不再同时占用三条轮廓。'],
            {'farm-west':'稻田西侧天际线中，京港国际左后方可见被点亮的集团字样、深色竖带及弧形顶框，位置与主楼东端吻合。',
             'paddy':'双子楼与博地高楼之间，蓝色楼后方的暗色圆弧筒顶比两侧玻璃翼更高，顶部可辨一排白字。'},
            [NORD, ZHINK, 'https://www.taogongwei.com/building/detail/2351',
             'https://www.gooood.cn/huahong-metropolitan-center-by-mudo-architects-do-design-group.htm'],
            '保留照片所见屋顶字光，窗灯和入口照明为模拟。', (47,15,188),
            structure='幕墙办公塔，弧形采光端与直线开间接合。承重体系未经结构图复核。'),
        Entry(
            581869890, 'nuode-wealth-center-nw', '诺德财富中心 B 座（希尔顿欢朋）',
            'Nuode Wealth Center B · Hampton by Hilton', 52.4, 12, None, nuode.hotel,
            '临皓月路的酒店。按会务资料中的楼层数调整体量，立面尚待近期照片核对。',
            'Twelve-storey hotel wing on Haoyue Road. Provisional massing.',
            ['希尔顿列明 B 座地址，会务资料载酒店主楼共 12 层、客房区到第 12 层。'],
            ['暂按 12 层、首层约 5.6 米、上部约 4 米层高及檐口估算 52.4 米。未确认独立屋顶实测值和其他非客房层。',
             '酒店页面只能辅助核对圆角、窗间墙和粗略体量，未证明拍摄时间。保留程序化模型，不计近期核验。'],
            {}, [VENUE,HAMPTON,ZHINK], '保留门厅模拟照明。', (29,18,118), category='hotel'),
        Entry(
            1020171745, 'nuode-wealth-podium', '诺德财富中心低区连接体',
            'Nuode Wealth Center · low link', 13.5, None, None, nuode.link,
            '仅保留连接主楼和酒店的低层轮廓。', 'Low connector between the two buildings.',
            ['OSM 有独立狭长连接体，两端分别接 B 座与主楼西北短边。'],
            ['以相邻大堂净高估算 13.5 米，非独立楼宇。外墙开间、顶部与内部交接尚待近照。'],
            {}, [NORD], '日常低亮度窗光模拟。', (48,21,66),
            independent=False, category='podium'),
    ]


# Stable descriptions are by location, not marketing or door numbers.
APARTMENTS = {
    76: (
        '南排东侧', 'Court', 7.30, 11.81,
        '左边缘起约 130 至 165 像素，前排左侧住宅有圆角和密集阳台，向右露出窄的浅色实墙。',
        {'farm-west': '原片左侧约第 1250 至 1284 像素，前景两幢白色横框楼之间只有部分上段露出。可见多级屋顶和一列向外挑出的阳台。'},
    ),
    77: (
        '北排东侧', 'East', 6.46, 12.11,
        '约第 168 至 208 像素，三座相邻暖色端墙中间的一幢。顶部和左边一幢接近，两端的暗色竖带不等宽。',
        {'paddy': '第 428 至 467 像素，瑰郦双塔右侧、正凯主塔左侧的暖色高楼。屋顶局部高起，一侧有浅色实墙，另一侧阳台连续外挑。西边一幢在这一视角几乎重合。',
         'harvest-east': '从东偏北看，第 487 至 506 像素有一段带卷角的浅棕色高层，楼顶的台阶和右侧的竖向窗带可见。'},
    ),
    78: (
        '北排西侧', 'North', 7.55, 11.86,
        '约第 210 至 257 像素，近处与中间楼的端墙断开，右边紧邻浅色竖框的办公楼。冠部有短实墙，窄面上有多级横带。',
        {'harvest-east': '第 516 至 529 像素，两片前景白色住宅之间。带竖向石柱的办公楼左侧露出另一段浅棕色顶边和阳台，和较近的暖色楼之间留有空隙。'},
    ),
}


def wanhe_house(k):
    zh, en, base, grade, may, views = APARTMENTS[k]
    count = wanhe_residence.FLOORS[k]
    h = wanhe_residence.height(k)
    return Entry(
        581869800+k,
        'wanhe-residence-'+en.lower(),
        '万和国际住宅 · '+zh,
        'Wanhe Residences · '+en,
        h, count, 148+k-76, lambda q: wanhe_residence.build(q,k),
        '皓月路两座写字楼以南的石材住宅。圆弧阳台沿短边折回，凸窗旁有一列狭窄的小窗。'
        + ('朝路口的一面有竖排楼名。' if k==78 else ''),
        'Stone apartment slab with round loggias, projected window bays and a stepped parapet.',
        [
            '项目资料载住宅部分 32、33 层，外墙大面积采用石材干挂。住宅与旁边的 28 层写字楼分开。',
            may,
            ('临街一面有四列一组的小窗，中间实墙上有竖排万和国际四字。' if k == 78 else
             '内部花园的近景可辨出圆弧阳台、转角凸窗、窄窗和石材分格。'),
        ],
        [
            f'按约 {count} 层估算。首层约 4.1 米，标准层约 2.96 米，屋面突出部分约 4.6 米，'
            f'模型高 {h:g} 米。原 OSM 标 90 米，与层数和透视比对有差距。无竣工标高，误差可达数米，百米临界值待复核。',
            '以 2025 年 5 月 20 日夏阳航拍的 3000 × 2249 原图左上角为原点，根据相机位置、'
            '原图 XMP 的 Upright 透视矫正和裁切，按博亚、博地 C、望朝、山水时代、诺德和大象的屋脊校准。'
            '局部偏差约十余像素。对照两个稻田方位、相邻写字楼和小区街角旧照区分相互遮挡的端面。',
            '沿用各自 OSM 轴向，方位后缀不代表楼号。背面窗数、转角尺寸和独立门厅根据同一小区的旧照近似复原。'
            '未核实每栋室内分隔、准确层数、首层入口位置和屋顶设备。未将项目设计示意图当作实拍。',
        ],
        {'wheat-may-west': may, **views},
        [
            'https://www.kan3721.com/newhouse/show-768.html',
            'https://hznews.hangzhou.com.cn/chengshi/content/2025-05/22/content_9000041.htm',
            'https://commons.wikimedia.org/wiki/File:Xiaoshan_Farm_CBD.jpg',
            'https://www.wanhe-guoji.cn/',
            'https://hz.5i5j.com/xq_news/100000000001179.html',
            'https://www.openstreetmap.org/way/1090381284',
        ],
        '以户为单位模拟部分开灯，首层门厅保持暖白照明。没有按照片核实逐层亮灯状态。',
        (98, 13, 160) if k != 78 else (167, 14, 206),
        structure='高层住宅，石材干挂、弧形阳台、玻璃及金属栏板。主体结构类型待核。',
        additional={
            'wanhe-fountain': '近景显示花园侧阳台为弧线，转角处有通长石材水平线，凸窗旁有一列窄窗。用来辨认小区共有构造，不据此分配楼号。',
            'wanhe-two-offices': '从路口看，两幢竖框办公楼右后侧有一幢浅棕色住宅，白色窗框之间的实墙上有竖排楼名，楼顶中间高、两边低。',
            'wanhe-lettering': '从路口仰拍，带竖排字的北排西侧住宅在商业裙楼右上方，后面露出一段较远的弧形阳台。',
        },
        category='residential', estimated=True, district_grade=base, city_grade=grade,
        photo_review_date='2027-01-02',
    )
