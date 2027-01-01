"""Photographic observations along Yuelang Road and Shixin North Road."""
from .evidence import Entry
from . import itc, wangjing, zhizun, zuoyou

RENEWAL = 'https://www.gooood.cn/integrarted-renewal-of-yuelang-road-block-by-original-design.htm'
ITC = 'https://www.guiguguoji.cn/'


def guigu(east):
    wing = 'east' if east else 'west'
    return Entry(
        581869909 if east else 581869908,
        'hz-tall-xiaoshan-345-581869909' if east else 'hz-tall-xiaoshan-344-581869908',
        '归谷国际中心东南塔（宁成大厦）' if east else '归谷国际中心西北塔',
        'ITC Guigu International Center '+('SE (Ningcheng Tower)' if east else 'NW'),
        101, 22, 116 if east else 117, lambda q: itc.build(q, wing),
        '沿市心北路的深色幕墙外框向上延伸成镂空栏架。侧面宽幅银色板与退入式条窗交替布置。',
        'Recessed dark street elevation framed by a silver lintel with open slots. Broad side fins.',
        ['公开项目资料均记载地上 22 层、标准层高 4.2 米。',
         '有开口的檐框越过屋面。沿月朗路可见竖向金属板、分缝和间杂的深色窗扇。入口大门有浅色石材包边。'],
        ['按约 6.8 米首层、21 层标准层与屋面框架估算约 101 米。用农场向西照片中东南塔顶与相邻楼群的视高交叉核对，非实测竣工值。',
         '以相对方位区分两塔。东南侧宁成大厦名称来自对应地图点，未分配未经核对的商业编号。',
         '入口采用无拍摄日期的楼宇页面大厦入口近景辅助。门窗尺寸、楼顶检修带和内院侧遮挡区域近似。'],
        ({'yue-cross':'沿路望向东南方向，右侧远塔上方露出与天际线分离的细竖向开口，较宽竖板延伸至顶。',
          'farm-west':'大象国际与博亚时代之间露出深色正面、侧向密集浅色竖板和两端上挑的亮色边框。'}
         if east else
         {'yue-cross':'十字口右侧近景为西北塔。窄玻璃之间的银灰竖板约占一个开间的一半，个别深色百叶嵌于板间，临街入口见深褐收边。'}),
        [ITC, 'https://www.sohu.com/a/803959163_121484367', RENEWAL],
        '门厅点光、窗光与窄雨棚下照明。亮灯比例为示意。',
        (152 if east else 226, 15, 170), structure='楼宇资料称框架结构。外墙为玻璃和金属板。',
        additional={'yue-lights':'画面右下并列两座方形塔楼，市心北路侧深框有透空段，屋顶深色分块和中间检修分界可见。',
                    'yue-night':'东端回看十字口，左侧银色宽竖板间光线暗，低区有分散的室内灯光。'})


def dongfang(west):
    wing = 'nw' if west else 'se'
    return Entry(
        581869906 if west else 581869907, 'dongfang-zhizun-'+wing,
        '东方至尊国际中心'+('西北楼' if west else '东南楼'),
        'Dongfang Zhizun International Center '+wing.upper(), 75, None, None,
        lambda q: zhizun.build(q, wing),
        '月朗路南侧办公楼。深色窗带和浅铜色竖框从店铺上方起步，浅色屋面中部有矩形凹口。',
        'Recessed blue-green glazing, bronze vertical piers and a dark well within a light roof.',
        ['两座塔楼各自有完整顶板和内凹矩形设备区，塔间有明显的高度落差。',
         '沿月朗路有底商雨棚。竖框凸出窗面，角部折返，横梁较暗。'],
        ['保留各自地图标注的 75 米高度。1 幢有 21 层地址，2 幢有至 22 层的办公地址，未查得两幢竣工总层数和总高，按 22 道分格表现外立面。',
         '沿市心路相反方向的两个转角缺口按各自地图轮廓保留。店面分隔、屋面井内格栅和背街门厅为近似。'],
        ({'yue-wang':'左侧紧邻望朝中心的塔身沿街呈现深色凹格和浅色窄边，蓝绿色玻璃被粗竖框与横梁分隔。',
          'yue-west':'月相环后方，左侧近楼与望朝间的第二栋办公楼能看到连续竖向窗框和底铺。'}
         if west else
         {'yue-west':'月相环左侧近楼转角有深色金属外框，蓝绿玻璃有上下分段，细竖条突出于玻璃面。'}),
        ['https://www.openstreetmap.org/way/'+('581869906' if west else '581869907'),
         RENEWAL, 'https://www.sheto.gov.hk/filemanager/content/pdf/sc/SHETO-Hangzhou-Guide.pdf#page=8',
         'https://epaper.cs.com.cn/zgzqb/images/2023-08/30/B151/zqB15130.pdf#page=1'],
        '局部散点窗光和商铺雨棚下的照明，未复刻商户标识。',
        (240 if west else 128, 15, 139), structure='可见金属框和玻璃围护。未推断内部承重体系。',
        category='commercial', additional={
            'yue-lights':'月朗路下侧中间两栋塔，较浅屋面中部各有一道平行长边的矩形深井。两楼间的商业部分显著低于塔楼。',
            **({} if west else {'yue-junction':'俯视图近侧可见较厚的窗角、深色横梁和有明暗变化的分格玻璃，屋面有浅色外边。'})})


def zhenze(high):
    number, height, levels = (2, 149.55, 39) if high else (1, 99.35, 25)
    return Entry(
        581869904 if high else 581869903,
        'hz-tall-xiaoshan-004-581869904' if high else 'hz-tall-xiaoshan-086-581869903',
        f'振泽左右世界 {number} 幢', f'Zhenze Zuoyou World Tower {number}',
        height, levels, 118 if high else None, lambda q: zuoyou.build(q, high),
        '靠近十字路口的高塔。密集竖框逐层贯通，塔顶保留字牌与圆形停机坪标记。' if high else
        '临鸿宁路的长板式办公楼。楼前商业立面有成排的叉形支撑和退进的玻璃窗。',
        'The taller office tower with a circular rooftop marking and vertical metal blades.' if high else
        'Long office slab set back from a row of forked storefront piers.',
        [f'楼宇介绍中逐栋说明 {number} 幢为 {levels} 层、{height} 米。街区另有五层商业配套。',
         '近方形屋顶内部可见圆形外环、中心方框和 H 标记，朝东南能看到发亮的字牌。' if high else
         '平面狭长，深色屋顶服务区退入女儿墙内。沿街店铺上方成对立柱在较低处向内汇合。'],
        ['同一网页概览另列 36 层，采用正文分栋数据。高塔的 39 层与地图楼层标签一致，远处楼顶视线比例也支持两塔的高度差。',
         '两个塔楼保留原有轮廓和位置。街侧配套未独立绘入地图，根据同济总平、航拍和现场店铺推算各段轮廓，不额外计栋。',
         '仅还原照片中可见的圆形平台和标线，不推断实际运营。字牌简化为字形，不含标志图案。' if high else
         '屋面设备排列和叉形构件间距按照片估计。楼间有遮挡的连接部分暂不向高层延伸。'],
        ({'farm-west':'望朝中心左边、萧山农商银行之后的塔楼露出狭长的亮色竖向肋。靠近东南面的顶部有四字发光标记。',
          'yue-west':'临月相环右侧近楼的立面有浅色竖板和蓝灰窄窗，低区柱间可见沿街店面。'}
         if high else
         {'yue-shop':'从长桌前向西北看，右侧玻璃上方竖条向下逐对收拢，在一排亮灯商铺上方形成叉形构件，后面楼体可辨窄向窗格。',
          'yue-wang':'在望京的高墙前，右下角露出的较低楼体有成排的深框窗与突出墙面的浅色竖向构件。'}),
        ['https://www.zzzzbgsj.cn/', RENEWAL],
        '少量玻璃窗亮起，商业层保留暖色照明。'+('屋面保留低亮度标记点。' if high else ''),
        (109 if high else 25, 15, 237 if high else 185),
        structure='金属竖肋和玻璃围护。主体结构待核。', category='commercial',
        additional={'yue-lights':'自上往下看，北侧第二地块的高塔顶部有独立的 H 圆形平台，塔基外有较低的临街部分。'
                    if high else '高塔左边的屋面明显低一截，深色矩形屋面、两组设备和低层商业的退让清晰可见。'})


def yuelang_entries():
    return [
        Entry(581869902, 'hz-tall-xiaoshan-017-581869902',
              '港丽望京商务中心', 'Gangli Wangjing Business Center', 150, 40, 119,
              wangjing.build, '沿鸿宁路错开排列的办公楼群，竖梃在低层折成斜撑，雨棚下方有并列的两组玻璃入口。',
              'Two high runs of narrow silver blades, separated over a recessed link. Paired glazed doors below a sloping canopy.',
              ['楼宇介绍区分 A、B、C 三座，其中 B、C 均为 40 层，约 150 米。',
               '临盈丰路近方形塔与内侧长板楼高处有缝隙，临月朗路另有低层商铺。浅色密竖肋、顶字和两侧的折线雨棚可辨。',
               '月朗路一侧的长楼屋面有分隔带和两组突起的设施。街区总平在方形屋面标出圆形平台。'],
              ['一条 OSM 轮廓同时包含两段高区和一道窄连接段。按原折点分开塔身，统一登记一次，未将项目 A、B、C 编号强行绑定到单一高区。',
               '楼层及高度采用主楼数据，连接段及沿街商业约 19 米。临月朗路裙房按街区总平推算，后侧设施、屋面平台和窗扇位置未实测。',
               '并列入口和雨棚尺寸由楼宇页面中的近景辅助，页面未给拍摄日期。'],
              {'skp-south':'从 SKP 一侧沿市心北路看，望京在望朝左边。塔楼竖直浅框超过最上层玻璃，底部宽雨棚在转角上折，临街有连续低层。',
               'yue-wang':'朝望朝中心看，右手浅色楼体侧面密集的白色竖梃与玻璃形成深浅错落的窄条。后方楼体独立封顶。',
               'yue-shop':'沿长桌后方店铺远望，巷口另一侧退进玻璃外墙，竖肋在低层向外折出。'},
              ['https://www.gangliwangjing.cn/', 'https://www.sohu.com/a/210222188_513927',
               'https://www.ligangwangjing.cn/index.html', RENEWAL],
              '使用窄窗分区的明暗和雨棚下的低亮度筒灯。字牌按白天所见的浅色立体字表现。',
              (231, 16, 266), structure='竖肋玻璃幕墙和金属斜撑挑檐。内部结构未核实。', category='commercial',
              additional={'yue-lights':'航拍靠左端长条形屋面可见分隔、设备间及其下方的内侧天井，没有连续的等高实心体。'}),
        zhenze(False), zhenze(True),
        dongfang(True), dongfang(False),
        Entry(605026703, 'dongfang-zhizun-base',
              '东方至尊国际中心连接裙房（体量）', 'Dongfang Zhizun link (massing)',
              13.6, 3, None, zhizun.podium, '退在两座塔之间的低层商业部分。',
              'Low retail section between two separately mapped buildings.',
              ['月朗路实景可见两幢独立屋面及连接段。'], ['按三层估算，独立扣除两楼，未作精修计数。'],
              {}, [RENEWAL], '无独立夜景照明。', (195, 21, 132),
              independent=False, category='commercial'),
        guigu(False), guigu(True),
        Entry(605026704, 'hz-xs-refined-016-605026704',
              '归谷国际中心裙房（体量）', 'Guigu retail base (massing)', 14.8, 3, None,
              itc.podium, '两座归谷塔楼之间的商业裙房，扣除两栋塔楼各自的轮廓。',
              'Shared three-level retail footprint, clipped around both separate towers.',
              ['地图外轮廓包住两座独立办公楼。'], ['楼板高度和商铺间距属估算，未列作独立精修建筑。'],
              {}, [ITC, RENEWAL], '保留玻璃和非发光支撑。', (200, 17, 182),
              independent=False, category='commercial'),
    ]
