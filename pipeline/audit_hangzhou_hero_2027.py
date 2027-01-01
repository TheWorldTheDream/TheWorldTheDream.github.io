#!/usr/bin/env python3
"""Write five independently reviewed architectural dossiers and precise registry merge patch."""
from __future__ import annotations
from pathlib import Path
import argparse, json, hashlib, struct, datetime
from sync_building_provenance import inspect_glb_provenance
from build_hangzhou_hero_2027 import ROOT,RAW,WORK,load,save

REVIEW='2027-01-01'
LOTUS='https://photo.zjol.com.cn/rd/202607/t20260726_31809476.shtml'
LOTUS_ENTRY='https://hznews.hangzhou.com.cn/chengshi/content/2025-03/26/content_8959879_0.htm'
LOTUS_CYCLE='https://www.dskb.cn/articles/2025-06-15/mkrGJAY7sV6'
LOTUS_TRACK='https://tidenews.com.cn/news.html?id=3596132'
FLOWER='https://pic.hangzhou.com.cn/hzyx/content/content_9072256.html'
GATE='https://zzhz.zjol.com.cn/ycpd/zhwgrym/202605/t20260529_31691544.shtml'
EXPO='https://hznews.hangzhou.com.cn/jingji/content/2026-06/30/content_9247182.htm'
BUTTERFLY='https://hzdaily.hangzhou.com.cn/hzrb/2026/06/24/article_detail_1_20260624A089.html'
TENNIS='https://apiv4.cst123.cn/cst/news/shareDetail?id=1290000488929951744'
QUAL='https://www.dskb.cn/articles/2025-09-16/k_l2ZezfLaJ'


def photo(file,page,author,date,proof,obs,view,interval=None,*,camera='external-camera'):
    # Direct inspection of individually cached actual images. No image bytes
    # or derived texture enters a model or distributable region directory.
    f=WORK/'photos'/file
    urls={}
    source_map=WORK/'recent-press-urls.json'
    if source_map.exists():
        for item in load(source_map):
            k,i,u=item;urls[f'{k}-actual-{i}.jpg']=u
    for path in WORK.glob('*-imgs.json'):
        for r in load(path):urls[r['file']]=r['url']
    if file.startswith('lotus-review-'):
        directory=RAW/'binjiang/lotus-review'
        page_index,image_index=file.removeprefix('lotus-review-').split('.')[0].split('-')
        f=directory/f'ref{page_index}-{image_index}.jpg'
        if f.exists():
            urls[file]=load(directory/f'page{page_index}.json')[int(image_index)]
    image_url=urls.get(file);digest=hashlib.sha256(f.read_bytes()).hexdigest() if f.exists() else None
    # Fresh clones intentionally omit external research images. Existing
    # region dossiers preserve their independently verified source and digest.
    if not image_url or not digest:
        for region in ('xiaoshan','binjiang'):
            for id in ('hangzhou-gate','olympic-big-lotus','olympic-small-lotus','olympic-butterfly-arena','hangzhou-intl-expo'):
                dossier=ROOT/region/'building'/f'{id}.json'
                if not dossier.exists():continue
                for ref in load(dossier).get('architecturalAudit',{}).get('photoReferences',[]):
                    if ref.get('title')==file:
                        image_url=image_url or ref.get('imageUrl');digest=digest or ref.get('imageSha256')
    if not image_url or not digest:raise ValueError(f'Research photo {file} is missing. Restore the source metadata or cached research image.')
    d={'title':file,'descriptionUrl':page,'imageUrl':image_url, 'artistHtml':author,
       'sourceType':'camera-photo','viewType':camera,
       'license':'原版权方保留；公开照片仅供建筑事实核对，不随资产分发。',
       'usage':'独立实图核查，无图像像素进入模型、贴图或分发资产。',
       'captureDate':date,'dateEvidence':proof,'observation':obs,
       'viewHeightEvidence':view,'imageSha256':digest}
    if date is None:d.pop('captureDate')
    if interval:d['captureDateRange']=interval
    return d

lotus_entry=photo('lotus-review-4-3.jpg',LOTUS_ENTRY,'都市快报 记者 夏阳','2025-03-25',
  '次日赛事报道记录中国对澳大利亚的世预赛当日。图中身穿中国队球衣的球迷在主体育场入口外集结，与正文赛事及到场场景相符。',
  '广场浅灰铺装按板块分缝，球迷后方可见金属瓣尖向下收拢，入口玻璃退入两瓣之间，瓣顶嵌灰色次瓣。',
  '广场人群中平视，未提供机位高度。',camera='ground')
lotus_cycle=photo('lotus-review-0-8.jpg',LOTUS_CYCLE,'橙柿互动·都市快报 记者殷佩琴，未列单图摄影者','2025-06-15',
  '文中注明6月15日桥上·小布嘉年华和下午绕圈赛路线。照片前景为当届围挡、湿地面及经过的骑行队员。',
  '从场馆群外侧看主体育场，宽白瓣上缘起伏较缓，邻瓣之间上部为深灰色收尖嵌片，下部为通透开口。',
  '地面赛道旁拍摄，离地高度未公布。',camera='ground')
lotus_race=photo('lotus-review-10-3.jpg',LOTUS_TRACK,'潮新闻，图源赛事组委会','2026-10',
  '照片中的莲奥杯赛事围挡和正在弯道比赛的运动员与报道所列10月24日至25日公开赛一致。组委会未区分两天的单张照片。',
  '红色环形跑道，蓝色分区座椅中混有玫红色，层间分设走道。向江一端的上两层看台留有开口，露出背后钢桁架。',
  '内场跑道边，具体高度未公布。',['2026-10-24','2026-10-25'],camera='interior')
lotus_start=photo('lotus-review-10-1.jpg',LOTUS_TRACK,'潮新闻，图源赛事组委会','2026-10',
  '报道所列10月24日至25日公开赛起跑现场，图中可辨别莲奥杯赛事标志、起跑器、道次牌和参赛选手。',
  '三层看台向内收阶，浅灰色交通梯分隔座席区，悬挂屏位于端部上层看台以上，屋面下方可见钢腹杆。',
  '内场起跑线旁，具体高度未公布。',['2026-10-24','2026-10-25'],camera='interior')
lotus=photo('lotus2026-actual-0.jpg',LOTUS,'记者 董旭明 摄','2026-07',
  '浙江在线摄影报道刊发于2026-07-26，配图由记者董旭明摄、与本月新获评4A级景区的新闻场景同期，照片上传路径为202607。照片不含EXIF，未公布具体拍摄日。',
  '高位黄昏同帧清楚看到大莲花外圈宽大白色花瓣、开敞椭圆内场和白色泛光；小莲花近景封闭旋转屋面形成八瓣中心螺旋；化蝶双馆位于画面右后景。',
  '高位俯瞰，未公布相机离地高度或飞行参数。',['2026-07-01','2026-07-26'])
flower3=photo('sunflower2025-3.jpg',FLOWER,'潮新闻记者 俞刘东 摄','2025-08-29',
  '新闻正文明确记者8月29日到博奥路与奔竞大道交叉口东南侧实地拍摄；每图分别注明潮新闻记者俞刘东摄，次日发布。',
  '花海后方双塔深蓝玻璃、连续竖向分格、柔和弧顶；相邻国博上盖楼体的波浪形金属屋面与深色玻璃横窗明确可见。','地面花海视角，拍摄机位高度未测。')
flower8=photo('sunflower2025-8.jpg',FLOWER,'潮新闻记者 俞刘东 摄','2025-08-29',
  '采访正文明确2025-08-29实地，图片逐张署记者俞刘东。',
  '高位宽景同框定位双塔与国博一期多段长廊及上盖物业弧形高冠，确认各实体之间的空间关系与色调。','高位或地面远视，实际AGL未公布。')
gate9=photo('gate2026-actual-9.jpg',GATE,'住在杭州网 记者 詹慧雯','2026-05',
  '2026-05-29新闻明确系记者当期实地调查，实拍双塔附近商业外立面仍在施工；照片路径202605，未公布拍摄日。',
  '临街高层双塔呈圆润顶部及连续深蓝玻璃，裙房可见曲线屋顶钢架和玻璃幕墙工事。','地面近景，AGL未测。',['2026-05-01','2026-05-29'])
gate3=photo('gate2026-actual-3.jpg',GATE,'住在杭州网 记者 詹慧雯','2026-05',
  '2026-05-29同期现场实探，稿件逐图说明商场的在建状态；图片目录202605，无具体拍摄日。',
  'AURA街面白色菱形表皮与背后的圆润玻璃塔身；实际临街尺度及金属几何。','地面现场视图，AGL未测。',['2026-05-01','2026-05-29'])
gate5=photo('gate2026-actual-5.jpg',GATE,'住在杭州网 记者 詹慧雯','2026-05',
  '同一2026-05-29实地调查稿件，内场二期裙房局部尚未完成幕墙和结构。',
  '混凝土梁柱及部分裸露框架、已安装的局部钢结构雨棚；竣工细部不可由该照片推断。','地面现场，AGL未测。',['2026-05-01','2026-05-29'])
expo2=photo('expo2026-2.jpg',EXPO,'杭州日报 记者 金华珊 文/摄','2026-06',
  '2026-06-30首场一期二期合体办展报道，明确活动2026-06-24至26日、摄影记者金华珊从空中连廊现场远眺一期；未识别单日。',
  '清晰记录一期多个高层上盖物业连续白色层间飘带、深色条窗，单侧向上翘曲弧形屋面和前方平台间的高位连接关系。','连廊高位实摄，相机AGL未测。',['2026-06-24','2026-06-26'])
small26=photo('smallopen2026-0.jpg',TENNIS,'记者 楼蕲；图片来源杭州网球公开赛报道，未标单图摄影者','2026-09-29',
  '2026-09-29晚杭州网球公开赛男单决赛同期报道，2026-09-30上传，照片记录该晚闭幕比赛场景及封闭旋转屋面。',
  '从上层坐席看闭合的大面积八瓣螺旋网架屋面；环形球场灯带、中心蓝色硬地场、连续看台。','室内看台高位，AGL未测。')
small25=photo('smallopen2025-2.jpg',QUAL,'橙柿互动 / 杭州网球公开赛，单图摄影者未单列','2025-09-16',
  '文字明确9月16日下午资格赛现场，同篇图片呈现该届赛事中央球场。',
  '场内蓝色硬地及下层蓝色、上层红色座椅；顶部大型网架与旋转屋面，确认内部色彩和结构。','室内看台视角，AGL未测。')
butt1=photo('butterfly2026-1.jpg',BUTTERFLY,'杭州日报记者 丁以婕 摄','2026-06-21',
  '2026-06-24独家摄影报道，正文明确6月21日两馆同日比赛，首图为当日现场篮球看台。',
  '体育馆赛事看台、结构及灯光仍在投入使用；屋面室内总体与外观不能仅从图中推演。','室内赛事近景，AGL未测。')
butt2=photo('butterfly2026-2.jpg',BUTTERFLY,'杭州日报记者 丁以婕 摄','2026-06-21',
  '6月24日报道明确照片对应6月21日全国游泳冠军赛收官和同期篮球赛事。',
  '游泳馆比赛泳池和看台实际使用状态，以泳馆与体育馆双体独立使用互为佐证。','室内拍摄，AGL未测。')

SOM='https://www.somchina.cn/projects/绿地杭州世纪中心/'
BIG='https://www.hzzx.gov.cn/cshz/content/2022-04/06/content_8219229.htm'
BIGDIM='https://hznews.hangzhou.com.cn/chengshi/content/2018-09/28/content_7074778.htm'
SMALL='https://www.bjatzxjq.com/index.html?hide_welcome=1'
BSTRUCT='https://www.10100.com/article/13154329'
EXSTRUCT='https://www.tunnelling.cn/PLibrary/PLibraryTechnicalDetail.aspx?Tech=1214'
BIAD='https://www.biad.com.cn/project/id/23/'

INFO={
 'hangzhou-gate':{
  'district':'xiaoshan','height':310.0,'architect':'Skidmore, Owings & Merrill (SOM)','floors':64,
  'desc':'真实两座约65×57m塔楼基底及弧形轮廓，310m连续玻璃、开放拱连桥、清透悬链线垂幕与AURA实测临街裙房。',
  'en':'310 m paired towers on separate surveyed oval footprints, open moon-gate bridge, lightweight transparent catenary curtain and current AURA retail frontage.',
  'facts':['way/1015040645、1015040647两座真实建筑平面和连线；1015040646连接体独立源形状。','SOM官网310m、64层，双塔连续玻璃、圆润顶缘和嵌入竖向灯线。','开放月洞门拱桥，玻璃与钢材悬链线垂幕；商业裙房真实白色几何表皮及部分未完工框架来自2026年5月现场。'],
  'photos':[flower3,flower8,gate9,gate3,gate5], 'refs':[SOM,'https://www.archiposition.com/items/20240606020748','https://www.openstreetmap.org/way/1015040645','https://www.openstreetmap.org/way/1015040647',GATE,FLOWER],
  'assumptions':['两个塔楼基底各约2910㎡、真实中心点间距约110m；坐标轴线从源轮廓直接烘焙。上部收分、局部曲率和吊幕参数按照片比例与SOM结构说明近似。','2026年5月照片仅证实当时商业外立面阶段性工况；2027年当前最终完工比例未知。裙房以已见外形及部分裸露梁柱表达，无临时广告标语复制。','实际夜景竖线LED由SOM记录，模型中发光线的亮度、节目和具体每窗灯具数量是近似。'],
  'structure':'双塔连续曲面幕墙；开放弧形连桥和悬链线钢索玻璃垂幕。','night':'垂直白青色嵌入灯线、桥下柔和暖色轮廓。','focus':(52,13,650)},
 'olympic-big-lotus':{
  'district':'binjiang','height':59.4,'architect':'NBBJ / CCDI 悉地国际','floors':6,'capacity':80800,
  'desc':'杭州奥体中心体育场，28片主瓣与27片次瓣围合开放式屋盖。架空环廊下设玻璃入口，宽阶梯通往石铺平台。三层看台环绕田径场，北侧上两层向钱塘江打开。',
  'en':'Hangzhou Olympic Stadium with a 55-panel canopy, stepped stone concourse, recessed entrance arcade, oval track and three seating tiers opening north towards the river.',
  'facts':['近期现场照片可辨认白色下收主瓣、灰色夹瓣、浅色石铺广场和深色架空入口。',
           '建筑高度59.4米，80800座，地上六层。钢罩棚公开设计尺寸南北333米、东西285米，OSM主体轮廓约330米×276米。',
           '28片大花瓣和27片小花瓣，管桁架及金属边缝独立建模。北侧二、三层看台朝钱塘江方向留出约40至60米的开口。',
           '2026年莲奥杯现场可见红色跑道、蓝色与玫红色分区座位、层间走道和端部悬屏。'],
  'photos':[lotus_entry,lotus_cycle,lotus_race,lotus_start],
  'refs':[BIG,BIGDIM,'https://www.archina.com/index.php?a=show&g=works&id=3484&m=index',
          'https://www.nbbj.cn/work/hangzhou-olympic-sports-center/','https://dfty.cc/news_page-511.html',
          'https://www.openstreetmap.org/relation/8718531',LOTUS_ENTRY,LOTUS_CYCLE,LOTUS_TRACK,LOTUS],
  'assumptions':['保留体育场原始坐标和朝向，一并替换主关系和39个部件。北侧16个部件超出旧区块裁剪范围，按同一来源、编号和轮廓包含关系归入城市版滨江分块。',
                 '照片和设计资料限定屋盖轮廓、开口和相对层次。金属板缝、桁架节点、石材分缝、平台高度、楼梯方位和数量按比例近似，未逐项测绘。',
                 '跑道和球场取标准平面尺寸。座席用分区台阶表达，颜色和排数近似，屏幕未还原赛事画面。外围步行连桥、商业街和滨水绿化未纳入体育场模型。',
                 '高位暮景报道仅辅助核对平台和白色泛光关系，未据其推断摄制日期。灯具位置和控制程序为近似。'],
  'structure':'空间管桁架罩棚，28片大花瓣与27片小花瓣。三层看台与六层建筑空间分开建模。',
  'night':'白色泛光、内环轮廓及暖色平台沿口照明。','focus':(135,30,530)},
 'olympic-small-lotus':{
  'district':'binjiang','height':37.96,'architect':'CCDI 悉地国际 / NBBJ','floors':3,'capacity':10000,
  'desc':'真实滨江网球总决赛大厅138m轮廓，24固定花瓣与近期实拍闭合八瓣螺旋屋面、蓝硬场及红蓝看台。',
  'en':'Mapped 138 m tennis finals arena with 24 fixed petals and the photographed closed eight-panel spiral roof, blue court and tiered seats.',
  'facts':['2026年7月高位图可见八片闭合屋盖的莲花状旋转螺旋。','2026年9月杭州网球公开赛现场可见闭合屋盖内部肋架与环形灯带。','2025年9月中央球场实图显示蓝硬地，分层红蓝座椅与开阔网架。','实际主体源关系9874418、滨江地区，轮廓径约138m；施工合同公告确认可开启屋盖最高37.96m、地上3层。'],
  'photos':[lotus,small26,small25], 'refs':[SMALL,'https://static.cninfo.com.cn/finalpage/2016-04-15/1202179381.PDF#page=1','https://z.hangzhou.com.cn/2022/jgxsd/content/content_8219997.htm','https://www.openstreetmap.org/relation/9874418',TENNIS,QUAL,LOTUS],
  'assumptions':['原萧山旧模型坐标偏近800m；原滨江程序化大厅hz-mega-binjiang-017-9874418与真实主体重复，使用新精模替换。','屋盖采用同期实摄关闭状态；屋盖扭角、上方弧曲线、分缝和实际传动机构尺寸近似。上市公司施工合同公告明确T1决赛馆屋盖最高点37.96m；整体网球设施座席15600，中央决赛馆约10000。','看台及球场以近期室内照片为配色和形体依据，后台空间未测。'],
  'structure':'24固定管桁架花瓣和8片旋转开合屋盖。','night':'闭合八瓣白色轮廓与赛事环形清白灯带。','focus':(145,32,275)},
 'olympic-butterfly-arena':{
  'district':'xiaoshan','height':45.0,'architect':'北京市建筑设计研究院（BIAD）','floors':5,'capacity':24000,
  'desc':'真实462×170m非对称连体屋面轮廓、45m双馆空间钢网壳银白面板、菱形缝肋和二层平台。',
  'en':'Asymmetric surveyed 462 × 170 m connected arena and aquatics roof, 45 m steel shell, diamond seams and concourse platform.',
  'facts':['OSM way/385665186显示河侧中央凹口、另一长侧连续弧形外缘的双翼形实际不对称平面。','工程文献明示45m最高标高、最大跨度164m、8m土建平台与约5.19万㎡钢屋面；场馆正式介绍明确顶部210个导光管，模型用独立屋顶采光罩表达。','2026年高位黄昏图片可见远景双翼整体银白外观；2026年6月21日两馆同时开展篮球和游泳赛事，当前运营状态经同期报道核验。'],
  'photos':[lotus,butt1,butt2], 'refs':[BSTRUCT,'https://www.hangzhou2022.cn/xwzx/jdxw/ttxw/202206/t20220627_50173.shtml','https://www.openstreetmap.org/way/385665186',BUTTERFLY,LOTUS,'https://www.thepaper.cn/newsDetail_forward_24367601'],
  'assumptions':['源形状与工程资料用于完整钢网壳曲面拟合；2026年高位图双馆位于远景，不能精确测量单片菱格和天窗尺寸；210个导光罩分别置于两馆曲面，实际排列和罩体尺度缺少调查。','平台、外立面窗格、网架密度及夜间配色为依据可见形态的估算；内部仅表达外围建筑实体，无具体座位和泳池复刻。'],
  'structure':'双馆连体非线性空间钢网壳，由游泳馆、中央大厅与体育馆三部分围护构成。','night':'银白屋面与连续入口暖色灯线。','focus':(-120,29,610)},
 'hangzhou-intl-expo':{
  'district':'xiaoshan','height':78.0,'architect':'北京市建筑设计研究院（BIAD）','floors':None,
  'desc':'国博一期真实583×346m总体平台、43.8m主厅屋面、三座实际曲面高冠上盖楼体、独立椭圆天窗和礼仪雨棚。',
  'en':'HIEC phase one surveyed platform and halls, 43.8 m main roof, attached curved upper-property wings, mapped low oval skylights and ceremonial canopy.',
  'facts':['2025年8月29日实拍显示与杭州之门相邻的国博一期白色横向窗带及弧形金属高冠；2026年6月同期连廊实摄明确一期连续弧冠物业外墙。','真实平台源轮廓约583×346m，中央主要体量约283×258m；按源ID区分三上盖翼楼和五个椭圆天窗。','工程资料明确43.800m屋面及城市客厅球壳、屋顶花园和上盖物业；BIAD公开资料明确新建落客平台最大约100m和主入口32m跨度。'],
  'photos':[flower3,flower8,expo2], 'refs':[EXSTRUCT,BIAD,'https://www.openstreetmap.org/way/582242842','https://www.openstreetmap.org/way/582090764','https://www.openstreetmap.org/relation/13341418',FLOWER,EXPO],
  'assumptions':['仅一期G20主会场源平台与属于一期的附属体量；2026年二期已具备运营，此资产不把外部二期独立建筑并入。','三个物业高冠高度约72–78m按当期照片比例估算，未得到完整的工程实测建筑最高点；43.8m主屋面来自工程文献。半球形城市客厅屋面是低矮弧面网壳表达，五个低位天窗采用OSM实际尺寸。','一期屋顶隐蔽机房及屋面细部无经校准的近期航拍，平台弧面、门头细节及灯具位置为估计。'],
  'structure':'钢筋混凝土展览平台、会展钢结构、上盖物业及曲面城市客厅网壳。','night':'礼仪入口的暖色灯光、屋檐线轮廓。','focus':(-145,29,680)},
}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--apply-registry',action='store_true')
    parser.add_argument('--id',choices=INFO,help='Re-audit a single existing landmark without the historical migration')
    a=parser.parse_args()
    entries=load(WORK/'registry-additions.json');patch={'remove':{'xiaoshan':['olympic-big-lotus','olympic-small-lotus'],'binjiang':['hz-mega-binjiang-017-9874418']},'upsert':{'xiaoshan':[],'binjiang':[]},'obsoleteFiles':{'xiaoshan':['landmarks/olympic-big-lotus.glb','landmarks/olympic-small-lotus.glb','building/olympic-big-lotus.json','building/olympic-small-lotus.json'],'binjiang':['landmarks/hz-mega-binjiang-017-9874418.glb','building/hz-mega-binjiang-017-9874418.json']}}
    if a.id:
        entries={a.id:entries[a.id]}
        patch={key:{region:[] for region in rows} for key,rows in patch.items()}
    for id,row in entries.items():
        cfg=INFO[id];region=cfg['district'];p=ROOT/region;manifest=load(p/'manifest.json');adcode=str(manifest['adcode']);region_id=manifest['id'];out=p/row['file'];stats=inspect_glb_provenance(out)
        actual=row['heightM'];row['heightM']=cfg['height'];row.update(description=cfg['desc'],descriptionEn=cfg['en'],focusYawDeg=cfg['focus'][0],focusPitchDeg=cfg['focus'][1],focusDistanceM=cfg['focus'][2]);row.pop('audit',None);row['stats']=stats
        audit={'officialName':row['name'],'officialNameEn':row['nameEn'],'architect':cfg['architect'],'architecturalHeightM':cfg['height'],'modelMaximumY':actual,'floors':cfg['floors'],'structuralSystem':cfg['structure'],'keyFeaturesVerified':cfg['facts'],'referenceSources':cfg['refs'],'photoReviewDate':REVIEW,'recentPhotoVerified':True,'photoReferences':cfg['photos'],'modelAssumptions':cfg['assumptions'],
                'coordinateAudit':{'sourceDistrict':region,'sourceOsmIds':row['replacesOsmIds'],'pivotWGS84':[row['lon'],row['lat']],'baseAltM':row['baseAltM'],'yawDeg':0,'method':'真实OSM平面按本地ENU米制直接转换，各模型世界轴向烘焙于网格；地面来自当前区DEM，基础向下覆盖。'},'nightLighting':{'signature':cfg['night'],'supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},'materialIds':sorted(set(stats['materialSlots']))}
        audit['photoReviewedSha256']=stats['sha256']
        if 'capacity' in cfg:audit['capacitySeats']=cfg['capacity']
        record={'schemaVersion':'theworld.building-provenance/v1','buildingId':f'cn-{adcode}-{id}','slug':id,'tier':'LoD3-Hero','qualityStatus':'verified-recent','regionId':region_id,'adcode':adcode,'name':row['name'],'nameEn':row['nameEn'],'category':row['category'],'location':{'crs':'EPSG:4326','lon':row['lon'],'lat':row['lat'],'baseAltM':row['baseAltM'],'yawDeg':0,'cutoutRadiusM':0,'replacesOsmIds':row['replacesOsmIds']},'architecturalAudit':audit,'modelArtifact':{'file':row['file'],'regionPath':f"{region_id}/{row['file']}",**stats},'provenance':{'author':row['author'],'generator':row['generator'],'skill':'.agent/skills/craft-landmark-lod3/SKILL.md','license':row['license'],'verifiedAt':'2027-01-01T00:00:00Z'}}
        save(p/'building'/f'{id}.json',record);patch['upsert'][region].append(row);print(id,stats['triangles'],stats['bytes'],stats['sha256'][:16],len(audit['photoReferences']),flush=True)
    save(WORK/'registry-patch.json',patch)
    if a.apply_registry:
        # Integration uses an explicit option after all concurrent registry
        # contributors have stopped. Other district rows and metadata persist.
        for region in patch['upsert']:
            if a.id:
                if not patch['upsert'][region]:
                    continue
                p=ROOT/region/'landmarks/registry.json'
                r=load(p)
                matches=[i for i,lm in enumerate(r['landmarks']) if lm['id']==a.id]
                if len(matches)!=1:
                    raise ValueError(f'Expected a single registered {a.id}')
                r['landmarks'][matches[0]]=patch['upsert'][region][0]
                save(p,r)
                continue
            p=ROOT/region/'landmarks/registry.json';r=load(p);ids={v['id'] for v in patch['upsert'][region]}|set(patch['remove'][region]);r['landmarks']=[v for v in r['landmarks'] if v['id'] not in ids]+patch['upsert'][region];save(p,r)
        print('Registry merge done.')
if __name__=='__main__':main()
