"""Site-by-site evidence for the Minhe / Haoyue Road group."""
from .evidence import Entry
from . import boya, daxiang, feili, jingang

DX = 'https://m.fang.com/news/hz/0_13153992.html'
DX_DETAILS = ['https://www.dxguoji.cn/', 'https://www.daxingguoji.cn/']
AXIS = 'https://www.dskb.cn/articles/2026-10-14/TM2kioP22YY'


def times_center():
    return Entry(1011581689, 'boya-times-center', '博亚时代中心', 'Boya Times Center',
                 223, 50, 111, boya.build,
                 '市心北路西侧的办公塔。肩部逐渐内收，两层银色边框沿幕墙转折，内框上方嵌有一道深槽。',
                 'A tapered office tower with nested silver frames and a deep slot above the inner arch.',
                 ['地上 50 层，高 223 米，标准层 4.2 米。配楼在东南侧，主入口朝市心北路。',
                  '银色竖框自上部折入，内框止于屋冠下方的深色横槽。外框向下延至低层商铺的顶边。'],
                 ['外框转折和凹槽高度按田埂及顺路视角照片估算。内凹深度、背面细节和裙房约 32 米均未实测。',
                  '沿路近景用于复核收分、分层和裙房连接。采用有独立拍摄时间的农场照片核实近期外观。'],
                 {'farm-west': '大象国际右上，偏深的塔身两面都向顶部收分。两条亮边在塔冠下方形成独立收窄的内框。',
                  'paddy': '从收割机右方看向远景，博亚在博地弧顶主塔左前，银色顶框和窄横槽与稻田西向照片一致。'},
                 ['https://www.skyscrapercenter.com/building/boya-times-center/42533',
                  'https://house.hangzhou.com.cn/content/2019-10/31/content_7295301.html',
                  'https://m.fang.com/xf/hz/2010186288/housedetail.html', AXIS],
                 '内框和入口少量暖白照明，其余幕墙以室内亮窗为主。', (145, 12, 312),
                 architect='Gresham Smith（公开项目介绍，未单独核实）',
                 structure='办公塔楼，低辐射中空玻璃幕墙与金属收边。',
                 parts=(1020171732,), part_heights={1020171732: 32.7})


def minhe_entries():
    return [
        times_center(), *feili_entries(),
        *(jingang_entry(side) for side in ('east','mid','west')),
        Entry(604681800, 'hz-tall-xiaoshan-346-604681800',
              '大象国际中心', 'Daxiang International Center', 150, 37, 110, daxiang.build,
              '民和路东侧的板式办公楼。三处空中花园贯穿楼体，顶部保留山东高速大象国际中心字样。',
              'A slender office slab punctured by three sky gardens, with a tall glazed entrance.',
              ['2014 年封顶报道给出地上 37 层、总高 150 米、24 米挑空大堂和三处空中花园。',
               '从东侧看，深色窄窗带位于通高玻璃立面两边，顶屏下方开口中可以看到天空。',
               '项目外立面及入口照片补充了下方两个开口、宽门框和拉杆玻璃雨棚的构造。'],
              ['按封顶资料定高。两家租赁网站分别写 34 和 38 层，采用封顶报道的 37 层。',
               '空中花园的净高和位置根据分格估算，未测量内部平台、栏杆和顶屏。租赁图拍摄日不明，仅作辅助。'],
              {'farm-west': '从田埂看向京港三栋楼背后，长条形平顶、山东高速大象国际中心字样和紧贴其下的透空横槽清晰可辨。'},
              [DX, *DX_DETAILS], '暮色中顶字未强亮。局部办公窗及花园退入处使用少量暖光。', (138, 13, 217),
              architect='GCA 中国荷亚瑟建筑咨询事务所（项目资料）', structure='框架结构、玻璃幕墙及跨通廊楼层。'),
        Entry(581869894, 'hz-tall-xiaoshan-085-581869894',
              '大象国际中心西南附楼（体量）', 'Daxiang SW annex (massing)', 21.4, None, None, daxiang.podium,
              '保留主楼外侧的低层轮廓。西南附楼立面和高度待近景核实。',
              'Provisional western apron outside the surveyed office shaft.',
              ['外轮廓与主楼边线重合，西南部为未被主楼覆盖的长条。楼顶上方没有第二座塔楼。'],
              ['按主楼入口尺度暂估为低层体量。165 米源标注覆盖整片，已在主楼内轮廓扣除重复部分。'],
              {}, [DX], '不添加独立照明。', (220, 25, 128), independent=False, category='commercial'),
    ]


def feili_entries():
    source = 'https://commons.wikimedia.org/wiki/File:Xiaoshan_Farm_CBD.jpg'
    lower = 'https://gaoloumi.cc/forum.php?mod=viewthread&tid=3256027'
    surface = 'https://m.kan3721.com/news-70417.html'
    assumptions = [
        '采用农场向西照片的屋脊投影估高。按博亚、博地 C、望朝、大象四栋参照，主楼约 156 米、副楼约 92 米，误差可达十余米。'
        '2020 年建设记录列出 178 与 100 米，与现状相对高度有差异，均未获竣工图证实。',
        '主副楼按各自 OSM 转折点拟合曲线。入口雨篷及背面分格为近似，营销渲染图中的交叉灯网不作现状依据。',
    ]
    return [
        Entry(604681804, 'hz-xs-refined-336-604681804',
              '新世界翡郦中心主楼', 'New World Feili Center', 156, 39, 112, feili.build,
              '新世界翡郦中心东南侧的高塔。三面青绿色幕墙收至窄角，东立面可见横向通风带和 FLC 顶字。',
              'A blue-green office tower on three shallow arcs, with short black vent slots and FLC letters.',
              ['实拍中 FLC 高塔在博地中心前方，银行字牌位于旁边较低的一座楼上。',
               '主楼高度大于同侧北翼，弧形幕墙有细密竖梃，横向通风带在转角前收住。'],
              [*assumptions, '楼层数采用楼盘资料中的 39 层，实际分层未逐层核实。'],
              {'farm-west':'田埂照片中 FLC 字母位于青色立面顶部靠右位置，横槽没有贯穿两侧收尖的转角。'},
              [source,lower,surface,'https://www.kan3721.com/newhouse/show-1977.html'],
              '顶字浅色金属。入夜仅保留零星的暖色办公窗光。', (91, 15, 228),
              structure='曲面玻璃幕墙，细金属竖梃。内部受力体系未确认。'),
        Entry(605314795, 'hz-xs-refined-331-605314795',
              '萧山农商银行总部', 'Xiaoshan Rural Commercial Bank', 92, None, None,
              lambda q: feili.build(q, True),
              '位于翡郦中心西北侧的低塔，临街弧形玻璃立面由两侧深色竖带夹合。',
              'The shorter bank tower with an arched frontage and recessed glazed shoulders.',
              ['银行楼朝向农场的一侧在较低位置封顶，角部为深色竖向分格，玻璃外侧能看到亮起的门楣。'],
              [*assumptions, '21 组水平分格仅用于表现楼层节奏，标志细字未能读清，采用简化发光构件。'],
              {'farm-west':'FLC 主塔右侧较低的玻璃建筑与后方高塔相互遮挡，暗色边框、屋脊和蓝黄标志可分别辨认。'},
              [source,lower,surface], '入口和上端字牌位置保留局部暖光。', (59, 17, 160),
              structure='弧形幕墙、竖向金属压条。结构体系待核。',category='commercial'),
        Entry(604681806, 'hz-tall-xiaoshan-166-604681806',
              '新世界翡郦中心裙房（体量）', 'Feili podium (massing)', 15.7, None, None,
              feili.podium,
              '沿用外轮廓，扣除两栋塔楼后保留的低层商业部分。尚缺完整近照。',
              'Provisional lower wing with both tower footprints removed.',
              ['楼宇资料提到两座塔楼和裙房。原外轮廓包住两栋现存塔楼，不能作为第三栋高楼计算。'],
              ['低层裙房约 16 米，顶部、底商和公共通道有待实测。'],
              {}, [surface,lower], '不建立独立照明。', (72,33,206),independent=False,category='commercial'),
    ]


def jingang_entry(side):
    oid, code, rank, title, en, view = {
        'east': (581869891,341,113,'东南楼','SE wing',
                 '从农场望西，三栋中最左的宽楼，侧墙较深，冠部宽矩形框下有连续水平分层。'),
        'mid': (581869893,343,114,'中楼','Centre wing',
                '两栋宽楼中间为独立窄楼。能看到两侧暗缝、较窄的内框和透光的高窗分格。'),
        'west': (581869892,342,115,'西北楼','NW wing',
                 '三栋最右，前景挡住大象国际下部。冠部下压，浅色边框在右侧深色窄窗带内侧。'),
    }[side]
    return Entry(oid, f'hz-tall-xiaoshan-{code}-{oid}', '京港国际'+title, 'Jingang International '+en,
                 100,29,rank,lambda q: jingang.build(q,side),
                 f'京港国际{title}，立面由退入式窗带、浅色外框和深色屋顶屏组成。低区为四层商业配套。',
                 'One of three independent towers with deeply framed window bays, glazed caps and stone end piers.',
                 ['地上 29 层，1 至 4 层为配套商业，5 至 29 层为大开间。三栋建筑两边宽、中间窄。',
                  '东南端窄面有竖排京港国际字牌和暖色石材。三栋临街的长面为浅色矩形内框，冠部留出深色竖窗。'],
                 ['公开资料为约 100 米，非竣工测量。三栋按 29 层和相近的屋脊估高，原 120 米标签与楼宇资料冲突。',
                  '端墙字牌和入口用楼宇近照补充，拍摄日未标。三栋间底商的连通范围未核，体量限于三块独立轮廓。'],
                 {'farm-west':view},
                 ['https://www.jinggang-guoji.cn/', 'https://m.kan3721.com/show-1291.html',
                  'https://house.leju.com/hz/121410/xinxi/'],
                 '入口横灯、少量分散窗光。保留东南端字牌，顶部不加大面积泛光。',(135,15,162),
                 structure='深窗、石材端墙及玻璃顶屏。受力体系未核实。', category='commercial')
