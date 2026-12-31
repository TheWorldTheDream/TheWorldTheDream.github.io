#!/usr/bin/env python3
"""Seven independent photo-audited buildings along Sydney's Rocks waterfront.

The complete OSM footprint geometry is imported directly. Architectural rules
for each actual prototype are explicit, grounded in open visual study and
public building/heritage documentation. The 131 source footprints remain in
the regional LoD1 denominator; the seven high models replace seven footprints.
"""
from __future__ import annotations
import json, math, random, re, zipfile
from pathlib import Path
from html import unescape

import numpy as np
from shapely.geometry import Polygon, Point, LineString, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely import constrained_delaunay_triangles, delaunay_triangles
from shapely.affinity import rotate

from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, write_glb
from build_san_francisco_pier39 import Edge, edges, cap, plate, recessed_bay, lettering, hvac
from build_sf_union_square_heritage import arch, punch

ROOT=Path(__file__).resolve().parents[1]
REGION='oceania/australia/new-south-wales/sydney/the-rocks-waterfront'
OUT=ROOT/REGION
RAW=ROOT/'raw-sources/sydney/the-rocks-waterfront'
AUTHOR='TheWorld Contributors (Codex)'
BOUNDS=[151.2075,-33.8616,151.21065,-33.8519]
ASN_CMP='https://dnxbygm18pffb.cloudfront.net/documents/cmp/008-CMP-ASN-Co-Building-Hickson-Road-1-5-2021.f1636936211.PDF'
HYATT_PLAN='https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=MP09_0044%2120190815T050236.266+GMT#page=20'
MCA_PLAN='https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=MP08_0064%2120190813T074004.114+GMT#page=95'
SIRIUS='https://www.bvn.com.au/project/sirius/'
PIER_PLAN='https://eplanning.cityofsydney.nsw.gov.au/Common/Integration/FileDownload.ashx?ext=PDF&filesize=108088&id=%21%21kR5PyTQhfl8CUBUCv3KePPyvNZQ4gwCo2yxWeQ%3D%3D5TZcajeaQA%3D%3D&modified=2014-02-19T03%3A14%3A28Z#page=7'
SPECS=[
 dict(id='museum-contemporary-art',uid=16599528,name='澳大利亚当代艺术博物馆',en='Museum of Contemporary Art Australia',
      cat='museum',height=30.0,floors='Original six floors; 2012 five-storey extension',kind='mca',focus=(100,83,20),
      sources=['https://www.mca.com.au/about-us/mca-story/our-building/',MCA_PLAN,'https://mcintoshphelps.com.au/portfolio/museum-of-contemporary-art/'],
      photos={'mca-1':'海湾高位实拍，砂岩原主体的中央高塔、两翼及退台屋顶玻璃层。','mca-2':'侧面近景确认屋顶轮廓、层间窗和浅色横线。','mca-3':'港边远景确认长砂岩门面、竖向石饰与纵窗密度、顶层透明栏。','mca-4':'北部2012新翼为不对称黑白立方体，层间水平玻璃缝及地面入口。',
              'mca-night':'真实活动夜景在砂岩立面上投影鲜艳色块。模型不复制投影作品图样。'},
      features=['1952年Maritime Services Board原六层Art Deco砂岩楼，中心竖向塔和长条竖窗。','2012年北侧附加五层Mordant Wing，黑白交替几何体、玻璃夹缝及连通George Street与Circular Quay的入口。'],
      structure='1952原Maritime Services Board楼砂岩围护；北新翼的现代立方体；内部承重系统未实测。',
      night='照片核实Vivid活动中楼体可彩色投光。采用模拟暖白窗光与可变立面灯光，原创非投影图样。',
      base='min',style='civic_arena_hub'),
 dict(id='cadmans-cottage',uid=232448864,name='卡德曼小屋',en="Cadman's Cottage",
      cat='heritage',height=7.45,floors=2,kind='cadman',focus=(26,72,15),
      sources=['https://www.nationalparks.nsw.gov.au/visit-a-park/parks/cadmans-cottage-historic-site',
               'https://www.environment.nsw.gov.au/topics/parks-reserves-and-protected-areas/park-management/park-management-documents?park-name=Cadmans+Cottage+Historic+Site'],
      photos={'cadman-ne':'2024东北方向实际两层浅白砂岩主体、两排木窗与门、灰色双坡屋顶。','cadman-nw':'2024西北侧实际深灰细鳞瓦面和相对较高树下坡地。','cadman-front':'原位正面三组木窗、淡石框、中心入口和单层附屋两道拱窗。'},
      features=['1816年两层格鲁吉亚式砂岩小屋，单层南附楼、主体双坡深色屋面、细木窗与中门。','现状主体周围地形高差、侧面石墙、附楼平屋面与双拱开口。'],
      structure='两层传统砂岩宅与单层附楼，木屋架及石墙，NSW历史保护地。',
      night='低强度暖色入口及个别窗灯模拟；无实测夜灯。',
      base='min',style='jiangnan_heritage'),
 dict(id='asn-co-building',uid=152763218,name='澳洲蒸汽航运公司旧仓库与钟楼',en='ASN Co Building',
      cat='heritage',height=36.7,floors='Four-storey northern office; five-storey four warehouse bays',kind='asn',focus=(82,82,20),
      sources=[ASN_CMP+'#page=66',ASN_CMP+'#page=12','https://gml.com.au/projects/asn-co-building-cmp-1-5-hickson-road-the-rocks/'],
      photos={'asn-1':'钟塔尖顶、钟盘、石窗框、红褐多色砖与北侧高架，带围栏平台。','asn-2':'滨水实拍四个连续仓库山花及北面高尖顶，形体与港岸一致。','asn-3':'遥望北办公室钟塔与低矮仓库的相对高度、石基。','asn-night':'实拍节庆多色投光，钟楼和山墙轮廓发光。'},
      features=['1884–1885年William Wardell的昂格鲁荷兰式仓房，四组五层仓库海向连续山花；北办公楼四层与独立钟塔。','2021 Conservation Management Plan核准四仓和北办公、后部水塔、砖石基座及原有吊货口。'],
      structure='历史红褐砖、多色砖装饰、砂岩基座和内部传统木柱梁结构。',
      night='钟盘和部分窗灯、入口暖光，节庆模式为原创彩色投光。',
      base='central',style='jiangnan_heritage'),
 dict(id='park-hyatt-sydney',uid=152761368,name='悉尼柏悦酒店',en='Park Hyatt Sydney',
      cat='hotel',height=20.73,floors='Ground + three main levels + rooftop suite level',kind='hyatt',focus=(145,65,17),
      sources=['https://newsroom.hyatt.com/2012-03-05-PARK-HYATT-SYDNEY-RE-OPENS-AFTER-A-COMPLETE-TRANSFORMATION',
               'https://www.hyatt.com/park-hyatt/en-US/sydph-park-hyatt-sydney',HYATT_PLAN,
               'https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=MP09_0044%2120190815T050235.704+GMT#page=21'],
      photos={'hyatt-1':'近景砂岩酒店的沿海平台、架空底层路径和多层阳台。','hyatt-2':'实际海侧长曲线宽面、落地窗、深阳台及薄的退层屋顶。','hyatt-3':'远景验证弧形端部和滨水的低矮四层体量。','hyatt-night':'节庆照明下连续酒店窗和阳台泛光。'},
      features=['真实弧形不规则海湾足迹，现代砂岩柱梁、三层深阳台和退层顶层套房。','NSW审批高程地面4.55、L1 7.50、L2 10.45、L3 13.40、L4 16.525、圆屋顶最大22.75m（原审批标高，实际完工局部未测）。'],
      structure='滨水砂岩外壳、混凝土楼层、玻璃和金属阳台；2012年改造。',
      night='港边暖色分散客房和餐厅光，节庆模式参考真实夜照片但灯光颜色模拟。',
      base='hyatt',style='residential_balcony_tower'),
 dict(id='pier-one-sydney',uid=152760665,name='一号码头酒店',en='Pier One Sydney Harbour',
      cat='hotel',height=9.0,floors='Two external heritage shed levels; internal adapted guest levels',kind='pier',focus=(145,260,18),
      sources=['https://www.pieronesydneyharbour.com.au/history/','https://crone.com.au/project/pier-one/',PIER_PLAN],
      photos={'pier-1':'海侧真实长形白红框双层货棚、间隔山花、海堤桩基及木甲板。','pier-3':'桥旁远景验证码头与水面、桥岸关系。','pier-4':'历史照片证实白色木架货棚、原码头支桩和两层外观。'},
      features=['1912年原货棚，实测约128×21m，当前OSM保留长条轮廓与轻微分段；外观两层。','实际白色窗框与立柱、红褐檐带、深灰长坡屋面和交错山墙，木甲板与真实桩基落到水下。'],
      structure='Walsh Bay历史木梁货棚与架空桩基码头；后来改造增加内层客房。',
      night='模拟木甲板暖灯、窗内光与入口标识。',
      base='central',style='industrial_factory'),
 dict(id='sirius',uid=554445041,name='天狼星公寓（Sirius）',en='Sirius Apartments',
      cat='residential',height=48.3,floors='Stepped modular levels; CTBUH occupied height 40.5m',kind='sirius',focus=(115,78,19),
      sources=[SIRIUS,'https://awards-api.skyscrapercenter.com/building/sirius/41135'],
      photos={'sirius-1':'改建前原有阶梯混凝土立方体与深开口。','sirius-2':'原体量高低错落、阶梯阳台与中部高塔。','sirius-3':'翻新施工时代资料，仅核实同一建筑位置和形态。'},
      features=['Tao Gofers于1970年代原有阶梯式混凝土模块；2024年BVN完成适应性改造，保留模块并点缀外伸铜色盒体。','CTBUH建筑高度48.3m，最高使用层40.5m；外形按实际阶梯足迹、公开立面照片及现况建筑师影像重建。'],
      structure='多高低模块的钢筋混凝土结构与更新后的铜色金属外挂单元，露台和深嵌结构玻璃。',
      night='分散住宅暖光和露台光模拟。',
      base='min',style='residential_balcony_tower'),
 dict(id='mercantile-hotel',uid=353199672,name='商业酒店（Mercantile Hotel）',en='Mercantile Hotel',
      cat='heritage',height=12.4,floors=3,kind='merc',focus=(36,80,12),
      sources=['https://www.themercantilehotel.com.au/about/','https://www.therocks.com/eat-drink/the-mercantile-hotel',
               'https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=SSD-8665%2120190304T045824.483+GMT#page=13',
               'https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=SSD-8665-PA-1%2120260223T232617.616+GMT#page=1'],
      photos={'merc-1':'实拍红褐面砖、奶白横带、绿色雨棚及地面门面。','merc-2':'实际青绿釉砖门脸、长条原店招、斜塔杆支撑及街巷。','merc-3':'实际连续坡地侧的绿色波纹雨棚、金属护架和街面出入口。'},
      features=['1914年Spain & Cosh设计、1915年开业，Federation Free Style红褐砖，奶白横向石饰，绿色金属雨棚。','2026官方营业资料确认改造后屋顶吧；屋顶新增设施位置为照片与规划资料的近似，建筑仍为同一实体。'],
      structure='三层历史砖石旅馆和木结构店面，露天屋顶酒吧与绿色遮棚。',
      night='模拟招牌暖灯、雨棚下灯及室内透光。',
      base='min',style='commercial_mall')
]


def load(path):return json.loads(Path(path).read_text())
def save(path,v):path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')


def materials():
    return {
      'stone':MeshBuilder('mat_stone_travertine_warm',material_id='mat_stone_travertine_warm',base_color=(.72,.58,.39,1),metallic=.03,roughness=.81),
      'ivory':MeshBuilder('sydney_warm_painted_stone',base_color=(.76,.70,.55,1),metallic=.02,roughness=.83),
      'grey':MeshBuilder('mat_concrete_architectural',material_id='mat_concrete_architectural',base_color=(.66,.64,.59,1),metallic=.02,roughness=.80),
      'brick':MeshBuilder('sydney_heritage_facebrick',base_color=(.36,.16,.105,1),metallic=.01,roughness=.88),
      'glass':MeshBuilder('mat_glass_clear_structural',material_id='mat_glass_clear_structural',base_color=(.60,.70,.73,1),roughness=.35,metallic=.12),
      'dark':MeshBuilder('sydney_dark_refined_metal',base_color=(.058,.064,.07,1),metallic=.40,roughness=.51),
      'roof':MeshBuilder('sydney_slate_and_metal_roof',base_color=(.16,.20,.22,1),metallic=.12,roughness=.81),
      'gold':MeshBuilder('sydney_warm_copper',base_color=(.54,.25,.12,1),metallic=.53,roughness=.54),
      'silver':MeshBuilder('mat_metal_anodized_silver',material_id='mat_metal_anodized_silver',base_color=(.65,.67,.65,1)),
      'green':MeshBuilder('sydney_deep_green_painted_wood',base_color=(.05,.20,.13,1),metallic=.14,roughness=.64),
      'wood':MeshBuilder('sydney_wharf_timber',base_color=(.25,.16,.095,1),metallic=.01,roughness=.90),
      'led':MeshBuilder('LED_warm_building',base_color=(1.,.80,.43,1),emissive=(1,.64,.26),metallic=.03,roughness=.46),
      'ledcolor':MeshBuilder('LED_exterior_uplight',base_color=(.75,.54,.25,1),emissive=(1.,.68,.29),metallic=.09,roughness=.50)
    }


def poly_parts(g):
    if g.geom_type=='Polygon':yield orient(g,sign=1)
    elif hasattr(g,'geoms'):
        for q in g.geoms:yield from poly_parts(q)


def front(poly,heading):
    a=math.radians(heading);v=np.asarray([math.sin(a),-math.cos(a)])
    fs=[e for e in edges(poly) if e.length>1.4]
    return max(fs,key=lambda e:float(e.normal@v)+.009*min(e.length,50))


def basewall(p,b,y0,y1,mat):
    for e in edges(p):e.panel(mat,0,e.length,y0,y1)


def wall_level(p,b,lo,hi,floors,material,trim,spacing=3.5):
    for e in edges(p):
        for y0,y1 in zip(np.linspace(lo,hi,floors+1)[:-1],np.linspace(lo,hi,floors+1)[1:]):
            punch(e,b,float(y0),float(y1),spacing*.55,material,trim,spacing)
    cap(b['roof'],p,hi)


def trim_surround(p,mat,y,w=.24,h=.13,off=.09):
    for e in edges(p):e.bar(mat,e.length/2,y,e.length,h,w,off)


def make_roof(p,b,eave,rise,axis='z',tile=False):
    # Ridge follows the actual long dimension; each roof patch preserves
    # the perimeter and correct pitch. Missing plane joins are capped.
    q=np.asarray(p.exterior.coords)
    mi=p.bounds;cross=0 if axis=='z' else 1
    center=(mi[cross]+mi[cross+2])/2;width=(mi[cross+2]-mi[cross])/2
    def y(x,z):return eave+rise*max(0,1-abs((x,z)[cross]-center)/max(.04,width))
    # Include exact ridge line to avoid cross-ridge triangulation.
    seam=LineString([(center,mi[1]-2),(center,mi[3]+2)]) if axis=='z' else LineString([(mi[0]-2,center),(mi[2]+2,center)])
    parts=[p.intersection(box(mi[0]-1,mi[1]-1,center,mi[3]+1)),p.intersection(box(center,mi[1]-1,mi[2]+1,mi[3]+1))] if axis=='z' else [
       p.intersection(box(mi[0]-1,mi[1]-1,mi[2]+1,center)),p.intersection(box(mi[0]-1,center,mi[2]+1,mi[3]+1))]
    for part in parts:
        for pp in poly_parts(part):
            if pp.area>.01:cap(b['roof'],pp,y)
    for e in edges(p):
        n=max(2,math.ceil(e.length/.6))
        for a,c in zip(np.linspace(0,e.length,n)[:-1],np.linspace(0,e.length,n)[1:]):
            v0=e.point(a,eave);v1=e.point(c,eave);ya=y(v0[0],v0[2]);yc=y(v1[0],v1[2])
            if max(ya,yc)>eave+.03:
                b['ivory'].add_quad(v0,e.point(a,max(eave+.001,ya)),e.point(c,max(eave+.001,yc)),v1)
    # Subtle standing seams or tile relief visible in the photo. Ridges are
    # thin geometry, not an image copied from the photographic roof.
    if tile:
        for a in np.arange(mi[0]+.10,mi[2]-.08,.23):
            q=LineString([(a,mi[1]-1),(a,mi[3]+1)]).intersection(p)
            if q.geom_type=='LineString' and q.length>.16:
                ends=list(q.coords)
                p0,p1=ends[0],ends[-1]
                b['roof'].add_tube((p0[0],y(*p0)+.028,p0[1]),(p1[0],y(*p1)+.028,p1[1]),.024,5)
    trim_surround(p,b['ivory'],eave-.09,.23,.17,.07)


def mca(p,b,h,foundation):
    basewall(p,b,foundation,0,b['stone'])
    south=p.intersection(box(-100,-18,100,100));north=p.intersection(box(-100,-100,100,-18))
    for old in poly_parts(south):
        wall_level(old,b,0,21.5,5,b['stone'],b['ivory'],3.05)
        # Strong Art Deco vertical strips and continuous masonry cornices.
        for e in edges(old):
            if e.length<1.4:continue
            n=max(1,round(e.length/3.05))
            for u in np.linspace(.12,e.length-.12,n+1):
                e.bar(b['stone'],float(u),11.50,.43,19.8,.45,.13)
                e.bar(b['ivory'],float(u),20.2,.58,.48,.55,.18)
            for y in (1.15,5.3,20.95,21.6):e.bar(b['ivory'],e.length/2,y,e.length,.22,.46,.18)
        smaller=old.buffer(-1.75,join_style=2)
        for q in poly_parts(smaller):
            for e in edges(q):
                e.panel(b['glass'],.0,e.length,21.6,24.1)
                for u in np.linspace(.1,e.length-.1,max(2,math.ceil(e.length/1.50))):
                    e.bar(b['silver'],float(u),22.85,.12,2.52,.16,.05)
            cap(b['roof'],q,24.40)
            trim_surround(q,b['ivory'],24.27,.34,.27,.10)
        # Vertical stair/flag tower at center of the harbor-facing shaft.
        center=old.intersection(box(-4.0,5.5,12.1,22.5))
        for q in poly_parts(center):
            basewall(q,b,21.5,28.2,b['stone']);cap(b['roof'],q,28.35)
            for e in edges(q):
                for u in np.linspace(.4,e.length-.4,max(3,math.ceil(e.length/2.8))):
                    e.bar(b['ivory'],float(u),25.0,.30,6.3,.32,.12)
            trim_surround(q,b['ivory'],28.16,.48,.30,.16)
            c=q.representative_point()
            b['stone'].add_box(c.x,28.84,c.y,2.3,1.1,2.3)
            b['silver'].add_tube((c.x,29.36,c.y),(c.x,30,c.y),.026,7)
    # The five-storey modern north wing is an actual independently stepped
    # component of the same footprint. Large white/charcoal boxes alternate.
    for q in poly_parts(north):
        basewall(q,b,0,4.4,b['grey'])
        for e in edges(q):
            if e.normal[0]>.65 or e.normal[1]<-.7:
                e.panel(b['glass'],.15,e.length-.15,.70,4.05,.02)
                for u in np.linspace(.2,e.length-.2,max(2,math.ceil(e.length/2.3))):e.bar(b['dark'],float(u),2.4,.09,3.55,.12,.09)
            e.bar(b['ivory'],e.length/2,4.36,e.length,.33,.28,.12)
        cap(b['roof'],q,4.48)
        for i,(lo,hi) in enumerate([(4.48,9.1),(9.1,14.15),(14.15,19.05),(19.05,24.0)]):
            # Authentic interlocking modules with low projecting/open strip.
            part=q.buffer(-(.22 if i%2==0 else .72),join_style=2)
            for a in poly_parts(part):
                mat=b['ivory'] if i%2==0 else b['dark']
                for e in edges(a):
                    e.panel(mat,0,e.length,lo,hi)
                    if e.length>4 and (e.normal[0]>.15 or e.normal[1]<-.2):
                        e.panel(b['glass'],e.length*.13,e.length*.87,hi-1.23,hi-.24,.055)
                        for u in np.linspace(e.length*.14,e.length*.86,max(2,math.ceil(e.length/3))):
                            e.bar(b['dark'],float(u),hi-.75,.065,1.01,.11,.097)
                    e.bar(mat,e.length/2,hi-.08,e.length,.18,.20,.04)
                cap(b['roof'],a,hi)
    # Entry stair, freestanding stone flags/door frames and facade uplights.
    f=front(p,90)
    for u in np.linspace(1.2,f.length-1.2,max(2,math.ceil(f.length/4))):
        f.bar(b['ledcolor'],float(u),.28,.20,.11,.17,.28)


def cadman(p,b,h,foundation):
    main=p.intersection(box(-30,-20,30,2.2));addition=p.difference(main)
    for q in poly_parts(main):
        basewall(q,b,foundation,0,b['stone'])
        # Whitewashed Georgian walls, three front window axes and central door.
        f=front(q,90)
        for e in edges(q):
            isfront=np.linalg.norm(e.a-f.a)<.03
            for level,(lo,hi) in enumerate([(0,2.75),(2.75,5.25)]):
                n=3 if isfront else max(1,round(e.length/4.2));step=e.length/n
                for i in range(n):
                    a=i*step;c=(i+1)*step;u=(a+c)/2;w=min(1.02,step*.56)
                    low=lo+.55;high=hi-.48
                    e.panel(b['ivory'] if isfront else b['stone'],a,c,lo,low)
                    e.panel(b['ivory'] if isfront else b['stone'],a,c,high,hi)
                    e.panel(b['ivory'] if isfront else b['stone'],a,u-w/2,low,high)
                    e.panel(b['ivory'] if isfront else b['stone'],u+w/2,c,low,high)
                    if isfront and level==0 and i==1:
                        e.bar(b['wood'],u,1.02,w,1.93,.15,.08)
                        e.bar(b['stone'],u,2.12,w+.25,.22,.25,.15)
                        e.bar(b['gold'],u-.35,1.04,.04,.06,.05,.19)
                    else:
                        recessed_bay(e,b['stone'],b['ivory'],b['glass'],u-w/2,u+w/2,low,high,depth=.18,horizontal=2)
                        for y in np.linspace(low+.13,high-.10,5):e.bar(b['ivory'],u,float(y),w-.07,.045,.085,-.07)
                        e.bar(b['stone'],u,high+.12,w+.25,.18,.25,.04)
                e.bar(b['stone'],e.length/2,hi-.035,e.length,.13,.18,.045)
            for u in (.15,e.length-.15):
                for yy in np.arange(.22,5.24,.42):e.bar(b['stone'],u,float(yy),.30,.30,.17,.08)
        make_roof(q,b,5.25,2.05,axis='z',tile=True)
        # Real small sandstone chimneys and tiled ridge.
        for z in (q.bounds[1]+1.1,q.bounds[3]-1.05):
            x=(q.bounds[0]+q.bounds[2])/2
            if q.buffer(-.25).contains(Point(x,z)):
                b['stone'].add_box(x,6.95,z,.58,1.00,.64);b['stone'].add_box(x,7.38,z,.73,.13,.80)
    for q in poly_parts(addition):
        basewall(q,b,foundation,0,b['stone']);f=front(q,90)
        for e in edges(q):
            if np.linalg.norm(e.a-f.a)<.03:
                n=2;step=e.length/n
                for i in range(n):
                    a=i*step;c=(i+1)*step;u=(a+c)/2;w=min(.98,step*.6);h1=2.57
                    e.panel(b['stone'],a,u-w/2,0,3.0);e.panel(b['stone'],u+w/2,c,0,3.0)
                    e.panel(b['stone'],u-w/2,u+w/2,h1+.20,3.0)
                    arch(e,b,u,w,.10,h1,b['stone'],b['ivory'])
            else:e.panel(b['stone'],0,e.length,0,3.1)
        cap(b['roof'],q,3.12);trim_surround(q,b['stone'],3.10,.25,.17,.055)


def asn(p,b,h,foundation):
    basewall(p,b,foundation,0,b['stone'])
    # 2021 CMP: northern 4-storey office, four 5-storey warehouse bays.
    zmin,zmax=p.bounds[1],p.bounds[3];bounds=np.linspace(zmin,zmax,6)
    for j,(z0,z1) in enumerate(zip(bounds[:-1],bounds[1:])):
        for q in poly_parts(p.intersection(box(-100,z0,100,z1))):
            eave=15.1 if j==0 else 17.1
            wall_level(q,b,0,eave,4 if j==0 else 5,b['brick'],b['stone'],3.1)
            for e in edges(q):
                e.bar(b['stone'],e.length/2,1.0,e.length,1.8,.14,.06)
                e.bar(b['stone'],e.length/2,eave-.17,e.length,.25,.36,.14)
                if abs(e.normal[0])>.65 and e.length>3.5:
                    # Distinct stepped Dutch gable with chamfered crest and
                    # central elongated Gothic stone window.
                    u=e.length/2;steps=[(0,eave),(0,eave+1.0),(.12,eave+1.0),(.12,eave+2.0),(.26,eave+2.0),(.26,eave+3.0),(.39,eave+3.0),(.50,eave+4.25),(.61,eave+3.0),(.74,eave+3.0),(.74,eave+2.0),(.88,eave+2.0),(.88,eave+1.0),(1,eave+1.0),(1,eave)]
                    coords=[(x*e.length,y) for x,y in steps]
                    from shapely.geometry import Polygon as PP
                    shape=PP(coords)
                    for t in constrained_delaunay_triangles(shape).geoms:
                        v=np.array([e.point(x,y,.035) for x,y in list(t.exterior.coords)[:3]])
                        b['brick'].add_mesh(v,np.array([0,2,1]))
                    for (a,ya),(c,yc) in zip(coords[:-1],coords[1:]):
                        if math.hypot(c-a,yc-ya)>.01:
                            b['stone'].add_tube(e.point(a,ya,.10),e.point(c,yc,.10),.13,8)
                    if e.length>5:arch(e,b,u,min(1.9,e.length*.26),eave+.28,eave+3.18,b['brick'],b['stone'])
                for x in (.12,e.length-.12):
                    for yy in np.arange(2,eave-.1,.48):
                        e.bar(b['stone'],x,float(yy),.26,.26,.15,.095)
            make_roof(q,b,eave,3.3,axis='x')
    north=p.intersection(box(-100,zmin,100,bounds[1]+.6))
    c=north.representative_point();tx,tz=c.x,c.y
    # Real pointed clock tower with brick body, corbel balcony, slate spire.
    q=orient(box(tx-3.0,tz-3.1,tx+3.0,tz+3.1),sign=1)
    for e in edges(q):
        e.panel(b['brick'],0,e.length,14.0,26.9)
        e.bar(b['stone'],e.length/2,21.8,e.length,.34,.51,.24)
        for u in np.linspace(.24,e.length-.24,10):
            e.bar(b['stone'],float(u),21.44,.18,.63,.29,.27)
        for u in np.linspace(.12,e.length-.12,21):
            e.bar(b['dark'],float(u),22.42,.040,1.0,.065,.40)
        e.bar(b['dark'],e.length/2,22.92,e.length,.07,.07,.42)
        # Clock disc vertical in each face, eight real markers and hands.
        if abs(e.normal[0])>.7 or abs(e.normal[1])>.7:
            u=e.length/2;y=19.8;r=.74
            cen=e.point(u,y,.14)
            for k in range(32):
                a=k*math.tau/32;c=(k+1)*math.tau/32
                p0=e.point(u+r*math.cos(a),y+r*math.sin(a),.15);p1=e.point(u+r*math.cos(c),y+r*math.sin(c),.15)
                b['dark'].add_mesh(np.array([cen,p1,p0]),np.array([0,1,2]))
                if k%4==0:b['ivory'].add_tube(e.point(u+.57*math.cos(a),y+.57*math.sin(a),.17),e.point(u+.69*math.cos(a),y+.69*math.sin(a),.17),.030,5)
            b['ivory'].add_tube(cen,e.point(u+.05,y+.49,.19),.034,6)
            b['ivory'].add_tube(cen,e.point(u+.34,y-.12,.19),.038,6)
            for a in (u-1.07,u+1.07):
                arch(e,b,a,.51,24.0,25.7,b['brick'],b['stone'])
        e.bar(b['stone'],e.length/2,26.78,e.length,.30,.49,.24)
    b['roof'].add_lathe(tx,tz,[(4.12,26.9),(3.58,27.8),(2.35,31.5),(.42,35.6),(.035,36.45)],segments=4)
    b['silver'].add_tube((tx,36.40,tz),(tx,36.70,tz),.022,7)
    # Small historic water tower on rear warehouse, battlement parapet.
    w=p.intersection(box(-100,bounds[2],100,bounds[4])).representative_point()
    q=orient(box(w.x-2.8,w.y-2.8,w.x+2.8,w.y+2.8),sign=1)
    basewall(q,b,18,24.2,b['brick']);cap(b['roof'],q,24.1)
    trim_surround(q,b['stone'],23.5,.34,.23,.12)
    for e in edges(q):
        for u in np.linspace(.5,e.length-.5,5):e.bar(b['brick'],float(u),24.43,.65,.72,.32,.09)
    for e in edges(p):
        for u in np.linspace(.6,e.length-.6,max(2,math.ceil(e.length/5))):
            e.bar(b['ledcolor'],float(u),.34,.16,.085,.18,.12)


def hyatt(p,b,h,foundation):
    # Approved floor RLs from public architecture documents. Base is
    # waterfront DTM 2.02m approximated in the project vertical datum.
    basewall(p,b,foundation,0,b['stone'])
    y=[0.0,2.53,5.48,8.43,11.38,14.505]
    for e in edges(p):
        if e.length<.35:continue
        n=max(1,round(e.length/3.85));step=e.length/n
        for fl,(lo,hi) in enumerate(zip(y[:-1],y[1:])):
            e.panel(b['stone'],0,e.length,lo,lo+.36)
            e.panel(b['stone'],0,e.length,hi-.25,hi)
            for j in range(n):
                a=j*step;c=(j+1)*step;pad=min(.24,step*.18)
                if step<.7:
                    e.panel(b['stone'],a,c,lo+.36,hi-.25);continue
                e.panel(b['stone'],a,a+pad,lo+.36,hi-.25)
                e.panel(b['stone'],c-pad,c,lo+.36,hi-.25)
                # Actual recessed guest balcony slab, clear glazing behind,
                # metal rails and separate stone piers.
                d=-.80 if fl>0 else -.24
                recessed_bay(e,b['stone'],b['silver'],b['glass'],a+pad,c-pad,lo+.36,hi-.25,depth=abs(d),horizontal=2)
                if fl in (1,2,3,4):
                    e.bar(b['stone'],(a+c)/2,lo+.105,c-a,.21,.64,.30)
                    e.panel(b['glass'],a+pad,c-pad,lo+.20,lo+1.0,.46)
                    e.bar(b['silver'],(a+c)/2,lo+1.01,c-a-2*pad,.06,.08,.51)
                    for u in (a+pad,c-pad):e.bar(b['silver'],u,lo+.61,.055,.83,.08,.51)
                if (j+fl)%7==1:e.bar(b['led'],(a+c)/2,hi-.34,(c-a)*.45,.05,.09,d+.09)
        e.bar(b['stone'],e.length/2,14.43,e.length,.22,.28,.09)
    cap(b['roof'],p,14.52)
    # Rooftop suites and low sculpted curved roof volumes, setback from
    # the observed continuous waterfront terrace.
    upper=p.buffer(-3.25,join_style=1)
    for q in poly_parts(upper):
        if q.area<22:continue
        wall_level(q,b,14.52,18.0,1,b['stone'],b['silver'],4.0)
        trim_surround(q,b['silver'],18.08,.24,.18,.07)
        # Roof forms respect the recorded maximum RL 22.75; the envelope
        # is a low raised cap, not an unapproved historic triangular frame.
        center=q.representative_point()
        cap(b['roof'],q,lambda x,z:18.05+2.35*min(1,Point(x,z).distance(q.boundary)/3))
        for e in edges(q):
            e.bar(b['silver'],e.length/2,18.10,e.length,.13,.21,.05)
        b['grey'].add_box(center.x,20.36,center.y,.9,.74,1.25)
    for e in edges(p):
        if e.length>1.3:
            e.panel(b['glass'],.10,e.length-.10,14.54,15.53,.07)
            e.bar(b['silver'],e.length/2,15.54,e.length,.055,.08,.08)


def pier(p,b,h,foundation):
    # 1912 goods shed: complete narrow measured plan. Original timber
    # wharf pier support and exterior two rows of real sash windows.
    deck=orient(p.buffer(1.38,join_style=2),sign=1)
    cap(b['wood'],deck,-.07);basewall(deck,b,-.28,-.07,b['wood'])
    for e in edges(deck):
        for u in np.linspace(.5,e.length-.5,max(2,math.ceil(e.length/2.8))):
            x,y,z=e.point(float(u),0,.08)
            b['wood'].add_cylinder(x,-3.24,z,.16,.19,5.85,9)
            b['wood'].add_tube(e.point(float(u),-.70),e.point(float(u),-3.4),.08,8)
        e.bar(b['wood'],e.length/2,-.26,e.length,.25,.32,.06)
    for e in edges(p):
        e.panel(b['wood'],0,e.length,-.26,0)
        n=max(1,round(e.length/3.65));step=e.length/n
        for fl,(lo,hi) in enumerate([(0,3.45),(3.45,6.65)]):
            for j in range(n):
                a=j*step;c=(j+1)*step;pad=min(.15,step*.2)
                e.panel(b['ivory'],a,c,lo,lo+.47);e.panel(b['ivory'],a,c,hi-.35,hi)
                e.panel(b['ivory'],a,a+pad,lo+.47,hi-.35);e.panel(b['ivory'],c-pad,c,lo+.47,hi-.35)
                if step>.7:
                    recessed_bay(e,b['ivory'],b['ivory'],b['glass'],a+pad,c-pad,lo+.47,hi-.35,depth=.27,horizontal=2)
                    e.bar(b['brick'],a+.07,(lo+hi)/2,.145,hi-lo,.23,.09)
                    if fl==1:
                        e.bar(b['ivory'],(a+c)/2,lo+.12,c-a,.15,.68,.29)
                        for u in np.linspace(a+.09,c-.09,max(3,math.ceil(step/.33))):e.bar(b['ivory'],float(u),lo+.65,.04,.95,.08,.60)
                        e.bar(b['ivory'],(a+c)/2,lo+1.13,c-a,.075,.08,.60)
                if (j+fl)%6==0:e.bar(b['led'],(a+c)/2,hi-.45,.24,.06,.09,-.12)
            e.bar(b['brick'],e.length/2,hi-.10,e.length,.17,.38,.16)
        # Visible wharf bracing/rails underneath and outside the shed.
        for u in np.linspace(.2,e.length-.2,max(2,math.ceil(e.length/2.9))):
            e.bar(b['ivory'],float(u),1.58,.13,3.1,.21,.66)
            b['ivory'].add_tube(e.point(float(u),2.46,.64),e.point(min(e.length,float(u)+.49),3.34,.08),.061,6)
    make_roof(p,b,6.65,2.35,axis='z',tile=False)
    # Distinct small gable features on long shed faces, aligned to the
    # photographed repeated roof peaks; no new footprint count.
    for e in edges(p):
        if e.length>16:
            for u in np.arange(7,e.length-4,18):
                half=2.1
                v=np.array([e.point(float(u-half),6.6,.40),e.point(float(u),8.35,.40),e.point(float(u+half),6.6,.40)])
                b['ivory'].add_mesh(v,np.array([0,1,2]))
                for a in (-half,half):b['roof'].add_tube(e.point(float(u+a),6.65,.43),e.point(float(u),8.38,.43),.09,7)
                b['dark'].add_tube(e.point(float(u),6.8,.47),e.point(float(u),7.96,.47),.047,6)
                b['ivory'].add_tube(e.point(float(u-half),6.6,.45),e.point(float(u+half),6.6,.45),.075,7)


def sirius(p,b,h,foundation):
    # The actual longitudinal footprint contains individual concrete module
    # steps. Intersections preserve all mapped source extents and taper the
    # upper apartment stacks according to the observed 2024 facade.
    rng=random.Random(554445041)
    zmin,zmax=p.bounds[1],p.bounds[3]
    zones=[(zmin,-44,17.1),(-44,-30,19.9),(-30,-17,23.1),(-17,-5,27.7),
           (-5,4.8,35.5),(4.8,15.8,48.3),(15.8,24.0,42.1),(24.0,33.2,34.3),
           (33.2,43.4,26.5),(43.4,zmax,20.9)]
    for i,(z0,z1,top) in enumerate(zones):
        for q in poly_parts(p.intersection(box(-50,z0,50,z1))):
            if q.area<.06:continue
            basewall(q,b,foundation,0,b['grey'])
            # Concrete box frames: each 3.2m module has thick recessed jambs,
            # separate glazing and some documented projecting copper additions.
            n=max(3,round((top-1.0)/3.05))
            levels=np.linspace(0,top-.52,n+1)
            for e in edges(q):
                if e.length<.25:continue
                if abs(e.normal[1])>.86 and e.length>4.0:
                    # The exposed stepped flank is primarily solid concrete.
                    e.panel(b['grey'],0,e.length,0,top-.2);continue
                count=max(1,round(e.length/3.45));step=e.length/count
                for fl,(lo,hi) in enumerate(zip(levels[:-1],levels[1:])):
                    lo=float(lo);hi=float(hi)
                    for j in range(count):
                        a=j*step;c=(j+1)*step;pad=min(.19,step*.21)
                        e.panel(b['grey'],a,c,lo,lo+.42)
                        e.panel(b['grey'],a,c,hi-.35,hi)
                        e.panel(b['grey'],a,a+pad,lo+.42,hi-.35)
                        e.panel(b['grey'],c-pad,c,lo+.42,hi-.35)
                        if step<.63:continue
                        d=.32 if ((i*3+fl+j)%5==0 and fl>1) else -.48
                        if d>0:
                            # Contemporary copper cubic projection with deep
                            # rectangular frame and actual glazing; no texture.
                            u0=a+pad;u1=c-pad;bottom=lo+.39;head=hi-.28
                            e.panel(b['glass'],u0,u1,bottom,head,d+.30)
                            for u in (u0,u1):
                                e.bar(b['gold'],u,(bottom+head)/2,.15,head-bottom,.69,d*.65)
                            for yy in (bottom,head):e.bar(b['gold'],(u0+u1)/2,yy,u1-u0+.13,.15,.71,d*.67)
                            e.bar(b['silver'],(u0+u1)/2,(bottom+head)/2,.065,head-bottom,.12,d+.36)
                        else:
                            # Deep structural concrete surrounds and simple
                            # recessed glazing plus sill.
                            recessed_bay(e,b['grey'],b['silver'],b['glass'],a+pad,c-pad,lo+.42,hi-.35,depth=.42,horizontal=2)
                        if (i+fl+j)%12==1:e.bar(b['led'],(a+c)/2,hi-.45,(c-a)*.42,.046,.05,d+.15)
                    e.bar(b['grey'],e.length/2,hi-.075,e.length,.18,.22,.08)
            cap(b['roof'],q,top-.40);trim_surround(q,b['grey'],top-.23,.28,.40,.07)
            if i not in (5,6):
                # Actual step terraces have safety rails; planting/paving
                # is small and restrained, not a separate arbitrary tower.
                for e in edges(q):
                    if e.length>1.6:
                        e.panel(b['glass'],.12,e.length-.12,top-.22,top+.67,.035)
                        e.bar(b['silver'],e.length/2,top+.67,e.length,.055,.075,.06)
            else:
                pp=q.buffer(-.78)
                for upper in poly_parts(pp):
                    basewall(upper,b,top-.4,top,b['grey']);cap(b['roof'],upper,top)
    # On the highest zone the architectural top is 48.3m; actual vertical
    # offsets from the 19m-lowest DTM are preserved.


def merc(p,b,h,foundation):
    basewall(p,b,foundation,0,b['stone'])
    for e in edges(p):
        if e.length<.5:continue
        n=max(1,round(e.length/2.7));step=e.length/n
        for fl,(lo,hi) in enumerate([(0,3.3),(3.3,6.45),(6.45,9.8)]):
            for j in range(n):
                a=j*step;c=(j+1)*step;pad=min(.26,step*.18)
                e.panel(b['green'] if fl==0 else b['brick'],a,c,lo,lo+.42)
                e.panel(b['brick'],a,c,hi-.42,hi)
                e.panel(b['brick'],a,a+pad,lo+.42,hi-.42)
                e.panel(b['brick'],c-pad,c,lo+.42,hi-.42)
                if step>.7:
                    recessed_bay(e,b['brick'],b['green'],b['glass'],a+pad,c-pad,lo+.42,hi-.42,depth=.24,horizontal=2)
                    e.bar(b['ivory'],(a+c)/2,hi-.42,c-a-2*pad+.18,.16,.20,.055)
            e.bar(b['ivory'],e.length/2,hi-.03,e.length,.22,.30,.10)
        # George Street east facade and northern return: observed green
        # steel cantilever canopy with slim diagonal supports and warm lamps.
        if e.normal[0]>.3 or e.normal[1]<-.65:
            e.bar(b['green'],e.length/2,2.91,e.length,.17,1.32,.65)
            e.bar(b['dark'],e.length/2,2.75,e.length,.13,.18,1.30)
            for u in np.linspace(.25,e.length-.25,max(3,math.ceil(e.length/1.8))):
                b['dark'].add_tube(e.point(float(u),3.72,.10),e.point(float(u),2.87,1.30),.035,7)
                e.bar(b['led'],float(u),2.78,.12,.07,.10,.85)
                e.bar(b['green'],float(u),1.33,.09,2.61,.13,.08)
        e.bar(b['ivory'],e.length/2,9.72,e.length,.29,.35,.11)
    cap(b['roof'],p,9.92)
    # Renovated rooftop hospitality terrace visible in 2026 planning
    # information; simplified metal railings and modest shade screen.
    for e in edges(p):
        e.bar(b['brick'],e.length/2,10.25,e.length,.61,.27,.08)
        for u in np.linspace(.1,e.length-.1,max(3,math.ceil(e.length/.31))):
            e.bar(b['dark'],float(u),10.93,.035,.76,.058,.12)
        e.bar(b['dark'],e.length/2,11.33,e.length,.065,.09,.13)
    upper=p.buffer(-1.6,join_style=2)
    for q in poly_parts(upper):
        c=q.representative_point()
        b['wood'].add_box(c.x,10.23,c.y,2.0,.12,2.4)
        for x in (c.x-1.15,c.x+1.15):
            for z in (c.y-1.28,c.y+1.28):b['dark'].add_box(x,11.30,z,.09,2.12,.09)
        b['dark'].add_box(c.x,12.36,c.y,2.4,.08,2.66)
    f=front(p,90)
    lettering(f,b['gold'],'MERCANTILE HOTEL',f.length/2,2.44,.25,1.42)


def source_shape(spec,f,ground):
    pr=f['properties'];lon=pr['centroidLon'];lat=pr['centroidLat'];enu=LocalENU(lon,lat)
    raw=f['geometry']['coordinates'];p=orient(Polygon([enu.to_xz(*c[:2]) for c in raw[0]],
             [[enu.to_xz(*c[:2]) for c in h] for h in raw[1:]]),sign=1)
    if not p.is_valid:raise ValueError(f'invalid {spec["uid"]}')
    vals=[ground.sample(*q[:2]) for q in raw[0]];center=ground.sample(lon,lat)
    base=min(vals)+.08
    if spec['base']=='central':base=center
    elif spec['base']=='hyatt':base=2.02
    foundation=min(-2.65,min(vals)-base-2.5)
    return p,lon,lat,round(base,3),foundation,vals


def photo(meta,k,obs):
    q=meta[k];m=q['metadata']
    def v(key,default=''):return unescape(re.sub('<[^>]+>','',str(m.get(key,{}).get('value',default)))).strip()
    return dict(source=q['page'],author=v('Artist'),license=v('LicenseShortName'),date=v('DateTimeOriginal',v('DateTime')),
                viewpoint='elevatedPhotograph' if k in ('mca-1','mca-2','pier-3','sirius-2') else 'groundOrHarbourPhotograph',
                heightAboveGroundM=None,altitudeEvidence='公开照片未提供经校准的离地摄影高度。',observation=obs)


def configure(spec,geo,meta):
    p,lon,lat,base,foundation,vals,stats=geo;focus,yaw,pitch=spec['focus']
    refs=[photo(meta,k,o) for k,o in spec['photos'].items()]
    sources=[f'https://www.openstreetmap.org/way/{spec["uid"]}']+spec['sources']+[rr['source'] for rr in refs]
    if spec['kind']=='sirius':
        refs.append({'source':SIRIUS,'author':'BVN project photography / original architect source','license':'Reference-only publicly displayed architectural photography; no image reproduction','date':'completed project 2024–2025','viewpoint':'elevatedAndStreetView','heightAboveGroundM':None,
            'altitudeEvidence':'建筑师开放访问项目照片无相机高度记录。','observation':'竣工后的东侧阶梯形混凝土体量、铜色外凸模块、深玻璃窗及现代新增细部。'})
    audit={'officialName':spec['name'],'officialNameEn':spec['en'],'architecturalHeightM':spec['height'],'floors':spec['floors'],
      'structuralSystem':spec['structure'],'keyFeaturesVerified':spec['features']+[
          f'实际OSM way/{spec["uid"]}，源多边形完整；近似AHD格网基点{base:.3f}m，边界地面范围{min(vals):.3f}到{max(vals):.3f}m。'],
      'referenceSources':sources,'photoReferences':refs,'visualReferences':refs,
      'nightLighting':{'signature':spec['night'],'supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},
      'modelingNotes':'地理底座使用真实栅格与源足迹。实际未公开测绘的窗细部、后部、室内、屋顶设备、灯光以实景比例近似；建筑高度除公开的CTBUH、规划审批或OSM外为相片尺度及楼层估计。原照片不被复制进入资产。基裙低于地面或码头底部2.5m以上。'}
    save(OUT/f'building/{spec["id"]}.json',{'architecturalAudit':audit})
    return {'id':spec['id'],'name':spec['name'],'nameEn':spec['en'],'category':spec['cat'],
            'replacesOsmIds':[spec['uid']],'countsTowardBuildingCoverage':True,
            'heightM':spec['height'],'floors':spec['floors'],'lon':lon,'lat':lat,'baseAltM':base,'yawDeg':0,'scale':1,
            'extentRadiusM':max(math.hypot(x,z) for x,z in p.exterior.coords)+4,
            'focusDistanceM':focus,'focusYawDeg':yaw,'focusPitchDeg':pitch,'description':'；'.join(spec['features']),
            'file':f'landmarks/{spec["id"]}.glb','author':AUTHOR,'generator':'pipeline/build_sydney_rocks_waterfront.py','license':'CC-BY-4.0','stats':stats}


def main():
    OUT.joinpath('landmarks').mkdir(parents=True,exist_ok=True)
    g=RasterGrid(load(RAW/'raster/ground.json'))
    with zipfile.ZipFile(RAW/'osm/the-rocks-waterfront.zip') as z:
        features=json.loads(z.read('the-rocks-waterfront/building.geojson'))['features']
    by_id={f['properties']['osm_id']:f for f in features if 'osm_id' in f['properties']}
    meta=load(RAW/'photos/commons-meta.json')
    entries=[]
    for spec in SPECS:
        p,lon,lat,base,foundation,vals=source_shape(spec,by_id[spec['uid']],g)
        b=materials()
        globals()[spec['kind']](p,b,spec['height'],foundation)
        stats=write_glb(OUT/f'landmarks/{spec["id"]}.glb',list(b.values()),scene_name=spec['en'])
        print(spec['id'],stats,flush=True)
        entries.append(configure(spec,(p,lon,lat,base,foundation,vals,stats),meta))
    save(RAW/'entries.json',{'landmarks':entries})

if __name__=='__main__':main()
