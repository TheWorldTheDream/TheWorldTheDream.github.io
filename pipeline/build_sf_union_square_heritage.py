#!/usr/bin/env python3
"""Five independent photo-audited San Francisco Union Square buildings.

Uses complete frozen OSM source polygons, establishes bases against USGS
3DEP 1 m DTM, and authors original facade details from inspected open photos.
The separately maintained tall-tower team builds the seven >100 m assets.
"""
from __future__ import annotations
import json, math, re, zipfile, random
from pathlib import Path
from html import unescape

import numpy as np
from shapely.geometry import Polygon, Point, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely import constrained_delaunay_triangles

from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, write_glb
from build_san_francisco_pier39 import Edge, edges, cap, plate, recessed_bay, lettering, hvac

ROOT=Path(__file__).resolve().parents[1]
REGION='north-america/united-states/california/san-francisco/union-square'
OUT=ROOT/REGION
RAW=ROOT/'raw-sources/san-francisco/union-square'
NAIP='https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPImagery/ImageServer/exportImage?bbox=-122.4119,37.7844,-122.4065,37.79&bboxSR=4326&imageSR=4326&size=1500,1800&format=jpg&adjustAspectRatio=false&f=image'
LIDAR='https://usgs-lidar-public.s3.amazonaws.com/CA_SanFrancisco_1_B23/ept.json'
AUTHOR='TheWorld Contributors (Codex)'
SPECS=[
  dict(id='beacon-grand',uid=32863429,name='Beacon Grand 历史酒店',en='Beacon Grand Hotel (Sir Francis Drake)',
       category='hotel',height=96.,floors=21,front=270,focus=105,kind='beacon',
       sources=['https://www.beacongrand.com/history','https://www.northviewhotels.com/portfolio/beacon-grand','https://www.sftravel.com/article/famous-historic-hotels-san-francisco',
                'https://en.wikipedia.org/w/index.php?title=List_of_tallest_buildings_in_San_Francisco&oldid=1392132939'],
       photos={'beacon':'真实酒店西南街角米黄竖向砖石、长条开窗、底层石雕与商铺。','beacon-02':'入口装饰石雕、原招牌、深色金边雨棚及旁边红色入口。',
               'beacon-entry':'2022改名后实际深色和金色BEACON GRAND雨棚、尖拱装饰及灯具。','beacon-top':'上部阶梯收分、尖顶竖向冠饰、金星、顶层连续透明玻璃与外露消防梯。',
               'dewey':'高位塔冠近照，浅米色砖、浅灰石饰、冠部多边形装饰和星标。'},
       structure='1928年复兴式旅馆，米黄砖石围护与垂直石饰、层层收分的高层塔身；内部结构未实测。',
       features=['真实西南角两翼连续竖窗节奏、底座深色门廊、几何装饰梁、退台顶部和五尖星。','官方21层Starlite休息室；2023 USGS 3DEP 屋顶P95 124.8m NAVD88，中心DTM 29.75m，参考建筑96m；OSM高度62m未能反映完整顶部。'],
       night='实际照片显示入口暖灯与部分客房亮窗，复原冠部装饰暖光。'),
  dict(id='flood-building',uid=1547963,name='弗拉德大楼',en='Flood Building',category='heritage',height=49.,floors=12,
       front=230,focus=115,kind='flood',
       sources=['https://www.floodbuilding.com/history.html','https://sfplanninggis.org/docs/landmarks_and_districts/LM154.pdf#page=4','https://upload.wikimedia.org/wikipedia/commons/4/48/Cornell_University_Library_digitization_%28IA_cu31924004974246%29.pdf#page=53'],
       photos={'flood':'2009实拍南侧弧形街角、石柱、层间大檐口、凹槽窗、深色首层店面及顶部圆角。'},
       structure='1904年Albert Pissis设计；历史工程记录为Colusa砂岩外墙、粉红花岗岩底座及防火楼板，轮廓含内部采光中庭。',
       features=['12层古典复兴办公楼，Powell与Market交汇处的实际曲线弧角、三段式外立面及重檐口。','原位OSM高度49m与12层官方记录一致合理；内部中庭空洞按源面环保留。'],
       night='暖色商铺入口及稀疏办公窗光模拟；未测夜景配色。'),
  dict(id='curran-theatre',uid=71504452,name='柯伦剧院',en='Curran Theatre',category='theatre',height=21.,floors=None,front=180,focus=64,kind='curran',
       sources=['https://www.broadway.org/theatres/curran-theater-san-francisco','https://www.usmodernist.org/AF/AF-1925-06.pdf#page=115','https://media.umbraco.io/atg-digital/p42l142o/curran-tech-packet-2024-w-app-update-sound-10_3_24.pdf#page=3'],
       photos={'curran':'2017近景真实暖黄砖饰、通高三拱窗、线脚与铜灰高檐顶，竖向CURRAN字牌。','curran-side':'确认三连拱开窗、深色悬挑矩形雨棚和屋檐端部装饰。','curran-night':'夜间实拍记录红白竖招牌、入口暖白点灯与立面上照。'},
       structure='1922年历史剧院，浅色砖石立面、三组拱窗、屋檐装饰、深色雨棚和后台舞台盒体。',
       features=['实际三组高拱窗；真三维柱饰、细部凹凸线脚、檐口托饰、灰蓝斜屋檐与竖立红字招牌。','真实独立OSM轮廓与21m标签高度，剧院内部楼层分配未测。'],
       night='红白竖招牌及雨棚暖白灯泡、暖色入口光有夜照片直接验证。'),
  dict(id='toni-rembe-theater',uid=71504438,name='托尼·伦比剧院（盖瑞剧院）',en='Toni Rembe Theater (Geary Theater)',category='theatre',height=23.,floors=None,front=180,focus=78,kind='rembe',
       sources=['https://www.kqed.org/arts/13919294/geary-theater-new-name-toni-rembe-act','https://encorespotlight.com/wp-content/uploads/2023/02/the-headlands-american-conservatory-theatre-2023-Encore.pdf#page=6','https://commons.wikimedia.org/wiki/Category:Toni_Rembe_Theater'],
       photos={'rembe':'2017东侧实拍三座巨大拱窗、科林斯式柱、浅暖砖墙，三重弧形雨棚。','rembe-west':'西侧实拍确认横向顶部女儿墙、小方窗、栏杆与三段波状雨棚。','rembe-angle':'2012近景确认彩色镶饰拱窗刻纹、细部柱头与立面真实分区。'},
       structure='1910年历史剧院，古典石柱、砖石墙和独立悬挑弧形钢雨棚；内部主舞台结构未测。',
       features=['四根高柱分隔三组拱窗，顶部彩色镶饰横框与小方窗，深色三重拱形入口雨棚。','现名Toni Rembe，原Geary剧院，真实独立OSM轮廓和23m标签高度。'],
       night='雨棚暖色嵌灯、独立入口及拱窗模拟。'),
  dict(id='apple-union-square',uid=332223480,name='苹果联合广场店',en='Apple Union Square',category='retail',height=15.,floors=2,front=180,focus=70,kind='apple',
       sources=['https://www.apple.com/newsroom/2016/05/19Apple-Union-Square-Highlights-New-Design-Elements-Community-Programs/',
                'https://www.eocengineers.com/projects/apple-union-square-290/','https://www.archilovers.com/projects/183766/apple-union-square.html','https://www.ledcor.com/newsroom/press-releases/-ledcor-built-apple-flagship-store-opens-in-union-square--san-fr'],
       photos={'apple-back':'2018背面真实高透玻璃、细竖缝、大尺度灰色钢门、金属边壳和广场台阶。','apple-exterior':'2018高位背面图，灰色金属屋面及玻璃立面，与原位相邻建筑吻合。','apple-interior':'2016实拍上层树池、木台、无柱玻璃及大白色分区发光顶棚。',
               'apple-front-17':'2017实拍入口大厅原位，浅色水磨石、玻璃楼梯、矩形木桌和大面积LED顶棚。'},
       structure='2016年Foster + Partners设计，钢框玻璃门与不锈钢壳体、深悬挑夹层和光伏屋顶。',
       features=['南面两片42英尺（12.8m）高、20.5英尺（6.25m）宽门叶；北面8m高门叶。','真实两层挑空、连续玻璃与少量金属竖框、独立屋顶PV、玻璃楼梯和可见木台；不以窗格贴图代替玻璃。'],
       night='官方施工记录28块漫射LED天花，从真实玻璃透光；模拟柔和白色。')
]


def load(p):return json.loads(Path(p).read_text())
def save(p,v):p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')


def mats():
    return {
      'stone':MeshBuilder('mat_concrete_architectural',material_id='mat_concrete_architectural',base_color=(.73,.61,.45,1),metallic=.02,roughness=.82),
      'ivory':MeshBuilder('mat_stone_travertine_warm',material_id='mat_stone_travertine_warm',base_color=(.79,.76,.65,1),metallic=.02,roughness=.85),
      'grey':MeshBuilder('sf_union_grey_sandstone',base_color=(.42,.39,.34,1),roughness=.84,metallic=.02),
      'brick':MeshBuilder('sf_union_brick_ochre',base_color=(.52,.35,.19,1),roughness=.88,metallic=.01),
      'glass':MeshBuilder('mat_glass_clear_structural',material_id='mat_glass_clear_structural',base_color=(.55,.62,.68,1),metallic=.1,roughness=.35),
      'dark':MeshBuilder('sf_dark_steel',base_color=(.045,.051,.052,1),metallic=.48,roughness=.42),
      'roof':MeshBuilder('sf_dark_grey_roof',base_color=(.17,.20,.23,1),roughness=.78,metallic=.2),
      'gold':MeshBuilder('mat_metal_champagne_bronze',material_id='mat_metal_champagne_bronze',base_color=(.94,.72,.34,1),metallic=.44,roughness=.5),
      'silver':MeshBuilder('mat_metal_anodized_silver',material_id='mat_metal_anodized_silver',base_color=(.65,.68,.69,1),metallic=.5,roughness=.43),
      'red':MeshBuilder('sf_theater_dark_red',base_color=(.52,.055,.041,1),roughness=.59,metallic=.12),
      'led':MeshBuilder('LED_warm_marquee',base_color=(1,.80,.48,1),emissive=(1,.64,.30),roughness=.4,metallic=.05),
      'ledred':MeshBuilder('LED_red_marquee',base_color=(.92,.06,.042,1),emissive=(1,.06,.025),roughness=.42,metallic=.1)
    }


def front(poly,heading):
    angle=math.radians(heading);v=np.array([math.sin(angle),-math.cos(angle)])
    fs=[e for e in edges(poly) if e.length>5]
    return max(fs,key=lambda e:float(e.normal@v)+.015*min(e.length,60))


def ring_edge(p,hole):
    coords=list(hole.coords)
    return [Edge(a,b) for a,b in zip(coords,coords[1:]) if np.linalg.norm(np.asarray(a)-b)>.05]


def all_edges(poly):
    return edges(poly)+[e for r in poly.interiors for e in ring_edge(poly,r)]


def bands(e,mat,u0,u1,y,depth=.22,h=.17,n=1):
    for k in range(n):e.bar(mat,(u0+u1)/2,y+k*h,u1-u0,h,depth,depth*.43)


def punch(e,b,y0,y1,width,wall,trim,spacing=3.1,lights=True):
    if e.length<.6 or y1-y0<1.0:
        e.panel(wall,0,e.length,y0,y1);return
    n=max(1,round(e.length/spacing));step=e.length/n
    for j in range(n):
        a=j*step;c=(j+1)*step;pad=max(.12,min((step-width)/2,.52))
        u0=a+pad;u1=c-pad;low=y0+.56;high=y1-.48
        if u1-u0<.42 or high-low<.5:e.panel(wall,a,c,y0,y1);continue
        e.panel(wall,a,c,y0,low);e.panel(wall,a,c,high,y1)
        e.panel(wall,a,u0,low,high);e.panel(wall,u1,c,low,high)
        # Deep masonry jambs and separate true central window mullion. The
        # perimeter casing uses in-recess planes and one projecting sill,
        # avoiding repeated hidden box backs in high-rise window rows.
        d=-.29;e.panel(b['glass'],u0,u1,low,high,d)
        for u,flip in ((u0,False),(u1,True)):
            v=[e.point(u,low),e.point(u,low,d),e.point(u,high,d),e.point(u,high)]
            wall.add_quad(*(v[::-1] if flip else v))
        wall.add_quad(e.point(u0,low),e.point(u1,low),e.point(u1,low,d),e.point(u0,low,d))
        wall.add_quad(e.point(u0,high,d),e.point(u1,high,d),e.point(u1,high),e.point(u0,high))
        for u in (u0+.035,u1-.035):
            e.panel(trim,max(u0,u-.045),min(u1,u+.045),low,high,d+.075)
        for y in (low+.045,high-.045):
            e.panel(trim,u0,u1,max(low,y-.05),min(high,y+.05),d+.075)
        e.bar(trim,(u0+u1)/2,(high+low)/2,.055,high-low,.11,d+.075)
        e.bar(trim,(u0+u1)/2,low-.075,u1-u0+.12,.13,.22,.025)
        if lights and (int(y0*10)+j*3)%13==2:e.bar(b['led'],(u0+u1)/2,high-.10,(u1-u0)*.58,.035,.04,-.20)


def layer(poly,b,lo,hi,floors,wall,trim,spacing=3.25):
    y=np.linspace(lo,hi,floors+1)
    for e in all_edges(poly):
        for a,c in zip(y[:-1],y[1:]):
            punch(e,b,float(a),float(c),min(1.55,spacing*.54),wall,trim,spacing)
        bands(e,trim,0,e.length,hi-.09,.25,.18)
    cap(b['roof'],poly,hi)


def cornice(poly,b,y,depth=.65):
    for e in all_edges(poly):
        bands(e,b['ivory'],0,e.length,y,depth,.19,3)
        n=max(1,math.ceil(e.length/.68))
        for j in range(n):
            u=(j+.5)*e.length/n
            e.bar(b['ivory'],u,y-.23,.17,.32,depth*.75,depth*.35)


def arch(e,b,u,w,low,high,wall,trim,glazing=True,columns=False):
    """Fully carved round opening with masonry spandrels and recessed glazing."""
    a=u-w/2;c=u+w/2;r=w/2;spring=high-r
    if low>=spring-.15:return
    d=-.35
    if glazing:
        e.panel(b['glass'],a,c,low,spring,d)
    for k in range(20):
        aa=math.pi*k/20;bb=math.pi*(k+1)/20
        p=e.point(u+r*math.cos(aa),spring+r*math.sin(aa),0)
        q=e.point(u+r*math.cos(bb),spring+r*math.sin(bb),0)
        pg=e.point(u+r*math.cos(aa),spring+r*math.sin(aa),d)
        qg=e.point(u+r*math.cos(bb),spring+r*math.sin(bb),d)
        wall.add_quad(p,pg,qg,q)
        if glazing:
            tri=np.array([e.point(u,spring,d),qg,pg]);b['glass'].add_mesh(tri,np.array([0,1,2]))
        trim.add_tube(p,q,.11,8)
        r2=r+.16
        po=e.point(u+r2*math.cos(aa),spring+r2*math.sin(aa),.075)
        qo=e.point(u+r2*math.cos(bb),spring+r2*math.sin(bb),.075)
        trim.add_quad(p,q,qo,po)
        # Upper surrounding facade between arch curve and flat bounding box.
        x0,y0=u+r*math.cos(aa),spring+r*math.sin(aa);x1,y1=u+r*math.cos(bb),spring+r*math.sin(bb)
        wall.add_quad(e.point(x0,y0),e.point(x0,high+.20),e.point(x1,high+.20),e.point(x1,y1))
    for x,flip in [(a,False),(c,True)]:
        pts=[e.point(x,low),e.point(x,spring),e.point(x,spring,d),e.point(x,low,d)]
        wall.add_quad(*(pts if not flip else pts[::-1]))
        e.bar(trim,x,(low+spring)/2,.16,spring-low,.24,.045)
    e.bar(trim,u,low-.08,w+.22,.19,.32,.015)
    if glazing:
        for x in np.linspace(a+.13,c-.13,5):e.bar(b['dark'],float(x),(low+spring)/2,.055,spring-low,.09,d+.06)
        for y in np.linspace(low+.10,spring-.10,7):e.bar(b['dark'],u,float(y),w-.12,.045,.08,d+.055)
        e.bar(b['dark'],u,spring,w,.12,.10,d+.045)
        for theta in np.linspace(.23,math.pi-.23,6):
            b['dark'].add_tube(e.point(u,spring,d+.06),e.point(u+(r-.08)*math.cos(theta),spring+(r-.08)*math.sin(theta),d+.06),.035,6)


def star(mesh,cx,y,cz,r):
    ring=[]
    for k in range(10):
        a=math.pi/2+k*math.pi/5;rr=r if k%2==0 else r*.42
        ring.append((cx+rr*math.cos(a),y+rr*math.sin(a),cz))
    for side in (-1,1):
        for k in range(10):
            p=ring[k];q=ring[(k+1)%10]
            v=np.array([(cx,y,cz+side*.22),(p[0],p[1],cz),(q[0],q[1],cz)])
            mesh.add_mesh(v,np.array([0,1,2] if side==1 else [0,2,1]))


def beacon(p,b,h,foundation):
    # Full podium and broad shaft followed by photo-matched setbacks.
    f=front(p,270)
    for e in edges(p):
        e.panel(b['stone'],0,e.length,foundation,0)
    layer(p,b,0,68,17,b['brick'],b['ivory'],3.5)
    for e in edges(p):
        bands(e,b['ivory'],0,e.length,6.75, .3,.16,2)
        bands(e,b['ivory'],0,e.length,11.5, .36,.18,2)
        # High base pilasters and inset ornamental frames seen on both sides.
        for u in np.linspace(.45,e.length-.45,max(2,math.ceil(e.length/3.8))):
            e.bar(b['ivory'],float(u),6.0,.40,10.6,.32,.13)
            e.bar(b['ivory'],float(u),10.8,.78,.46,.46,.19)
    cornice(p,b,67.7,.49)
    up=orient(p.buffer(-2.8,join_style=2),sign=1)
    layer(up,b,68,85,4,b['brick'],b['ivory'],2.65)
    for e in edges(up):
        for u in np.linspace(.35,e.length-.35,max(2,math.ceil(e.length/3.25))):
            e.bar(b['ivory'],float(u),76.4,.36,15.8,.26,.12)
            e.bar(b['ivory'],float(u),83.3,.53,1.7,.33,.16)
        # Long narrow rooftop lounge glazing.
        e.panel(b['glass'],.1,e.length-.1,81.6,84.2,.025)
        for u in np.linspace(.12,e.length-.12,max(3,math.ceil(e.length/1.9))):
            e.bar(b['silver'],float(u),82.9,.1,2.65,.15,.10)
    cornice(up,b,84.5,.50)
    crown=orient(up.buffer(-.8,join_style=2),sign=1)
    for e in edges(crown):
        n=max(1,round(e.length/3.75))
        for j in range(n):
            a=j*e.length/n;c=(j+1)*e.length/n;u=(a+c)/2
            e.panel(b['brick'],a,c,85,90.2)
            e.bar(b['ivory'],a+.16,87.8,.32,5.65,.30,.08)
            e.bar(b['ivory'],c-.16,87.8,.32,5.65,.30,.08)
            # The crown has actual pointed brick motifs with pale borders.
            v=np.array([e.point(a+.16,90.15),e.point(u,92.8),e.point(c-.16,90.15)])
            b['brick'].add_mesh(v,np.array([0,1,2]))
            for u0 in (a+.15,c-.15):
                b['ivory'].add_tube(e.point(u0,90.1,.07),e.point(u,92.86,.07),.095,7)
            arch(e,b,u,min(1.30,(c-a)*.43),86.35,89.65,b['brick'],b['ivory'])
    cap(b['roof'],crown,90.3)
    center=crown.representative_point();b['silver'].add_cylinder(center.x,92.0,center.y,.08,.08,2.9,10)
    star(b['gold'],center.x,94.35,center.y,1.6)
    # Real marquee: dark fascia, gilded hand-built repeating small arch truss.
    w=min(9.0,f.length*.36);u=f.length*.56
    f.bar(b['dark'],u,3.6,w,.53,2.25,1.14)
    f.bar(b['gold'],u,3.92,w,.13,2.31,1.15)
    f.bar(b['gold'],u,3.28,w,.12,2.31,1.15)
    for a in np.linspace(u-w/2+.13,u+w/2-.13,25):
        b['gold'].add_tube(f.point(a-.13,3.72,2.25),f.point(a,3.38,2.25),.036,7)
        b['gold'].add_tube(f.point(a,3.38,2.25),f.point(a+.13,3.72,2.25),.036,7)
        f.bar(b['led'],float(a),3.24,.10,.05,.12,1.85)
    lettering(f,b['gold'],'BEACON GRAND',u,3.46,.30,2.30)
    for u0 in (u-w/2-.2,u+w/2+.2):
        f.bar(b['dark'],u0,2.0,.18,.68,.23,.15);f.bar(b['led'],u0,2.0,.075,.49,.05,.29)
    for e in edges(up):
        if e.normal[0]>.82 and e.length>6:
            # Open metal fire escape observed on high rear side.
            u=e.length*.55;d=.96
            for yy in (70.2,74.5,78.8):
                e.bar(b['silver'],u,yy,2.6,.11,1.03,d*.54)
                for x in np.linspace(u-1.2,u+1.2,14):e.bar(b['silver'],float(x),yy+.52,.035,.90,.04,d)
                e.bar(b['silver'],u,yy+.98,2.6,.05,.055,d)
                b['silver'].add_tube(e.point(u-1.05,yy,d+.05),e.point(u+1.05,yy+4.22,d+.05),.055,7)
                for s in range(15):e.bar(b['silver'],u-1.05+s*2.1/15,yy+s*4.22/15,.60,.06,.75,d*.57)


def flood(p,b,h,foundation):
    stone=b['grey'];trim=b['ivory']
    for e in all_edges(p):
        e.panel(stone,0,e.length,foundation,0)
        # Tall storefront bays, pink-grey granite base, deep recesses.
        punch(e,b,0,5.4,2.0,stone,trim,4.0)
        punch(e,b,5.4,9.4,1.9,stone,trim,3.55)
        # Rusticated stone courses of the lower two storeys.
        for y in [1.0,2.5,4.3,5.3,8.9]:bands(e,stone,0,e.length,y,.18,.10)
    y=np.linspace(9.4,h-1.6,11)
    for e in all_edges(p):
        for j,(lo,hi) in enumerate(zip(y[:-1],y[1:])):
            punch(e,b,float(lo),float(hi),1.65,stone,trim,3.25)
            if j in (0,3,6,8):bands(e,trim,0,e.length,hi-.12,.24,.12)
    for y in (9.3,22.6,36.9,46.6):cornice(p,b,y,.52 if y<44 else .70)
    for e in all_edges(p):
        e.panel(stone,0,e.length,h-1.35,h-.08)
        bands(e,trim,0,e.length,h-.18,.42,.20)
    cap(b['roof'],p,h-.20)
    # Real open inner light court remains clear, with parapet and discrete
    # roof plant on the surviving surrounding slab, visible in NAIP.
    centers=[]
    for x in np.arange(p.bounds[0]+3,p.bounds[2]-2,9):
        for z in np.arange(p.bounds[1]+3,p.bounds[3]-2,9):
            if p.buffer(-2.5).contains(Point(x,z)) and len(centers)<10:centers.append((x,z,1.2,1.5))
    hvac(b['roof'],b['silver'],b['dark'],p,centers,lambda x,z:h-.75)


def pilaster(e,b,u,y0,y1,w=.70):
    h=y1-y0
    e.bar(b['ivory'],u,(y0+y1)/2,w,h,.45,.17)
    e.bar(b['ivory'],u,y0+.21,w*1.45,.41,.64,.21)
    e.bar(b['ivory'],u,y1-.26,w*1.45,.52,.72,.21)
    for a in np.linspace(u-w*.34,u+w*.34,7):
        e.bar(b['grey'],float(a),(y0+y1)/2-.10,.032,h-.85,.055,.405)
    for a in np.linspace(u-w*.58,u+w*.58,5):
        x,y,z=e.point(float(a),y1-.43,.57)
        b['ivory'].add_sphere(x,y,z,.12,.22,.13,rings=5,sectors=8)


def marquee(e,b,w,u,waves):
    # Three gently arched Rembe canopies or the Curran straight canopy,
    # in original geometry with lit bulbs along the perimeter.
    y=4.15;depth=2.1
    n=60
    def curve(pos):
        if not waves:return y
        t=(pos-(u-w/2))/w
        return y+.56*max(0,math.sin(math.pi*((t*waves)%1)))
    for i in range(n):
        a=u-w/2+w*i/n;c=u-w/2+w*(i+1)/n;ya=curve(a);yc=curve(c)
        v=[e.point(a,ya,.08),e.point(a,ya,depth),e.point(c,yc,depth),e.point(c,yc,.08)]
        b['dark'].add_quad(*v)
        b['dark'].add_quad(*[e.point(a,ya-.18,depth),e.point(a,ya,depth),e.point(c,yc,depth),e.point(c,yc-.18,depth)])
        b['silver'].add_tube(e.point(a,ya+.025,depth+.025),e.point(c,yc+.025,depth+.025),.042,6)
        x,y1,z=e.point((a+c)/2,(ya+yc)/2-.18,depth-.12)
        b['led'].add_sphere(x,y1,z,.064,.045,.064,rings=4,sectors=8)
    for pos in (u-w/2,u+w/2):
        b['dark'].add_tube(e.point(pos,5.8,0.05),e.point(pos,curve(pos),depth),.045,8)


def theater(p,b,h,foundation,rembe=False):
    f=front(p,180)
    # Real auditorium/roof and side and rear masonry, plus recessed narrow
    # service windows only at intervals outside the documented main facade.
    for e in edges(p):
        if np.linalg.norm(e.a-f.a)<.01 and abs(e.length-f.length)<.02:continue
        e.panel(b['grey'],0,e.length,foundation,0)
        for y0,y1 in [(0,4.5),(4.5,10),(10,16.8),(16.8,h-.9)]:
            if e.length>11 and abs(e.normal[1])>.7:punch(e,b,y0,y1,1.0,b['brick'],b['grey'],4.7,False)
            else:e.panel(b['brick'],0,e.length,y0,y1)
    f.panel(b['grey'],0,f.length,foundation,0)
    # Ground-floor tall theatre doors and box offices, lower rusticated wall.
    n=6;step=f.length/n
    for j in range(n):
        a=j*step;c=(j+1)*step;u=(a+c)/2
        f.panel(b['ivory'],a,a+.30,0,4.0);f.panel(b['ivory'],c-.30,c,0,4.0)
        f.panel(b['ivory'],a,c,3.4,4.0)
        recessed_bay(f,b['grey'],b['dark'],b['glass'],a+.30,c-.30,.10,3.4,depth=.45,horizontal=3)
        for yy in (1.25,2.42):f.bar(b['gold'],u,yy,step-.76,.045,.12,-.32)
    # Three equally spaced tall openings bounded by substantial panel piers
    # as confirmed by the two independent theatre facades.
    left=f.length*.12;right=f.length*.88;spacing=(right-left)/3;w=spacing*.61
    y0=5.35;top=15.8 if rembe else 14.7
    f.panel(b['brick'],0,left,4.1,top+.4);f.panel(b['brick'],right,f.length,4.1,top+.4)
    for j in range(3):
        a=left+j*spacing;c=left+(j+1)*spacing;u=(a+c)/2
        f.panel(b['brick'],a,u-w/2,4.1,top+.4)
        f.panel(b['brick'],u+w/2,c,4.1,top+.4)
        f.panel(b['ivory'],u-w/2,u+w/2,4.1,y0)
        arch(f,b,u,w,y0,top,b['brick'],b['ivory'])
        f.panel(b['brick'],u-w/2,u+w/2,top+.20,top+.42)
        if rembe:
            # Colored mosaic spandrels are factual palette approximations;
            # original decorative tile geometry, no photograph reused.
            for k in range(12):
                xx=u-w/2+(k+.5)*w/12
                f.bar(b['gold'],xx,top+.55,w/12-.04,.42,.085,.10)
            f.bar(b['red'],u,top+.48,.56,.36,.10,.15)
        else:
            f.bar(b['ivory'],u,top+.52,w+.26,.18,.22,.13)
        f.bar(b['ivory'],u,y0-.18,w+.35,.25,.48,.15)
        for k in np.linspace(u-w/2+.14,u+w/2-.14,14):
            f.bar(b['ivory'],float(k),y0+.10,.060,.45,.09,.33)
    for u in np.linspace(left,right,4):
        pilaster(f,b,float(u),4.75,top+.65,.92 if rembe else .55)
    for u in (.30,f.length-.30):pilaster(f,b,u,4.15,top+.65,.55)
    # Projecting entablature, ornamented attic level, true cornice dentils.
    for yy in (4.12,top+.78,top+1.20,top+1.54):
        f.bar(b['ivory'],f.length/2,yy,f.length,.23,.70,.35)
    for u in np.linspace(.2,f.length-.2,math.ceil(f.length/.39)):
        f.bar(b['ivory'],float(u),top+1.28,.13,.25,.40,.43)
    attic_top=h-.42 if rembe else h-2.45
    f.panel(b['brick'],0,f.length,top+1.66,attic_top)
    for j in range(5):
        u=(j+.5)*f.length/5
        w0=min(2.9,f.length*.12)
        f.bar(b['ivory'],u,(top+1.68+attic_top)/2,w0,attic_top-top-1.68,.13,.085)
        f.bar(b['brick'],u,(top+1.72+attic_top)/2,w0-.25,max(.2,attic_top-top-2.02),.10,.18)
        if rembe:f.panel(b['dark'],u-.28,u+.28,top+2.04,attic_top-.25,.20)
        else:
            x,y,z=f.point(u,(top+1.68+attic_top)/2,.26)
            b['dark'].add_sphere(x,y,z,.28,.28,.060,rings=8,sectors=12)
    f.bar(b['ivory'],f.length/2,attic_top+.04,f.length,.24,.52,.3)
    # Rear building roof and real front sloping Curran roof piece.
    cap(b['roof'],p,h-.65)
    if not rembe:
        for j in range(max(2,round(f.length/.32))):
            u0=f.length*j/max(2,round(f.length/.32));u1=f.length*(j+1)/max(2,round(f.length/.32))
            b['roof'].add_quad(f.point(u0,attic_top,.10),f.point(u0,h,-1.75),f.point(u1,h,-1.75),f.point(u1,attic_top,.10))
            b['silver'].add_tube(f.point(u0,attic_top,.13),f.point(u0,h,-1.71),.035,6)
        for u in (1.0,f.length-1.0):
            x,y,z=f.point(u,h-.05,-1.62)
            b['gold'].add_lathe(x,z,[(.27,h-1),(.17,h-.70),(.35,h-.50),(.14,h-.27),(.03,h-.03)],segments=18)
    w=f.length*.89;u=f.length/2
    marquee(f,b,w,u,3 if rembe else 0)
    if not rembe:
        # Vertical historic CURRAN sign with warm-white backing and red
        # individual raised letters on the face; original vector strokes.
        u=f.length*.10
        f.bar(b['red'],u,11.3,1.05,8.9,.85,.71)
        f.bar(b['ivory'],u,11.3,.81,8.62,.06,1.16)
        for j,ch in enumerate('CURRAN'):
            lettering(f,b['ledred'],ch,u,14.58-j*1.23,.65,1.21)
        lettering(f,b['led'],'CURRAN',f.length/2,3.95,.25,2.14)
    else:
        lettering(f,b['gold'],'ACT',f.length/2,4.0,.29,2.14)
    for k in range(4):
        x,y,z=f.point((k+.5)*f.length/4,4.9,.28)
        b['led'].add_sphere(x,y,z,.105,.13,.095,rings=5,sectors=10)


def apple(p,b,h,foundation):
    # Glazed front and back in the actual two-storey high thin steel shell.
    # Dedicated physical alpha glass is required for the visible interior.
    glass=MeshBuilder('mat_glass_clear_structural',material_id='mat_glass_clear_structural',
                      base_color=(.75,.86,.90,.28),metallic=.02,roughness=.12,double_sided=True,alpha_mode='BLEND')
    b['apple-glass']=glass
    b['white']=MeshBuilder('LED_white_ceiling',base_color=(.93,.90,.81,1),emissive=(.7,.62,.49),metallic=.02,roughness=.63)
    b['wood']=MeshBuilder('sf_apple_oak',base_color=(.60,.40,.20,1),metallic=.01,roughness=.73)
    f=front(p,180);back=front(p,0)
    steel=b['silver'];floor=b['ivory'];dark=b['dark']
    # Photo-visible brushed steel facade with narrow true panel seams.
    for e in edges(p):
        e.panel(floor,0,e.length,foundation,0)
        if np.linalg.norm(e.a-f.a)<.03 or np.linalg.norm(e.a-back.a)<.03:continue
        row=math.ceil(e.length/1.5)
        for j in range(row):
            a=e.length*j/row;c=e.length*(j+1)/row
            e.panel(steel,a+.008,c-.008,0,h-1.25)
            e.bar(dark,c,(h-1.25)/2,.018,h-1.25,.025,.018)
    for e,south in [(f,True),(back,False)]:
        base=0.20 if south else 3.8;head=base+(12.8 if south else 8.0)
        head=min(h-1.02,head);a=.45;c=e.length-.45
        e.panel(steel,0,.45,0,h-.72);e.panel(steel,c,e.length,0,h-.72)
        if base>.2:e.panel(floor,.45,c,0,base)
        e.panel(steel,.45,c,head,h-.72)
        # Two giant 6.25 m door panels in the central span and spanning
        # fixed structural panes to either side.
        mid=e.length/2;positions=sorted(set([a,*[q for q in (mid-12.6,mid-6.25,mid,mid+6.25,mid+12.6) if a<q<c],c]))
        for x0,x1 in zip(positions[:-1],positions[1:]):
            e.panel(glass,x0+.026,x1-.026,base+.05,head-.04,.0)
            e.bar(steel,x0,(base+head)/2,.058,head-base,.14,.05)
        e.bar(steel,c,(base+head)/2,.08,head-base,.16,.04)
        e.bar(steel,e.length/2,head,e.length-.7,.12,.24,.035)
        e.bar(steel,e.length/2,base+.08,e.length-.7,.105,.22,.035)
    plate(floor,p, -.12,.08)
    cap(b['roof'],p,h-.30)
    for e in edges(p):e.bar(steel,e.length/2,h-.37,e.length,.68,.225,.065)
    # Mezzanine over north side and its clear glass balustrade.
    mid=p.intersection(box(p.bounds[0]-.1,p.bounds[1]-.1,p.bounds[2]+.1,0.0))
    if mid.geom_type=='Polygon':
        plate(floor,mid,5.05,5.30)
        for e in edges(mid):
            if e.normal[1]>.7:
                e.panel(glass,.12,e.length-.12,5.30,6.44,.015)
                e.bar(steel,e.length/2,6.44,e.length,.045,.055,.06)
    # Distinct white ceiling panels and narrow dark seams.
    for x in np.arange(p.bounds[0]+.6,p.bounds[2],2.0):
        for z in np.arange(p.bounds[1]+.7,p.bounds[3],3.4):
            q=p.intersection(box(x,z,x+1.90,z+3.30))
            if q.geom_type=='Polygon' and q.area>.4:cap(b['white'],q,h-1.12,down=True)
    # Solar modules on roof, geometrically separated and low profile.
    for x in np.arange(p.bounds[0]+1,p.bounds[2]-1,1.05):
        for z in np.arange(p.bounds[1]+1,p.bounds[3]-1,1.72):
            q=box(x,z,x+.96,z+1.61)
            if p.buffer(-.34).contains(q):
                b['roof'].add_box(x+.48,h-.19,z+.805,.99,.09,1.64)
                b['silver'].add_box(x+.48,h-.132,z+.805,.96,.024,.018)
                b['silver'].add_box(x+.48,h-.132,z+.805,.018,.025,1.61)
    # Oak display tables and original floating glass stair tread geometry.
    for x in np.arange(p.bounds[0]+2,p.bounds[2]-1,5.1):
        for z in np.arange(1.3,p.bounds[3]-1,4.2):
            if not p.buffer(-1.3).contains(Point(x,z)):continue
            b['wood'].add_box(x,.88,z,2.05,.09,.86)
            for dx in (-.88,.88):
                for dz in (-.32,.32):b['wood'].add_box(x+dx,.43,z+dz,.10,.86,.10)
            for dx in (-.61,0,.61):b['dark'].add_box(x+dx,.96,z,.23,.065,.20)
    cx=p.representative_point().x-9.0
    for j in range(29):
        z=7.2-j*.28;y=.13+j*5.1/29
        if not p.buffer(-.6).contains(Point(cx,z)):continue
        glass.add_box(cx,y,z,1.4,.075,.34)
        steel.add_box(cx-.69,y-.035,z,.08,.09,.36)


def base_shape(spec,feature,ground):
    prop=feature['properties'];lon=prop['centroidLon'];lat=prop['centroidLat']
    enu=LocalENU(lon,lat);raw=feature['geometry']['coordinates']
    ring=[enu.to_xz(*q[:2]) for q in raw[0]]
    holes=[[enu.to_xz(*q[:2]) for q in hole] for hole in raw[1:]]
    p=orient(Polygon(ring,holes),sign=1)
    values=[ground.sample(*q[:2]) for q in raw[0]]
    base=round(min(values)+.11,3)
    if spec['kind']=='beacon':base=29.75
    if not p.is_valid:raise ValueError(f'invalid source polygon {spec["uid"]}')
    return p,lon,lat,base,min(values)-base-2.55,values


def make_photo(meta,key,obs):
    m=meta[key];x=m['metadata']
    def val(k,default=''):
        return unescape(re.sub('<[^>]+>','',str(x.get(k,{}).get('value',default)))).strip()
    return {'source':m['page'],'author':val('Artist'),'license':val('LicenseShortName'),
            'date':val('DateTimeOriginal',val('DateTime')),
            'viewpoint':'elevatedStreet' if key in ('beacon-top','apple-exterior','apple-back') else 'streetLevel',
            'heightAboveGroundM':None,'altitudeEvidence':'拍摄离地高度没有可核实测量值。',
            'observation':obs}


def write_record(spec,res,meta):
    stats=res['stats'];i=spec['id']
    refs=[make_photo(meta,k,obs) for k,obs in spec['photos'].items()]
    refs.append({'source':NAIP,'author':'USDA Farm Service Agency / USGS The National Map','license':'Public Domain (US Government)','date':'accessed 2027-01-01',
                 'viewpoint':'orthorectifiedAerial','heightAboveGroundM':None,'altitudeEvidence':'正射图未公布本次航空摄影相机高度。',
                 'observation':'真实建筑完整平面、相邻街道与屋面、后院位置；结合实际照片地理配准校验。'})
    entry={'id':i,'name':spec['name'],'nameEn':spec['en'],'category':spec['category'],'heightM':spec['height'],'floors':spec['floors'],
           'lon':res['lon'],'lat':res['lat'],'baseAltM':res['base'],'replacesOsmIds':[spec['uid']],'countsTowardBuildingCoverage':True,
           'extentRadiusM':res['radius'],'yawDeg':0,'scale':1,'focusYawDeg':spec['front']+180,'focusPitchDeg':16 if spec['kind']!='beacon' else 23,
           'focusDistanceM':spec['focus'],'file':f'landmarks/{i}.glb','description':'；'.join(spec['features']),
           'author':AUTHOR,'generator':'pipeline/build_sf_union_square_heritage.py','license':'CC-BY-4.0','stats':stats}
    record={'architecturalAudit':{'officialName':spec['name'],'officialNameEn':spec['en'],'architecturalHeightM':spec['height'],'floors':spec['floors'],
              'structuralSystem':spec['structure'],'keyFeaturesVerified':spec['features']+[f'OSM way/{spec["uid"]} 完整源轮廓，USGS DTM基底 {res["base"]:.3f}m NAVD88；地面范围 {min(res["grounds"]):.3f}–{max(res["grounds"]):.3f}m。'],
              'referenceSources':[f'https://www.openstreetmap.org/way/{spec["uid"]}',NAIP,LIDAR]+spec['sources']+[q['source'] for q in refs if q['source']!=NAIP],
              'photoReferences':refs,'visualReferences':refs,
              'nightLighting':{'signature':spec['night'],'supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},
              'modelingNotes':'原始照片仅作事实视觉核查；几何与材质独立制作。未测的背立面细节、屋面设备、室内和灯光为近似。真实完整OSM轮廓，基底裙边伸入最低实际地面2.55m。'}}
    save(OUT/f'building/{i}.json',record)
    return entry


def main():
    OUT.joinpath('landmarks').mkdir(parents=True,exist_ok=True)
    g=RasterGrid(load(RAW/'raster/ground.json'))
    with zipfile.ZipFile(RAW/'osm/union-square.zip') as z:
        feats=json.loads(z.read('union-square/building.geojson'))['features']
    by={f['properties'].get('osm_id'):f for f in feats}
    meta=load(RAW/'photos/commons-meta.json')
    entries=[]
    for spec in SPECS:
        p,lon,lat,base,foundation,grounds=base_shape(spec,by[spec['uid']],g)
        b=mats()
        if spec['kind']=='beacon':beacon(p,b,spec['height'],foundation)
        elif spec['kind']=='flood':flood(p,b,spec['height'],foundation)
        elif spec['kind']=='apple':apple(p,b,spec['height'],foundation)
        else:theater(p,b,spec['height'],foundation,rembe=spec['kind']=='rembe')
        stats=write_glb(OUT/f'landmarks/{spec["id"]}.glb',list(b.values()),scene_name=spec['en'])
        print(spec['id'],stats,flush=True)
        r=max(math.hypot(x,z) for x,z in p.exterior.coords)+3.0
        entries.append(write_record(spec,dict(stats=stats,lon=lon,lat=lat,base=base,radius=r,grounds=grounds),meta))
    save(RAW/'heritage-entries.json',{'landmarks':entries})

if __name__=='__main__':main()
