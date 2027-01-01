"""Buildings beside the Benjing Avenue junction on the Minhe Road side."""
from . import baosheng, baoyi, tailong
from .evidence import Entry

BO = 'https://www.bao-yi.cn/index.html'
BO_STREET = 'https://www.baoyizhongxin.cn/index.html'
BO_SW = 'https://m.fang.com/esf/hz/3_265414031.html'
BOTH = 'https://ezhou.focus.cn/zixun/2c5c4dddb7b74b00.html'
BLOSSOM = 'https://www.focus.cn/a/1040029998_121484367'
BS_DETAIL = 'https://www.baoshengshiji.cn/index.html'
BS_STREET = 'https://www.baoshengdasha.cn/'
BS_COURT = 'https://hz.5i5j.com/sold/90865619.html'
TL = 'https://zjrb.zjol.com.cn/html/2018-06/21/content_3145614.htm'
OBLIQUE = 'https://hangzhou.zjol.com.cn/202609/t20260912_31906341.shtml'
PREVIOUS = 'https://hznews.hangzhou.com.cn/jingji/content/2025-08/14/content_9059910.htm'

# Observations refer to the uncropped camera file, not the web thumbnail.
SIGHT = ('江北视角取原图 4240 × 2832。以山水时代、博地 C、瑰郦及朝龙汇双塔等六处塔顶校准，'
         '参照点横向误差约 6 像素，纵向约 5 像素。远景只核对外廓、相对高度和可见分格。'
         '历史照片与未标拍摄日的近景用于补充细节，不能证明商户、招牌和灯光仍完全相同。')


def boee(tall):
    letter = 'B' if tall else 'A'
    height, levels = (180.,43) if tall else (100.,25)
    photos = {
        'minhe-north': '位于朝龙汇北塔左后，约 x=1958–2010，y=1365 一带的浅色楼体。平直檐口向右分段，黑色凹槽与宽、窄两组浅石竖梃分开。' if tall else
        '朝龙汇两层白色顶框之间的狭缝下半段，x 约 2034–2046，自 y 约 1441 起有低于两边的平屋檐、左侧深色竖带和密集横窗。仅此一段可见。'
    }
    if tall:
        photos['minhe-east'] = '望朝右后方可见高出白框屋顶的暗色长墙，转角深槽上方有红字，短翼高出相邻的较矮商业楼。'
    return Entry(
        baoyi.B if tall else baoyi.A,
        'hz-tall-xiaoshan-349-605026701' if tall else 'hz-tall-xiaoshan-350-605026702',
        f'保亿中心 {letter} 座', f'Boee Center Tower {letter}',
        height,levels,130 if tall else 131,lambda q: baoyi.build(q,letter.lower()),
        '市心北路西侧的保亿中心高塔，四翼错位。深色百叶藏在凹角处，窄端有双层一组的亮色挑檐。' if tall else
        '靠西侧的矮塔，沿院落展开。石材竖梃在转角处让开玻璃端窗，正面与商业翼相接。',
        'Tall staggered office tower with vented reveals, alternating end sills and a full-height lobby.' if tall else
        'Western office tower with an independent windmill plan behind the street wing.',
        [f'楼宇资料列 {letter} 座地上 {levels} 层，建筑高度约 {int(height)} 米。办公室标准层约 3.9 米，底部三层层高约 4.6 米，大堂净空约 12 米。',
         '四个臂端错位，深色通风带与外凸端窗分开。上部以浅色石材竖线分隔玻璃，较窄的一面为双层一组的着重分格。',
         '一期商业及另一座办公塔与主塔各有独立测绘轮廓。'],
        ['采用楼宇资料的建筑高度。没有竣工测绘，屋檐标高和冗余的近共线转折已按四翼校正。',
         SIGHT,
         '近照可见深石门套和旋转门。入口分格、灯带间距和设备百叶进深为估计。' if tall else
         '最近视线只露出十余像素宽。两座朝龙汇之后投影最靠前的低檐属于本楼，投影宽度覆盖整个缝隙，后侧宝盛 B 座不得据此重复核验。完整四翼、字牌方位及入口依其余角度复原，部分门扇沿用同项目做法。',
         '架空连廊的确切落位、构造和标高不明，暂不跨接两座楼。'],
        photos, [BO,BO_STREET,BO_SW,BOTH,*([OBLIQUE,PREVIOUS] if tall else [])],
        '部分办公窗和大堂暖光，窄端翼两层一道灯线，楼名字牌红色。时序非实测。',
        (154,15,258) if tall else (218,14,166),
        architect='gmp（据项目介绍），HBA 负责室内公共区域',
        structure='框架结构，单元式幕墙，背栓石材及中空 Low-E 玻璃。',
        additional={
            'baoyi-front':'从两塔之间向上看，四翼之间有高而窄的凹口，整段百叶较外墙深。',
            'baoyi-door':'浅色大门框两侧是竖直石柱，门厅中间为玻璃旋转门。',
            'baoyi-road':'高低两座楼各有错动的竖向玻璃窄面，后退一侧竖肋更宽。',
            'baoyi-back':'西南来向可比对两楼翼端的横档和深槽、浅石材分格与底商开间。',
            'baoyi-court':'内侧面有深色通风竖槽，底商与塔楼隔着内院。',
            'baoyi-night':'高塔临街侧有红色字牌，双层端窗间可见亮檐。较矮塔在院落的另一头，前后均有低矮商业体。'})


def boee_store(front):
    return Entry(
        baoyi.FRONT if front else baoyi.REAR, 'boee-retail-'+('north' if front else 'south'),
        '保亿中心'+('北侧' if front else '南侧')+'商业翼',
        'Boee Center '+('North' if front else 'South')+' Retail Wing',
        13.95,3,None,baoyi.retail,
        '沿用裙房自身的折角轮廓，保留塔楼及院落开口。立面待现场近照核验。',
        'Three-storey retail mass following its own concave footprint.',
        ['楼宇资料为两栋裙房，低区一至三层层高 4.6 米，内外高差 0.15 米。'],
        ['总高按三层及室内外高差估计。缺少有拍摄日期的近景，采用简化窗间柱和玻璃窗带。'],
        {},[BO,BOTH],'低亮度商铺窗光。',(157 if front else 9,19,94),
        independent=False,category='commercial')


def blossom():
    return Entry(
        baosheng.MAIN,'hz-xs-refined-406-605026698','宝盛世纪中心 A 座',
        'Blossom Century Center Tower A',150,40,132,baosheng.main,
        '民和路上的高塔。暖色石柱之间是三分玻璃窗，弧形蓝玻璃绕过两道深色风口。屋顶有独立的竖向格栅。',
        'Rounded blue glazing, paired vent belts and a recessed roof behind an illuminated slotted screen.',
        ['项目介绍列 A 座 150 米、40 层，低区 5 层为商业。主楼与另一塔和商铺分别建模。',
         '两侧宽墙各六个大开间，下部是通高石柱。浅色石材到达冠部后变成窄竖条，顶部有“宝盛股份”四字。',
         '弧形转角连续上升，两个设备层的暗带止于转角。'],
        ['选用分栋资料。原地图名称含酒店经营主体，轮廓本身位于高塔，按项目楼号命名。',
         SIGHT,'南北面窗扇和避难层按实景中可数的窗列定位，未核到准确层号。屋面检修设施被格栅遮挡，不外加高于檐口的楼块。'],
        {'minhe-north':'泰隆斜切屋冠下方、保亿高塔左边，x 约 1933–1957。可辨窄长的竖向窗列，顶层两角较亮，平檐明显低于两侧高楼。',
         'minhe-east':'望朝中心右侧边缘沿线露出一小段浅色竖向立面和亮色檐口。其上部低于右后侧带红字的保亿高塔，只用来核对相对位置。'},
        [BLOSSOM,BS_DETAIL,BS_STREET,BS_COURT,BOTH,OBLIQUE,PREVIOUS],
        '屋顶格栅有淡蓝紫色竖灯，办公窗和商业门厅分开照明，按历史夜景近似。',
        (143,14,222),structure='石材竖向构件与蓝灰玻璃围护。未取得主体结构图。',
        additional={'baosheng-east':'临街低角度，蓝色转角上方是连续冠部格栅，下方两道通风口由石柱分隔。',
                    'baosheng-back':'塔顶短竖条下置楼名。正面两道暗横带水平收口，另一座塔明显较矮。',
                    'baosheng-door':'主楼一层入口由整跨的深色门楣和玻璃挑棚标出。',
                    'baosheng-podium':'从后侧广场望向主楼，中央小窗有部分上悬开启，设备带和窗扇开合区分开。',
                    'baoyi-night':'保亿东南的高塔有浅蓝紫色灯光冠部，细密竖向灯条，靠下为暖色商业入口。'})


def sister():
    return Entry(
        baosheng.ANNEX,'blossom-century-b','宝盛世纪中心 B 座（体量）',
        'Blossom Century Center Tower B (massing)',100,28,None,baosheng.secondary,
        '窄面向街的西侧独立副塔。保留 28 层体量，立面待近照核验。',
        'Slender western tower following the separate mapped hotel footprint.',
        ['分栋资料记载 B 座 100 米、地上 28 层。单独轮廓完全包含在 605026699 的范围内。'],
        ['江北角度被前排高楼挡住。历史资料可辨尺度，尚无可单独确认的近期实拍，暂保留简化石材柱带。'],
        {},[BLOSSOM,BS_DETAIL,BOTH],'仅少量室内窗光。',(343,18,168))


def shops():
    return Entry(
        baosheng.BASE,'hz-tall-xiaoshan-348-605026699','宝盛世纪中心商业裙房',
        'Blossom Century Center Commercial Base',23,None,None,baosheng.podium,
        '扣除 A、B 座的实测轮廓，保留低区商业部分。',
        'Low commercial wings outside the independent office and apartment towers.',
        ['楼宇资料列 C、D 组成部分均高 23 米，分别为地上 4 层和 6 层。'],
        ['外围测绘面未区分低区内部界线和中庭，沿外缘概括商业窗带。屋面、内院和店面待实地核对。'],
        {},[BLOSSOM,BS_COURT],'无独立夜景光效。',(332,16,147),
        independent=False,category='commercial')


def bank():
    return Entry(
        tailong.BANK,'hz-xs-refined-416-605026697','泰隆银行大厦',
        'Tailong Bank Tower',tailong.HEIGHT,43,133,tailong.build,
        '奔竞大道路口的蓝灰玻璃高楼，楼角在上部逐渐切开形成三角折面。两道避难层为深色百叶。',
        'Glass tower at Benjing Avenue with spreading corner facets and two dark mechanical bands.',
        ['浙江日报报道主楼 197.65 米，地上 43 层，裙房 5 层，12、28 层为避难层。',
         '保亿和宝盛后方露出的玻璃塔有明显的上部斜棱和横向窗带。街面角度能看到靠上方的泰隆银行标识及成排风口。'],
        ['按建设资料记载的高度和层数建模，未经竣工测量。低区转角收分、各层层高、幕墙分缝及侧面文字尺寸为近似。',
         SIGHT,'实景中避难层水平暗带分段，斜角处亮度随反射而变。报道所配效果图只辅助理解被邻楼遮挡的下部折线。'],
        {'minhe-north':'x 约 1932–1973，y 约 1349。朝龙汇以左一座深蓝玻璃塔从宝盛及保亿后方露出。左侧深色面上收，右侧较浅，斜交界沿横窗逐层错开。'},
        [TL,BS_STREET,BS_DETAIL],'零星暖色室内窗和楼名亮起，不加轮廓灯。',(124,15,283),
        structure='横向玻璃幕墙与切角折面，主体结构形式待竣工资料核对。',
        additional={'baosheng-east':'画面左侧有上宽下窄的斜切折面，楼名位于切面上方。横向玻璃下可辨成排深色通风口。'})


def bank_annex():
    return Entry(
        tailong.ANNEX,'tailong-bank-base','泰隆银行大厦裙房',
        'Tailong Bank Annex',tailong.BASE,5,None,tailong.podium,
        '保留沿街的五层轮廓，主楼范围从裙房中完整扣除。',
        'Five-storey return outside the bank tower footprint.',
        ['工程报道记载五层裙房。地图边界包含主楼和弧形侧翼。'],
        ['层高未公布，约 24.6 米按首层和四层商业层高估计。仅保留测绘转折和简化竖肋。'],
        {},[TL],'无独立夜景灯带。',(351,24,108),
        independent=False,category='commercial')


def benjing_entries():
    return [boee(True),boee(False),boee_store(True),boee_store(False),
            blossom(),sister(),shops(),bank(),bank_annex()]
