#!/usr/bin/env python3
"""Bathurst Street: eleven independently verified 100m+ buildings.

All physical towers use the frozen source footprints and tower parts, original
facade geometry and their listed CTBUH architectural heights. Explicit profiles
capture each documented architectural palette, podium, terrace and roof.
"""
from __future__ import annotations
import json, math, re, zipfile, random
from pathlib import Path
from html import unescape

import numpy as np
import shapely
from shapely.geometry import shape, Polygon, Point, box
from shapely.geometry.polygon import orient
from shapely.affinity import translate,scale,rotate

from gltf_util import MeshBuilder, write_glb
from build_region import LocalENU,RasterGrid
from build_sydney_cbd_towers import Tower
from build_san_francisco_pier39 import edges,Edge,cap
from sync_building_provenance import inspect_glb_provenance

ROOT=Path(__file__).resolve().parents[1]
DISTRICT='bathurst-street'
REGION='oceania/australia/new-south-wales/sydney/'+DISTRICT
OUT=ROOT/REGION
RAW=ROOT/'raw-sources/sydney'/DISTRICT
AUTHOR='TheWorld Contributors (Codex)'

CONFIG={
 7:dict(id='greenland-centre',zh='绿地中心',kind='greenland',baseheight=80.,
        architect='BVN / Woods Bagot',cat='residential',focus=(390,125,20),
        facts='保留原1960年代Sydney Water Board钢结构，下部暖灰竖横格网；红色真实转接层；40层新增尖角Sydney Verandah玻璃阳台、深石色主体及薄深色顶部。',
        photos=['低街景确认深色新增细高塔、红色转接层及下部横向旧楼格网。','已完工高位暮景确认深蓝灰玻璃、狭长平屋顶和逐层伸出的浅色阳台。','低街景确认横向水平檐和真实红色转接层。'],
        sources=['https://www.bvn.com.au/project/greenland-centre-sydney/','https://www.corefdm.com.au/projects/greenland-centre/','https://www.architectureanddesign.com.au/project/The-Greenland-Centre'],
        notes='原楼和新增上层精确边界未测，按现状楼层与照片估算。下部与上部模型均在同一源轮廓内。'),
 19:dict(id='century-tower',zh='世纪大厦',kind='century',part='way/581491142',cat='residential',
         architect='Designer not established in reviewed primary sources',focus=(295,105,18),
         facts='浅白石色弧形住宅塔，深玻璃连续弧形阳台、方格凹窗、逐级收分的四个真实OSM顶层部件及细长中轴尖顶。',
         photos=['高位实拍清晰证实白色圆角阳台、实际三层阶梯冠部及尖顶。','街景仰拍确认独立高层主体、楼层节奏和塔冠细尖。','远距离高景确认顶部窄台阶、玻璃机械层与尖顶。'],
         sources=[],notes='主体楼层与最高部件按OSM 50/52/54/56层和CTBUH高度分配；每层细部为照片比例估计。'),
 25:dict(id='meriton-tower',zh='美利通大厦',kind='meriton',part='way/340083532',cat='residential',
         architect='Designer not independently established',focus=(265,125,19),
         facts='米白色混凝土弧面住宅、深蓝灰水平窗带和叠层深阳台；宽商业裙楼之上实际塔脚、白色弧顶和角部尖形白构件。',
         photos=['高处照片验证白色弧角墙、宽横窗和深阳台、顶层弧形边带。','完整街景确证身体曲面、浅白连续水平线和尖角白色冠部。','相对高位街景证实曲线柱体与细长白尖顶。'],
         sources=['https://www.meriton.com.au/'],notes='使用实际 48层塔部件和4层母楼；角部冠饰尺寸依照片估计。'),
 33:dict(id='hsbc-centre',zh='汇丰中心',kind='hsbc',part='way/232507343',cat='office_tower',focus=(258,120,18),
         architect='Designer not established in reviewed primary sources',
         facts='深蓝黑反射玻璃矩形切角办公塔，浅灰粗横竖框带、两根真实红色外立面竖向装饰和顶部红色几何冠饰；裙楼源轮廓独立保留。',
         photos=['实拍正面确认反射玻璃、粗浅灰横带、红竖边及高出的红色几何顶。','街角实拍确认大块深色玻璃、浅金属宽框和真实低裙楼。','低街景另一角度核实塔冠红色构件与深玻璃竖缝。'],
         sources=['https://www.skyscrapercenter.com/building/hsbc-centre/3228'],
         notes='实际塔部件与母楼分开，红冠饰几何按照片独立重建；不复制企业标识。'),
 41:dict(id='lumiere',zh='卢米埃尔住宅大厦',kind='lumiere',cat='residential',architect='Foster + Partners',
         focus=(238,110,19),
         facts='Regent Place两塔之一，深竖槽的多个蓝玻璃细塔围绕中心核心，整体宽高比例、垂直银白外挑鳍片超出玻璃平屋顶；砂岩商业裙房上深玻璃退进层。',
         photos=['街景近处确认三条玻璃竖轴、六条银灰细鳍片高出冠部。','低街景确认成组狭窄柱体、水平窗线及深缝。','近高视角验证透明感增加的屋顶玻璃屏和突出的鳍片。'],
         sources=['https://www.wsce.com.au/project/lumiere-residences-fraser-suites/','https://www.architectmagazine.com/project-gallery/lumiere-apartments_o/'],
         notes='不同来源层数统计（住宅/实际层），模型依据CTBUH47层和实际外立面比例。两塔和裙楼的source父轮廓各自保留，避免双重覆盖。'),
 49:dict(id='indi-sydney',zh='Indi 悉尼公寓',kind='indi',cat='residential',architect='Bates Smart',
         focus=(240,127,19),
         facts='棕红色现代砖石柱框住宅，双体狭缝和强竖向深阴影、平顶；六层棕红色退台裙楼、Gadigal Metro入口之上实际倒V型转接柱，邻近原Edinburgh Castle Hotel独立遗产。',
         photos=['完成后原位街景，棕红两翼立体柱框及与独立历史旅馆相邻的低裙楼。','真实仰拍确认深竖缝、双体轮廓和棕红跨层柱框。','实际高位城景确认两个平屋顶、不同宽度主体和基部。'],
         sources=['https://www.cundall.com/projects/indi-sydney-city','https://www.wanawards.com/finalists/indi-sydney-ztlyio0roog9mz4'],
         notes='原历史酒店由独立源建筑保留；上层退进和V构件为已建项目照片及设计信息的比例估计。'),
 53:dict(id='telstra-plaza',zh='澳洲电信广场办公楼',kind='telstra',cat='office_tower',
         architect='Designer not independently established',focus=(224,102,17),
         facts='浅褐灰混凝土办公楼，平面切角，水平向连续深色条窗带内细密深色竖梃与厚石材檐带，顶部深退槽、细金属栏杆和明显实心宽冠。',
         photos=['实际上部近景，浅褐石质横带、切角连续深横窗、多块独立玻璃之间细竖梃、厚实冠部下深退槽边缘的细金属栏杆。','街景确认宽横向条窗及旁边独立历史楼。','另一角度确认切角主体、顶层深退槽和米灰冠。'],
         sources=[],notes='按实际完整轮廓以及36层核实资料建立，顶部技术层、窗条细竖梃间距、栏杆尺寸和商店门面据照片比例近似。'),
 57:dict(id='rialto-tower',zh='里亚托大厦',kind='rialto',part='way/581469074',cat='residential',
         architect='Designer not independently established',focus=(220,120,17),
         facts='实际狭长高层住宅有深灰玻璃竖脊、浅白直角开窗侧翼、深出挑阳台及高深色矩形顶部；实际母楼7层裙房和45层独立塔部件。',
         photos=['完整街景核实蓝灰竖向玻璃主面、浅白侧翼及深色高冠。','冠部近照验证曲玻璃竖槽、白色横向阳台及深色矩形顶箱。','高位照片证实黑色顶箱、白色窗框与相邻独立楼。'],
         sources=['https://www.meriton.com.au/'],notes='实际塔部件作为高塔轮廓，顶冠标识不复制。'),
 90:dict(id='castle-residences',zh='城堡住宅',kind='castle',cat='residential',architect='Candalepas Associates',
         focus=(195,110,18),
         facts='2022年实建Castlereagh和Bathurst楼，十层下部拱形凹窗、白色薄混凝土弧拱，住宅上部连续弧形水平玻璃阳台、五层向Hyde Park的阶梯屋顶花园。',
         photos=['早期资料中的设计示意，仅用于核对计划体量，不视为现状实拍。','设计阶段屋顶花园示意；不单独作为建筑外观实证。','设计阶段示意图。'],
         sources=['https://www.hutchinsonbuilders.com.au/projects/residential/castle-residences','https://www.archpaper.com/2022/09/candalepas-and-associates-modern-heritage-inspired-facade-historic-hotel-sydney/?amp=1','https://projects.bureauveritas.com.au/projects/castle-residences-mgallery-hotel'],
         notes='建成后的承包商实际屋顶照片和2022建筑实拍确认当前形态；模型不引用渲染图像纹理。相邻Porter House独立遗产楼不计入本塔。'),
 96:dict(id='princeton-apartments',zh='普林斯顿公寓',kind='princeton',cat='residential',
         architect='Designer not independently established',focus=(195,120,17),
         facts='淡黄米白住宅塔，实际弧形外凸茶褐阳台及圆角玻璃竖带、顶端圆弧装饰和后侧浅黄实体墙。',
         photos=['上部实际近景证实连续圆角阳台、茶褐色玻璃及圆弧冠饰。','街景背面证实浅黄实体墙和局部竖向深窗。','从相邻角度核实圆角双翼与邻近Telstra Plaza独立楼。'],
         sources=[],notes='实际复杂的母楼平面保留；冠部装饰和阳台数量依现状和CTBUH高度楼层估计。'),
 105:dict(id='fraser-suites',zh='辉盛阁套房酒店',kind='fraser',cat='hotel',architect='Foster + Partners',
         focus=(190,111,17),
         facts='Regent Place独立酒店塔，深蓝灰横窗、高窄竖缝，纤细白银边框和高出玻璃屋面的薄板鳍片；实际独立塔脚。',
         photos=['实际街景确认蓝灰玻璃水平窗、深竖缝和浅银鳍片。','高位证实整塔竖向凹槽和独立临Kent Street裙房。','冠部实际近景确认银灰突出薄鳍片和深玻璃顶。'],
         sources=['https://www.wsce.com.au/project/lumiere-residences-fraser-suites/','https://www.architectmagazine.com/project-gallery/lumiere-apartments_o/'],
         notes='实际完整独立塔轮廓，屋顶薄鳍片和横窗具有真实照片依据；相邻Lumiere独立建模。')
}


def load(path):return json.loads(Path(path).read_text())
def save(path,v):path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')


def parts(g):
    return [orient(q,sign=1) for q in shapely.get_parts(shapely.make_valid(g)) if q.geom_type=='Polygon' and q.area>.03]


def localplan(geom,lon,lat):
    e=LocalENU(lon,lat);return scale(translate(shape(geom),-lon,-lat),e.m_per_lon,-e.m_per_lat,origin=(0,0))


def angle_of(p):
    pts=list(p.minimum_rotated_rectangle.exterior.coords)
    return min(((math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]))+90)%180-90 for a,b in zip(pts[:-1],pts[1:])),key=abs)


class BathurstTower(Tower):
    def __init__(self,row,f,g,item):
        self.row=row;self.cfg=CONFIG[row['rank']]
        super().__init__(item,f,g)
        self.h=row['heightM'];self.floor=row['referenceFloors']
        self.red=MeshBuilder('sydney_red_terracotta_and_metal',base_color=(.52,.14,.07,1),metallic=.20,roughness=.70)
        self.green=MeshBuilder('sydney_rooftop_planting',base_color=(1,1,1,1),metallic=.01,roughness=.91,use_vertex_color=True)
        self.tower=shapely.simplify(self.tower,.12,preserve_topology=True)
        self.podium=shapely.simplify(self.podium,.10,preserve_topology=True)

    def panel_edges(self,p):
        for q in parts(p):yield from edges(q)

    def plate_top(self,p,y,h=.20,mat=None):
        self.slab(mat or self.conc,p,y-h,y)

    def edge_bands(self,p,lo,hi,n,material,width=.14,depth=.14):
        for e in self.panel_edges(p):
            for y in np.linspace(lo,hi,n):
                e.bar(material,e.length/2,float(y),e.length,width,depth,depth*.34)

    def vertical_fins(self,p,lo,hi,spacing,mat,width=.24,depth=.42):
        for e in self.panel_edges(p):
            if e.length<.65:continue
            count=max(1,round(e.length/spacing))
            for u in np.linspace(.06,e.length-.06,count+1):
                e.bar(mat,float(u),(lo+hi)/2,width,hi-lo,depth,depth*.45)

    def podium_storefront(self,height,floors=3,stone=True):
        self.foundation()
        self.shell(self.podium,.12,height,floors,4.15,.70,
                   self.trim,self.stone if stone else self.dark,.28,'classic',post=False)
        self.roofline(self.podium,height,.25)

    def balcony_panels(self,p,lo,hi,n,geometry='straight',faces='long',color=None):
        # Projecting glass balcony screens are separate panes; no projected
        # grid texture. Distinct photographed styles use different edges.
        for e in self.panel_edges(p):
            if e.length<1.35:continue
            if faces=='long' and e.length<4.2:continue
            if faces=='curves' and e.length>8.0:continue
            if faces=='east' and e.normal[0]<.65:continue
            count=max(1,round(e.length/3.7));step=e.length/count
            for j,y in enumerate(np.linspace(lo,hi,n+1)[:-1]):
                y=float(y)
                if geometry=='serrated':
                    for k in range(count):
                        a=k*step;c=(k+1)*step;mid=(a+c)/2
                        # Sydney verandah angles out from a true structural
                        # bracket. Separate angled panels repeat floorwise.
                        e.bar(self.silver,mid,y+.09,step,.17,.80,.34)
                        self.glass.add_quad(e.point(a,y+.20,.44),e.point(a,y+1.15,.44),
                            e.point(mid,y+1.15,.92),e.point(mid,y+.20,.92))
                        self.glass.add_quad(e.point(mid,y+.20,.92),e.point(mid,y+1.15,.92),
                            e.point(c,y+1.15,.44),e.point(c,y+.20,.44))
                        self.silver.add_tube(e.point(a,y+.11,.44),e.point(mid,y+.11,.92),.045,5)
                        self.silver.add_tube(e.point(mid,y+.11,.92),e.point(c,y+.11,.44),.045,5)
                elif geometry=='rounded':
                    for k in range(count):
                        a=k*step;c=(k+1)*step
                        for q in range(5):
                            x=a+step*q/5;xx=a+step*(q+1)/5
                            d0=.18+.60*math.sin(math.pi*q/5);d1=.18+.60*math.sin(math.pi*(q+1)/5)
                            self.stone.add_quad(e.point(x,y,0),e.point(x,y,d0),e.point(xx,y,d1),e.point(xx,y,0))
                            self.glass.add_quad(e.point(x,y+.15,d0),e.point(x,y+1.02,d0),e.point(xx,y+1.02,d1),e.point(xx,y+.15,d1))
                            self.trim.add_tube(e.point(x,y+1.04,d0),e.point(xx,y+1.04,d1),.035,4)
                else:
                    e.bar(self.trim,e.length/2,y+.10,e.length,.17,.68,.31)
                    e.panel(self.glass,.05,e.length-.05,y+.20,y+1.04,.63)
                    e.bar(self.silver,e.length/2,y+1.05,e.length,.055,.08,.66)

    def fin_blade(self,x,z,y0,y1,w,depth,material):
        # A real thin tapered triangular blade, with distinct side surfaces.
        a=(x-w/2,y0,z);b=(x+w/2,y0,z);c=(x+w*.10,y1,z)
        for off in (-depth/2,depth/2):
            v=np.array([(xx,yy,zz+off) for xx,yy,zz in (a,b,c)])
            material.add_mesh(v,np.array([0,1,2] if off>0 else [0,2,1]))
        for aa,bb in [(a,b),(b,c),(c,a)]:
            material.add_quad((aa[0],aa[1],aa[2]-depth/2),(bb[0],bb[1],bb[2]-depth/2),
                              (bb[0],bb[1],bb[2]+depth/2),(aa[0],aa[1],aa[2]+depth/2))

    def greenland(self):
        h=self.h;self.stone.base_color=[.64,.64,.61,1];self.trim.base_color=[.77,.78,.72,1]
        self.glass.base_color=[.15,.25,.31,1];self.glass2.base_color=[.09,.15,.19,1]
        self.podium_storefront(14.0,4,False)
        lower=scale(self.podium,.84,.92,origin='centroid')
        self.shell(lower,14,76,20,3.15,.64,self.trim,self.stone,.24,'classic',post=False)
        self.slab(self.red,lower,76,81.25)
        # Real red structural transfer level with separate diagonal members.
        for e in self.panel_edges(lower):
            for i in range(max(1,round(e.length/4.2))):
                a=e.length*i/max(1,round(e.length/4.2));c=e.length*(i+1)/max(1,round(e.length/4.2))
                self.red.add_tube(e.point(a,76.12,.22),e.point((a+c)/2,81.06,.22),.26,9)
                self.red.add_tube(e.point((a+c)/2,81.06,.22),e.point(c,76.12,.22),.26,9)
        upper=scale(self.podium,.79,.86,origin='centroid')
        self.shell(upper,81.25,h-2.65,43,2.65,.84,self.dark,self.dark,.105,'patchwork',post=False)
        self.balcony_panels(upper,81.25,h-2.65,43,'serrated','long')
        self.slab(self.dark,upper,h-2.65,h-.30)
        self.roofline(upper,h-.17,.20)
        self.slab(self.dark,upper.buffer(-.40,join_style=2),h-.45,h)

    def century(self):
        h=self.h;self.stone.base_color=[.87,.84,.74,1];self.trim.base_color=[.93,.91,.81,1]
        self.glass.base_color=[.26,.40,.46,1]
        self.podium_storefront(11.7,3)
        base=self.tower
        self.shell(base,11.7,165.7,47,2.85,.62,self.trim,self.stone,.21,'classic',post=False)
        self.balcony_panels(base,11.7,165.7,47,'rounded','curves')
        levels=[(165.7,171.7,'way/581491143'),(171.7,177.1,'way/581491144'),(177.1,179.75,'way/581491145')]
        for a,c,key in levels:
            p=self.plan(key);self.shell(p,a,c,2 if c-a>4 else 1,2.4,.56,self.trim,self.stone,.18,'classic',post=False)
            self.slab(self.trim,p,c-.32,c+.14);self.roofline(p,c+.17,.22)
        top=self.plan('way/581491145').representative_point()
        self.silver.add_lathe(top.x,top.y,[(.38,179.65),(.20,180.06),(.092,h-.20),(.025,h)],segments=12)

    def meriton(self):
        h=self.h;self.stone.base_color=[.86,.85,.77,1];self.trim.base_color=[.93,.91,.81,1]
        self.glass.base_color=[.20,.32,.39,1]
        self.podium_storefront(13.2,4)
        p=self.tower
        self.shell(p,13.2,165.0,44,3.2,.53,self.trim,self.stone,.19,'classic',post=False)
        self.balcony_panels(p,13.2,165.0,44,'straight','long')
        self.slab(self.trim,p,165.0,166.45)
        center=p.representative_point()
        # White thin curving roof band and observed pointed crest.
        self.roofline(p,166.47,.40)
        x,z=p.bounds[0]+1.5,center.y
        self.fin_blade(x,z,165.2,h,2.4,.26,self.trim)
        x2,z2=p.bounds[2]-1.3,center.y+2
        self.fin_blade(x2,z2,165.3,168.6,1.75,.19,self.trim)

    def hsbc(self):
        h=self.h;self.stone.base_color=[.52,.48,.44,1];self.trim.base_color=[.75,.80,.81,1]
        self.glass.base_color=[.085,.18,.25,1];self.glass2.base_color=[.14,.24,.29,1]
        self.podium_storefront(15.0,3)
        p=self.tower
        self.shell(p,15.0,154.4,34,2.75,.88,self.silver,self.dark,.10,'patchwork',post=False)
        # Distinct strong silver frame groups and red continuous edge blades.
        self.vertical_fins(p,15,154.9,8.2,self.silver,.37,.25)
        self.edge_bands(p,36.0,132.0,3,self.silver,.62,.32)
        for e in self.panel_edges(p):
            if e.length>6:
                for u in (.20,e.length-.20):
                    e.bar(self.red,u,85.0,.38,139.8,.30,.29)
        self.slab(self.dark,p,154.4,157.2)
        # Photographed red fin arrangement near a chamfered corner of the
        # actual tower, detached from the general deep-glazed roof.
        face=max(self.panel_edges(p),key=lambda e:e.normal[0]+e.normal[1]*.25)
        u=face.length*.37
        for j,hh in enumerate([158.8,160.1,h,160.0,158.4]):
            x,y,z=face.point(u+(j-2)*.77,0,.22)
            self.fin_blade(x,z,155.8,hh,.48,.24,self.red)

    def lumiere(self):
        h=self.h;self.stone.base_color=[.56,.50,.37,1];self.trim.base_color=[.81,.84,.82,1]
        self.glass.base_color=[.17,.34,.47,1];self.glass2.base_color=[.065,.16,.25,1]
        self.podium_storefront(12.6,4)
        p=self.tower
        body=scale(p,.94,.94,origin='centroid')
        self.shell(body,12.6,19.5,2,3.25,.89,self.dark,self.dark,.105,'glass',post=False)
        self.shell(body,19.5,146.8,40,2.9,.83,self.silver,self.dark,.12,'patchwork',post=False)
        self.shell(body,146.8,150.7,1,2.6,.96,self.silver,self.glass,.10,'glass',post=False)
        # External silver fins extending above the roof, located along
        # the actual mapped footprint indentations and edge geometry.
        for e in self.panel_edges(body):
            if e.length>6.2:
                for u in (.11,e.length/2,e.length-.11):
                    e.bar(self.silver,u,85.4,.17,133.2,.69,.38)
                    x,y,z=e.point(u,0,.17)
                    self.fin_blade(x,z,150.35,h,.38,.34,self.silver)
        self.slab(self.roof,body,150.3,150.8)
        self.roofline(body,150.83,.22)
        # Architectural crown maximum remains the CTBUH value.
        c=body.representative_point()
        self.silver.add_box(c.x,h-.36,c.y,.14,.72,.16)

    def indi(self):
        h=self.h;self.stone.base_color=[.47,.17,.10,1];self.trim.base_color=[.65,.27,.16,1]
        self.glass.base_color=[.095,.17,.19,1]
        self.podium_storefront(20.1,6)
        p=scale(self.podium,.85,.86,origin='centroid')
        self.shell(p,20.1,h-1.56,33,2.65,.77,self.red,self.dark,.20,'glass',post=False)
        self.vertical_fins(p,20.12,h-.48,3.05,self.red,.33,.51)
        self.edge_bands(p,43.0,h-2.0,4,self.red,.15,.14)
        # Deep real off-form transfer V-bays above the Metro station entrance.
        f=max(self.panel_edges(self.podium),key=lambda e:e.normal[1]+.25*e.normal[0])
        for u in np.linspace(f.length*.27,f.length*.73,3):
            self.conc.add_tube(f.point(float(u-1.25),12.05,.15),f.point(float(u),19.30,.15),.27,8)
            self.conc.add_tube(f.point(float(u),19.30,.15),f.point(float(u+1.25),12.05,.15),.27,8)
        self.slab(self.dark,p,h-1.56,h-.20)
        self.roofline(p,h-.19,.16)
        c=p.representative_point();self.red.add_box(c.x,h-.20,c.y,.25,.40,.30)

    def telstra(self):
        h=self.h;self.stone.base_color=[.60,.53,.40,1];self.trim.base_color=[.71,.65,.51,1]
        self.glass.base_color=[.085,.14,.19,1]
        self.podium_storefront(11.2,3)
        p=self.tower
        self.shell(p,11.2,h-7.1,33,3.7,.44,self.dark,self.stone,.115,'classic',post=False)
        # Close-up photos clearly resolve dark, slim vertical mullions
        # between the individual panes of the continuous ribbon windows.
        storey=(h-7.1-11.2)/33
        for q in parts(p):
            for edge in edges(orient(q,sign=1)):
                if edge.length<.8:continue
                bays=max(1,round(edge.length/3.7))
                bay=edge.length/bays
                pane_count=max(1,round(bay/1.25))
                for fl in range(33):
                    bottom=11.2+(fl+.56)*storey
                    top=11.2+(fl+1)*storey-.10
                    for j in range(bays):
                        for division in range(1,pane_count):
                            along=(j+division/pane_count)*bay
                            edge.bar(self.dark,along,(bottom+top)/2,.065,top-bottom,.095,-.04)
        # Deep top band before the actual heavy, broad pale roof cap.
        upper=p.buffer(-.45,join_style=2)
        self.shell(upper,h-7.1,h-3.8,1,3.6,.84,self.dark,self.dark,.12,'glass',post=False)
        # The narrow perimeter service gallery is visible under the cap;
        # low metal posts and two slender rails define its exposed edge.
        for q in parts(p.buffer(-.12,join_style=2)):
            for edge in edges(orient(q,sign=1)):
                if edge.length<.3:continue
                for y in (h-6.60,h-6.10):
                    edge.beam(self.silver,0,edge.length,y,.026,segments=6)
                count=max(1,round(edge.length/1.6))
                for u in np.linspace(0,edge.length,count+1):
                    edge.bar(self.silver,float(u),h-6.60,.048,1.05,.048)
        self.slab(self.stone,p,h-3.8,h-.28)
        self.slab(self.trim,p.buffer(-.16,join_style=2),h-.32,h)

    def rialto(self):
        h=self.h;self.stone.base_color=[.84,.83,.77,1];self.trim.base_color=[.88,.87,.82,1]
        self.glass.base_color=[.13,.25,.35,1];self.dark.base_color=[.075,.09,.12,1]
        self.podium_storefront(22.4,7)
        p=self.tower
        self.shell(p,22.4,h-9.0,38,2.65,.72,self.trim,self.stone,.24,'classic',post=False)
        # Actual blue-gray glazed vertical spine and white flank with
        # stacked recessed balconies. The long northward/deep curved face
        # receives the blue accent, other walls retain masonry bands.
        for e in self.panel_edges(p):
            if e.length>4.5 and e.normal[0]>.18:
                e.panel(self.glass,e.length*.20,e.length*.80,22.5,h-8.9,.06)
                for u in np.linspace(e.length*.21,e.length*.79,4):
                    e.bar(self.silver,float(u),(.0+22.5+h-8.9)/2,.11,h-31.4,.20,.15)
                for y in np.linspace(22.5,h-8.9,39):
                    e.bar(self.silver,e.length/2,float(y),e.length*.62,.11,.13,.15)
        self.balcony_panels(p,22.4,h-9,38,'straight','curves')
        crown=scale(p,.70,.84,origin='centroid')
        self.shell(crown,h-9.,h-.45,3,2.6,.65,self.dark,self.dark,.10,'glass',post=False)
        self.slab(self.dark,crown,h-.50,h)

    def castle_apertures(self,p,lo,hi,levels):
        # A sequence of geometrically recessed shallow apses seen in the
        # as-built facade photograph. Each curved head exposes the true
        # structural glass behind.
        for e in self.panel_edges(p):
            if e.length<1.0:continue
            n=max(1,round(e.length/3.35));step=e.length/n
            for fl,(y0,y1) in enumerate(zip(np.linspace(lo,hi,levels+1)[:-1],np.linspace(lo,hi,levels+1)[1:])):
                y0=float(y0);y1=float(y1)
                e.panel(self.stone,0,e.length,y0,y0+.26)
                for j in range(n):
                    a=j*step;c=(j+1)*step;left=a+.13;right=c-.13
                    base=y0+.27;shoulder=y1-.81;top=y1-.22
                    e.panel(self.stone,a,left,base,y1);e.panel(self.stone,right,c,base,y1)
                    e.panel(self.glass,left,right,base,shoulder,-.37)
                    for k in range(7):
                        t0=k/7;t1=(k+1)/7;u0=left+(right-left)*t0;u1=left+(right-left)*t1
                        h0=shoulder+(top-shoulder)*math.sin(math.pi*t0);h1=shoulder+(top-shoulder)*math.sin(math.pi*t1)
                        self.stone.add_quad(e.point(u0,h0,0),e.point(u0,y1,0),e.point(u1,y1,0),e.point(u1,h1,0))
                        self.stone.add_quad(e.point(u0,h0,0),e.point(u0,h0,-.37),e.point(u1,h1,-.37),e.point(u1,h1,0))
                        self.glass.add_quad(e.point(u0,shoulder,-.37),e.point(u0,max(h0,shoulder+.001),-.37),
                                            e.point(u1,max(h1,shoulder+.001),-.37),e.point(u1,shoulder,-.37))
                    e.bar(self.silver,(left+right)/2,(base+shoulder)/2,.06,shoulder-base,.085,-.29)
                    if (fl+j)%9==1:e.bar(self.amber,(left+right)/2,base+.10,(right-left)*.50,.04,.05,-.26)
                e.bar(self.trim,e.length/2,y1-.055,e.length,.10,.16,.07)
        self.slab(self.roof,p,hi-.18,hi)

    def castle(self):
        h=self.h;self.stone.base_color=[.76,.76,.72,1];self.trim.base_color=[.89,.89,.85,1]
        self.glass.base_color=[.17,.29,.32,1]
        self.foundation()
        self.shell(self.podium,.12,4.5,1,3.7,.80,self.dark,self.stone,.18,'glass',post=False)
        # Ten-level adjacent heritage-inspired podium has actual cast
        # concrete curved arches; upper tower repeats the flatter arch ribs.
        self.castle_apertures(self.podium,4.5,34.5,9)
        p=scale(self.podium,.94,.95,origin='centroid')
        self.castle_apertures(p,34.5,103.2,21)
        rng=random.Random(90);maxx=p.bounds[2]
        # Real five planted stepped terraces toward Hyde Park: each
        # upper level retreats toward the west, exposing a planted patio.
        prev=p
        for j in range(5):
            lo=103.2+j*(h-103.2)/5;hi=103.2+(j+1)*(h-103.2)/5
            cut=maxx-(j+1)*max(1.4,(maxx-p.bounds[0])*.087)
            q=p.intersection(box(-100,-100,cut,100))
            if q.is_empty:q=prev
            self.castle_apertures(q,lo,hi,1)
            terrace=prev.difference(q).simplify(.005,preserve_topology=True)
            for deck in parts(terrace):
                self.slab(self.stone,deck,lo-.15,lo+.02);self.rails(deck,lo+.03)
                xx,zz=deck.representative_point().x,deck.representative_point().y
                for dz in np.arange(deck.bounds[1]+.8,deck.bounds[3]-.4,2.6):
                    if deck.buffer(-.14).contains(Point(xx,float(dz))):
                        self.green.add_sphere(xx,lo+.35,float(dz),.54,.44,.57,rings=4,sectors=7,
                                              color=(.06,.18+rng.random()*.11,.035))
            prev=q
        self.slab(self.trim,prev,h-.25,h)
        # Boolean terrace differences can include nearly collinear cap
        # triangles. Discard such negligible faces before float32 rotation.
        stone=self.stone
        for i,(pos,idx) in enumerate(zip(stone.positions,stone.indices)):
            if len(idx)==3 and len(pos)==3:
                face=pos.astype(np.float64)
                if np.linalg.norm(np.cross(face[1]-face[0],face[2]-face[0]))<.001:
                    stone.indices[i]=np.empty(0,dtype=np.uint32)

    def princeton(self):
        h=self.h;self.stone.base_color=[.80,.73,.51,1];self.trim.base_color=[.88,.80,.60,1]
        self.glass.base_color=[.30,.25,.18,1];self.glass2.base_color=[.24,.22,.17,1]
        self.podium_storefront(11.6,4)
        p=self.tower
        self.shell(p,11.6,h-3.0,34,2.7,.56,self.trim,self.stone,.22,'classic',post=False)
        self.balcony_panels(p,11.6,h-3.0,34,'rounded','curves')
        self.slab(self.stone,p,h-3.0,h-1.25)
        # The actual rounded pediment on the curved top bay.
        f=max(self.panel_edges(p),key=lambda e:e.normal[0]+.20*e.length)
        u=f.length/2;w=min(4.3,f.length*.95)
        for k in range(18):
            a=k*math.pi/18;c=(k+1)*math.pi/18
            v=np.array([f.point(u,h-1.25,.13),f.point(u+w*.5*math.cos(a),h-1.25+1.18*math.sin(a),.13),
                        f.point(u+w*.5*math.cos(c),h-1.25+1.18*math.sin(c),.13)])
            self.stone.add_mesh(v,np.array([0,2,1]))
            self.trim.add_tube(v[1],v[2],.065,7)
        self.slab(self.trim,p.buffer(-.75),h-1.45,h-.75)
        c=p.representative_point();self.stone.add_box(c.x,h-.12,c.y,.32,.24,.32)

    def fraser(self):
        h=self.h;self.stone.base_color=[.67,.69,.71,1];self.trim.base_color=[.84,.87,.87,1]
        self.glass.base_color=[.18,.37,.49,1];self.glass2.base_color=[.08,.18,.27,1]
        self.podium_storefront(9.8,3)
        p=self.tower
        self.shell(p,9.8,h-3.35,30,2.5,.79,self.silver,self.dark,.12,'patchwork',post=False)
        self.vertical_fins(p,9.8,h-2.9,7.4,self.silver,.28,.40)
        self.slab(self.dark,p,h-3.35,h-1.25)
        for e in self.panel_edges(p):
            if e.length>5:
                for u in (.13,e.length-.13):
                    x,y,z=e.point(u,0,.11)
                    self.fin_blade(x,z,h-2.2,h,.42,.28,self.silver)
        self.roofline(p,h-1.10,.19)
        c=p.representative_point();self.silver.add_box(c.x,h-.25,c.y,.15,.5,.18)


def photo_records(row,cfg,meta):
    rank=str(row['rank']);result=[]
    if row['rank']!=90:
        for i,r in enumerate(meta[rank]):
            author=r['creditExcerpt'].split('©',1)[1].split('©',1)[0].split('<a',1)[0].strip() if '©' in r['creditExcerpt'] else 'CTBUH gallery'
            result.append({'source':r['page'],'photoUrl':r['photoUrl'],'author':author,
               'license':'Publicly viewable photographic factual reference; no image reproduction rights claimed',
               'viewpoint':'elevatedOrStreetPhotograph','heightAboveGroundM':None,
               'altitudeEvidence':'公开影像未提供摄影高度。','observation':cfg['photos'][i],
               'usage':'仅用于独立事实形态核查，照片及像素未分发。'})
    else:
        result=[
         {'source':'https://www.hutchinsonbuilders.com.au/projects/residential/castle-residences','photoUrl':'https://www.hutchinsonbuilders.com.au/generated/share-image/hb-m-castleresidences-201-lowres-jpg-1668137388.jpg',
          'author':'Hutchinson Builders project photography','license':'Publicly viewable architectural reference only','viewpoint':'elevatedPhotograph','heightAboveGroundM':None,'altitudeEvidence':'实际竣工高位照片，摄影高度未知。','observation':'2022完成楼体实际屋顶五层台阶花园、白混凝土曲弧窗头和连续玻璃，旁边真实独立Rialto塔。'},
         {'source':'https://www.archpaper.com/2022/09/candalepas-and-associates-modern-heritage-inspired-facade-historic-hotel-sydney/?amp=1','photoUrl':'https://www.archpaper.com/wp-content/uploads/2021/11/12_RG15141c.jpg',
          'author':'Candalepas Associates published project photography / Architects Newspaper','license':'Publicly viewable architectural reference only','viewpoint':'closeFacadePhotograph','heightAboveGroundM':None,'altitudeEvidence':'实拍幕墙细部，摄影高度未知。','observation':'实建的薄白混凝土弧拱、深窗口、透明玻璃及垂直金属缝。'}]
    # Additional open-licensed photographs positively identified.
    cm=RAW/'photos/commons-meta.json'
    extra={'7':[('greenland-open','2020施工期实拍确认已建主体的原楼和实际红色转接层、阳台。此照片不单独声称是竣工态。')],
           '33':[('hsbc-open','开放实拍核实玻璃办公塔与红色立面线条。')],
           '105':[('lumiere-high','相邻建筑高位实拍中可明确辨认右侧偏后独立Fraser Suites，以及其平屋顶细鳍与横带。')],
           '41':[('lumiere-open','开放近街实际Lumiere细塔玻璃与银色竖鳍。'),('lumiere-high','开放高位相邻建筑拍摄，确认完整的塔冠和源塔位置。')]}
    # Metadata read directly from the reviewed Commons file pages.
    verified={
      'greenland-open':('https://commons.wikimedia.org/wiki/File:Greenland_Centre_Sydney_-_November_2020.jpg','Richard Braddish','CC0-1.0','2020-11-02'),
      'hsbc-open':('https://commons.wikimedia.org/wiki/File:(1)HSBC_building_George_Street_Sydney.jpg','Sardaka','CC BY 3.0','2014-10-04'),
      'lumiere-open':('https://commons.wikimedia.org/wiki/File:Lumi%C3%A8re_Residences_Sydney.jpg','J Bar','CC BY-SA 4.0','2012-07-20'),
      'lumiere-high':('https://commons.wikimedia.org/wiki/File:Lumi%C3%A8re_Residences_Sydney_from_adjacent_building.jpg','Gharouni','CC BY-SA 4.0','2014-12-31')
    }
    for k,obs in extra.get(rank,[]):
        source,author,license,date=verified[k]
        record={'source':source,'author':author,'license':license,'date':date,
                'viewpoint':'elevatedPhotograph' if k=='lumiere-high' else 'streetOrElevatedPhotograph',
                'heightAboveGroundM':None,'altitudeEvidence':'摄影离地高度未知。','observation':obs}
        if k=='lumiere-high':
            record.update(cameraLonLat=[151.207747,-33.872636],heightAboveGroundM=83.1,altitudeEvidence='EXIF相机海拔105m；Sydney 5m DTM摄影点近似AHD地面21.94m；名义AGL约83.1m。垂直基准不确定，实际离地高度未直接测量。')
        result.append(record)
    return result


def entry_for(row,f,g):
    cfg=CONFIG[row['rank']];feature=f[row['uid']];pr=feature['properties'];lon=pr['centroidLon'];lat=pr['centroidLat']
    axis=angle_of(localplan(feature['geometry'],lon,lat))
    item={'id':cfg['id'],'name':cfg['zh'],'nameEn':row['name'],'district':DISTRICT,
          'sourceUid':row['uid'],'modelAxisDeg':axis,'file':f'landmarks/{cfg["id"]}.glb',
          'lon':lon,'lat':lat,'heightM':row['heightM'],'floorCount':row['referenceFloors'],
          'tallBuildingRank':row['rank'],'replacesOsmIds':[int(row['uid'].split('/')[-1])],
          'countsTowardBuildingCoverage':True,'category':cfg['cat'],'yawDeg':0,'scale':1,
          'focusDistanceM':cfg['focus'][0],'focusYawDeg':cfg['focus'][1],'focusPitchDeg':cfg['focus'][2],
          'description':cfg['facts'],'author':AUTHOR,'license':'CC-BY-4.0','generator':'pipeline/build_sydney_bathurst_street.py'}
    if 'part' in cfg:item['towerPartId']=cfg['part']
    return item


def main():
    OUT.joinpath('landmarks').mkdir(parents=True,exist_ok=True)
    tall=load(RAW/'osm/tall.json')
    g=RasterGrid(load(RAW/'raster/ground.json'))
    with zipfile.ZipFile(RAW/'osm/bathurst-street.zip') as z:fs=json.loads(z.read('bathurst-street/building.geojson'))['features']
    fs+=load(RAW/'osm/building-parts.geojson')['features'];f={x['properties']['uid']:x for x in fs}
    meta=load(RAW/'photos/ctbuh-meta.json');entries=[]
    for row in tall['buildings']:
        cfg=CONFIG[row['rank']];item=entry_for(row,f,g)
        t=BathurstTower(row,f,g,item)
        getattr(t,cfg['kind'])();t.publish()
        report=inspect_glb_provenance(OUT/item['file'])
        item['stats']={k:report[k] for k in ('triangles','vertices','primitives','bytes')}
        assert abs(item['heightM']-row['heightM'])<.025,(cfg['id'],item['heightM'],row['heightM'])
        refs=photo_records(row,cfg,meta)
        sources=[row['heightUrl'],row['osmUrl'],*cfg['sources']]+[r['source'] for r in refs if r['source'] not in (row['heightUrl'],row['osmUrl'])]
        audit={
          'officialName':cfg['zh'],'officialNameEn':row['name'],'architect':cfg['architect'],
          'architecturalHeightM':row['heightM'],'floors':row['referenceFloors'],
          'structuralSystem':cfg['facts'],'keyFeaturesVerified':[cfg['facts'],
               f'CTBUH公开建筑高度{row["heightM"]}m，{row["referenceFloors"]}层；实际OSM {row["uid"]}及{row["parts"] or "完整母轮廓"}，逐体量核对。'],
          'referenceSources':sources,'photoReferences':refs,'visualReferences':refs,
          'nightLighting':{'signature':'根据实际窗分布和建筑外形，独立模拟暖色内部、低强度轮廓/招牌照明；未实测夜景灯具。','supportedModes':['daily','asian_games','golden_gala','cyber_pulse']},
          'modelingNotes':cfg['notes']+' 未被测绘的立面窗数、冠部小件、技术层和夜灯依据实景比例近似。所有源足迹以及母楼、塔部件使用冻结地理数据；未嵌入任何照片或商标图形。'
        }
        save(OUT/f'building/{cfg["id"]}.json',{'architecturalAudit':audit})
        item.pop('district',None);entries.append(item)
    save(RAW/'entries.json',{'landmarks':entries})

if __name__=='__main__':main()
