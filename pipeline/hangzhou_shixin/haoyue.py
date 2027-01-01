"""Independent assessments of the buildings on both sides of Haoyue Road."""
from .evidence import Entry
from . import huahong, nuode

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


def haoyue_entries():
    return [
        metropolitan(True), metropolitan(False),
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
