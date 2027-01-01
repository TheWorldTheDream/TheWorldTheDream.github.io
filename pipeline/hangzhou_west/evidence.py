"""Field observations, source conflicts and dimensional controls, January 2027.

No image bytes are packaged. Photograph IDs index the inspected originals
in visual-review.json, never the content of a rendering or an upload date.
"""
import json
from pathlib import Path

from .geometry import CENTRES, GATE_Z, wgs
from .models import ASSETS
from . import efc, forecourt, rail, towers

REVIEW = json.loads(Path(__file__).with_name('visual-review.json').read_text())
PLAN = 'https://cdn.keyland.com.cn/news/75293.html'
PHASE_ONE = 'https://cdn.keyland.com.cn/news/73197.html'
SITE = 'https://hznews.hangzhou.com.cn/chengshi/content/2026-11/20/content_9374216.htm'
ARCH = 'https://m.thepaper.cn/newsDetail_forward_33218716'
STATION = 'https://www.archcollege.com/51704.html'
HALL = 'https://www.hzzx.gov.cn/cshz/content/2022-09/16/content_8354807.htm'
SOLAR = 'https://zjnews.zjol.com.cn/zjnews/hznews/202309/t20230919_26234211.shtml'
RISE = 'https://hznews.hangzhou.com.cn/chengshi/content/2021-06/30/content_7997985.htm'
DECK = 'https://zjnews.zjol.com.cn/zjnews/hznews/202104/t20210404_22341877.shtml'
EFC = 'https://www.sidd.com.cn/kongjianyanjie/518.html'
UAD = 'https://www.archina.com/index.php?a=show&g=works&id=12712&m=index'
FOSTER = 'https://www.credaward.com/project/245230/'
MZA = 'https://mza-us.com/work/hangzhou-efc/'
AMERICA = 'https://kknews.cc/zh-hk/design/jpk8ozl.html'
WEST = 'https://video-intl.alicdn.com/trust-center/ISO22301.pdf#page=1'
STOREYS = 'https://www.llinkslaw.com/news/projects-and-cases/1021'
AUSTRALIA = 'https://zjnews.zjol.com.cn/zjnews/hznews/202005/t20200515_11966221_ext.shtml'
T8_PROJECT = 'https://www.hangzhoueda.com/upfile/2022/06/20220621105906_208.pdf#page=5'
T8_LEVELS = 'https://m.fang.com/esf/hz/8_1012618765.html?source_page=13'
T8_LOFT = 'https://hz.zu.anjuke.com/fangyuan/4875683460361231'
T8_MARKETING = 'https://zzhz.zjol.com.cn/gsdt/201904/t20190428_10014084.shtml'
MALL = 'https://www.archina.com/index.php?a=show&g=works&id=15389&m=index'
FACADE = 'https://www.forcitis.com/en/case/s-f1fc53be-f7ce-435c-ad35-9e4418913848'
HEIGHT_URL = {'A': SITE, 'B': SITE, 'C': SITE, 'D': SITE, 'T6': UAD, 'T2': UAD,
              'T4': MZA, 'T5': AMERICA, 'T1': AMERICA, 'T3': AMERICA}
HOTEL = 'https://www.marriott.com/en-us/hotels/hghez-marriott-executive-apartments-hangzhou/photos/'

# All directions relative to true north, not screen positions.
FEATURES = {
    'station': [
        '白色双曲屋面在南北端抬起，东西两侧收腰，十字形采光顶沿云谷伸向站场。',
        '光伏板沿弧形边缘分区，中央为无光伏区。菱形支承网、玻璃天窗与铝屋面分别成面。',
        '两端檐下红色站名、悬挑雨篷、通高玻璃和下层出站口分层构造。'],
    'apron': [
        '落客路跨过站场，两侧设抬升匝道。站侧附楼分成四段，檐口悬挑，腰部由连廊相接。',
        '车道边缘、雨棚板、水平遮阳和柱列分开建模。'],
    'rail': [
        '站房下方保留中间云谷，南侧六座岛台和到发线、接触网柱沿站场布置。',
        '北侧五座预留站台只表达土建，不添加运营股道和列车。'],
    'gate': [
        '东西长 180 米，南北宽 60 米，高约 80 米，站房南侧向内收的非对称五边形洞口。',
        '屋面天井、连续孔壁、内折喉口以及弧形幕墙的边框为独立实形。'],
    'A': [
        '东北侧主塔高 320 米，地上 61 层，弧面随高度收分，下部外凸，上段向塔冠汇聚。',
        '约高 40 米、跨度 50 米的倒 U 形钢拱中间贯通。16 根主钢柱双向弯曲，南北两侧向鞍部汇合。',
        '浅色楼层边带、窄侧翼、圆弧转角和深色层间玻璃依次退进。'],
    'B': [
        '西北侧主塔高 300 米，规划地上 68 层。顶部为向内卷收的圆钝轮廓。',
        '幕墙至第 66 层，收口处保留钢肋与施工层。塔身曲面、肩部和顶部均与东侧主塔不同。'],
    'C': [
        '西南侧 213 米塔，49 层，内收腰身，两端加宽并切角。',
        '从西侧商业平台中独立拔起，深色竖梃与横向层带交错，角部竖肋加深。'],
    'D': [
        '东南侧 213 米塔，49 层。与东北侧 A 塔错开，侧翼外伸，中段明显收窄。',
        '底层对接东侧商业平台，连续幕墙外设竖肋及设备层横带。'],
    'plaza': [
        '云门前中央净空，两侧四层弧形退台环绕主塔和副塔。',
        '塔楼占地从平台扣除，边缘有悬挑板、连续栏板和采光口。'],
    'T6': [
        '84 号西地块的英国中心西座。标准层约 54 × 42 米，层高 4.2 米。',
        '长边有逐层外挑窗带与角部百叶。短边为三段式构图，中段透亮，边跨窗带较深。',
        '双层花园窗、约 10 米净高入口大堂、银色角柱、镂空楼冠和 EFC 字样。'],
    'T2': [
        '85 号东地块，景兴路东侧。与西座隔路相对，轴向随地块略偏。',
        '标准层约 54 × 42 米，层高 4.2 米，长边横向压条，侧面三跨，转角后退并嵌入百叶。',
        '地面门廊、双层花园窗、顶部设备屏和 EFC 字样。'],
    'T7': [
        '英国中心西侧、澳洲中心南楼，东西展开的薄板式公寓。',
        '南立面分成四个大区，五组浅色竖肋贯通至屋面。窗间有细密银灰横线，短边有竖向深色窄窗。'],
    'T8': [
        '澳洲中心北楼长边近南北向，垂直于南楼。面向创明路的西立面有银白层间压条、成对竖框和一列深色百叶。',
        '北端金属屏底部架空，中央竖槽在楼顶分叉。西向低层挑出，衔接弧形商业裙房。北端和退台依据历史实景。'],
    'T4': [
        '景兴路东侧、T2 西北侧的美国中心高座，标准平面长边为南北向。项目档案 182 米、42 层。',
        '深色玻璃角部有连续凹槽，水平遮阳带在角部提前终止，顶部灯栅比英国中心低。'],
    'T5': [
        '联创街一侧的美国中心矮座，横向布置，与 T4 由低层商业相接。设计资料高度 108 米。',
        '楼冠有暖色竖向灯栅，顶部层间横向边带。完整转角形式由设计方的历史实景补充。'],
    'T1': [
        '万创国际南楼在英国中心东侧。南立面深色分层玻璃、浅色窗帘、窗间横向挑板和双行浅色字牌可辨。',
        '面向运河的长边约 50 米，转角通高玻璃带比中段窗带更深，东侧接临街入口。'],
    'T3': [
        '万创国际北楼在同组南楼的西北方，与南楼有明显夹角。南面冠部也有双行字牌。',
        '约 56 米的长边中间是连续水平窗带，深色窄端转角和冠部金属屏与南楼呼应。'],
    'live': [
        '景兴路两侧商业体在首层断开，上层由直线门廊与弯曲的玻璃连廊接驳，桥下有两幅地面车道。',
        '西南角圆头白色悬挑和密排遮阳翼，东部内街、采光口、入口折板和跨街步行廊分开建模。',
        '东南角商铺沿源轮廓斜交街道。按幕墙顾问的实景资料复原两层金属折板、底层橱窗与东面立体字牌。',
        '西北商场对应 way/1449306779 内塔身以外的街面。按历史实景建模双曲线轮廓、密排竖片和转角屏。'],
}

VIEWS = {
    'station': {'station20258': '檐口两翼起伏，明亮十字采光带与两侧深色光伏区可辨，股道分置。',
                'zj052210': '从北侧看到站房前檐、檐下横向窗带与后方云门的相对高度。'},
    'rail': {'station202511': '平行高架股道、混凝土跨梁、横跨接触网和侧向防护栏清楚可见。',
             'station20258': '轨道展开进入站房，入站线与站房屋顶轴线相交。'},
    'apron': {'station20258': '站房西侧架空平台、站侧附楼与站场间有明显高差。',
              'zj05227': '南侧两端站场之上可辨横向高架和站侧建筑，中央被云门部分遮挡。'},
    'A': {'19': '从南侧看，右侧主塔双向弯曲的裸露拱冠、深色幕墙和浅色边带可辨。',
          'w05226': '近景可见拱脚两侧多道弯曲主钢柱、横向连杆和中间透空的合龙段。',
          'hz03180': '画面明确标出东面 A 塔，3 月塔冠尚在施工，用于对照后续形态。'},
    'B': {'19': '从南侧看画面左侧的 B 塔顶向内收拢，外层弧形钢构仍外露。',
          'hz03180': '带楼号的西侧 B 塔明显高于西南 C 塔，冠顶两角圆收，水平分层清楚。'},
    'C': {'hz03180': '西南侧 C 塔靠前，深色竖肋延伸到屋顶，侧面折进。', '19': '西侧副塔长边与北面的 B 塔错位，塔顶平直。'},
    'D': {'hz03180': '最右侧 D 塔外侧宽，内侧收腰，下部与东裙房相接。', '19': '副塔角部细竖向分格和上部设备带可辨。'},
    'gate': {'19': '门洞没有填充，尖部偏心，覆面沿洞口卷入，背后站房可从中间看到。',
             'hz03180': '银色立面明显低于四塔，门洞向下张开并折回，两侧内凹。'},
    'plaza': {'hz03180': '主塔和副塔之间的裙楼分层退进，两翼均有悬挑楼板。',
              'zj05227': '站前中间留空，弧形边带与两侧塔身交接。照片仍处于施工期。'},
    'T6': {'21': '花田方向近侧的深色西塔，短边三分、银白角柱、正面逐层明暗带及顶端字样清楚。',
           '28': '夜景从北侧看可见高座的竖向暖色冠灯，横向细灯带与零散窗光。'},
    'T2': {'21': '位于 T6 东侧的同高塔楼，短边中央长窗、凹角和横向窗带可辨。',
           '22': '从东北看，画面左侧高座的冠框、退进短边与美国中心的高度关系可辨。'},
    'T7': {'20': '浅色公寓的五组竖向分隔、四排宽窗和略高于檐口的竖肋清楚可见。',
           '21': '与两座英国中心和奥克斯塔同时入镜，可见窄端墙和宽长边比例。',
           '22': '用长焦画面中英国中心和奥克斯高楼的相对高度约束公寓高度。'},
    'T8': {'b2Winter': '站口右上方近处的西面外墙，原图横坐标约 3290 至 4095 像素。可见分层银边、深色窗扇和竖框之间逐层重复的六片横向百叶。',
           'b2Autumn': '另一机位原图横坐标约 4040 像素起可辨同一西北角、开窗、浅色凸竖框和百叶。画面偏左的另一座楼冠属于后方楼栋。'},
    'T4': {'28': '前方美国中心高座的低矮亮冠与 LEGEND、EFC 发光字样清楚，背后是更高的 T6。',
           '22': '日景可见窄面转角、较低的楼顶和后侧英国中心之间的错位。'},
    'T5': {'28': '画面左下边缘，T4 前方矮座的冠部竖灯、局部发光字和最上方两条横带可见，下方有遮挡。',
           '22': '与夜景交叉核对矮座顶部所在位置。远景被前方住房遮住，不用于细部分格测量。'},
    'T1': {'21': '原图右侧、英国中心东塔外缘旁，可读万豪字牌的一部分及顶层横向窗带。屋顶右缘约在 (1840,845)。',
           'efcSouth': '右侧前排楼顶约 (2965,727)，可见两行白字、阳面深蓝玻璃、横挑板、逐间分隔的浅色帘幕和窄侧面。'},
    'T3': {'efcSouth': '南楼右后方约 (3070,725) 可见第二处白色双行字、屋面浅色收边和较暗的立面。下半部被前楼遮挡。',
           '21': '从反侧核对，两座英国中心之间仅露出北楼的深色西端上角及数层窗带，约 (1545,887)。不把后方浅色住宅算作本楼。'},
    'live': {'14': '欧洲中心外场活动对面的 EFC 商业界面，能看到深色玻璃、挑出檐口和浅色裙边。仅核对街面。',
             '15': '外街近景可见商铺玻璃分缝、外挑玻璃雨篷和斜向支臂。仅辅助核对商业界面，不据此推定桥梁构造。'}
}

def plan_footprint(key):
    """Measured from the dimensioned site plan, registered to Cloud Gate.

    The OSM extract contains a land-use parcel, no separate building ways
    for these four towers. Never convert that parcel to a building ID.
    """
    if key not in CENTRES:
        raise ValueError(key)
    dx, dz = CENTRES[key]
    ring = towers.plan(key, 0., 6, 3) if key in 'AB' else forecourt.flank_plan(key)
    coords = [wgs(x+dx, z+dz+GATE_Z) for x, z in ring]
    if coords[-1] != coords[0]:
        coords.append(coords[0])
    if key == 'C':
        coords.reverse()
    # Local +z is south, while GeoJSON's second axis points north.
    return dict(type='Polygon', coordinates=[list(reversed(coords))])


def registration(key):
    if key in CENTRES:
        return dict(sourceType='dimensioned-site-plan', sourcePartId=f'YH-18-F09/{key}',
                    sourceUrl=PLAN, osmLanduseParcel='way/1070123397',
                    sourceFootprint=plan_footprint(key),
                    alignment='按图上云门 180 × 60 米长宽定标，图纸比例约 5.34 像素/米。取云门北边及西站中轴配准，'
                              '向东轴转角 4.34°。四塔只使用分栋轮廓，未挖去整宗地。',
                    footprintAccuracy='图纸量读与配准有米级误差，圆角及柱网非实测。')
    if key == 'rail':
        return dict(sourceType='osm-centrelines', supportedBy='way/1006124833',
                    trackWayIds=[f'way/{i}' for i in rail.TRACKS],
                    alignment='沿实际轨道线展开，保留南北站场差异。')
    if key == 'plaza':
        return dict(sourceType='dimensioned-site-plan', sourcePartId='YH-18-F09/podium',
                    sourceUrl=PLAN, alignment='按四座塔楼及南侧云门地面轮廓相互扣除。')
    source = [('relation/' if i == 20827685 else 'way/')+str(i) for i in ASSETS[key].osm]
    record = dict(sourceType='osm', sourceIds=source)
    if key == 'station':
        record.update(associatedParts=['relation/14434013', 'relation/14434014', 'way/1084383944',
                                       'way/1084383945', 'way/1084433403'],
                      alignment='以站场两侧边线间的云谷定中心。只替换输入清单中存在的两个地上部分，保留地下站。')
    if key in efc.SITES:
        record.update(axisDegrees=efc.SITES[key][2],
                      alignment='采用源建筑最小外接矩形的中心和长边方向，按项目分栋图辨认楼号。' if key != 'live'
                      else '按景兴路两幅车道拆开首层，独立塔楼从裙楼扣除。北楼保留单独的塔身。')
    return record


def design(key):
    if key in ('station', 'rail', 'apron'):
        return (
            [STATION, HALL, RISE, DECK, SOLAR],
            '站房大跨钢屋盖与高架站台分层。高架路桥和站侧悬挑楼板独立支承。',
            '站名字为红色，十字天窗冷白，檐下灯暖白。屋面光伏及承重构件不自发光。',
            ['屋面与站场尺度按设计剖面、公开尺寸和轨道线复核。7540 块光伏组件的排布与接缝为近似表达。',
             '桥面和落客层以站区统一标高为准，站外纵坡和墩位为可视化插值。预留站场未推断行车线路。',
             '只表达可见外壳和贯通空间，不包含完整室内、信号系统或运营调度。'])
    if key in (*CENTRES, 'gate', 'plaza'):
        return (
            [PLAN, PHASE_ONE, SITE, ARCH],
            '主塔呈双曲收分，塔冠为弯曲钢构。' if key in 'AB' else
            '裙楼水平叠板与主体幕墙分离。云门洞口形成连续曲面，侧塔的底层与平台分离。',
            '按在建状态关闭塔身整面自发光，只保留已建站房及公共通道的局部照明。',
            ['采用 2026 年施工照片，并参考 11 月披露的幕墙进度。塔冠为施工期表达，未展示吊机和临时安全网。',
             '结构进深、竖框分缝、基座和塔冠构件截面为照片及总图推算。'
             '南广场仅绘制与主体相接的固定结构，未核实的绿化及店铺未补造。'])
    identity = {
        'T6': '认证文件载明 West Tower T6，故保留旧西座入口。OSM 西座 232 米、47 层和北面 T6 名称与设计资料不符。',
        'T2': '设计方将东侧 2 号楼与西侧 6 号楼列为同组。标准层按设计方对外尺寸复位，略大于 OSM 外接矩形。',
        'T7': '采用浙江在线对 T7 的 43 层记录，保留 OSM 的 44 层冲突。175.5 米为照片相对标高估算，不作已确认高度。',
        'T8': '两份明确标注 T8 的房源资料均为 33 层，与实景窗带相符。OSM 记录 44 层，保留冲突。'
              '按 MZA 公寓项目说明估算约 150 米，未见直接标出 T8 竣工高度的图纸。',
        'T4': '该南北向体块在 OSM 中名为 T6。按分栋图修正，采用 MZA 的 182 米和 42 层，报道常用 180 米。',
        'T5': '采用项目资料的 108 米，25 层按窗带和标准层高估计。近期视图仅见冠部局部，其他细部参考设计方历史照片。',
        'T1': 'MZA 项目说明列出两幢 100 米公寓，采用其发布的整米数。楼号依分栋图，26 层依源轮廓标签。字牌按南向照片简化为自制立体字。',
        'T3': 'MZA 项目说明列出两幢 100 米公寓，采用其发布的整米数。26 层依源轮廓标签。近期照片只辨认冠部和端面，主要窗带参考幕墙顾问的同组实景。',
        'live': '连续商业关系包含上方连廊，不能从首层填满。各铺位、台阶及设备房为视觉推算，地面以下空间未开挖。'}
    sources = [EFC, UAD, FACADE, FOSTER]
    if key in ['T6', 'T2']:
        sources.extend([WEST, STOREYS])
    if key in ['T4', 'T5', 'T1', 'T3', 'live']:
        sources.extend([MZA, AMERICA])
    if key in ('T1', 'T3'):
        return (sources+[HOTEL, ARCH], '高层公寓楼板外侧为横向金属挑板及玻璃幕墙，端部收分为窄边玻璃。内部受力体系未实测。',
                '大堂暖光、分户窗光及双行标识。以项目夜景图为构造补充，分户亮灯与色温均为示意。',
                [identity[key], '两张照片从西南、东南分别观察。楼号和位置按总平面复核，不以酒店名称推断经营范围。'
                 '酒店与幕墙顾问的未定年照片只作辅助。遮挡处的窗间距、雨篷弧度、入口位置和机房布置依可见比例推算。'])
    if key == 'T8':
        return (sources+[MZA, AMERICA, T8_PROJECT, T8_MARKETING, T8_LEVELS, T8_LOFT],
                '板式公寓，层间金属遮边及玻璃幕墙，北端金属包板下有外露支承。内部结构未经图纸证实。',
                '北端竖槽暖光，屋顶西侧有 EFC 字牌、暖色顶带和收边。仅据早期夜景表达，当前启用情况及亮窗分布未核实。',
                [identity[key], '两次近期拍摄分别核实西侧窗格及百叶。北端、楼顶和基座以项目历史照片补足。'
                 '东面和南面部分被遮挡，分格延续西面模数。出入口、设备、百叶深度和挑出尺寸为比例推算。'])
    if key == 'live':
        sources.append(MALL)
    if key == 'T7':
        sources.append(AUSTRALIA)
    return (
        sources, '核心筒与周边柱支撑楼板，外覆分层玻璃和金属遮阳构件。' if key != 'live'
        else '跨街钢梁、独立柱、上部玻璃廊道和退台商业外壳。',
        '暖白楼冠、局部水平灯带和分组办公窗按照片层次表达。亮窗分布为固定种子示意，不采集租户信息。',
        [identity[key], '设计方的早期照片与线图只作构造补充。转角半径、机电构件与分缝依照可见比例估算。'])


def audit(key):
    item = ASSETS[key]
    refs, structure, lighting, notes = design(key)
    result = dict(
        officialName=item.cn, officialNameEn=item.en, floors=item.floors,
        architecturalHeightM=item.height, structuralSystem=structure,
        keyFeaturesVerified=FEATURES[key], modelAssumptions=notes,
        nightLighting={'signature': lighting, 'supportedModes': ['daily', 'asian_games', 'golden_gala', 'cyber_pulse']},
        referenceSources=refs, siteRegistration=registration(key),
        geographicAttribution='© OpenStreetMap contributors, ODbL 1.0. https://www.openstreetmap.org/copyright',
        photoReviewDate=REVIEW['photoReviewDate'], recentPhotoVerified=True,
        photoReviewedSha256=REVIEW['reviewedModels'][key],
        photoReferences=[dict(REVIEW['references'][ident], observation=obs)
                         for ident, obs in VIEWS[key].items()])
    if key in HEIGHT_URL:
        result.update(heightSource=HEIGHT_URL[key], heightStatus='documented')
    if key == 'T7':
        result.update(heightStatus='inferred', heightEstimateMethod='2025-03-23 的长焦照片以 220 米双塔和 273.8 米奥克斯为基准，'
                      '按建筑中心相对距离估算屋顶，结合地上 43 层复核，约 175 米。未取得施工图标高。')
    if key == 'T8':
        result.update(heightStatus='inferred', heightSource=AMERICA,
                      heightEstimateMethod='MZA 列出一座 150 米及两座 100 米公寓。两座较低公寓在东侧，'
                      '北楼按 33 层与约 4.4 米的窗带间距复核。未将估计高度列入确定排名。')
        result['photoMatch'] = {
            'method': '以创景路站 B2 出入口朝向和门前距离估计机位。用后方办公楼西北角、西南角及 EXIF 等效焦距估算'
                      '水平朝向，独立预测前方 T8 西北角。按等比缩放至 1280×960 的照片量读，横坐标原点在左。'
                      '未校正镜头畸变与俯仰。控制点误差约 10 至 13 像素，只用于辨认，不能据此推断定位精度。',
            'entrance': 'way/1308123596', 'control': 'way/1451294430', 'footprint': 'way/1527147976',
            'originWgs84': [119.995258, 30.282472], 'metresPerDegree': [96200, 110864],
            'controlEastSouthM': [[48.27, -264.34], [60.93, -215.03]],
            'northwestEastSouthM': [21.94, -144.58],
            'views': [
                dict(reference='b2Winter', cameraEastSouthM=[-134.5,18.6], equivalentFocalLengthMm=27,
                     controlPx=[834,940], predictedPx=1028.6, observedPx=1028),
                dict(reference='b2Autumn', cameraEastSouthM=[-134.5,18.0], equivalentFocalLengthMm=24,
                     controlPx=[891,993], predictedPx=1076.5, observedPx=1078)],
            'limitations': '两张照片的地理标签与实拍站口位置不一致，均以画面 B2 编号和站亭轮廓为准。'}
    if key in ('T8', 'live'):
        result['historicalReferences'] = [{
            'descriptionUrl': FOSTER,
            'imageUrl': 'https://www.credaward.com/wp-content/uploads/2022/01/2189_FP749353_indesign.jpg',
            'imageSha256': 'e7b0f1d2186aae3de3f0d33a04f522081177ff04291c4b3b0a8e52c0ee5b8154',
            'observation': '西北侧夜景照片。北端竖槽在冠部分叉；西立面底部约八层突出，转角商业竖片有波形蓝光。',
            'dateEvidence': '早期项目资料。文件修改时间为 2020 年，实际拍摄日未知，仅作历史参考。'}]
    if key in ('T1', 'T3'):
        result['photoMatch'] = {
            'method': '按实拍原图左上角为像素原点。以英国中心双塔、美国中心高座及奥克斯楼冠为参照，'
                      '对照两组不同视向的投影和分栋总平面。透视配准只作辨识，非测绘。',
            'footprint': 'way/'+str(item.osm[0]),
            'southImageSizePx': [3840, 2160],
            'southwestImageSizePx': [2000, 1333],
            'occlusion': '东塔遮挡大部分西南立面。' if key == 'T1' else '南楼和外侧住宅挡住大部分立面。'}
    return result
