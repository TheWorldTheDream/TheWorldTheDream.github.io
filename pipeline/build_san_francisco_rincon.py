#!/usr/bin/env python3
"""Rincon Hill residential towers, authored from OSM plans, LiDAR sections and photographs.

Run with the frozen input described by building/references/footprint-inventory.json.
The local drawing plane follows the street grid. At export both positions and normals
rotate back to ENU. No photograph, third-party texture or proprietary asset is embedded.
"""
import json
import zipfile
from math import cos, sin, pi

import numpy as np
import shapely as sh
from shapely.geometry import Polygon, shape, box
from shapely import affinity as af

from build_region import LocalENU, RasterGrid
from build_san_francisco_pier39 import Edge, edges, cap, plate, polygon
from gltf_util import REPO_ROOT, MeshBuilder, write_glb

R = "north-america/united-states/california/san-francisco/rincon-hill"
ROOT = REPO_ROOT / R
RAW = REPO_ROOT / "raw-sources/san-francisco/rincon-hill"
LIDAR = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23/ept.json"
NAIP = "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPImagery/ImageServer/exportImage?bbox=-122.3927,37.7862,-122.3899,37.7907&bboxSR=4326&imageSR=4326&size=820,1667&format=jpg&adjustAspectRatio=false&f=image"
GLASS, STEEL = "mat_glass_clear_structural", "mat_metal_anodized_silver"
STONE, MINERAL = "mat_stone_travertine_warm", "mat_concrete_architectural"
LED = "mat_led_accent_secondary"
SLUGS = {44:"mira",48:"infinity-ii",60:"lumina-i",87:"infinity-i",88:"lumina-ii",94:"bridgeview"}
CN = {44:"米拉公寓",48:"无限公寓二号塔",60:"露米娜公寓一号塔",87:"无限公寓一号塔",88:"露米娜公寓二号塔",94:"桥景公寓"}
# Centroid anchors refer to the frozen OSM outer polygons. The two LUMINA
# towers share a street-level slab. The eastern tower uses its own local pivot.
ANCHORS = {44:939499092,48:421816061,60:1328554757,87:421816062,88:421816059,94:1474572306}
# Stable street-grade values in metres NAVD88. The interior of the MIRA site
# is elevated, so use the median perimeter grade instead of the courtyard.
GRADES = {44:4.05,48:4.07,60:5.59,87:4.37,88:5.59,94:7.26}


def read(path):
    return json.loads(path.read_bytes())


def store(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n")


def ccw(p):
    return sh.orient_polygons(p, exterior_cw=False)


def point(q,y):
    return (q[0],y,q[1])


def rot(q,a):
    x,z=q
    return np.array([cos(a)*x-sin(a)*z,sin(a)*x+cos(a)*z])


def rect(x,z,w,d):
    return ccw(box(x-w/2,z-d/2,x+w/2,z+d/2))


def shell(poly,y0,y1,mesh):
    for e in edges(ccw(poly)):
        e.panel(mesh,0,e.length,y0,y1)


def ring_plate(mesh,p,y,thickness):
    plate(mesh,ccw(p),y,y+thickness)


def pal(rank):
    g = {44:(.33,.48,.67),48:(.17,.47,.42),87:(.20,.5,.46),
         60:(.16,.36,.57),88:(.21,.43,.65),94:(.49,.62,.69)}[rank]
    def pane(level,light=(.018,.026,.033)):
        return MeshBuilder(GLASS,base_color=(*[v*level for v in g],1),emissive=light,roughness=.69)
    warm=pane(1.15,(.56,.33,.15))
    # Keep the shared clear glass maps. A separate light group allows
    # apartment interiors to glow independently of the curtain-wall mode.
    warm.name="residential_window_luminaire"
    return dict(glass=pane(.94),pale=pane(1.32),dark=pane(.56),room=warm,
                white=MeshBuilder(STEEL,base_color=(.99,.98,.94,1),metallic=.36),
                rail=MeshBuilder(STEEL,base_color=(.62,.71,.74,1)),
                shadow=MeshBuilder(STEEL,base_color=(.15,.19,.22,1)),
                mineral=MeshBuilder(MINERAL,base_color=(.79,.76,.69,1)),
                sand=MeshBuilder(STONE,base_color=(.65,.60,.53,1)),
                lid=MeshBuilder(MINERAL,base_color=(.91,.91,.89,1)),
                beacon=MeshBuilder(LED,base_color=(1,.91,.68,1),emissive=(1,.74,.39)),
                garden=MeshBuilder("mat_foliage_canopy_lush",base_color=(.42,.63,.34,1)))


def pane(m,level,i):
    v=(level*131+i*83+(i//4)*level*23+level*level*31)%113
    return m["room" if v<10 else "pale" if v<27 else "dark" if v>104 else "glass"]


def balcony(m,e,begin,end,y,out,depth=0,width=.16):
    """Project a slab, transparent-looking inset guard and stainless cap."""
    mid=(begin+end)/2
    e.bar(m['mineral'],mid,y,end-begin,width,out,depth+out*.5)
    e.panel(m["pale"],begin,end,y+width*.5,y+.92,depth+out-.09)
    e.bar(m["rail"],mid,y+.98,end-begin,.08,.09,depth+out-.07)
    for u in [begin,end]:
        e.bar(m["rail"],u,y+.5,.054,.95,.06,depth+out-.08)


def penthouse(m,x,z,y,w,d,h):
    ring_plate(m["lid"],rect(x,z,w,d),y,h)
    for side in (-1,1):
        for k in range(4):
            m["rail"].add_box(x,y+h*.34+k*h*.13,z+side*(d/2+.03),w*.73,.078,.14)
    for j in range(3):
        m["shadow"].add_box(x+(j-1)*w*.25,y+h+.07,z,w*.18,.14,d*.65)
        for k in range(5):
            m["rail"].add_box(x+(j-1)*w*.25,y+h+.16,z+(k-2)*d*.10,w*.17,.05,.077)


def lobby(m,p,top,base=-3):
    p=ccw(p)
    ring_plate(m["mineral"],p,base,.45-base)
    cap(m["shadow"],p,top,True)
    for i,e in enumerate(edges(p)):
        n=max(1,round(e.length/3.4))
        for j in range(n):
            a,b=e.length*j/n,e.length*(j+1)/n
            e.panel(m["glass"],a,b,.45,top)
            e.bar(m["shadow"],a,(top+.45)/2,.10,top-.45,.19,.06)
            e.bar(m["rail"],(a+b)/2,top*.66,b-a,.11,.16,.065)
            if i%6==0 or e.length>9 and j%2==0:
                e.bar(m["mineral"],a,(top+.45)/2,.48,top-.45,.53,.15)
            if e.length>9 and j%3==1:
                e.bar(m["beacon"],(a+b)/2,top-.38,b-a-.17,.073,.12,.145)
        if e.length>12:
            e.bar(m["mineral"],e.length/2,top-.13,e.length*.83,.26,1.46,.54)
    cap(m["mineral"],p,top)


def planted_court(m,x,z,y,scale=1.):
    m["shadow"].add_cylinder(x,y,z,.135,.089,2.7*scale,segments=7)
    m["garden"].add_sphere(x,y+3.32*scale,z,1.68*scale,2.15*scale,1.6*scale,5,9)
    m["garden"].add_sphere(x+.37,y+2.83*scale,z+.36,1.54*scale,1.49*scale,1.48*scale,5,8)
    m["rail"].add_cylinder(x+.98,y,z-1.,.063,.054,2.15,segments=6)
    m["beacon"].add_box(x+.98,y+2.3,z-1.,.22,.30,.22)


def midrise(m,p,y0,y1,n,tone="white",green=True):
    """Infill street wings and lower podiums with alternating terrace recesses."""
    p=ccw(p)
    height=(y1-y0)/n
    for i,e in enumerate(edges(p)):
        count=max(1,round(e.length/4.2))
        w=e.length/count
        for j in range(count):
            a,b=w*j,w*(j+1)
            e.bar(m[tone],a,(y0+y1)/2,min(.44,w*.48),y1-y0,.56,.12)
            for level in range(n):
                y=y0+height*level
                e.panel(pane(m,level,i*17+j),a,b,y,y+height)
                e.bar(m["rail"],a+w/2,y+height/2,.095,height,.125,.038)
                if (i+j)%3==0 and w>2.9:
                    balcony(m,e,a+.18,b-.18,y+.18,1.12)
        for y in np.linspace(y0,y1,n+1):
            e.bar(m[tone],e.length/2,y,e.length+.1,.35,.48,.14)
    cap(m["lid"],p,y1)
    cap(m["shadow"],p,y0,True)
    shell(p,y1,y1+.52,m[tone])
    if green:
        inset=p.buffer(-2,join_style=2)
        if inset.geom_type=="Polygon" and not inset.is_empty:
            for e in edges(ccw(inset)):
                if e.length>7:
                    e.bar(m["mineral"],e.length/2,y1+.18,e.length-.5,.36,1.5)
                    e.bar(m["garden"],e.length/2,y1+.47,e.length-1,.27,1.3)


class Tower:
    def __init__(self,rank,geom,t):
        self.rank=rank
        self.t=t
        self.h=t["heightM"]
        self.n=t["referenceFloors"]
        self.m=pal(rank)
        self.geom=geom
        p=geom[ANCHORS[rank]].centroid
        self.enu=LocalENU(p.x,p.y)

    def plan(self,key):
        def convert(x,y):
            return rot(self.enu.to_xz(x,y),pi/4)
        g=self.geom[key]
        if g.geom_type=="MultiPolygon":g=max(g.geoms,key=lambda r:r.area)
        return ccw(Polygon([convert(x,y) for x,y in g.exterior.coords]).simplify(.28))

    def finish(self):
        basis=np.array([[cos(pi/4),0,-sin(pi/4)],[0,1,0],[sin(pi/4),0,cos(pi/4)]],dtype=np.float32)
        meshes=[v for v in self.m.values() if v.vertex_count]
        for m in meshes:
            m.positions=[p@basis for p in m.positions]
            m.normals=[n@basis for n in m.normals]
        file="landmarks/"+SLUGS[self.rank]+".glb"
        stats=write_glb(ROOT/file,meshes,self.t["name"])
        print(file,stats,flush=True)
        return stats


def mullioned(m,p,y0,y1,n,accent="shadow"):
    """Segmented curtain wall with exposed profiles and staggered room lights."""
    p=ccw(p)
    cap(m["shadow"],p,y0,True)
    cap(m["lid"],p,y1)
    dy=(y1-y0)/n
    for i,e in enumerate(edges(p)):
        w=e.length
        e.bar(m[accent],0,(y0+y1)/2,.094,y1-y0,.14,.05)
        for j in range(n):
            y=y0+j*dy
            e.panel(pane(m,j,i),0,w,y+.37,y+dy)
            e.panel(m["dark"],0,w,y,y+.37)
            # Projected floor-edge cap, top and soffit returns.
            d=.135
            e.panel(m[accent],-.016,w+.016,y+.29,y+.395,d)
            for h,k in ((y+.29,-1),(y+.395,1)):
                a,b=(0,w) if k>0 else (w,0)
                m[accent].add_quad(e.point(a,h,0),e.point(b,h,0),e.point(b,h,d),e.point(a,h,d))
    return p


def infinity(t):
    m,h,n=t.m,t.h,t.n
    # Four rounded lobes, not a cylindrical shell. The 45-degree corner
    # diagonals carry bespoke balcony stacks and the center bays turn inward.
    pts=[]
    for q in range(4):
        for i in range(8):
            x=-8.+2*i
            pts.append(rot((x,-15.35-2.32*(x/8.)**2),q*pi/2))
        for a in np.linspace(-pi/2,0,10,endpoint=False):
            pts.append(rot((8+9.67*cos(a),-8+9.67*sin(a)),q*pi/2))
    p=polygon(pts)
    lobby(m,af.scale(p,.93,.93),4.9)
    top=h-4.3
    mullioned(m,p,4.9,top,n-1)
    step=(top-4.9)/(n-1)
    for q in range(4):
        for j in range(n-1):
            y=4.9+j*step
            # Corner balconies follow the 45-degree radial line, with glazed sides.
            a=rot((13.4,-16.62),q*pi/2)
            b=rot((16.62,-13.4),q*pi/2)
            e=Edge(a,b)
            balcony(m,e,.13,e.length-.13,y+.12,1.32,-.27)
            if j>=n-12:
                for seg in range(2,6):
                    a=pts[18*q+seg];b=pts[18*q+seg+1]
                    e=Edge(a,b)
                    balcony(m,e,0,e.length,y+.09,1.18,-.09)
        for k in (2,6):
            a=pts[18*q+k]
            m["rail"].add_box(a[0],(top+4.9)/2,a[1],.16,top-4.9,.21)
    # The white cylindrical roof drum and inset mechanical plant are distinct
    # from the four projecting corners, clearly legible in the NAIP orthophoto.
    drum=polygon([(13.8*cos(a),13.8*sin(a))for a in np.linspace(0,2*pi,60,endpoint=False)])
    for e in edges(drum):
        e.panel(m["white"],0,e.length,top,h)
        e.bar(m["rail"],0,(top+h)*.5,.055,h-top,.095,.045)
        e.bar(m["white"],e.length*.5,h-.1,e.length,.20,.21)
    cap(m["lid"],drum,h-.65)
    penthouse(m,0,0,h-.63,14,9,.36)
    for x,z in [(-10,1),(9,3),(-3,-10),(3,10)]:
        penthouse(m,x,z,h-.62,3,3,.33)
    # Glass portico and wall lighting on the public outer side.
    sign=1 if t.rank==48 else -1
    for z in (-4,-1.5,1.5,4):
        m["rail"].add_box(16.6*sign,2,z,.18,4,.18)
    m["white"].add_box(16.3*sign,4.06,0,4.4,.24,9.9)
    m["beacon"].add_box(18.45*sign,3.9,0,.06,.09,9.8)


def lumina(t):
    m,h,n=t.m,t.h,t.n
    western=t.rank==60
    if western:
        base=t.plan(1328554757)
        lobby(m,base,7.6)
        for i,top in ((421816064,27),(421816065,26)):
            p=t.plan(i)
            midrise(m,p,7.6,top,6)
            c=p.centroid
            penthouse(m,c.x,c.y,top,13,8,2.3)
        for x,z in [(-5,-6),(3,4),(-8,-2),(7,-1),(1,8)]:
            m["lid"].add_box(x,7.9,z,4,.6,3.4)
            m["garden"].add_box(x,8.4,z,3.8,.73,3.2)
            planted_court(m,x,z,8.3,.85)
        m["mineral"].add_box(0,7.86,0,8,.2,5)
        m["pale"].add_box(0,8,0,7.5,.10,4.6)
    p=t.plan(421816060 if western else 421816059)
    c=np.array(p.centroid.coords[0])
    a=pi/4 if western else -pi/4
    # Two nested arcs meet along vertical seams. The street-facing balconies
    # sit in four indented joints. The western and eastern sails turn 90°.
    def rim(i):
        theta=2*pi*i/64
        rx,rz=(21.45,14.8) if western else (20.95,15.25)
        x=cos(theta)*rx
        z=sin(theta)*rz*(1-.12*cos(2*theta))
        bulge=1.038 if i%32<10 or i%32>23 else .995
        inset=.92 if i%32 in (7,8,24,25) else 1
        return c+rot((x*inset*bulge,z*inset*bulge),a)
    loop=[rim(i)for i in range(64)]
    tower=polygon(loop)
    top=h-5.2
    # Upper residence wraps are set back behind the longer blade.
    step=(top-7.57)/(n-2)
    k=n-14
    lower=af.scale(tower,1.034,1.034,origin=tuple(c))
    mullioned(m,lower,7.57,7.57+step*k,k)
    mullioned(m,tower,7.57+step*k,top,n-2-k)
    # A common slab is only emitted with tower I. Both towers need a separate
    # supporting core at ground level so they remain anchored on terrain.
    ring_plate(m["mineral"],af.scale(tower,.63,.63,origin=tuple(c)),-3,7.6)
    for i in [7,24,39,56]:
        for j in range(n-2):
            y=7.57+step*j
            scale=1.034 if j<k else 1.
            u,v=[c+(rim(r)-c)*scale for r in (i-1,i+2)]
            e=Edge(u,v)
            balcony(m,e,-.07,e.length+.07,y+.06,2.35,-1.18)
            for pos in (0,e.length):
                e.bar(m["dark"],pos,y+.54,.092,.95,1.95,.08)
            e.bar(m["rail"],e.length*.5,y+.55,.06,.94,.08,1.1)
    def crest(j):
        theta=2*pi*j/64
        droop=(1-(.5+.5*cos(theta))**1.45)*3.25
        return h-droop-(.75 if 7<j%64<25 else 0)
    for i,e in enumerate(edges(tower)):
        high=crest(i)
        nxt=crest(i+1)
        d=.18 if i%32 in (7,24) else 0
        a1,b1=e.point(0,high,d),e.point(e.length,nxt,d)
        m["pale"].add_quad(e.point(0,top,d),a1,b1,e.point(e.length,top,d))
        e.bar(m["rail"],0,(top+high)*.5,.088,high-top,.15,d)
        # Trim follows the raked crown and wraps both faces of the blade.
        m["rail"].add_quad(e.point(0,high-.17,d+.055),e.point(0,high,d+.055),
                           e.point(e.length,nxt,d+.055),e.point(e.length,nxt-.17,d+.055))
        m["dark"].add_quad(e.point(e.length,top,d-.12),e.point(e.length,nxt,d-.12),
                           e.point(0,high,d-.12),e.point(0,top,d-.12))
    penthouse(m,*c,top,15,14,.96)
    for j in (-1,1):
        q=c+rot((j*13.3,0),a)
        penthouse(m,*q,top,4,4,.9)
        q=c+rot((0,j*11.9),a)
        penthouse(m,*q,top,4,3,.76)
    if western:
        for z in [-38.2,38.2]:
            m["white"].add_box(0,5.35,z,12,.28,4.2)
            m["beacon"].add_box(0,5.16,z,11.8,.085,2.8)


def mira(t):
    m,h,n=t.m,t.h,t.n
    p=t.plan(939499092)
    lobby(m,p,4.65)
    # Heights and the open west court follow local roof point clusters.
    for x,z,w,d,y,levels in [(-31.4,5.1,20,37,27,8),(-15.35,16,12.1,15.4,20,5),
                              (-16,-18.7,51,9.8,16.4,4),(25.45,-18.7,31,9.8,26.8,7)]:
        wing=rect(x,z,w,d)
        midrise(m,wing,4.65,y,levels)
        penthouse(m,x,z,y,min(10,w*.44),min(7,d*.5),1.95)
    midrise(m,rect(-4,17,10,13),4.65,20,5)
    for j in range(4):
        x=-16+(j%2)*11
        z=-9+int(j/2)*10
        m["mineral"].add_box(x,5,z,7,.72,7)
        m["garden"].add_box(x,5.5,z,6.6,.70,6.6)
        planted_court(m,x,z,5.66,1.08)
    # Four banks of eight bays. Each window is a genuinely folded two-face
    # assembly. The peak moves across the bay, with a distinct corner phase
    # on each street. Recessed balcony channels replace selected bay windows.
    c=np.array([21.1,4.35])
    width=35.15
    y0=4.65
    dy=(h-4.1-y0)/(n-1)
    base=rect(*c,width,width)
    cap(m["mineral"],base,y0,True)
    for side,face in enumerate(edges(base)):
        w=face.length/8
        balconies=(1,6) if side%2==0 else (3,)
        for j in range(n-1):
            y=y0+j*dy
            for i in range(8):
                a,b=i*w,(i+1)*w
                phase=j*2*pi/11+i*.49+side*pi/2
                u=a+w*(.5+.33*sin(phase))
                depth=1.55+.68*cos(phase+.45)
                peak=face.a+u*face.tangent+depth*face.normal
                left=face.a+a*face.tangent
                right=face.a+b*face.tangent
                if i in balconies:
                    face.panel(m["dark"],a,b,y,y+dy)
                    face.bar(m["rail"],(a+b)/2,y+dy/2,.1,dy,.13,.02)
                    # Deck corners follow the same moving folds as the neighboring bays.
                    for e in (Edge(left,peak),Edge(peak,right)):
                        e.panel(m["pale"],0,e.length,y+.13,y+.98)
                        e.bar(m["rail"],e.length/2,y+1,e.length,.066,.068,.015)
                    deck=polygon([left,peak,right])
                    ring_plate(m["white"],deck,y-.10,.22)
                    continue
                for half,e in enumerate((Edge(left,peak),Edge(peak,right))):
                    w2=e.length
                    e.panel(pane(m,j,i*8+side+half),0,w2,y+.51,y+dy-.16)
                    e.bar(m["white"],w2/2,y+.175,w2+.085,.67,.43,-.014)
                    e.bar(m["white"],.12,y+dy/2,min(.37,.24*w2),dy,.24,.023)
                    if w2>2.0:
                        e.bar(m["shadow"],w2/2,y+dy/2,.062,dy-.35,.135,.025)
                    if w2<1.65:
                        e.bar(m["white"],w2*.69,y+dy/2,.5*w2,dy-.21,.31,-.01)
                # The soffit and overhanging part of the rotated bay must meet.
                shelf=polygon([left,peak,right])
                cap(m["white"],shelf,y-.13,True)
                cap(m["white"],shelf,y+dy-.16)
    top=h-4.1
    cap(m["lid"],base,top)
    lid=rect(*c,26,25).buffer(1.5,quad_segs=4)
    ring_plate(m["white"],lid,top,3.87)
    penthouse(m,*c,h-.23,13,9,.05)
    for e in edges(ccw(lid)):
        if e.length>7:
            for i in range(7):
                e.bar(m["rail"],e.length*.52,top+.8+i*.32,e.length*.56,.13,.15,.035)
    for x in (-30,-13,23):
        m["white"].add_box(x,4.2,-23.7,8,.28,3.2)
        m["beacon"].add_box(x,4.01,-24.7,7.8,.10,.27)


def bridgeview(t):
    m,h,n=t.m,t.h,t.n
    lobby(m,t.plan(1474572306),5.)
    # The aerial survey resolves three linked volumes. The southern wing
    # steps down and the northern end is chamfered. The top target follows
    # the published height despite the lower visible roof in the point cloud.
    podium=t.plan(1474572306)
    midrise(m,podium,5,13,3,"sand",False)
    wings=[
        ([(-10,-38),(-5,-43),(5,-43),(10,-38),(10,-26),(7,-23),(7,-20),(-7,-20),(-7,-23),(-10,-26)],h-10,20),
        ([(-12.8,-22.1),(12.85,-22.1),(12.85,-3),(-12.8,-3)],h-5.2,n-4),
        ([(-10,-3),(12.7,-3),(12.7,29),(9.6,29),(9.6,33),(5,37),(5,40),(-8.2,40),(-8.2,11),(-10,11)],48,10)]
    for num,(path,top,floors) in enumerate(wings):
        p=polygon(path)
        cap(m["lid"],p,top)
        shell(p,top,top+.57,m["sand"])
        dy=(top-13)/floors
        for i,e in enumerate(edges(p)):
            k=max(1,round(e.length/4.1));w=e.length/k
            for j in range(k):
                u=j*w
                gallery=k>=3 and (j==0 or j==k-1)
                field=k>=4 and not gallery
                e.bar(m["sand"] if field else m["rail"],u,(top+13)/2,.51 if field else .18,top-13,.5,.13)
                for level in range(floors):
                    y=13+level*dy
                    e.panel(pane(m,level,i*11+j),u,u+w,y,y+dy)
                    e.bar(m["sand"] if field else m["rail"],u+w/2,y+.37,w,.97 if field else .43,.46,.13)
                    e.bar(m["rail"],u+w/2,y+dy/2,.084,dy,.14,.07)
                    if w>3:
                        e.bar(m["shadow"],u+w*.22,y+dy/2,.052,dy,.08,.028)
                    if gallery:
                        balcony(m,e,u+.15,u+w-.15,y+.36,1.33,.12)
                        for end in (u+.19,u+w-.19):
                            e.bar(m["rail"],end,y+1.32,.08,.076,1.32,.8)
        c=p.centroid
        penthouse(m,c.x,c.y,top,12,10,4.85 if num==1 else 3.1)
        for e in edges(p):
            if e.length>6:
                e.bar(m["mineral"],e.length/2,top+.66,e.length,.28,.52,.12)
    for u in [-8,-4,0,4,8]:
        m["rail"].add_box(u,5.6,-45.2,.32,11.2,.3)
    m["lid"].add_box(0,11.2,-45.8,17,.35,3.3)
    m["beacon"].add_box(0,10.94,-46.2,15,.085,.22)


def geometry():
    with zipfile.ZipFile(RAW/"osm/rincon-hill.zip") as source:
        buildings=json.loads(source.read("rincon-hill/building.geojson"))["features"]
    parts=read(RAW/"osm/building-parts.geojson")["features"]
    return {int(f["properties"]["osm_id"] if "osm_id" in f["properties"] else f["properties"]["uid"].split("/")[-1]):shape(f["geometry"])for f in buildings+parts if not f["properties"]["uid"].startswith("gers/")}


def build():
    geom=geometry()
    tall=read(RAW/"osm/tall.json")["buildings"]
    stats={}
    for r in tall:
        rank=r["rank"]
        tower=Tower(rank,geom,r)
        {44:mira,48:infinity,60:lumina,87:infinity,88:lumina,94:bridgeview}[rank](tower)
        stats[rank]=tower.finish()
    store(RAW/"stats.json",stats)


if __name__=="__main__":
    build()
