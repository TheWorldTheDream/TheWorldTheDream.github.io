"""Model-to-source mapping. Ranks are stable keys, not a height ranking.

References are links to original sources, not bitmaps, traces or textures.
The same panorama can verify different facades only with separate, specific
observations. The dated photos are distinct from technical and design sources.
"""
from dataclasses import dataclass, field
import json
from pathlib import Path

from . import guili, regent, shanshui, skp
from .profiles import mapped, SOURCES

PHOTOS = json.loads(Path(__file__).with_name('photographs.json').read_text(encoding='utf-8'))
REGENT = 'https://hznews.hangzhou.com.cn/chengshi/content/2023-02/21/content_8475262_0.htm'
TIMES = 'https://www.sohu.com/a/1039948151_121484367'
GUILI = 'https://house.hangzhou.com.cn/content/2025-07/08/content_9034453.html'
SKP = 'https://www.sohu.com/a/791049630_99964967'
SITE = 'https://www.sina.cn/news/detail/5288609915079385.html'
PROGRESS = 'https://www.guandian.hk/article/20261206/10090647.html'


@dataclass(frozen=True)
class Entry:
    oid: int
    id: str
    name: str
    en: str
    height: float
    floors: object
    rank: int | None
    make: object
    description: str
    description_en: str
    facts: list
    assumptions: list
    photos: dict
    urls: list
    night: str
    focus: tuple
    architect: str | None = None
    structure: str | None = None
    additional: dict = field(default_factory=dict)
    parts: tuple = ()
    independent: bool = True
    category: str = 'skyscraper'
    status: str = 'existing'

    @property
    def keys(self):
        return tuple(map(str, (self.oid, *self.parts)))


def photo_list(data):
    return [dict(PHOTOS[key], observation=observation) for key, observation in data.items()]


def times(wing):
    apt = wing == 'A'
    label = '公寓塔' if apt else '办公塔'
    height = 248.9 if apt else 177.4
    return Entry(
        920617152 if apt else 920617153,
        'hz-tall-xiaoshan-002-920617152' if apt else 'hz-tall-xiaoshan-083-920617153',
        f'山水时代 {wing} 座', f'Shanshui Times Tower {wing}', height, 56 if apt else 43,
        102 if apt else 103, lambda q: shanshui.build(q, wing),
        f'钱江世纪城山水时代{label}。细密银色竖梃环绕玻璃幕墙，斜切屋冠和另一塔错落对望。',
        'The taller residential wing of Shanshui Times with a swept parapet.' if apt else
        'The lower office wing of Shanshui Times with an inclined roof screen.',
        ['两座塔楼共用三层商业裙房，分别对应两个独立 OSM 建筑部件。',
         '南侧仰视可辨连续银色竖梃、内凹玻璃窗扇和深色设备层。',
         '东南侧高塔屋冠略带弧线，向背面降低。高位可读“山水时代”。' if apt else
         '靠丽晶国际一侧的低塔檐口朝侧面倾斜，顶部可读“山水置业”。'],
        [f'采用项目资料的 {height} 米，与 OSM 的 {round(height)} 米相符。其他报道中的更高数值未作竣工实测依据。',
         '以临公园照片估计檐口高差、窗格模数和避难层位置。背面、屋面检修区和窗扇开启细节未经现场测绘。',
         '低区裙房保留独立登记，塔楼在裙顶以下收进基础。裙房立面不计入塔楼核验范围。'],
        {'farm-west': '萧山农场向西的远景中，靠近丽晶国际的一对高楼里，左侧较高塔的连续玻璃表皮和弧形高边可辨。'
         if apt else '同一视线下，低塔在高塔和丽晶国际之间，露出独立的斜檐和部分窄向竖梃。底层被前景遮挡。'},
        [TIMES, 'https://www.shanshuishidai.cn/', 'https://house.hangzhou.com.cn/content/2025-07/08/content_9034453.html'],
        '低强度窗灯和屋顶字牌单独控制。灯光开闭及色温近似，未复原节庆灯光脚本。',
        (204, 13, 379 if apt else 294),
        structure='可见铝合金竖梃和玻璃围护。内承重体系待工程资料核实。',
        additional={'times-park': '近公园视角右侧高楼：连续竖向浅色构件和顶部字牌，长边向后折低。'
                    if apt else '近公园视角中央偏左的楼体：竖梃密，左高右低斜檐和独立字牌清楚可见。'})


def guili_center(wing):
    north = wing == 'north'
    return Entry(
        1089987750 if north else 1089987749, 'guili-center-'+wing,
        '新世界瑰郦中心' + ('北塔' if north else '南塔'),
        'New World Guili Center '+wing.title()+' Tower',
        250, 59, 104 if north else 105, lambda q: guili.build(q, wing),
        '市心北路与利丰路交会处的曲面三角形双塔。松石色玻璃外的白色铝翼随视角开合。',
        'A bowed triangular tower with turquoise glazing and rotating aluminium fins at each bay.',
        ['浙江省建筑设计研究院说明两塔采用曲面三角形平面，白色铝合金装饰翼与通风窗结合。',
         '两塔各高 250 米，按现场报道采用 59 层。各自保留独立的地图中心和朝向。',
         '可见四道浅色设备带。设备带在通透转角前中断，各侧竖翼沿弧面改变朝向。'],
        ['按相对位置命名南、北塔，未将未核对方位的 T1、T2 编号强行分配。',
         '三条连续曲线由三个角点及九个中间测点拟合。窗扇数、避难层标高、屋面内收和灯光分布为近似。']
        + (['附属酒店 T3 仅随北塔建一次。依实景门框、两塔间距及原商业地块 way/604013273 限定范围，参考项目资料暂按 12 层。后侧、进深和屋面缺实测数据，不另计高楼。'] if north else []),
        {'farm-west': '画面左侧一对塔楼中靠右的一座。北塔高出住宅，设备带在背光中呈暗色，近乎平顶的屋冠有窄边。'
         if north else '画面最左侧的高塔。东侧玻璃上有另一塔的映影，横向设备带在拍摄视角下只覆盖部分宽度。',
         'paddy': '收割机上方右侧一座。转角连续绿玻璃、竖向白色铝肋、避难层留空。' if north else
         '收割机上方左侧一座。尖角处松石色玻璃与密集白色竖翼同时可辨，塔冠随平面转折。'},
        [GUILI, 'https://m.sohu.com/a/914003863_100203501/'],
        '白天亮边由材料高光和遮挡形成。夜间只模拟少量窗灯和大堂灯，不给整片幕墙加自发光。',
        (120, 12, 419), architect='浙江省建筑设计研究院',
        structure='曲面三角形平面，玻璃幕墙配通气扇和铝合金装饰翼。承重系统未推断。',
        additional={'guili-street': '路口方向可见两塔之间低矮的酒店体量，塔身四条浅色横带在转角前结束。',
                    'guili-side': '沿水渠仰视，三面玻璃的接缝细而连续，可见中间低层体量的深框檐口。',
                    'guili-blades': '同组近景显示转角为深色玻璃，白色金属片有显著进深，横向百叶与玻璃局部交接。'})


def skp_tower(wing):
    number, oid, note, cross, suffix = {
        'B': (106, 1444652622, '与 A 座商业连成一体，塔身有切角和宽横框，顶部仍覆盖蓝色爬架。',
              '左侧是切角的 B 塔，爬架下方仍有多层开敞结构，腰部连续条窗已局部安装。', '酒店塔'),
        'C': (107, 1444652621, '鸿宁路侧双办公楼中偏东的一座，短边圆转，下部为深色玻璃和断续竖梃。',
              '鸿宁路一侧看向建筑，双办公楼中紧邻切角 B 塔的一座，下部玻璃在约四成高度处终止。', '东办公塔'),
        'D': (108, 1444652620, '鸿宁路侧双办公楼中偏西的一座，短边圆转，上部开敞楼板与屋顶钢架轮廓可辨。',
              '双办公楼中靠近圆角 E 塔的一座，楼板与立柱在玻璃安装面以上清晰可分。', '西办公塔'),
        'E': (109, 1444652619, '与商场相对的独立圆角塔。分段玻璃横带之上仍露出楼板和顶部钢架。',
              '临街方向最靠西的独立高塔，圆角楼板和未封闭的顶部钢环可辨。', '瑞吉酒店所在塔'),
    }[wing]
    height, floors = skp.TOWERS[wing][:2]
    shots = {'skp-hongning': cross,
             'skp-intersection': '路口斜向观察，'+note}
    if wing == 'E':
        shots['skp-crown'] = '圆角塔下部已有数段层间银色横框，上部开敞楼层有红色临边防护，顶端仍见透空圆角钢构架。'
    if wing == 'B':
        shots['skp-service'] = '后场转角看见八边形酒店塔，蓝色爬架包住塔头，裙房高度明显低于完成设计。'
    return Entry(
        oid, 'hangzhou-skp-'+wing.lower(), f'杭州 SKP {wing} 座（在建）',
        f'Hangzhou SKP Tower {wing} (under construction)',
        height, floors, number, lambda q: skp.build(q, wing),
        f'杭州 SKP {suffix}，按 2026 年末施工实景建模。'+note,
        f'Tower {wing} at Hangzhou SKP, in the photographed construction state of late 2026.',
        [note, '工程总平面标明四栋高楼的相互位置。照片中已安装玻璃的下部楼层与仍裸露的上部框架分界明显。'],
        ['高度和层数为项目技术指标，施工现场顶部标高未实测。现场记录截至 2026 年末，幕墙后续施工会改变外观。',
         '玻璃分界、红色临边防护、柱距、核心筒与塔冠深度根据楼板分隔和照片比例估算。省略施工机械与临时塔吊。'],
        shots, [SKP, SITE, PROGRESS, 'https://cdn.keyland.com.cn/mnews/82402.html'],
        '保留施工态，未模拟交付后的酒店灯光或办公窗灯。', (215, 11, 358),
        structure='外露的楼板、周边柱、楼顶钢构以及局部玻璃幕墙。核心筒细部与受力体系未测绘。',
        status='under-construction')


def definitions():
    def podium(q):
        return shanshui.podium(q, [mapped(k, 120.243633, 30.24319) for k in (920617152, 920617153)])

    def mall(q):
        ring = SOURCES['1444652622']['ringE7']
        center = [sum(x)/len(ring)/1e7 for x in zip(*ring)]
        return skp.mall(q, mapped(1444652622, *center))

    return [
        Entry(581811453, 'hz-tall-xiaoshan-009-581811453',
              '丽晶国际', 'Regent International Center', 208, [39, 36], 101,
              regent.build,
              '两翼相接的 S 形高层，沿弧线退进的阳台、转角玻璃和两翼错落的屋顶组成连续轮廓。',
              'A continuous S-shaped complex with recessed balconies, curved glazing and stepped roof terraces.',
              ['保留原始 S 形平面主轴，连体两翼在上部逐级退台。',
               '近景可见阳台边梁、金属护栏、向内退进的窗扇和连续转角玻璃。',
               '内弯入口有宽台阶、双层门厅和深色出挑雨篷。'],
              ['地图标签为 180 米、38 层，采用现场报道的 208 米和项目资料中两翼 39/36 层。层数按对外主层计，不把室内夹层另建为阳台。',
               '遮帘、楼层高度分配、顶部检修构件和入口尺寸按实景比例估计。未模拟独立住户室内。'],
              {'regent-lobby': '正面可辨两侧逐层出挑的浅色板边、贯穿弯角的玻璃护栏以及阳台后方不同深度的窗扇。',
               'farm-west': '远景右侧相邻高塔背后可见转折的水平阳台、顶层多级后退轮廓。'},
              [REGENT, 'https://mqjwb.tidenews.com.cn/epaper/article/2013-05-24/2150513',
               'https://www.kan3721.com/newhouse/xinxi.php?itemid=724'],
              '夜景实拍可见隔层的连续浅色灯带和局部房间亮灯。实际户内亮灯数、灯色及亮度以稳定近似代替。',
              (204, 14, 363), structure='连体双翼，连续楼板、退进阳台与玻璃围护。未推断内部承重结构。',
              additional={'regent-evening': '夜景出现沿曲面连续的隔层横向灯光和零散室内光。',
                          'regent-river': '较低机位下两翼相连，转角玻璃和多级退台清晰。',
                          'regent-stairs': '大堂外侧可见宽台阶、深色雨棚、后退的门扇和两边石材挡墙。'}),
        times('A'), times('B'),
        Entry(581811454, 'hz-mega-xiaoshan-184-581811454', '山水时代商业裙房',
              'Shanshui Times Retail Podium', 18, 3, None, podium,
              '两座塔楼共用的三层裙房，按源轮廓和已知层数保留简化立面。',
              'Shared retail base with separate foundation openings for the two towers.',
              ['原有裙房测绘面内含两处独立的塔楼部件。'],
              ['门厅和商铺划分暂为程序化估算，缺少拍摄时间可核实的近景。'], {},
              ['https://www.shanshuishidai.cn/'], '暂用低亮度门厅照明。',
              (205, 22, 180), independent=False, category='commercial'),
        guili_center('north'), guili_center('south'),
        *(skp_tower(w) for w in 'BCDE'),
        Entry(1444652623, 'hz-mega-xiaoshan-027-1444652623',
              '杭州 SKP A 座商场（在建）', 'Hangzhou SKP Retail Podium (under construction)',
              45, 6, None, mall, '沿市心北路的商场施工段，已建楼板与后场围护高度不同。',
              'Retail construction, with early insulation on the service wing and incomplete floor plates.',
              ['商场主体与 B 塔共用地块。后场立面已见水平分隔、外保温及局部竖向起伏的试挂样板。'],
              ['45 米及地上六层为设计指标。主区按 12 月报道表现到第四层，局部后场墙体较高。各分段标高和样板位置未实测。'],
              {'skp-test': '场地一角外保温板覆盖大部分设备用房外墙，带状深色分缝明显。',
               'skp-service': '路口图中最外侧商场转角高度超过蓝色围护段，幕墙尚未完成。'},
              [PROGRESS, SKP, SITE], '施工状态，不添加商业灯带。', (208, 26, 337),
              independent=False, category='commercial', status='under-construction')
    ]
