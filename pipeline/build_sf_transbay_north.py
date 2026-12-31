"""Salesforce–Transbay, north. Independent, photo-reviewed high rises in ENU metres.

From the repository root, run this script after the SF inventory and USGS rasters.
The regional builder merges the resulting swfc-entries.json into its registry.
"""
import json
import zipfile
import math
from math import atan2, cos, pi, sin, sqrt
import numpy as np

from build_region import triangulate_polygon_xz, RasterGrid
from gltf_util import REPO_ROOT
from gltf_util import MeshBuilder, write_glb


def box(m,x,z,w,d,b,t):
    m.add_box(x,(b+t)/2,z,w,t-b,d,cap_bottom=True,uv_meter_tile=5)


def rect(x,z,w,d):
    return [complex(x+u*w/2,z+v*d/2) for u,v in [(-1,1),(1,1),(1,-1),(-1,-1)]]


def sides(ring):
    return [Face(a,b) for a,b in zip(ring,ring[1:]+ring[:1])]


def skin(m,ring,b,t,cover=True):
    fs=sides(ring)
    for f in fs:
        f.panel(m,0,b,f.w,t-b,0)
    if cover:
        pts=[(p.real,p.imag) for p in ring]
        tri=np.reshape(triangulate_polygon_xz(pts),(-1,3))
        m.add_mesh([(x,t,z) for x,z in pts],tri.ravel(),uv=np.array(pts)/6)
        m.add_mesh([(x,b,z) for x,z in pts],tri[:,::-1].ravel(),uv=np.array(pts)/6)
    return fs


def shell(m,x,z,w,d,b,t):
    box(m,x,z,w,d,b,t)
    return sides(rect(x,z,w,d))


def ring(x,z,w,d,rad,n=5):
    p=[]
    for u,v,a in [(-1,1,pi),(1,1,pi/2),(1,-1,0),(-1,-1,-pi/2)]:
        for th in np.linspace(a,a-pi/2,n+1):
            p.append(complex(x+u*(w/2-rad)+rad*cos(th),z+v*(d/2-rad)+rad*sin(th)))
    return p


def row(n,w,c=0):
    return [(i+.5-n/2)*w/n+c for i in range(n)]


class Face:
    """Horizontal u=0 at centre of the wall. Positive relief projects outward."""
    def __init__(self,a,b):
        self.w=abs(b-a)
        self.dir=(b-a)/self.w
        self.at=(a+b)/2
        self.yaw=atan2(self.dir.imag,self.dir.real)

    def p(self,u,y,r=0):
        q=self.at+self.dir*complex(u,r)
        return q.real,y,q.imag

    def block(self,m,u,y,w,h,d,r=0):
        assert min(w,h,d)>0,(w,h,d)
        m.add_box(*self.p(u,y+h/2,r+d/2),w,h,d,yaw=self.yaw,cap_bottom=True,uv_meter_tile=4)

    def ledge(self,m,u,y,w,h,d,start=.012):
        """Solid projecting band. Back and abutting end caps are occluded."""
        a,b=u-w/2,u+w/2
        self.panel(m,u,y,w,h,d)
        m.add_quad(self.p(a,y,start),self.p(b,y,start),self.p(b,y,d),self.p(a,y,d))
        m.add_quad(self.p(a,y+h,d),self.p(b,y+h,d),self.p(b,y+h,start),self.p(a,y+h,start))

    def course(self,m,y,h,d,lip=0,r=0):
        self.block(m,0,y,self.w+lip*2,h,d,r)

    def panel(self,m,u,y,w,h,r=.018):
        a,b=u-w/2,u+w/2
        m.add_quad(self.p(a,y,r),self.p(b,y,r),self.p(b,y+h,r),self.p(a,y+h,r),
                   (0,h/4),(w/4,h/4),(w/4,0),(0,0))

class Palette:
    def __init__(self):
        def mat(s,r=1,g=1,b=1):
            return MeshBuilder('mat_'+s,base_color=(r,g,b,1))
        self.lime=mat('stone_travertine_warm')
        self.stone=mat('stone_travertine_warm',.82,.78,.75)
        self.blue=mat('glass_clear_structural',.29,.61,.83)
        self.flint=mat('stone_granite_plaza',.81,.77,.69)
        self.paving=mat('stone_granite_plaza')
        self.cream=mat('concrete_architectural')
        self.silver=mat('metal_anodized_silver')
        self.brass=mat('metal_champagne_bronze')
        self.dark=mat('metal_anodized_silver',.074,.078,.092)
        self.green=mat('metal_anodized_silver',.32,.57,.54)
        self.grey=mat('metal_anodized_silver',.41,.43,.47)
        self.glass=mat('glass_clear_structural',.35,.50,.59)
        self.ink=mat('glass_clear_structural',.11,.18,.26)
        # Standalone glTF consumers default to the material's emissive factor.
        for glass in (self.blue,self.glass,self.ink):
            glass.emissive=[.034,.046,.057]
        self.red=MeshBuilder('aircraft_warning_lights',emissive=(.86,.04,.02))
        self.light=MeshBuilder('mat_led_accent_primary',emissive=(1,.61,.26))
        self.glow=MeshBuilder('mat_led_accent_secondary',emissive=(1,.79,.48))

    def window(self,f,x,y,w,h,bars=1,trim=None,d=.42,lit=False):
        f.panel(self.ink,x,y,w,h)
        for u in row(bars+1,w,x)[:-1]:
            f.block(self.dark,u+w/(bars+1)/2,y,.063,h,.093,.022)
        f.block(self.brass,x,y+h*.7,w,.064,.095,.022)
        if trim:
            for s in [-1,1]:
                f.block(trim,x+s*w/2,y,.124,h,d)
            f.block(trim,x,y-.12,w+.31,.15,d+.1)
        if lit:
            f.panel(self.light,x,y+h*.89,w*.67,.078,.032)

    def plant(self,x,z,y,n=3):
        box(self.grey,x,z,n*2.25+.21,1.88,y,y+.18)
        for u in row(n,n*2.25,x):
            box(self.silver,u,z,2.08,1.64,y+.15,y+1.35)
            self.dark.add_cylinder(u,y+1.34,z,.69,.69,.097,segments=12)
            for t in [-.36,-.18,0,.18,.36]:
                box(self.silver,u,z+t,1,.045,y+1.44,y+1.48)
            for side in [-1,1]:
                for j in range(5):
                    box(self.grey,u,z+side*.833,1.9,.061,y+.31+j*.18,y+.406+j*.18)

    def entry(self,f,x,y,w,h,n=3,d=1):
        for u in row(n,w,x):
            self.window(f,u,y,w/n-.09,h,1,self.dark,.14)
            for s in [-1,1]:
                f.block(self.brass,u+s*.106,y+.83,.037,.77,.16,.106)
        for u in np.linspace(x-w/2,x+w/2,n+1):
            f.block(self.brass,u,y,.117,h,.24)
        f.block(self.grey,x,y+h,w+.4,.18,d+.07)
        f.block(self.light,x,y+h-.037,w+.07,.044,.065,d-.13)

    def steps(self,f,x,y,w,n=5,d=.5):
        for i in range(n):
            f.block(self.paving,x,-2.88,w+.15*i,2.88+y-i*.16,.36+d+i*.33)

def parapet(m,fs,y,h=.85,d=.24):
    for f in fs:
        f.course(m,y-.1,h+.1,d,.05,-.085)



def fins(f,m,n,b,t,d=.18,r=.021,w=.074):
    for i in range(n+1):
        f.block(m,(i/n-.5)*f.w,b,w,t-b,d,r)


def rooms(m,f,n,b,t,floors,seed=0,step=3):
    """Short ceiling lights behind the outer frame, not a luminous roof grid."""
    h=(t-b)/floors
    for i in range(floors):
        for j,u in enumerate(row(n,f.w)):
            if (i*29+j*23+i*j*7+seed*11)%19<step:
                f.panel(m.glow,u,b+h*(i+.71),f.w/n*.64,.092,.047)


def lobby(m,ring,y,main=0,entry_y=.67,trim=None,bays=6,depth=1.06):
    """Glass behind freestanding piers. The enclosing block receives a buried skirt."""
    trim=trim or m.cream
    outer=sides(ring)
    inner=skin(m.ink,[q*.932 for q in ring],-2.98,y)
    skin(m.paving,[p*1.012 for p in ring],-2.97,entry_y)
    skin(trim,ring,y-.47,y)
    for j,(f,g) in enumerate(zip(outer,inner)):
        if f.w<5:continue
        n=max(2,round(f.w/bays))
        fins(g,m.grey,n*3,entry_y,y-.34,.109)
        for v in np.arange(3.49+entry_y,y,3.25):
            g.course(m.silver,v,.096,.139)
        for i in range(n+1):
            x=(i/n-.5)*(f.w-.69)
            if j==main and abs(x)<4.57:continue
            f.block(trim,x,entry_y-.1,.86,y-entry_y,1.46,-1.33)
            f.block(m.flint,x,entry_y,.97,.68,1.56,-1.37)
            f.block(m.light,x,y-.65,.59,.14,.091,.08)
        if j!=main:continue
        w=min(10.7,f.w*.67)
        m.entry(g,0,entry_y,w,3.76,3,depth+1.92)
        m.steps(f,0,entry_y,w+1.39,6,.59)
        for x in (-w/2-.64,w/2+.64):
            f.block(trim,x,entry_y,.86,y-entry_y,1.42,-1.26)
            f.block(m.dark,x,entry_y+.68,.15,2,.15,.14)
            f.block(m.light,x,entry_y+1.18,.091,1.25,.075,.28)
        for u in row(5,w):
            g.block(m.silver,u,entry_y+3.87,.074,.19,depth+1.92)
        for s in [-1,1]:
            for u in [w/2+1.47,w/2+2.91]:
                if u>f.w/2-.24:continue
                m.grey.add_cylinder(*f.p(u*s,-1.12,1.91),.13,.126,entry_y+1.8,segments=8)
                m.glow.add_cylinder(*f.p(u*s,entry_y+.63,1.91),.134,.134,.052,segments=8)
    return outer


def roof(m,x,z,w,d,y,h,finish=None):
    """Ventilated plant enclosure with inset vent grilles and chiller fans."""
    finish=finish or m.cream
    fs=shell(finish,x,z,w,d,y-.09,y+max(.16,h-1.48))
    for f in fs:
        n=max(2,round(f.w/4))
        if h>1.53:
            f.course(finish,y+h-1.48,1.21,.32,.19,-.1)
        for u in row(n,f.w*.94):
            f.panel(m.dark,u,y+.31,f.w*.86/n,max(h-.92,.21))
            for t in np.linspace(y+.52,y+h-.78,6):
                f.block(m.grey,u,t,f.w*.88/n,.12,.129)
        f.course(finish,y+h-.32,.32,.3,.31)
    n=max(2,int(w/2.65))
    for a in ([-1,1] if d>6 else [0]):
        m.plant(x,z+d*a*.22,y+h-1.48,min(n,6))
    for s in [-1,1]:
        m.dark.add_cylinder(x+s*w*.44,y+h-1.41,z+d*.39,.078,.062,1.04,segments=7)
        m.red.add_sphere(x+s*w*.44,y+h-.22,z+d*.39,.121,.15,.121,rings=4,sectors=7)


def west(m):
    # Warm precast slab, stepped-in corner strips and two mechanical bands.
    outer=rect(0,0,49.68,36.78)
    lobby(m,outer,8.73,0,.77,m.lime,6.39,1.95)
    box(m.stone,0,0,47.4,34.8,8.64,181.8)
    for j,f in enumerate(sides(outer)):
        n=10 if j%2==0 else 7
        w=f.w-7.18
        dx=w/n
        f.block(m.ink,0,8.72,w,173.08,.097,-.088)
        for i in range(n+1):
            u=(i/n-.5)*w
            f.block(m.lime,u,8.74,1.43,173,.59)
            f.block(m.stone,u-.47,8.8,.046,172.8,.04,.588)
            if i<n:
                f.block(m.dark,u+dx*.5,8.98,.086,171.83,.132)
        for s in [-1,1]:
            for x,t,d in [(w/2+1.33,.23,1.33),(w/2+2.74,-.94,1.51)]:
                f.block(m.glass,x*s,8.79,d,172.79,.089,t)
                f.block(m.lime,(x+d/2)*s,8.76,.38,173,.36,t)
        pitch=172.91/40
        for i in range(40):
            y=8.74+i*pitch
            if i in (12,13,14):
                for h in np.arange(.05,pitch,.38):
                    f.block(m.grey,0,y+h,w,.151,.26)
                continue
            f.block(m.lime,0,y,w,2.06,.57)
            f.block(m.stone,0,y+2.04,w,.09,.61)
            for u in row(n,w):
                f.block(m.dark,u,y+pitch-.12,dx-1.34,.092,.162)
                f.block(m.grey,u,y+2.11,dx-1.34,.077,.33)
            if i in (11,39):
                f.block(m.light,0,y+2.14,w,.05,.117,.38)
        rooms(m,f,n,8.74,181.71,40,j)
        f.block(m.lime,0,181.56,w+2.41,1.44,.83,-.21)
    box(m.cream,0,0,48,35,181.75,182.08)
    m.plant(0,-3,181.49,5)
    m.plant(0,2,181.49,5)


def rounded_outline(pts,r=1.38,n=4):
    result=[]
    for i,p in enumerate(pts):
        a,b=pts[i-1]-p,pts[(i+1)%len(pts)]-p
        u=p+a/abs(a)*min(abs(a)*.29,r)
        v=p+b/abs(b)*min(abs(b)*.29,r)
        for t in np.linspace(0,1,n+1):
            result.append((1-t)**2*u+2*t*(1-t)*p+t*t*v)
    return result


def front(m):
    # Shaklee. The four stair steps are in plan, with radiused re-entrant
    # corners. The striped roof line also descends towards the east.
    pts=[-20.53-22.72j,-20.53+14.1j,-7.41+31.44j,-1.62+31.44j,-1.62+25.65j,
         4.14+25.65j,4.14+21.14j,10.14+21.14j,10.14+16.06j,16.14+16.06j,
         16.14+11.76j,22.28+11.76j,22.28-22.72j]
    path=rounded_outline(pts,2.09,4)
    lobby(m,pts,7.47,1,.52,m.paving,6.75,1.39)
    fs=skin(m.ink,path,7.38,151.09)
    dy=(151.02-7.48)/36
    for j,f in enumerate(fs):
        # A solid aluminium sheet turns the radii without cutting through the glass.
        for i in range(36):
            f.ledge(m.silver,0,7.48+i*dy,f.w,1.49,.184)
            f.panel(m.grey,0,7.48+i*dy+1.42,f.w,.037,.20)
        if f.w>2.1:
            fins(f,m.grey,max(2,round(f.w/1.72)),7.48,151.14,.151)
            rooms(m,f,max(1,int(f.w/2.01)),7.48,151.01,36,j)
            for t in (8,18,28,35):
                f.course(m.glow,t*dy+7.48,.052,.084)
    for k,(x,w,d,z,t) in enumerate([(-13.95,12.2,36,-4,164),(-4.05,7.6,46,1.71,161.18),
                                      (2.8,6.08,40,-1.39,158.41),(8.96,6.08,36,-3.58,156.05),
                                      (15.73,7.35,30,-6.74,153.69)]):
        fs=skin(m.silver,ring(x,z,w,d,1,3),151,t)
        for f in fs:
            if f.w<2:continue
            for y in np.arange(151.61,t-1,3.61):
                f.panel(m.ink,0,y,f.w,1.54)
                f.course(m.grey,y-.055,.085,.11)
            f.course(m.light,t-.31,.057,.082)
    m.plant(0,2,158.43,2)


def first(m):
    # 525 Market, closely spaced twin vertical fins and a blank crown band.
    outline=rect(0,0,56.67,47.54)
    lobby(m,outline,10.71,0,.57,m.stone,5.93,2.64)
    fs=skin(m.glass,outline,10.64,154.1)
    for j,f in enumerate(fs):
        n=21 if not j%2 else 18
        dx=f.w/n
        for i in range(n+1):
            u=(i/n-.5)*f.w
            if not i or i==n:
                f.block(m.cream,u,10.57,.66,144,.63)
                continue
            f.block(m.stone,u,10.57,.47,143.81,.64)
            f.block(m.lime,u-.182,10.57,.086,143.73,.08,.64)
            f.block(m.silver,u+.33,10.57,.074,143.73,.23)
            f.block(m.dark,u+dx*.49,10.74,.073,143.31,.134)
        for i in range(36):
            y=10.69+i*3.98
            f.course(m.grey,y,1.19,.12)
            for x in row(n,f.w):
                f.ledge(m.dark,x,y+.72,dx-.49,.075,.175)
            f.course(m.brass,y+1.14,.096,.16)
            f.course(m.dark,y+.06,.14,.18)
        rooms(m,f,n,10.72,154,36,j,4)
        f.course(m.lime,153.84,7.36,.72,.67)
        fins(f,m.stone,n,154,161,.077,.681)
        f.course(m.glow,153.95,.081,.11,.71,.68)
    box(m.paving,0,0,56.87,47.91,156,158.52)
    roof(m,0,-1,32,19,158.5,2.63,m.lime)


def market425(m):
    path=rect(0,0,37.23,59.83)
    lobby(m,path,8.22,0,.46,m.paving,7.11,2.31)
    fs=skin(m.ink,path,8,151.56)
    for j,f in enumerate(fs):
        n=13 if j%2==0 else 21
        fins(f,m.silver,n*2,8.23,151.72,.16)
        for i in range(36):
            y=8.19+i*3.98
            f.course(m.cream,y,1.37,.58,.45)
            f.course(m.grey,y+1.34,.109,.65,.49)
            for u in np.linspace(-f.w/2,f.w/2,n+1):
                f.block(m.silver,u,y+1.37,.124,2.63,.39)
        rooms(m,f,n,8.2,151.5,36,j,4)
        for u in [-f.w/2,f.w/2]:
            f.block(m.cream,u,8.19,.67,143.42,.52)
        f.course(m.cream,151.37,8.32,.68,.68)
        fins(f,m.silver,n,151.43,159.63,.07,.67)
        f.course(m.light,151.28,.086,.12,.51,.49)
    box(m.paving,0,0,37,59.67,151.56,151.86)
    for z in (-19,0,19):
        roof(m,0,z,19,13,151.86,6.65)


def pge(m):
    # Existing tower, not the unbuilt Matson Block redevelopment.
    pts=[-18.86+28.68j,18.07+28.68j,18.07+22.95j,20.91+22.95j,
         20.91-22.91j,18.07-22.91j,18.07-28.68j,-18.86-28.68j,
         -18.86-22.91j,-20.65-22.91j,-20.65+23.29j,-18.86+23.29j]
    lobby(m,pts,10.4,0,.84,m.flint,5.02,2.6)
    fs=skin(m.ink,pts,10.26,146.01)
    for j,f in enumerate(fs):
        if f.w<8:
            f.course(m.paving,10.32,139.63,.48,.14)
            continue
        n=9 if f.w<40 else 11
        dx=f.w/n
        fins(f,m.paving,n,10.31,149.96,.64,0,.88)
        for i in range(32):
            y=10.36+4.095*i
            f.course(m.paving,y,1.78,.43,.32)
            f.course(m.flint,y+1.72,.175,.48,.31)
            f.course(m.grey,y+2.57,.105,.13)
            for u in row(n,f.w):
                f.block(m.grey,u,y+1.87,.098,2.25,.15)
                f.panel(m.flint,u,y+.52,dx*.59,.21,.45)
        rooms(m,f,n,10.34,141.4,32,j,3)
        for u in row(n,f.w):
            f.block(m.grey,u,141.28,dx-.75,5.35,.16)
            for k in range(4):
                f.block(m.flint,u,142.51+k*.87,dx-.72,.23,.31)
        f.course(m.paving,146.56,3.38,.55,.49)
        f.course(m.glow,141.29,.063,.093,.25,.44)
    roof(m,0,2,23,31,146,4.0,m.paving)


def fremont(m):
    # Slender end piers, deep continuous spandrels, a double service band.
    path=rect(0,0,45.14,36.1)
    lobby(m,path,10.3,0,.85,m.lime,6.47,2.71)
    fs=skin(m.ink,path,10.21,136.67)
    for j,f in enumerate(fs):
        n=4 if j%2==0 else 3
        fins(f,m.grey,4*n,10.28,136.73,.13)
        for u in np.linspace(-f.w/2,f.w/2,n+1):
            m.lime.add_cylinder(*f.p(u,10.06,.19),.543,.543,126.58,segments=12)
            f.block(m.stone,u,10.21,.83,126.47,.49)
        for i in range(32):
            y=10.31+3.948*i
            if i in (20,21):
                f.course(m.stone,y,3.96,.48,.41)
                for k in range(8):
                    f.course(m.paving,y+.31+k*.46,.126,.101,.46,.44)
            else:
                f.course(m.lime,y,1.72,.46,.42)
                f.course(m.paving,y+1.67,.123,.53,.44)
                f.course(m.brass,y+1.78,.069,.56,.46)
                for x in row(n*4,f.w):
                    f.block(m.cream,x,y+1.33,.069,.41,.094,.46)
        rooms(m,f,n*3,10.3,136.5,32,j)
        f.course(m.glow,96.98,.06,.15,.43,.48)
        f.course(m.lime,136.5,.71,.55,.56)
    roof(m,0,-2,24,21,136.64,8.36,m.lime)


def market333(m):
    # The fine saw-tooth outline of way 288505729 marks pointed mullions.
    plan=rect(0,0,46.52,37.22)
    lobby(m,plan,8.23,0,.52,m.lime,5.31,1.82)
    fs=skin(m.ink,plan,8.17,142.6)
    for k,f in enumerate(fs):
        n=10 if k%2==0 else 8
        for u in np.linspace(-f.w/2,f.w/2,n+1):
            x0,_,z0=f.p(u-.56,0,.029)
            x1,_,z1=f.p(u,0,1.01)
            x2,_,z2=f.p(u+.56,0,.029)
            for a,b in [(complex(x0,z0),complex(x1,z1)),(complex(x1,z1),complex(x2,z2))]:
                g=Face(a,b)
                g.panel(m.lime,0,8.18,g.w,135.82,0)
                for i in range(32):
                    g.panel(m.flint,0,8.37+4.18*i,g.w,.056,.013)
            f.block(m.brass,u,8.2,.095,135.78,.087,.98)
        for u in row(n,f.w):
            for v in [-.57,.57]:
                f.block(m.grey,u+v,8.27,.086,134.61,.148)
            for i in range(32):
                y=8.26+4.17*i
                f.block(m.dark,u,y,f.w/n-.94,1.24,.081)
                f.block(m.brass,u,y+1.24,f.w/n-.99,.1,.125)
                f.ledge(m.grey,u,y+.14,f.w/n-1.14,.11,.124)
        rooms(m,f,n*2,8.31,141.7,32,k,3)
        f.course(m.paving,141.71,2.28,.23,.18)
        f.course(m.light,8.33,.069,.162)
    m.plant(0,-2,142.49,5)
    m.plant(0,3,142.49,5)


def plaza(m):
    # Level changes read from the point-cloud ridges. The top setback is
    # registered to way 1410929341, rather than to the centre of the podium.
    lower=[-39.1-25j,-39.1-.29j,-36.23-.16j,-36.65+23.4j,37.91+22.21j,38.9-18.16j,
           35.91-18.16j,35.91-22.68j,-2.29-23.27j,-2.29-19.19j,-6.11-19.19j,
           -6.11-15.87j,-7.07-15.87j,-7.07-11.74j,-8.04-11.74j,-8.04-6.03j,
           -9.23-6.03j,-9.23-2.09j,-12.59-2.09j,-12.59-25.45j]
    fs=skin(m.stone,lower,-2.96,11.87)
    for f in fs:
        if f.w<6:continue
        f.panel(m.glass,0,1.42,f.w,9.35)
        fins(f,m.lime,max(round(f.w/4.36),1),.37,11.42,.42,0,.46)
        f.course(m.paving,5.54,.76,.51)
        f.course(m.light,10.67,.069,.38)
        f.course(m.stone,10.78,1.13,.44)
    m.entry(fs[4],0,1.22,12.32,4.05,4,2.54)
    m.steps(fs[4],0,1.23,13.72,7,1.31)
    # Interlocking stepped east and west wings; the tall, projecting glass
    # bay is continuous through the alternating stone and bronze window fields.
    for k,(x,z,w,d,y,t,n) in enumerate([(9.83,.03,54.14,42.96,11.81,73.67,14),
                                         (13.8,.29,41.24,38.59,73.67,95.51,5),
                                         (14.92,.25,30.72,34.6,95.51,112.13,4)]):
        outline=[complex(x+w*u,z+d*v) for u,v in [(-.5,.28),(-.31,.28),(-.31,.5),(.35,.5),
                (.35,.31),(.5,.31),(.5,-.31),(.35,-.31),(.35,-.5),(-.31,-.5),(-.31,-.28),(-.5,-.28)]]
        # Narrow edge projections give the side elevators a continuous rise.
        fs=skin(m.glass,outline,y,t)
        for j,f in enumerate(fs):
            bays=max(2,round(f.w/3.22))
            if j in (0,1,3,4,6,7,9,10):
                fins(f,m.silver,bays*2,y,t,.129,.03,.071)
                for i in range(n):
                    f.course(m.grey,y+(t-y)/n*i,.19,.175)
                continue
            pitch=(t-y)/n
            for u in row(bays,f.w):
                side=u-f.w/(2*bays)
                for sign in [-1,1]:
                    f.block(m.lime,side+.18*sign,y,.35,t-y,.53+.13*sign)
                for i in range(n):
                    v=y+i*pitch
                    f.block(m.stone,u,v,f.w/bays,2.01,.37)
                    f.block(m.silver,u,v+1.99,f.w/bays,.091,.47)
                    f.block(m.grey,u,v+2.04,.083,pitch-2.04,.14)
            rooms(m,f,bays,y,t,n,k,3)
            f.course(m.light,t-.24,.07,.37)
            f.course(m.lime,t-.18,.48,.5)
    for y,z,w,d in [(112,115.21,25.83,29.3),(115.2,117.37,21.4,23),(117.36,120.5,14.22,16.11)]:
        fs=shell(m.stone,14.6,.5,w,d,y,z)
        for f in fs:
            fins(f,m.lime,4,y,z+.51,.43,0,.277)
            f.course(m.paving,z-.36,.32,.26)
    # Tapered finial, slightly to the east of the centre on the OSM axis.
    m.lime.add_cylinder(17.74,120.5,2.34,2.43,.66,7.22,segments=8)
    m.silver.add_cylinder(17.74,127.66,2.34,.268,.112,8.41,segments=9)
    m.red.add_sphere(17.74,136.07,2.34,.13,rings=4,sectors=7)
    for x in [-29.6,-23.6]:
        m.plant(x,12.71,11.85,2)


def prov(m):
    # 201 Mission: offset, faceted shaft within a much longer stepped parcel.
    low=[-33.16-39.84j,-33.21-24.72j,-22.69-15.37j,-21.91+3.79j,-9.84+14.31j,
         -9.46+32.44j,-1.21+39.21j,-.86+49.91j,10.54+59.53j,19.74+59.39j,19.74-39.85j]
    fs=skin(m.lime,low,-2.96,13.03)
    for f in fs:
        n=max(2,round(f.w/2.93))
        for v in (1.04,5.08,9.12):
            f.panel(m.glass,0,v,f.w,2.8)
            f.course(m.stone,v+2.76,.21,.28)
        fins(f,m.cream,n,.97,12.11,.36,0,1.11)
    m.entry(fs[-1],3,.62,10.44,4.3,3,2.16)
    m.steps(fs[-1],3,.62,13.28)
    shaft=[15.15+12.11j,15.02-13.1j,8.48-25.16j,-4.31-35.08j,-22.08-34.69j,
           -20.82-10.95j,-15.85+1.39j,-.79+12.63j]
    fs=skin(m.ink,shaft,12.97,126.6)
    for k,f in enumerate(fs):
        n=round(f.w/2.74)
        dx=f.w/n
        for i in range(n+1):
            x=dx*(i-n/2)
            f.block(m.cream,x,12.98,1.15,113.93,.47)
            f.block(m.lime,x-.21,13,.72,114,.53,.06)
        for i in range(27):
            y=13.03+4.14*i
            f.course(m.lime,y,1.56,.42)
            f.course(m.stone,y+1.47,.121,.45)
            for u in row(n,f.w):
                f.block(m.dark,u,y+1.62,dx-1.04,.105,.187)
                f.block(m.grey,u,y+3.04,dx-1.08,.057,.119)
        f.course(m.stone,124.72,2.15,.52,.34)
        f.course(m.glow,124.5,.083,.19,.23,.33)
        rooms(m,f,n,13,124.8,27,k)
    # Recessed vents between the parapets.
    m.plant(-6,-9,125.5,5)
    m.plant(5,22,13.04,4)


def east(m):
    # The street wall rises above a four-storey open urban room. A folded
    # curtain wall catches light differently on each half of a panel.
    path=rect(0,0,36.83,38.81)
    lobby(m,path,16.91,0,1.22,m.silver,8.12,1.85)
    fs=skin(m.ink,path,16.87,124.21)
    for j,f in enumerate(fs):
        n=19 if not j%2 else 20
        dy=4.42
        dx=f.w/n
        for i in range(24):
            y=16.91+i*dy
            for k,x in enumerate(row(n,f.w)):
                a,b=x-dx/2,x+dx/2
                relief=.32 if (i+k)%2==0 else .095
                colour=m.blue if (i*3+k*2+j)%5 in (1,3) else m.glass
                m.glass.add_quad(f.p(a,y,.039),f.p(b,y,.039),f.p(b,y+dy,relief),f.p(a,y+dy,.039))
                # Use one folded, projecting edge and one flat glass return.
                colour.add_quad(f.p(b,y,.04),f.p(b,y,.375),f.p(b,y+dy,.375),f.p(b,y+dy,relief))
                f.block(m.silver,b-.03,y,.057,dy,.121,.22)
                f.ledge(m.grey,x,y,dx,.079,.272)
                if (7*i+11*k+j)%11==0:
                    f.panel(m.glow,x,y+dy*.71,dx*.63,.061,.274)
        for x in [-f.w/2,f.w/2]:
            f.block(m.silver,x,16.84,.112,107.91,.3)
        f.course(m.dark,123,.91,.286)
        f.course(m.glow,123.89,.061,.319)
        f.course(m.blue,123.94,1.94,.26)
        fins(f,m.silver,n,123.88,125.89,.19,.17)
    # Entry media wall is an original abstract relief. No image or screen texture.
    f=fs[0]
    f.block(m.dark,0,7.38,22.8,7.11,.23,-1.13)
    for i,x in enumerate(row(72,22.31)):
        h=2.3+1.7*math.sin(i*.17)+.45*math.cos(i*.28)
        f.block(m.blue,x,8,.275,5.63,.098,-.863)
        f.block(m.glow if i%5 else m.light,x,8.84+1.26*math.sin(.14*i+1.65),.14,max(.24,h*.58),.07,-.71)
    roof(m,0,-2,19,18,124.21,1.69)


def mission123(m):
    # Reduced shoulders on the east service core. Low pediment above a
    # pale square-punched block and a tall glazed entry on Mission Street.
    path=[-19.16+16.77j,14.01+16.77j,14.01+11.17j,21.39+11.17j,
          21.39-10.69j,14.04-10.69j,14.04-16.73j,-19.16-16.73j]
    lobby(m,path,7.15,7,.47,m.cream,5.17,2.1)
    fs=skin(m.glass,path,7.1,115.63)
    for j,f in enumerate(fs):
        n=max(2,round(f.w/3.28))
        dx=f.w/n
        fins(f,m.cream,n,7.1,115.69,.5,0,.85)
        for i in range(27):
            y=7.16+i*3.88
            f.course(m.cream,y,1.27,.47)
            f.course(m.stone,y+1.21,.12,.56)
            for u in row(n,f.w):
                f.block(m.grey,u,y+1.35,dx-.87,.084,.22)
                f.block(m.dark,u,y+3.76,dx-.84,.11,.11)
        rooms(m,f,n,7.12,111.91,27,j)
        f.course(m.cream,111.91,3.68,.54)
        f.course(m.lime,18.88,.62,.71)
        f.course(m.glow,19.5,.08,.62)
        f.course(m.paving,115.44,.36,.59)
    gate=fs[7]
    for u in [-5.36,5.36]:
        gate.block(m.cream,u,.38,1.48,18.92,1.63,-.73)
        gate.block(m.flint,u,1.24,.64,16.77,.28,.91)
    gate.block(m.glass,0,7.09,8.76,10.86,.21,.54)
    for x in row(7,8.53):
        gate.block(m.silver,x,7.14,.093,10.77,.28,.71)
    roof(m,-1,0,23,21,115.61,6.74,m.stone)
    box(m.cream,-1,0,14.7,13.5,122.34,124)


def main135(m):
    fs=shell(m.flint,0,0,37.1,32.63,-2.97,5.27)
    for f in fs:
        for v in [1.42,2.91,4.32]:
            f.course(m.grey,v,.065,.097)
        f.course(m.stone,4.97,.32,.56)
    m.steps(fs[0],0,.34,9.82,3,.52)
    m.entry(fs[0],0,.42,8.78,3.66,3,1.16)
    frame=fs[0]
    for s in [-1,1]:
        m.lime.add_tube(frame.p(0,5.81,.74),frame.p(5.67*s,5.02,.74),.23,segments=5)
        frame.block(m.green,5.61*s,3.62,1.93,10.35,.64)
        for x in row(7,1.74,5.61*s):
            frame.block(m.silver,x,3.97,.041,9.72,.081,.64)
    shaft=shell(m.blue,0,0,37.1,32.63,5.23,95.67)
    for j,f in enumerate(shaft):
        fins(f,m.grey,18,5.35,95.46,.136)
        for i in range(20):
            y=14.12+i*3.942
            f.course(m.cream,y,1.29,.54,.36)
            for u in row(18,f.w):
                f.block(m.silver,u,y+1.27,f.w/18,.109,.58)
                f.block(m.dark,u,y+3.91,f.w/18,.083,.22)
        for t in [0,1,2,3]:
            u=(t/3-.5)*f.w
            f.block(m.cream,u,14.04,.79,79.48,.59)
            f.block(m.green,u,13.81,.18,79.63,.087,.58)
        f.course(m.glow,13.89,.062,.55)
        f.course(m.cream,93.12,2.53,.48)
        f.course(m.green,95.59,.31,.67)
        rooms(m,f,15,14.1,93.06,20,j)
    crown=shell(m.glass,0,0,34,29,95.64,103.57)
    for f in crown:
        fins(f,m.green,9,95.71,103.6,.51,0,.21)
        for u in row(9,f.w):
            a,b=u-f.w/18,u+f.w/18
            m.green.add_quad(f.p(a,98.41,.1),f.p(b,98.41,.1),f.p(b,103.39,.1),f.p(a,103.39,1.11))
        f.course(m.cream,96.31,.86,.48)
        f.course(m.grey,103.39,.21,.81)
    m.plant(-2,-3,102.11,4)


# id, OSM building, Chinese display name, year, CVU floors, yaw, camera yaw and pitch,
# photographed elevations, verified observations, approximations, lighting.
SITES={
    west: ('salesforce-west',288716396,'Salesforce 西楼',1985,43,135,52,25,['west0'],
           'Pale punched bays climb a pair of setbacks. A tall band of ventilation grilles interrupts the regular openings.',
           '短边方窗排列紧密，转角收进两次。深色格栅横带在浅色楼身中间隔出现。',
           'Corner widths, louvre spacing and service-floor heights follow the street photograph. Lettering is omitted.',
           'Recessed lobby fixtures, isolated office lights and reflected grille edges.'),
    front: ('one-front-street',148710877,'前街 1 号',1982,38,8.75,118,22,['front0'],
            'The diagonal street edge breaks into four rounded setbacks. Bright horizontal spandrels wrap the darker glazing.',
            '银白色窗间墙沿圆角连续转折，朝广场的一侧逐级退进，屋顶也随之降低。',
            'The serrated outline comes from the footprint. The curved corner radii and the five roof steps are fitted to the photograph and LiDAR profile.',
            'Slim lamps below selected satin metal returns and an illuminated entrance.'),
    first: ('first-market-tower',32946570,'市场街 525 号',1972,38,-135,-104,24,['first0','first1'],
            'Paired vertical lines alternate narrow bronze reveals and deep, warm grey fins below a solid, pale parapet.',
            '两道紧邻的竖框贯穿立面，玻璃间可以看到深褐色窗框，顶部用浅色实体女儿墙收口。',
            'CVU counts 38 floors against 39 in OSM. Floor divisions, pier spacing and roof equipment are simplified.',
            'Occasional warm office lights, entrance canopy and concealed light beneath the upper parapet.'),
    market425: ('425-market-street',32946526,'市场街 425 号',1973,38,-135,-168,24,['market4250','market4251'],
                'Broad dark window ribbons sit behind pale floor edges. Narrow silver mullions divide the bays beneath a high blank top band.',
                '细银色竖框分隔深色长窗，浅色楼板边缘突出，楼顶是一圈较高的浅色实墙。',
                'The top rim encloses the lower service deck visible in the height returns. Equipment clusters are representative.',
                'Warm lobby and intermittent office light, thin reflected upper soffit.'),
    pge: ('pacific-gas-electric-building',260291405,'太平洋天然气与电力公司大楼',1971,34,-45,-116,27,['pge0','pge1'],
          'Stepped shoulders and heavy corner piers frame paired horizontal lights. The deep grid terminates in tall vent recesses.',
          '两端墙身略收，粗石材转角包住成对方窗，顶层通风口比普通窗洞更高。',
          'Represents the photographed existing 77 Beale Street tower. Proposed redevelopment is excluded. Vent and plinth details are approximate.',
          'Restrained lobby illumination, small office lights and recessed points at the mechanical floor.'),
    fremont: ('45-fremont-center',32946535,'弗里蒙特街 45 号',1979,34,-45,-52,26,['fremont0','fremont1'],
              'Rounded vertical piers pass a deep double service band. Dark glazing alternates with thick cream spandrels below a set-back plant block.',
              '圆角立柱穿过上部加宽的设备带。米白色窗间墙与深色长窗交替，设备房向内退进。',
              'Two wider spandrels represent the mechanical band. The service block is scaled to the 136 and 145 metre LiDAR bands.',
              'Thin mechanical floor accent, entrance soffit and scattered interior lights.'),
    market333: ('333-market-street',288505729,'市场街 333 号',1979,33,-135,-165,21,['market3330','market3331'],
                'The dark curtain wall is ribbed with pointed, bronze-edged vertical fins. A lighter colonnade opens at street level.',
                '深色玻璃外一列列竖肋向外折出尖角，底层浅色柱廊向街道敞开。',
                'OSM traces the corner returns and the four-sided rhythm of 10 and 8 bays. Small trim sections follow the street photos.',
                'Canopy lamps and office lights between the vertical ribs.'),
    plaza: ('100-first-plaza',91626348,'第一街 100 号广场',1988,27,45,76,31,['plaza0','plaza1','plaza2','plaza3'],
            'Several stepped stone shoulders recede to a needle finial. Contrasting glazed notches rise through the lower wings.',
            '塔楼从低矮裙楼的一侧升起，蓝黑色玻璃嵌入浅色石墙，层层退台上方立着细尖顶。',
            'The 3-storey OSM tag describes the base. Upper setbacks fit part 1410929341 and the LiDAR bands near 73 and 103 m. The needle axis was sampled near local (17.8, 2.3) m. Decorative buttresses are simplified.',
            'Small warm ledge lights, office lamps and a red point on the finial.'),
    prov: ('providian-financial-building',32862919,'普罗维登金融大楼',1983,30,43.59,-168,24,['prov0'],
           'A slender, faceted shaft sits at the Mission Street end of a stepped podium. Deep pale piers flank narrow windows.',
           '折线形塔身靠近米慎街一端，细长窗洞夹在浅色竖肋间。低层裙楼沿街逐段收窄。',
           'The tower outline follows part 616813259. Its 138 m OSM tag differs from CVU. The model uses the CVU architectural height of 127 m, also a strong local return band.',
           'Warm lobby canopy and individual office lights between the folded piers.'),
    east: ('350-mission-street',226514310,'米慎街 350 号',2015,27,-135,18,38,['east0','east1','east2'],
           'Folded blue glazing alternates reflected light over an exceptionally tall transparent lobby. Construction views show the slab edges.',
           '蓝色玻璃幕墙在相邻窗格间微微折转，通透的门厅跨越数层，内部可见发光屏幕。',
           'The panel fold and multi-storey atrium are approximated. A static original arrangement of narrow lights suggests the lobby media wall. No video, commercial artwork or logos are reproduced.',
           'Cool corner glazing surrounds a warm, abstract lobby display.'),
    mission123: ('123-mission-street',192026933,'米慎街 123 号',1986,29,-44.57,-166,23,['mission1230','mission1231','mission1232'],
                 'Square dark windows puncture the pale tower. Tall lower openings and a central portal sit under a shallow stepped cap.',
                 '浅色墙体上密布深色方窗，低层窗洞加高，中央门廊略向内收，楼顶有低矮的退台。',
                 'Side return and back service core use the additional width mapped on the east. Portal and rooftop proportions are estimated.',
                 'Entrance lighting and selective office lights below the lower cornice.'),
    main135: ('135-main-street',192026935,'主街 135 号',1990,22,-44.84,135,33,['main1350'],
              'Three groups of horizontal strip windows span above a tall glazed entry. Green-toned fluted piers flank the shallow arched doorway.',
              '横向带窗划成三组，底部通高玻璃两侧立着青绿色竖槽柱。正门上方是浅拱形石楣。',
              'The 2026 street photograph records the front. The upper enclosure and unseen sides are estimates from the distant CVU view and LiDAR roof returns.',
              'Entry canopy, fine light at the double-height lobby head and intermittent floor lights.'),
}
# The source photos remain on their hosts. Only credits, file pages and our observations travel with the model.

VIEWS={
    'west0': ('Dead.rabbit','CC BY-SA 4.0','Salesforce_West_2021.jpg'),
    'front0': ('Eric Hunt','CC BY-SA 4.0','Shaklee_Terraces.jpg'),
    'first0': ('Dead.rabbit','CC BY-SA 4.0','First_Market_Tower.jpg'),
    'first1': ('Gianluca Cogoli','CC BY 3.0','Looking_up,_525_Market,_SF.jpg'),
    'market4250': ('Dead.rabbit','CC BY-SA 4.0','425_Market_Street_2021_corner.jpg'),
    'market4251': ('Dead.rabbit','CC BY-SA 4.0','425_Market_Street_2021.jpg'),
    'pge0': ('Minesweeper','CC BY-SA 3.0','77_Beale_Street,_San_Francisco.jpg'),
    'pge1': ('Dead.rabbit','CC BY-SA 4.0','Pacific_Gas_%26_Electric_Building_02.jpg'),
    'fremont0': ('Minesweeper','CC0','45_Fremont_Center,_San_Francisco.jpg'),
    'fremont1': ('Dead.rabbit','CC BY-SA 4.0','45_Fremont_Center.jpg'),
    'market3330': ('Dead.rabbit','CC BY-SA 4.0','333_Market_Street_2021.jpg'),
    'market3331': ('Minesweeper','CC BY-SA 3.0','333_Market_Street.JPG'),
    'plaza0': ('Dead.rabbit','CC BY-SA 4.0','100_First_Plaza_from_Salesforce_Park_02.jpg'),
    'plaza1': ('Dead.rabbit','CC BY-SA 4.0','100_First_Plaza_from_Salesforce_Park_03.jpg'),
    'plaza2': ('Dead.rabbit','CC BY-SA 4.0','100_First_Plaza_from_Salesforce_Park.jpg'),
    'plaza3': ('Miguel Chavez','Public domain','100FirstPlaza.png'),
    'east0': ('Minesweeper','CC BY-SA 4.0','350_Mission_Street,_San_Francisco.jpg'),
    'east1': ('Dead.rabbit','CC BY-SA 4.0','Salesforce_East_2021.jpg'),
    'east2': ('Charles Kremenak from San Francisco, U.S.A.','CC BY 2.0','Salesforce_tower_(15096146159).jpg'),
    'mission1230': ('Dead.rabbit','CC BY-SA 4.0','123_Mission_Street_corner.jpg'),
    'mission1231': ('Dead.rabbit','CC BY-SA 4.0','123_Mission_Street_from_Main_Street.jpg'),
    'mission1232': ('The wub','CC BY-SA 4.0','123_Mission_Street,_San_Francisco_2023-07-18.jpg'),
    'prov0': ('Minesweeper','CC BY-SA 3.0','201_Mission_Street,_San_Francisco.jpg'),
    'main1350': ('Aquintero82','CC0','135_Main_Street,_San_Francisco_(2026).jpg'),
}

# USGS B23 sparse returns within each source polygon, retained N and p90/95/99 above grade.
RIDGES={
    'prov': (2238, 122.2, 127.6, 135.3),
    'market425': (610, 154.2, 155.3, 157.0),
    'fremont': (1200, 139.3, 145.1, 146.1),
    'first': (3552, 153.2, 160.3, 161.4),
    'plaza': (1965, 104.0, 112.9, 117.3),
    'front': (2537, 151.9, 161.9, 165.7),
    'mission123': (1222, 116.5, 120.1, 125.8),
    'main135': (866, 96.0, 99.9, 108.6),
    'east': (1387, 121.9, 126.8, 128.3),
    'pge': (2027, 144.8, 147.2, 152.3),
    'market333': (2147, 135.7, 140.7, 145.8),
    'west': (2278, 176.8, 181.8, 183.2),
}

EXTRA={
    west:'https://s3.amazonaws.com/images.skyscrapercenter.com/thumbs/1173_500x650.jpg',
    front:'https://images.skyscrapercenter.com/building/nathaniel-lindsey_4727.jpg',
    plaza:'https://s3.amazonaws.com/images.skyscrapercenter.com/thumbs/22741_500x650.jpg',
    prov:'https://www.201mission.com/uploads/1/5/3/2/153220932/201mission_brochure_custom_design_6.20.25.pdf#page=1',
    main135:'https://s3.amazonaws.com/images.skyscrapercenter.com/thumbs/79152_500x650.jpg',
}
ROOT=REPO_ROOT/'north-america/united-states/california/san-francisco/salesforce-transbay'
RAW=REPO_ROOT/'raw-sources/san-francisco/salesforce-transbay'


def audit(fn,info):
    slug,way,zh,year,floors,yaw,az,pitch,views,summary,cn,note,night=SITES[fn]
    photos=[]
    for k in views:
        artist,license_id,file=VIEWS[k]
        photos.append(dict(page='https://commons.wikimedia.org/wiki/File:'+file,credit=artist,
                           license=license_id,heightAGLM=None,use='Visual reference only. No photos redistributed.'))
    if fn in EXTRA:
        photos.append(dict(page=EXTRA[fn],credit='201 Mission / JLL' if fn==prov else 'CVU / The Skyscraper Center',
                           heightAGLM=None,use='Visual study only. No reuse of imagery.'))
    structural='All-steel' if fn in [west,front,first,market425,pge,fremont,market333,prov] else (
        'All-concrete' if fn==east else 'Primary structure not specified in the reviewed height entry')
    n,a,b,c=RIDGES[fn.__name__]
    url=info['references'][0].replace('http://','https://')
    return dict(officialName=info['name'],yearBuilt=year,architecturalHeightM=info['heightM'],
                floors=floors,structuralSystem=structural,dimensionStatus='Architectural top, above-grade floor count and completion year per CVU.',
                keyFeaturesVerified=[summary,cn],
                referenceSources=[url,info['osmUrl']]+['https://www.openstreetmap.org/'+part for part in info['parts']],
                photoReferences=photos,
                heightCrossCheck=dict(source='https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23/ept.json',
                    credit='USGS 3DEP, public domain. San Francisco B23, EPT levels 2–5.',
                    sampleSha256='db95934964d408f8702fd48c095e4cfa2da46df2cee52139e2092cdf864139b2',
                    points=n,p90M=a,p95M=b,p99M=c,
                    method='WGS84 returns inside the OSM footprint less centroid NAVD88 terrain. Excludes noise classes 7/18 and returns more than 1 m below grade. The sample includes walls, aerials and plant. Quantiles provide a check on massing, not an architectural height.'),
                nightLighting=dict(signature=night,status='Interpretation of visible daytime openings and soffits. No measured photometry or night program.',
                                   supportedModes=['daily','asian_games','golden_gala','cyber_pulse']),
                modelAssumptions=[note,'Recess depth, unseen elevations, ground-level fixtures, services and exact bay counts are approximations. The frame system is not modelled internally.'])


def dump(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def main():
    from shapely.geometry import shape
    from build_region import LocalENU
    source=json.loads((RAW/'osm/tall.json').read_text())['buildings']
    tall={item['uid']:item for item in source}
    ground=RasterGrid(json.loads((RAW/'raster/ground.json').read_text()))
    with zipfile.ZipFile(RAW/'osm/salesforce-transbay.zip') as archive:
        features=json.loads(archive.read('salesforce-transbay/building.geojson'))['features']
    sites={f['properties'].get('osm_id'):shape(f['geometry']) for f in features}
    parts={f['properties']['uid']:shape(f['geometry']) for f in
           json.loads((RAW/'osm/building-parts.geojson').read_text())['features']}
    result=[]
    for fn,(slug,way,zh,year,floors,yaw,az,pitch,views,summary,cn,note,night) in SITES.items():
        info=tall['way/'+str(way)]
        geom=sites[way]
        lon,lat=geom.centroid.coords[0]
        local=LocalENU(lon,lat)
        m=Palette()
        fn(m)
        meshes=[mb for mb in vars(m).values() if mb.vertex_count]
        extent=max(math.hypot(*local.to_xz(x,y)) for x,y in geom.exterior.coords)
        landmark=dict(id=slug,name=zh,nameEn=info['name'],category='tower',file='landmarks/'+slug+'.glb',
                      lon=lon,lat=lat,baseAltM=round(ground.sample(lon,lat),3),yawDeg=yaw,scale=1,
                      heightM=info['heightM'],floors=floors,tallBuildingRank=info['rank'],replacesOsmIds=[way],
                      extentRadiusM=math.ceil(extent+3),cutoutRadiusM=0,focusYawDeg=az,focusPitchDeg=pitch,
                      focusDistanceM=round(info['heightM']*1.97,1),description=cn,descriptionEn=summary,
                      author='TheWorld contributors (Codex)',license='CC-BY-4.0',generator='pipeline/build_sf_transbay_north.py')
        if info['parts']:
            tower=info['parts'][0]
            centre=parts[tower].centroid
            landmark.update(towerPartId=tower,focusLon=centre.x,focusLat=centre.y)
        stats=write_glb(ROOT/landmark['file'],meshes,scene_name=slug)
        if not (25000<=stats['triangles']<=160000 and stats['primitives']<=16 and stats['bytes']<8*1024**2):
            raise ValueError(f'Out of budget: {slug} {stats}')
        ledger=ROOT/'building'/(slug+'.json')
        record=json.loads(ledger.read_text()) if ledger.exists() else {}
        record['architecturalAudit']=audit(fn,info)
        dump(ledger,record)
        result.append(landmark)
        print(slug,stats,flush=True)
    dump(RAW/'swfc-entries.json',{'landmarks':result})


if __name__=='__main__':
    main()
