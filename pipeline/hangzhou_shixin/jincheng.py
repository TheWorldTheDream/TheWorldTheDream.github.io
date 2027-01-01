"""The crossroads of Jincheng Road and Shixin Middle Road, People's Square."""
from .evidence import Entry
from . import kaiyuan, lvdu

LVDU = 'https://m.sohu.com/a/753715594_121484367/'
PARK = 'https://m.thepaper.cn/newsDetail_forward_16118551'
COURT = 'https://hz.jiwu.com/loupan/667019.html'


def trade(west):
    wing = 'west' if west else 'east'
    return Entry(
        lvdu.WEST if west else lvdu.EAST, 'lvdu-world-trade-'+wing,
        '绿都世贸广场'+('西北楼' if west else '东南楼'),
        'Lüdu World Trade Plaza '+('Northwest' if west else 'Southeast'),
        lvdu.HEIGHT, 28, 127 if west else 128, lambda q: lvdu.build(q,wing),
        '人民广场南的青绿玻璃塔，临入口有金色竖排楼名，长翼朝金城路展开。' if west else
        '市心中路一侧的圆角塔，双筒挑出玻璃幕墙，弧形门廊朝向街角广场。',
        'Curved jade glazing, a tall stone sign pier and a stepped double drum above the entrance.' if west else
        'South wing along Shixin Road. Cylindrical roof structures over the curved shopfront.',
        ['楼宇资料记载地上 28 层。两座塔楼各有带圆弧转角的玻璃窗带和并排窄筒窗，面向同一处商业入口。',
         '金城路一侧连接长翼，两处绿色竖向玻璃带上有通透的矩形顶框。' if west else
         '临广场入口的低层石材立面呈内弧，外挑檐口下有落地圆柱和一段深色格栅。',
         '塔顶见两组带环形平台的竖筒，上部有钢格架横向相连。'],
        ['总高为估算。按三层临街商业约 15 米、上部可数窗带约 3.3 米一层、屋面约 98 米、钢构顶约 106 米，计细杆最高点约 114.5 米。未将房源标注的 3.8 米层高套用于住宅层。未查得竣工测量。',
         '保留 OSM 连体轮廓，以路口方位区别各栋。双筒、塔后采光带、后侧分间及平台栏杆尺寸按广场和街面视角近似。外立面细节辅以历史照片，不能确认所有招牌如今仍在。',
         '竖排楼名依入口石壁实际位置布置，西侧长翼的背立面用近似窗列。' if west else
         '内嵌的北侧局部轮廓 1010851635 与 1010851634 合并一次。连接两栋的弧形门廊只随东南楼加载，曲率和进深依两端测绘位置与入口照片估计。为避免远景双层屋顶，内嵌轮廓仅保留底商高度。'],
        {'ld-horse': '右侧塔楼有浅石材竖带、金色的“世贸广场”字样和一对细筒窗。右边转角弯成连续窗带，后方长翼露出较低的矩形框。' if west else
         '左侧塔楼横窗两边各有通高的青色玻璃带，靠弧形门廊的一侧有双窄凸窗，另一侧窗列绕过圆角。'},
        [LVDU, COURT, PARK], '低亮度分户窗灯与街面门厅照明。楼名字牌暖色，非实测灯光时序。',
        (136 if west else 210, 14, 175),
        structure='石材和玻璃围护，顶部可见金属构架。主体承重方式待结构文件核实。',
        additional={'ld-rise':'从人民广场向南，两塔的临街立面接近直角排列，北面是带两处凸出窗带的长翼。',
                    'ld-park':'开元名都以西的两翼，塔头有两组圆柱状构件和突出的平檐。镜头一侧的长翼可见外凸扇形窗和深槽。',
                    **({'ld-name':'主入口右侧石壁有绿都世贸广场六字，上方是格架及两支金属筒。'} if west else
                       {'ld-court':'自商场入口仰望，塔帽分为两支银色竖筒和挑空格架，下部为成组横向玻璃。',
                        'ld-arc':'两塔间有石材弯弧，外侧伸出多层深色百叶，低层为通高门廊。'})},
        parts=() if west else (1010851635,),
        part_heights={} if west else {1010851635: 17.94})


def hotel():
    filing = 'https://static.sse.com.cn/bond/bridge2/disclosure/announcement/c/202604/9c0e79_20260421_TSGS.pdf'
    report = 'https://static.sse.com.cn/bond/bridge2/disclosure/announcement/c/202609/9c0e79_20260930_YS26.pdf'
    return Entry(
        544319782, 'new-century-grand-hotel', '杭州开元名都大酒店',
        'New Century Grand Hotel Hangzhou', kaiyuan.HEIGHT, 45, 129, kaiyuan.build,
        '市心中路和金城路交会处。主楼正对弧形入口，深窗与石材竖框向上收进阶梯金冠。背面另有外挂观光电梯。',
        'A 218 m hotel with deeply set openings, a stepped gold lantern above a two-wing podium and a glazed rear lift shaft.',
        ['原设计院记录建筑高 218 米，地下 2 层。戴德梁行估价表列为钢混结构。',
         '初始估价报告 5.7 节的两张外观照可辨弧形门楣及双语店名、圆柱、红褐色裙房，以及后立面突出墙身的玻璃电梯井。招募说明书记载增加两部观光电梯。',
         '从人民广场方向观察，每面两端各 4 列窗，中段为 10 列连续竖肋，数排较暗的通风口集中在中段。金色塔冠逐级退进，顶部有细杆。'],
        ['按设计院采用 218 米。原设计院公开介绍为地上 44 层，开业报道用 47 层。本档按 2026 年估价报告地上编号至 45 层记录。说明书另记 45 层与屋面之间的夹层改造。窗排按可见立面计数，未把夹层推算为另外两整层窗。',
         '保留整个 544319782 的登记坐标。将塔身置于两翼之间的入口中轴，依据人民广场方向和高位照片核对，取消此前偏在西南端的方塔。无独立塔脚测量，进深和后墙附梯位置为估计。',
         '先查 4 月申报稿的现场估价附件，9 月版本复用同一组图，查勘区间不等同于某张照片的准确日期。屋冠细节和弧墙半径另据历史实拍和未标明拍摄日期的营业照片近似。'],
        {'kaiyuan-inspection':'估价对象 1 外观 1：两根圆柱上是向外鼓出的主入口门楣，后方凹弧裙楼上沿开连续横窗。外观 2：背面裙房有挑出墙面的石框，偏向一侧可见多层外置玻璃电梯。'},
        ['https://www.azut.cn/news/shownews.php?id=394','https://www.azut.cn/news/shownews.php?id=397',
         report+'#page=954',report+'#page=89',report+'#page=90',
         filing+'#page=920',filing+'#page=978','https://news.sina.cn/sa/2005-01-06/detail-ikknscsi5417920.d.html',
         'https://www.newcenturygrandhangzhou.cn/Contact.html'],
        '按暮色外景近似金冠分层泛光、门楣和分散客房灯。未还原节庆图案和实时入住情况。',
        (218,14,359),architect='浙江工业大学工程设计集团（单玉川、管棣伟、陈弘、王洁、李强、应义淼等）',
        structure='钢混结构，外墙为暖色石材窗框与玻璃，顶部阶梯形金色围护。',
        additional={'kaiyuan-side':'历史实拍可数出 4、10、4 的分组窗列，中段较高，有三排深色开口。塔冠下部可辨两片横向格栅，尖端有一支细杆。',
                    'kaiyuan-north':'酒店方塔居中，两翼伸向街角。裙房前部有连续凹弧，转角设圆形凸窗。',
                    'kaiyuan-gold':'暮色中金色塔顶逐层内收，设备带的暗窗与浅色竖框分开，低区有弧形门楣和两侧屋面。',
                    'ld-park':'主塔从街角商业裙房中部升起，人民广场方向可辨独立金冠、通风带和两翼。'},
        category='hotel')


def jincheng_entries():
    return [trade(True),trade(False),hotel()]
