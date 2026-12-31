"""Martin Place. Local metres with the main architectural elevation facing +Z.
Each design uses its own measurements, section and profile. Photo ledger and placement
in build_sydney_martin_place.py. No photographs or third-party meshes embedded.
"""
import math
from math import atan2, cos, pi, sin, sqrt
import numpy as np

from build_region import triangulate_polygon_xz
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

    def line(self,m,u,y,v,t,rad,r=.2,n=6):
        m.add_tube(self.p(u,y,r),self.p(v,t,r),rad,segments=n)

    def arc(self,m,x,y,a,b,t,r,n=10,point=False,glass=None):
        # Open bottom arch with actual moulding, optionally a glazed fanlight.
        pts=[]
        for q in np.linspace(0,pi,n+1):
            u=-cos(q)
            dy=sin(q) if not point else sqrt(max(0,1-((abs(u)+.6)/1.6)**2))/.927025
            pts.append((x+a*u,y+b*dy))
        for (u,v),(s,h) in zip(pts,pts[1:]):
            self.line(m,u,v,s,h,t,r)
            if glass is not None:
                # One triangle of the first/last trapezoid is coincident at the spring.
                glass.add_quad(self.p(u,y-.02,.041),self.p(s,y-.02,.041),
                               self.p(s,h,.041),self.p(u,v,.041))


class Palette:
    def __init__(self):
        def mat(s,r=1,g=1,b=1):
            return MeshBuilder('mat_'+s,base_color=(r,g,b,1))
        self.lime=mat('stone_travertine_warm')
        self.sand=mat('stone_travertine_warm',.86,.63,.44)
        self.brick=mat('stone_granite_plaza',.74,.31,.2)
        self.rose=mat('stone_travertine_warm',.92,.56,.47)
        self.paving=mat('stone_granite_plaza')
        self.cream=mat('concrete_architectural')
        self.silver=mat('metal_anodized_silver')
        self.brass=mat('metal_champagne_bronze')
        self.dark=mat('metal_anodized_silver',.074,.078,.092)
        self.green=mat('metal_anodized_silver',.18,.67,.53)
        self.grey=mat('metal_anodized_silver',.41,.43,.47)
        self.glass=mat('glass_clear_structural',.35,.50,.59)
        self.ink=mat('glass_clear_structural',.11,.18,.26)
        self.stone=mat('stone_travertine_warm',.85,.81,.79)
        self.flint=mat('stone_granite_plaza',.8,.76,.72)
        self.blue=mat('glass_clear_structural',.224,.525,.744)
        for m in (self.glass,self.ink,self.blue):
            m.emissive=[.059,.083,.106]
        self.beacon=MeshBuilder('aircraft_warning_lights',emissive=(.84,.041,.013))
        self.red=mat('metal_anodized_silver',.98,.055,.02)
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

    def lamp(self,f,u,y,d=.87):
        f.block(self.dark,u,y+1.18,.18,1.67,d)
        self.dark.add_cylinder(*f.p(u,y+1.2,d),.18,.22,.56,segments=6)
        self.light.add_cylinder(*f.p(u,y+1.23,d),.195,.235,.48,segments=6)
        self.dark.add_cylinder(*f.p(u,y+1.74,d),.29,.092,.17,segments=6)
        for a in np.arange(6)*pi/3:
            self.dark.add_cylinder(*f.p(u+.219*cos(a),y+1.2,d+.219*sin(a)),.022,.022,.58,segments=4)


def parapet(m,fs,y,h=.85,d=.24):
    for f in fs:
        f.course(m,y-.1,h+.1,d,.05,-.085)


def profile(m,x,z,pts,n=16):
    m.add_lathe(x,z,pts,segments=n,flip_winding=False)


def gpo(m):
    # Way 282238525 with the continuous Pitt Street return (448339172).
    # Independent lower walls behind a walkable covered colonnade on three sides.
    shell(m.brick,0,-1.65,98,31.3,-2.98,7.95)
    fs=shell(m.sand,0,0,104.1,33.75,7.95,23.77)
    for j,f in enumerate(fs):
        street=j!=2
        count=21 if j%2==0 else 7
        dx=f.w/count
        if street:
            f.course(m.paving,-2.95,4.35,4.4,.4,-3.85)
            f.course(m.sand,7.25,.82,3.54,.15,-3.07)
            f.course(m.lime,7.99,.32,.65,.59)
            for k in range(count+1):
                x=(k-count/2)*dx
                if j and k==count and j==3 or j==1 and k==0:
                    continue
                if k in (0,count) or (j==0 and k in (9,12)):
                    f.block(m.sand,x,1.4,1.35,4.34,1.18,-.69)
                    for i in range(8):
                        f.block(m.lime,x,1.67+.46*i,1.38,.06,1.23,-.71)
                else:
                    u,_,z=f.p(x,0)
                    profile(m.paving,u,z,[(.61,1.4),(.61,1.78),(.45,1.93),(.36,5.11),(.48,5.25),(.56,5.51)],12)
                f.block(m.lime,x,5.42,1.22,.28,1.16,-.56)
                f.block(m.sand,x,5.66,.76,1.78,1,-.59)
            for i,x in enumerate(row(count,f.w)):
                r=dx/2-.25
                # Open voussoirs and soffit between granite shafts.
                def arch(t,s=0,off=.43):
                    return f.p(x+(r+s)*cos(t),5.51+(1.97+s)*sin(t),off)
                for a,b in zip(np.linspace(0,pi,11),np.linspace(0,pi,11)[1:]):
                    m.lime.add_quad(arch(a),arch(a,.24),arch(b,.24),arch(b))
                    m.sand.add_quad(arch(a,0,-.59),arch(a),arch(b),arch(b,0,-.59))
                    m.sand.add_quad(arch(a,.22,.31),f.p(x+r*cos(a),7.94,.31),
                                    f.p(x+r*cos(b),7.94,.31),arch(b,.22,.31))
                f.block(m.lime,x,7.31,.4,.54,.42,.27)
                f.block(m.ink,x,1.35,2.93,4.76,.05,-2.96)
                for u in [-1.45,0,1.45]:
                    f.block(m.brass,x+u,1.39,.08,4.75,.09,-2.92)
                q,_,v=f.p(x,0,-1.58)
                m.dark.add_cylinder(q,6.89,v,.037,.037,1.09,segments=5)
                m.light.add_cylinder(q,6.44,v,.16,.27,.56,segments=6)
                m.brass.add_cylinder(q,6.98,v,.34,.09,.16,segments=6)
            f.course(m.glow,7.93,.042,.11,.18,.39)
        else:
            f.course(m.sand,-2.96,11,1,0,-1)
        for y,h,d in [(13.64,.32,.31),(18.91,.3,.51),(19.52,.21,.87),(22.7,.27,.39),(23.45,.47,.48)]:
            f.course(m.lime,y,h,d,d*.96)
        for x in row(count,f.w):
            if not street:
                for y in [3,9,14.3,20.33]:
                    m.window(f,x,y,2.18,3 if y<18 else 1.71,1,m.sand)
                continue
            for y,h in [(8.76,2.63),(14.5,2.81)]:
                for u in [x-.8,x+.8]:
                    f.panel(m.ink,u,y,1.34,h)
                    f.arc(m.lime,u,y+h,.68,.72,.08,.138,6,glass=m.ink)
                for u in [x-1.6,x,x+1.6]:
                    f.block(m.lime,u,y,.21,h,.31)
                f.block(m.lime,x,y-.15,3.59,.22,.39)
                f.arc(m.sand,x,y+h,1.67,1.47,.115,.306,8)
            f.block(m.lime,x,19.11,.31,.54,.74)
            f.block(m.lime,x+dx*.5,19.11,.31,.54,.74)
            m.window(f,x,20.26,2.3,1.63,1,m.sand)
    front=fs[0]
    m.steps(front,0,1.43,14.63,8,.76)
    # Double-pedimented entry and sculptural niche. The figured group is abstracted.
    for y,w in [(8.63,7.46),(15.73,4.66),(23.76,12.18)]:
        for side in [-1,1]:
            front.line(m.lime,w*side/2,y,0,y+1.88,.25,.99)
        front.block(m.lime,0,y-.19,w,.31,1.31)
    for u in [-1.81,1.81]:
        m.paving.add_cylinder(*front.p(u,8.73,.86),.26,.21,6.85,segments=10)
    front.block(m.lime,0,9.06,3.41,1.04,1.7)
    m.cream.add_cylinder(*front.p(0,10.15,1.1),1.12,.5,1.87,segments=10)
    m.cream.add_sphere(*front.p(0,12.41,1.1),.37,.47,.39)
    # Copper mansard, dormers and roof lanterns.
    for side in [-1,1]:
        z=15.95*side
        box(m.grey,0,z*.87,101,3.2,23.78,24.8)
        for u in row(19,99.25):
            box(m.sand,u,z,2.76,1.69,23.78,25.0)
            box(m.ink,u,z+side*.88,1.64,.12,23.91,24.73)
            box(m.grey,u,z,3.04,1.99,25,25.2)
    for x in [-28,28]:
        box(m.glass,x,-1,24,11,23.77,24.21)
        for k in range(13):
            box(m.grey,x-12+k*2,-1,.119,11.24,24.2,24.35)
    # Clock tower at the surveyed centreline of OSM part 544415841.
    tx,tz=-1.46,11.85
    tf=shell(m.sand,tx,tz,8.4,8.28,23.71,54.75)
    for j,f in enumerate(tf):
        for y in [26,31.32,36.64,41.96]:
            f.course(m.lime,y,.45,.45,.43)
            for x in [-2.24,0,2.24]:
                m.window(f,x,y+.77,1.52,4.04,0,m.lime)
        f.course(m.lime,46.58,.51,.68,.68)
        f.course(m.lime,54.67,.55,.69,.7)
        for side in [-1,1]:
            f.block(m.lime,side*3.66,47,.53,7.73,.56)
        # Deep clock rim, bright enamel face and independent hands on every side.
        for i in range(48):
            a,b=2*pi*i/48,2*pi*(i+1)/48
            def point(t,r,d):
                return f.p(r*cos(t),50.91+r*sin(t),d)
            m.glow.add_quad(point(a,.02,.43),point(a,3.3,.43),point(b,3.3,.43),point(b,.02,.43))
            m.brass.add_tube(point(a,3.38,.51),point(b,3.38,.51),.15,segments=7)
            major=i%4==0
            m.dark.add_tube(point(a,2.48 if major else 2.97,.53),point(a,3.19,.53),.104 if major else .042,segments=4)
        for ang,r in [(pi*.18,2.87),(pi*.795,2.15)]:
            m.dark.add_tube(f.p(0,50.91,.65),point(ang,r,.65),.114,segments=7)
    profile(m.sand,tx,tz,[(4.31,54.98),(3.7,56.06),(3.7,62.7),(4.16,63.22)],12)
    for i in range(12):
        t=i*pi/6
        x,z=tx+3.88*cos(t),tz+3.88*sin(t)
        m.lime.add_cylinder(x,55.38,z,.33,.24,7.79,segments=8)
        a=t+pi/12
        m.ink.add_box(tx+3.6*cos(a),59.05,tz+3.6*sin(a),1.34,5,.05,yaw=a+pi/2)
    profile(m.green,tx,tz,[(4.21,63.19),(3.99,63.7),(3.42,65.22),(2,66.67),(1.03,66.92),
                            (1.01,68.89),(1.74,69.24),(1.27,70.39),(.41,71.79),(.17,73)],24)
    m.glow.add_cylinder(tx,67,tz,.9,.9,1.91,segments=12)
    m.brass.add_cylinder(tx,72.8,tz,.112,.043,7.2,segments=8)


def bank(m):
    stone=m.rose
    fs=shell(m.brick,0,0,42.84,58.8,-2.99,13.3)
    upper=shell(stone,0,0,42.84,58.8,13.28,44.8)
    for j,(f,h) in enumerate(zip(fs,upper)):
        n=5 if not j%2 else 7
        width=f.w-11.72
        spacing=width/n
        for t in np.arange(1,13,.58):
            f.course(m.sand,t,.042,.027,.012)
        for x in row(n,width):
            f.panel(m.ink,x,1.45,3.36,4.59,.058)
            f.arc(m.dark,x,6,1.71,1.78,.13,.188,12,glass=m.glass)
            for s in [-1,1]:
                f.block(m.dark,x+s*1.64,1.29,.149,4.75,.19)
                f.block(m.brass,x+s*.6,1.44,.078,4.58,.123)
            f.block(m.dark,x,6.08,3.41,.12,.19)
            f.block(m.brick,x,1.18,3.65,.26,.41)
            m.window(f,x,10.04,3.85,2.56,2,m.brick)
            m.lamp(f,x+spacing/2,5.4,.56)
            for i in range(6):
                y=14.72+4.1*i
                m.window(h,x,y,4.28,3.4,2,m.dark,.15,(j+i+int(x))%6==0)
                h.block(m.dark,x,y+3.36,4.41,.75,.19)
                for u in row(3,4.12,x):
                    h.block(m.grey,u,y+3.58,.93,.38,.214)
            m.window(h,x,41.36,4.11,1.91,2,m.rose)
        for s in [-1,1]:
            u=s*(f.w/2-2.59)
            for i in range(6):
                m.window(h,u,14.75+i*4.1,1.53,2.71,0,stone)
            f.block(m.ink,u,1.01,1.42,4.7,.09)
            f.block(m.ink,u,10.11,1.5,2.53,.09)
            m.window(h,u,41.4,1.46,1.86)
            h.block(stone,s*(f.w/2-.4),13.3,.84,26.4,.47)
        for i in range(1,n):
            x=spacing*(i-n/2)
            if j:
                h.block(stone,x,13.5,1.73,25.96,.55)
                h.block(m.lime,x,38,2.21,1.39,.77)
                continue
            a,_,z=h.p(x,0,1.19)
            profile(stone,a,z,[(1.61,13.42),(1.61,14.37),(1.43,14.72),(1.31,15.02),
                              (1.14,37.9),(1.31,38.61),(1.61,39.23)],20)
            for th in np.arange(20)*pi/10:
                m.lime.add_tube((a+1.31*cos(th),15,z+1.31*sin(th)),(a+1.14*cos(th),38,z+1.14*sin(th)),.066,segments=5)
            for s in [-1,1]:
                q,_,r=h.p(x+s*.96,38.9,1.78)
                m.lime.add_tube((q,38.9,r-.51),(q,38.9,r+.74),.52,segments=12)
                m.brass.add_tube((q,38.9,r+.74),(q,38.9,r+.84),.18,segments=12)
            h.block(stone,x,39.22,3.36,.31,2.97)
            h.block(m.light,x,14.36,2.67,.07,.11,2.78)
        for y,height,d in [(9.07,.29,.47),(13.02,.61,.9),(39.38,1.18,.97),(43.58,.42,.81),(44.09,.52,1.11)]:
            f.course(stone if y>10 else m.brick,y,height,d,d)
        for x in row(round(f.w/.91),f.w):
            f.block(stone,x,43.21,.37,.54,.71)
            f.block(m.sand,x,12.77,.33,.29,.68)
        f.course(m.glow,44.01,.069,.17,.77,.85)
    m.entry(fs[0],0,1.4,3.26,4.6,1,.47)
    m.steps(fs[0],0,1.42,5.46,10,.39)
    # Rounded glazed roof over the old banking chamber, with double-curved edges.
    grid=[]
    for j in range(12):
        t=j/11*pi/2
        a,b=15+5*cos(t),22.5+5*cos(t)
        pts=ring(0,0,2*a,2*b,5.44+5*cos(t),7)
        grid.append([(p.real,44.76+11.24*sin(t),p.imag) for p in pts+[pts[0]]])
    # Ring advances clockwise in plan; swap winding relative to an ascending lathe.
    m.glass.add_grid_surface(np.asarray(grid),flip_winding=True)
    for a in grid[1::2]:
        m.silver.add_polyline_tube(a,.077,segments=4)
    for a in zip(*grid):
        m.silver.add_polyline_tube(a,.081,segments=4)
    skin(m.glass,ring(0,0,30,45,5.44,7),55.86,56)
    for x in row(15,28):
        box(m.silver,x,0,.13,41,55.98,56.09)
    for z in row(23,41):
        box(m.silver,0,z,28,.13,55.99,56.08)


def mlc(m):
    fs=shell(m.brick,0,0,29.39,35.83,-2.98,8.64)
    top=shell(m.lime,0,0,29.39,35.83,8.61,45.87)
    for j,(f,h) in enumerate(zip(fs,top)):
        n=9 if j%2==0 else 11
        dx=f.w/n
        for x in row(n,f.w):
            m.window(f,x,.92,dx-.55,6.71,1,m.brick,.52)
            for i in range(10):
                y=8.63+i*3.62
                h.block(m.sand,x,y+2.59,2.06,1.04,.19)
                for u in [x-.5,x+.5]:
                    m.window(h,u,y+.089,.91,2.55,0,lit=(i+int(x*2))%9==0)
                h.block(m.sand,x,y,.11,2.73,.23)
                h.block(m.sand,x,y,2.14,.097,.26)
                for r in range(2):
                    h.panel(m.paving,x,y+2.81+r*.29,1.85,.041,.204)
        for u in np.linspace(-f.w/2,f.w/2,n+1):
            h.block(m.lime,u,8.43,.74,36.68,.43)
            h.block(m.sand,u,44.85,.89,.41,.49)
            f.block(m.brick,u,-2.85,.55,11.35,.57)
        f.course(m.brick,7.72,.97,.59,.4)
        h.course(m.sand,45.62,.38,.41,.34)
        h.course(m.glow,45.57,.061,.092,.31,.29)
        if j in (0,1):
            x=dx if not j else 0
            m.steps(f,x,.91,6.15,7)
            m.entry(f,x,.91,5.26,4.75,2,.77)
            f.block(m.brick,x,5.66,5.9,.74,.85)
            for u in [x-2.86,x+2.86]:
                f.block(m.lime,u,.78,.39,4.97,.78)
                m.lamp(f,u,2.17,1.04)
    parapet(m.lime,top,45.84,.16)
    box(m.cream,-2,-3,18,19,45.8,47)
    m.plant(-2,-7,47,5)
    m.plant(-2,-3,47,5)
    # Corner pylon above Castlereagh Street. Relief is a simplified stone group.
    fs=shell(m.sand,10,13.1,9.66,9.7,45.8,60.3)
    for j,f in enumerate(fs):
        for x in [-2.1,2.1]:
            m.window(f,x,46.28,2.06,1.55,1,m.lime)
        f.block(m.paving,0,50.76,6.07,4.83,.1)
        for t in np.arange(51,55.44,.18):
            f.block(m.lime,0,t,5.81,.071,.22)
        f.block(m.lime,0,55.32,6.26,1.08,.63)
        f.block(m.lime,0,60,9.22,.39,.41)
        if j>1:
            continue
        for pts in [[(-2.56,48.52),(-2.56,49.82),(-1.84,48.94),(-1.12,49.82),(-1.12,48.52)],
                    [(-.41,49.82),(-.41,48.52),(.74,48.52)],[(2.48,49.8),(1.37,49.8),(1.37,48.54),(2.48,48.54)]]:
            m.dark.add_polyline_tube([f.p(u,y,.38) for u,y in pts],.103,segments=6)
        m.lime.add_sphere(*f.p(.28,57.63,.45),1.23,1.45,.38)
        m.lime.add_sphere(*f.p(-.22,59.39,.5),.49,.59,.35)
        for side in [-1,1]:
            f.line(m.lime,.34,58.63,side*1.37,57.97,.26,.75)
            f.line(m.lime,side*1.37,57.97,side*1.03-.45,57.52,.25,.84)
            f.line(m.lime,side*.43,57.07,side*1.6,56.64,.54,.59)
        for i in range(4):
            f.line(m.sand,-1.87,57.33+.091*i,.66,57.19+.091*i,.054,1.09)
    for x in [6,14]:
        for z in [9.13,17.14]:
            profile(m.lime,x,z,[(.91,45.79),(.91,55.09),(1.29,57.13),(1.29,57.38)],16)
    box(m.sand,10,13.1,8.9,8.9,60.29,61)


def gothic(m,f,x,y,w,height,lights=2,sill=True):
    """Limestone tracery. Each shaft is a separate three-dimensional member."""
    r=w/2
    head=min(.46*w,.45*height)
    h=height-head
    f.panel(m.ink,x,y,w,h)
    for a in (.045,.24):
        f.arc(m.lime,x,y+h,r+a,head+a,.086,.43-a,12,True,m.ink if a<.1 else None)
    for side in [-1,1]:
        f.block(m.sand,x+side*(r+.15),y,.43,h,.54)
        f.block(m.lime,x+side*r,y,.121,h,.47)
    if sill:
        f.block(m.lime,x,y-.16,w+.37,.21,.54)
    dx=w/lights
    for i in range(1,lights):
        z=i*dx-r
        top=h+head*sqrt(max(0,1-((abs(z/r)+.6)/1.6)**2))/.927025
        f.block(m.lime,x+z,y,.15 if i%2 else .21,top,.31)
    for u in row(lights,w,x):
        f.arc(m.lime,u,y+h-.48,dx/2,.54,.089,.29,6,True)
        if lights>2:
            f.arc(m.lime,u,y+h+.19,dx*.39,.71,.049,.27,6,True)
            for side in [-1,1]:
                f.line(m.lime,u+side*dx*.38,y+h+.19,u+side*dx*.48,y+h-.43,.046,.27)
            # Diagonal lead came over the tall lancets.
            for i in np.arange(0,h-dx-.44,.44):
                for sign in [-1,1]:
                    f.line(m.grey,u-sign*dx*.48,y+i,u+sign*dx*.48,y+i+dx,.013,.075,4)
    if lights>=4:
        for s in [-1,1]:
            f.arc(m.lime,x+s*w/4,y+h+head*.26,w*.232,head*.43,.098,.31,10,True)
            f.arc(m.lime,x+s*w/9,y+h+head*.58,w*.06,head*.18,.055,.31,8,True)


def stephens(m):
    # Basalt-coloured basement. The deep entry stairs rise to the raised nave.
    box(m.brick,0,-5,17.79,27.89,-2.99,3.75)
    nave=shell(m.sand,0,-5,17.79,27.9,3.73,17.95)
    for k in (1,3):
        f=nave[k]
        for u in row(6,27.21):
            gothic(m,f,u,8.23,2.43,7.38)
            f.block(m.sand,u-2.12,3.74,.52,13.41,.62)
            f.block(m.lime,u-2.12,17.15,.67,.32,.72)
    # Narrow pitched roof between the parapets.
    for a,b,y,z in [(-8.94,0,17.95,20.44),(0,8.94,20.44,17.95)]:
        m.grey.add_quad((a,y,9.78),(b,z,9.78),(b,z,-18.95),(a,y,-18.95))
        for t in range(14):
            m.silver.add_tube((a,y,9.31-t*2.08),(b,z,9.31-t*2.08),.044,segments=5)
        m.sand.add_quad((b,17.92,-18.94),(a,17.92,-18.94),(a,y,-18.94),(b,z,-18.94))
    skin(m.sand,[complex(-13.17,16.25),complex(11.56,16.25),complex(11.56,8.12),
                 complex(-8.78,8.12),complex(-8.78,10.91),complex(-13.17,10.91)],-2.97,17.14)
    f=Face(-13.17+16.25j,11.56+16.25j)
    for s in [-1,1]:
        u=8.56*s
        gothic(m,f,u,8.24,2.49,6.67)
        for k in [-1,1]:
            a=u+k*1.57
            gothic(m,f,a,3.16,1.98,2.47)
        for x in row(8,6.88,u):
            f.arc(m.lime,x,16.12,.33,.41,.055,.34,6,True)
            f.block(m.lime,x-.34,15.75,.084,.45,.37)
        for y in [2.56,6.03,15.74,16.81]:
            f.block(m.lime,u,y,7.73,.21,.52)
        for x in [s*5.91,s*12.13]:
            f.block(m.sand,x,1.97,.68,15.78,.6)
            f.arc(m.lime,x,17.74,.31,.3,.13,.52,6,True)
    centre=shell(m.sand,-.805,12.85,11.74,7.9,-2.92,20.98)[0]
    gothic(m,centre,0,8.06,7.26,10.56,6)
    for u in row(6,7.14):
        centre.arc(m.lime,u,7.21,.58,.61,.075,.41,8,True)
        centre.block(m.lime,u-.58,6.53,.11,.83,.39)
    for s in [-1,1]:
        u=s*1.81
        centre.panel(m.dark,u,1.67,3.26,3.23)
        centre.arc(m.lime,u,4.73,1.61,.64,.14,.57,12,True,m.dark)
        centre.arc(m.lime,u,4.73,1.67,.89,.13,.76,12,True)
        centre.block(m.lime,u,6.36,3.78,.23,.82)
        for i in row(4,2.97,u):
            centre.panel(m.ink,i,5.52,.52,.62)
            centre.arc(m.lime,i,6.01,.26,.25,.061,.34,6,True)
            centre.block(m.glow,i,6.25,.52,.041,.1,.55)
        m.steps(centre,u,2.89,3.38,9,.51)
        for i in (.034,3.64):
            centre.block(m.sand,i*s,1.69,.39,3.17,.88)
        for u in [4.37*s,5.43*s]:
            centre.block(m.sand,u,1.57,.81,19.93,.71)
            for y in [7,14.61,19,21]:
                centre.block(m.lime,u,y,.88,.14,.89)
                centre.arc(m.lime,u,y+1.21,.33,.43,.087,.81,8,True)
                if y>7:
                    centre.block(m.brick,u,y+.36,.49,.91,.027,.75)
            m.lamp(centre,u,2.13,1.16)
        centre.line(m.lime,0,21.44,4.58*s,20.73,.127,.41)
    for x in row(12,8.19):
        centre.arc(m.lime,x,19.97,.321,.45,.071,.39,8,True)
    for x in [-10.33,8.81]:
        m.dark.add_cylinder(x,1.02,18.72,.066,.066,4.9,segments=9)
        m.glow.add_sphere(x,6.12,18.72,.31)
    # Pair of shaped stair handrails on each side of the two entry flights.
    for x in (-3.46,-.24,.24,3.46):
        for i in range(8):
            p=centre.p(x,2.81-.16*i,.94+.33*i)
            m.brass.add_cylinder(*p,.043,.043,1.15,segments=7)
        m.brass.add_tube(centre.p(x,3.96,.94),centre.p(x,2.84,3.25),.068,8)
    for u in (-3.91,3.91):
        m.lamp(centre,u,3.81,1.23)
    for u in (-3.36,3.36):
        for v in (2.54,3.01,3.48,3.95):
            centre.block(m.brass,u,v,.54,.061,.22)
    for u in (-9.83,9.83):
        m.lamp(f,u,4.04,.83)
    # Octagonal openwork copper fleche, flanking pinnacles and finial.
    x,z=-.84,12.31
    profile(m.green,x,z,[(2.74,20.8),(2.88,21.39),(2.22,21.68),(2.12,21.89),
                         (2.15,25.92),(2.39,26.14),(1.5,27.71),(.13,35.79)],8)
    m.brass.add_sphere(x,35.84,z,.16,rings=6,sectors=8)
    for f in sides([complex(x+2.27*cos(a),z-2.27*sin(a)) for a in np.arange(8)*pi/4]):
        for u in [-.46,.46]:
            f.panel(m.dark,u,21.91,.68,3.12,.13)
            f.arc(m.green,u,25,.34,.59,.096,.22,8,True)
            f.block(m.green,u-.38,21.9,.088,3.41,.26)
        a,_,b=f.p(.78,0,.18)
        profile(m.green,a,b,[(.28,21.53),(.28,26.21),(.48,26.31),(.39,27.53),(.095,29.53)],6)
        f.course(m.light,21.78,.047,.19)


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
        m.beacon.add_sphere(x+s*w*.44,y+h-.22,z+d*.39,.121,.15,.121,rings=4,sectors=7)


def wall(f,x,w,r=0):
    c=f.at+f.dir*complex(x,r)
    return Face(c-f.dir*w/2,c+f.dir*w/2)


def outline(*pairs):
    return [complex(x,z) for x,z in pairs]


def curtain(m,f,b,t,count,step=1.53,finish=None,band=.49,depth=.17,horizontal=False):
    """Extruded transoms and vertical profiles in front of a glazed wall."""
    trim=finish or m.silver
    n=max(1,round(f.w/step))
    fins(f,m.grey,n,b,t,.109,.014,.062)
    rooms(m,f,n,b,t,count,n,4)
    for i,y in enumerate(np.linspace(b,t,count,endpoint=False)):
        f.ledge(trim,0,y,f.w,band,depth)
        f.ledge(m.dark,0,y+band,f.w,.093,depth+.055)
        if horizontal:
            f.ledge(m.silver,0,y+(t-b)/count*.79,f.w,.097,depth+.09)
    f.course(trim,t-.21,.249,depth)
    if not horizontal and n>=6:
        fins(f,trim,round(n/3),b,t,depth+.13,0,.126)


def braced(m,f,x,y,X,Y,r=.49,d=1.05):
    f.line(m,x,y,X,Y,r,d,10)


def service(m,f,y,h,trim=None):
    trim=trim or m.grey
    f.panel(m.dark,0,y,f.w,h,.036)
    for v in np.arange(y+.05,y+h-.08,.29):
        f.ledge(trim,0,v,f.w,.142,.24)
    fins(f,m.grey,round(f.w/2),y,y+h,.31,.02,.134)


def chifley(m):
    # RSHP's south core. Five-storey height is left open over the square.
    box(m.paving,0,0,39.18,37.4,-2.98,.74)
    fs=shell(m.ink,0,13.81,37.68,9.52,.71,133.77)
    for i,f in enumerate(fs):
        curtain(m,f,1,131,27,1.25,m.grey,.72)
        if i%2==0:
            for x in [-15,-8,8,15]:
                f.block(m.silver,x,.8,2.13,133.27,.73)
    glass=shell(m.glass,0,-4.14,20.37,24.3,1.73,19.81)
    for f in glass:
        curtain(m,f,1.73,19.66,4,1.84,m.grey,.23)
    m.entry(glass[2],0,1.75,8.03,4.13,3,2.72)
    m.steps(glass[2],0,1.72,10.73,7)
    for u in (-17.96,17.96):
        for z in (-17.44,8.43):
            box(m.grey,u,z,1.84,1.92,.42,138.48)
        for z in (-17.44,-4.91,8.43):
            m.grey.add_tube((u*.51,.56,z),(u,21.11,z),.71,10)
    for x in row(10,37):
        box(m.silver,x,-4.58,.45,27.99,19.06,20.03)
        box(m.glow,x,-6.87,.148,21,18.99,19.09)
    for i,(b,t,n) in enumerate(((19.9,72.31,12),(78.47,129.77,12))):
        fs=shell(m.glass,0,-4.61,37.3 if i==0 else 36.74,26.76,b,t)
        for j,f in enumerate(fs):
            curtain(m,f,b,t,n,1.19,m.silver,.4,.38,True)
            if j==2:
                for y in np.linspace(b,t,n,endpoint=False):
                    f.course(m.grey,y,.32,1.02)
                    for v in (2.7,3.16,3.62):
                        f.course(m.silver,y+v,.121,.86)
                fins(f,m.grey,9,b,t,1.14,.031,.116)
            if j%2:
                for y in np.linspace(b,t,n,endpoint=False):
                    for u in (-11,11):
                        f.block(m.silver,u,y,4.1,.48,1.09)
                        for v in np.linspace(.73,3.9,6):
                            f.ledge(m.silver,u,y+v,4.1,.091,.81)
                    for u in (-7.71,0,7.71):
                        f.block(m.grey,u,y,.16,1.16,.51)
            elif j==2:
                for y in np.linspace(b,t,n,endpoint=False):
                    for u in row(8,35):f.block(m.silver,u,y+.33,.103,3.97,.9)
    for f in shell(m.ink,0,1,22,16,72.2,78.52):
        curtain(m,f,72.41,78.43,1,1.21)
    for u in row(11,36):
        box(m.grey,u,-4.3,.37,27.46,77.66,78.49)
        box(m.glow,u,-5.3,.16,24.46,77.58,77.69)
    for f in sides(rect(0,-4.79,37.02,26.04))[1::2]:
        for a,b in zip(np.linspace(.81,137.97,5),np.linspace(.81,137.97,5)[1:]):
            for s in (-1,1):
                braced(m.red,f,11.91*s,a,-11.91*s,b,.57,.91)
                m.red.add_tube(f.p(11.91*s,a,.22),f.p(11.91*s,a,1.55),.89,10)
    for f in shell(m.grey,0,-4.2,36.1,26,129.66,136.87):
        service(m,f,130.03,6.57,m.silver)
    roof(m,0,-5,19,11,136.81,3.69)
    for a in (-1,1):
        for z in (-17.38,8.17):
            m.silver.add_cylinder(18.66*a,134,z,.172,.1,6.16,segments=9)
            m.beacon.add_sphere(18.66*a,140.31,z,.14,.156,.14,4,7)


def deutsche(m):
    # The occupied stepped envelope ends well below the two open spires.
    box(m.paving,-.4,-1.4,36.29,57.53,-2.98,.78)
    fs=shell(m.ink,-13.73,-1.4,9.26,56.76,.76,150.17)
    for i,f in enumerate(fs):
        curtain(m,f,.76,150.17,38,1.26,m.dark,.51)
        if i%2:
            for u in (-21,-7,7,21):
                f.block(m.cream,u,.79,1.19,151.4,.88)
    foyer=shell(m.glass,-1,-5.61,13.26,34.27,.67,15.08)
    for f in foyer:curtain(m,f,.79,15,3)
    m.entry(foyer[1],0,.84,9.73,4.37,4,5)
    m.steps(foyer[1],0,.83,10.84,6,2.2)
    for x in row(9,25):
        box(m.silver,x+5,-.7,.41,60,14.2,15.01)
        box(m.light,x+5,-.7,.11,55,14.08,14.25)
    # East-facing public elevation, with five successively lower terraces.
    for j in range(6):
        z=-25.4+j*10.31
        t=153.74-max(0,j-1)*8.72
        fs=shell(m.ink,4.57,z,25.61,10.3,14.91,t)
        for k in [1,3]:
            f=fs[k]
            curtain(m,f,15.04,t,36-max(0,j-1)*2,1.26,m.grey,.27,.11,True)
            for y in np.arange(15.23,t,15.29):
                f.course(m.silver,y,.69,.67)
        if j==0:
            curtain(m,fs[2],15,t,36,1.34,m.grey,.33,.12)
        if j==5:
            curtain(m,fs[0],15,t,28,1.34,m.grey,.33,.12)
        elif j>=1:
            curtain(m,fs[0],t-8.71,t,2,1.54,m.grey,.31,.12)
        parapet(m.silver,fs,t)
        m.plant(4.5,z,t,4)
        for s in (-1,1):
            x=4.57+13.46*s
            box(m.silver,x,z-5.17,.85,.9,.52,t+1.1)
    for s in (-1,1):
        box(m.silver,4.57+13.46*s,31.27,.85,.83,.49,120.8)
    for u in (-8.87,18.04):
        for z in [-30.19,31.02]:
            for a in (-1,1):
                m.grey.add_tube((u,1.03,z),(u+4.14*a,15.08,z),.62,9)
    # Open ladder truss, transverse bars and cross-bracing.
    m.glow.emissive=[.18,.29,1.0]
    for j in range(6):
        z=-30.33+10.32*j
        high=209.16-15.37*j
        bottom=153.39-max(0,j-1)*8.72
        for x in [-8.88,18.03]:
            if high>bottom:
                m.silver.add_tube((x,bottom,z),(x,high,z),.51,9)
            m.silver.add_tube((x,high,z),(x,high-15.37,z+10.32),.64,10)
            if j<5:
                m.silver.add_tube((x,bottom,z),(x,high-15.37,z+10.32),.31,8)
        m.silver.add_tube((-8.88,high,z),(18.03,high,z),.54,10)
        m.glow.add_tube((-8.88,high+.56,z),(18.03,high+.56,z),.101,6)
        for x,X in [(-8.88,18.03),(18.03,-8.88)]:
            m.silver.add_tube((x,high,z),(X,high-15.37,z+10.32),.244,8)
    for x in [-8.88,18.03]:
        m.silver.add_cylinder(x,205,-30.33,.66,.16,34.88,segments=12)
        m.beacon.add_sphere(x,239.72,-30.33,.21,.28,.21,4,7)
    for y in (162,176,192):
        m.silver.add_tube((-8.88,y,-30.33),(18.03,y,-30.33),.37,8)
        for x,X in [(-8.88,18.03),(18.03,-8.88)]:
            m.silver.add_tube((x,y,-30.33),(X,y+16,-30.33),.218,7)


def capita(m):
    # Castlereagh Street sees a deep, asymmetrically braced atrium.
    fs=shell(m.glass,2,-.8,38.43,27.7,10.31,136.66)
    plaza=shell(m.ink,0,0,31.46,22.1,-2.98,10.37)
    for f in plaza:curtain(m,f,.39,10.36,2)
    m.entry(plaza[1],0,.73,9.01,4.77,3,5.58)
    m.steps(plaza[1],0,.72,12,5,5.01)
    for k,f in enumerate(fs):
        curtain(m,f,10.31,136.62,30,1.45,m.lime,1,.54,True)
        for y in np.linspace(10.31,132.38,30):
            for u in row(round(f.w/3.12),f.w):
                f.block(m.silver,u,y+.04,.103,4.13,.37)
                f.ledge(m.cream,u,y+.83,2.74,.063,.69,.46)
            if k==1:
                for x in [-7.25,7.25]:
                    f.block(m.grey,x,y,10,.18,1.31)
                    f.block(m.light,x,y+.09,2.44,.092,.06,1.28)
        if k==1:
            for u in (-13.43,0,13.43):
                f.block(m.silver,u,-.38,1.05,140.87,1.35)
            for i,(y,h) in enumerate(((1.01,38),(38,66),(66,91),(91,119),(119,146))):
                for a,b in ([(-13.46,13.46),(13.46,-13.46)] if i%2==0 else [(13.46,0),(0,-13.46)]):
                    braced(m.silver,f,a,y,b,h,.61,1.25)
        else:
            for u in (-f.w*.433,.41*f.w):
                f.block(m.cream,u,.32,2.02,138.68,.91)
    for x,z,w,d,t in ((-19.08,4,6.4,13.3,128),(-11.17,-8.24,10.99,10.7,146)):
        for f in shell(m.stone,x,z,w,d,-2.89,t):
            for v in np.arange(12.72,t,4.33):
                f.panel(m.ink,0,v,f.w*.64,1.51)
                f.ledge(m.cream,0,v-.21,f.w,.25,.28)
    roof(m,4,0,13.76,16.73,136.67,7.82)
    m.silver.add_cylinder(21.56,136.3,0,.69,.122,36.45,segments=11)
    for x,z in [(-18.11,-12),(-18.11,12),(21.57,-13.6),(21.57,13.6)]:
        m.silver.add_tube((x,139.24,z),(21.56,169.82,0),.36,8)
        m.silver.add_tube((x,139.24,z),(21.56,149.29,0),.23,8)
    m.beacon.add_sphere(21.56,172.71,0,.25,.29,.25,5,8)


def centre(m):
    # MLC's eight corner piers are broad at the base. Long and narrow bays
    # alternate around the octagon. Work in the 548822770 parcel frame.
    x,z=3.09,32.07
    lot=outline((-42,27),(-38,27),(-38,39),(-24,44),(-5,53),(8,55),(27,37),(33,29),
                (33,-42),(28,-47),(19,-49),(-3,-62),(-3,-52),(-15,-46),(-17,-10),(-40,-9))
    fs=skin(m.stone,lot,-2.99,3.02)
    for f in fs:
        if f.w>14:
            f.course(m.lime,2.7,.34,.46)
    # Curved shopfronts and public terrace at the foot of the tower.
    for u,v,w,d,r in [(-4,-3,24,39,9.81),(-31,11,20,37,5.72),(19,-2,25,31,5.31)]:
        fs=skin(m.ink,ring(u,v,w,d,r,7),2.94,14.16)
        for f in fs:
            f.course(m.cream,8.1,1.11,1.65,.16)
            f.course(m.glow,7.84,.13,1.2,.14)
            f.course(m.silver,11.94,2.98,.69,.07)
            fins(f,m.grey,max(1,round(f.w/.45)),11.99,14.76,.12,.66,.084)
            fins(f,m.silver,max(1,round(f.w/2.46)),3.1,11.97)
    t=outline((-24.4,6),(-6.38,24.45),(5.98,24.45),(24.43,6.13),
              (24.62,-6.19),(5.4,-24.6),(-6.38,-24.85),(-24.02,-6.44))
    t=[q+complex(x,z) for q in t]
    fs=skin(m.ink,t,2.91,222.11)
    for k,f in enumerate(fs):
        g=wall(f,0,f.w-2.66)
        n=round(g.w/1.62)
        fins(g,m.grey,n,6.11,220,.125)
        rooms(m,g,n,10.21,220.19,58,k)
        for u in (-1,1):
            f.block(m.cream,u*(f.w/2-.6),3,1.3,220.18,.76)
            f.block(m.lime,u*(f.w/2-.23),2.96,.54,70.1,1.14)
        for y in np.linspace(10.34,216.3,58):
            if 162<y<168:continue
            f.course(m.cream,y,1.98,.7,.21)
            f.ledge(m.lime,0,y+.37,f.w,.19,.764,.67)
            f.ledge(m.stone,0,y+1.85,f.w,.123,.79,.68)
            f.ledge(m.silver,0,y+3.31,f.w,.093,.22)
        for u in row(round(g.w/2.8),g.w):
            g.block(m.grey,u,162.02,.115,6.52,.38)
        f.course(m.lime,219.34,4.64,.78,.27)
        f.course(m.light,219.22,.084,.31)
    roof(m,x,z,18.45,20.76,222.11,5.89)
    m.entry(fs[5],0,3.04,7.81,5.48,3,2.54)
    # Commercial Travellers Business Club at the plaza. Flared concrete ribs
    # carry the circular upper storeys above a narrow stem.
    x,z=24.14,-56.24
    profile(m.cream,x,z,[(3.67,-2.99),(3.76,5.48),(4.14,7.11),
                          (4.91,8.27),(6.5,9.36),(8.17,10.2),(10,10.42)],36)
    for a in np.linspace(0,2*pi,18,endpoint=False):
        m.stone.add_polyline_tube([(x+r*cos(a),y,z+r*sin(a)) for r,y in
                                  [(3.76,.38),(3.84,5.19),(4.62,7.69),(6.29,9.14),(9.81,10.49)]],.217,7)
    m.ink.add_cylinder(x,10.32,z,9.84,9.84,8.97,segments=48)
    for i in range(3):
        m.cream.add_cylinder(x,10.41+3*i,z,10,10,2.54,segments=48)
        m.grey.add_cylinder(x,12.86+3*i,z,10.13,10.13,.123,segments=48)
    m.grey.add_cylinder(x,19.18,z,10,10,.14,segments=48)
    for a in np.linspace(0,2*pi,28,endpoint=False):
        m.silver.add_cylinder(x+9.85*cos(a),10.43,z+9.85*sin(a),.066,.066,8.76,segments=5)
    for u,v in [(-34,39),(-15,49)]:
        m.stone.add_cylinder(u,-2.89,v,8.41,8.41,15.21,segments=24)
        m.plant(u,v,12.34,4)
    for i in range(13):
        box(m.paving,5.48,-44-i*.59,17.61,.63,-2.9,3.17-.14*i)


def market(m):
    # 39 Martin Place, southern over-station development. Sawtooth glazed
    # reveals in a rounded terracotta podium. The tower steps back to the south.
    lobby(m,rect(0,0,40.59,41.36),8.72,2,.87,m.rose,8.36,2.26)
    for k,f in enumerate(skin(m.rose,ring(0,0,40.48,41.27,1.64,4),8.66,40.31)):
        if f.w<2:continue
        for j,x in enumerate(row(10,f.w-.44)):
            w=(f.w-.44)/10
            a=f.at+f.dir*complex(x-w*.42,.041)
            b=f.at+f.dir*complex(x+w*.42,.94)
            g=Face(a,b)
            g.panel(m.ink,0,9.46,g.w,29.81,0)
            fins(g,m.grey,2,9.46,39.44,.064,0,.082)
            rooms(m,g,2,9.5,39.2,7,j)
            for y in np.linspace(10.03,27.33,5):
                g.course(m.rose,y,.76,.16)
            Face(b,b+f.dir*complex(w*.132,-.92)).panel(m.rose,0,9.1,1.1,30.53)
            f.block(m.rose,x+w*.44,9.11,.39,30.35,1.12)
        f.course(m.rose,31.66,.92,1.24)
        f.course(m.rose,39.41,.89,1.24)
        for u in row(4,f.w):
            for x in row(5,1.21,u):
                f.block(m.brick,x,1.11,.166,7.57,.61)
    for u in (-18.86,18.86):
        for v in (-19.21,19.21):
            m.rose.add_cylinder(u,.62,v,1.49,1.61,39.77,segments=18)
    fs=skin(m.ink,ring(0,3.73,38.88,32.91,2.23,6),40.17,122.66)
    for i,f in enumerate(fs):
        if f.w>.91:
            curtain(m,f,40.29,122.6,21,1.33,m.dark,.52,.4,True)
            for v in np.linspace(40.73,119.65,21):
                for x in row(6,f.w):
                    f.block(m.grey,x,v,.11,.34,.79)
                    f.ledge(m.dark,x,v+.54,f.w/6,.061,.72,.21)
            if i%7==6:
                for v in np.linspace(40.71,120.13,21):
                    f.course(m.dark,v,.18,.81)
        else:
            for y in np.linspace(40.53,120.41,21):
                f.ledge(m.dark,0,y,f.w+.144,.23,.46)
    # Tall rear shear blade returns around the upper roof screen.
    box(m.rose,0,19.32,36.18,2.32,40.16,130.1)
    box(m.rose,18.84,9.43,2.23,19.81,40.16,130.1)
    top=shell(m.rose,-.46,3.91,36.61,30.74,122.62,128.14)
    for f in top:
        service(m,f,123.27,4.61,m.brick)
    for i in [-1,1]:
        m.plant(i*9.23,2.45,128.14,4)
    for u in row(7,31):
        box(m.silver,u,-16.76,.09,5.86,40.31,40.58)


def elizabeth(m):
    # Rounded north block. A family of shorter floor plates and reducing
    # corner radii defines the glazed southern shoulder visible over 50 MP.
    lobby(m,rect(0,0,40.3,66.83),8.86,0,.92,m.silver,7.05,2.33)
    def section(y):
        a=max(0,min(1,(y-74)/99.99))
        b=max(0,min(1,(y-130)/43.95))
        start=-33.81+6.52*b**2
        end=34.14-40*(1-sqrt(max(.0001,1-a*a)))
        w=40.81-18*(1-sqrt(max(.0001,1-b*b)))
        return ring(0,(end+start)/2,w,end-start,min(w*.474,16.2,(end-start)*.449),9)
    for i in range(38):
        y,t=8.79+i*4.344,8.79+(i+1)*4.344
        lower,upper=section(y),section(t)
        n=len(lower)
        for j in range(n):
            v=(j+1)%n
            p,q=lower[j],lower[v]
            r,s=upper[j],upper[v]
            def pt(p,y):return p.real,y,p.imag
            m.blue.add_quad(pt(p,y),pt(q,y),pt(s,t),pt(r,t))
            for x in np.linspace(0,1,max(1,round(abs(q-p)/1.94)),endpoint=False):
                a,b=p+(q-p)*x,r+(s-r)*x
                m.silver.add_tube(pt(a,y),pt(b,t),.063,5)
            f=Face(p,q)
            f.ledge(m.silver,0,y,f.w+.05,.33,.22,0)
            f.ledge(m.dark,0,y+.33,f.w+.05,.24,.25,0)
            if (i*7+j*3)%13<4:
                g=Face(.31*p+.69*r,.31*q+.69*s)
                g.panel(m.glow,0,y+(t-y)*.69,g.w*.69,.111,.088)
    fs=skin(m.glass,section(173.86),173.81,174)
    for f in fs:
        f.course(m.grey,173.74,.26,.17)
    # Fins on the lower station volume parallel the two street elevations.
    for f in sides(rect(0,0,40.77,34.58))[1::2]:
        f.panel(m.ink,0,9.08,f.w,43.44,.08)
        fins(f,m.brass,20,9.11,52.86,.47,.099,.14)
        for y in np.linspace(9.07,52.59,10):
            f.course(m.dark,y,.39,.41)
            f.course(m.silver,y+.4,.081,.42)


def angel(m):
    # Pitt Street presents a sandstone commercial frontage with two canopies.
    lobby(m,rect(0,0,69.06,39.72),10.36,1,.72,m.sand,8.48,2.2)
    for k,f in enumerate(shell(m.sand,0,0,69.11,39.7,10.32,30.46)):
        n=round(f.w/6)
        for u in row(n,f.w-2.12):
            for y in (12.26,17.79,23.3):
                m.window(f,u,y,f.w/n-1.6,4.51,2,m.sand,.32,True)
        for y in np.arange(10.76,30,.79):f.ledge(m.stone,0,y,f.w,.046,.123)
        if k==1:
            for x in (-6.11,6.11):
                f.block(m.dark,x,4.27,8.44,.42,3.67)
                f.block(m.light,x,4.22,8.31,.081,.12,3.61)
    fs=shell(m.glass,-10.34,-.7,49.39,38.71,30.34,141.42)
    for j,f in enumerate(fs):
        curtain(m,f,30.47,141.42,29,1.16,m.silver,.48,.11)
        for i,u in enumerate(row(round(f.w/3.64),f.w)):
            if j==1 and abs(u)<6:continue
            f.block(m.silver,u,30.56,.23,111.41,.65)
            for h in np.arange(31.1,138.9,7.68):
                f.block(m.silver,u,h,.41,.34,.87)
        for h in np.arange(31.16,140,15.38):f.course(m.silver,h,.46,.57)
    # Recessed upper bays and blade rising past the mechanical screen.
    for f in shell(m.ink,-10.3,1.07,43.26,34.66,141.4,146.51):
        service(m,f,141.63,4.52,m.silver)
    for x,z in ((-21,-7),(-6,1)):m.plant(x,z,146.52,5)
    for u in (4,14.16):
        box(m.silver,u,-11.61,.92,7.42,133.73,152.4)
    box(m.silver,9.12,-11.61,10.27,7.36,151.17,152.37)
    for f in shell(m.ink,24.03,.07,19.63,35.61,30.37,49.67):
        curtain(m,f,30.54,49.64,5,1.63,m.silver,.41)
        fins(f,m.silver,round(f.w/3.6),30.36,50.36,.43,.19,.18)
    m.plant(24,-9,49.67,3)


def colonial(m):
    # Martin Place station concourse and the seven stacked roof strips above.
    fs=lobby(m,rect(0,0,34.08,65.88),10.97,0,.54,m.brick,7.27,2.03)
    for f in fs:
        for s in (-1,1):
            f.block(m.brick,s*(f.w/2-2.11),-.5,4.26,17.11,.43)
            for y in np.arange(.17,16.07,1.17):
                f.ledge(m.sand,s*(f.w/2-2.11),y,4.18,.056,.51,.43)
    for f in shell(m.ink,0,0,34.08,65.86,10.96,24.17):
        curtain(m,f,11,24,3,1.63,m.brick,.47)
    # Bronze-coloured pier strips separate narrow flutes in dark curtain glass.
    for j,(z,d,w,t) in enumerate(((-9.21,5.94,23.39,125.61),(-2.96,6.49,24.79,132.18),
        (3.55,6.49,26.06,140.06),(10.11,6.64,27.95,148.0),(16.66,6.47,26.33,140.06),
        (23.11,6.41,27.07,132.18),(29.27,5.89,26.06,125.61))):
        fs=shell(m.ink,0,z,w,d,24.08,t-.48)
        for k,f in enumerate(fs):
            if k%2 or (j==0 and k==2) or (j==6 and k==0):
                curtain(m,f,24.21,t-.57,27+min(j,6-j)*2,1.31,m.dark,.37)
                for u in row(round(f.w/2.72),f.w):
                    f.block(m.brass,u,24.18,.1,t-24.35,.41)
                    for v in np.linspace(25.6,t-4.13,28):
                        f.block(m.grey,u,v,.121,.22,.53)
            elif (j<3 and k==2) or (j>3 and k==0) or j==3:
                service(m,f,t-6.19,5.51,m.dark)
            for s in (-1,1):
                f.block(m.brick,s*(f.w/2-.38),24.12,.74,t-24.12,.54)
                f.block(m.brass,s*(f.w/2-.76),24.14,.094,t-24.14,.61)
            f.course(m.brass,t-.61,.61,.61)
    for z,y in [(-7.92,125.22),(29.32,125.22),(16.46,139.61)]:
        m.plant(0,z,y,4)
    roof(m,0,-22,18.25,11.21,24.17,4.65,m.brick)


def tal(m):
    lot=outline((-29.11,-11.08),(-29.11,18.42),(-4.78,18.42),(-4.78,23.14),(19.81,23.14),
                (19.81,15.3),(26.39,15.3),(26.39,-8.18),(28.93,-8.18),(28.93,-22.95),
                (-7.3,-17.43),(-8.3,-24.03),(-23.7,-20.17),(-21.71,-11.08))
    fs=skin(m.lime,lot,-2.98,18.46)
    for i,f in enumerate(fs):
        if f.w<7:continue
        for v in np.arange(.32,18.41,.77):f.ledge(m.stone,0,v,f.w,.063,.081)
        n=round(f.w/5.63)
        for j,u in enumerate(row(n,f.w)):
            if i==6 and j in (1,2):continue
            m.window(f,u,.64,f.w/n-.94,5.76,3,m.lime,.53)
            m.window(f,u,8.11,f.w/n-1.14,6.41,2,m.lime,.46,True)
            f.block(m.lime,u,15.83,f.w/n-.42,.74,.38)
        f.course(m.stone,17.91,.69,.41)
    m.entry(fs[6],0,.62,10.52,6.21,3,3.58)
    m.steps(fs[6],0,.63,12.67,5)
    for u in row(9,10.37):
        fs[6].block(m.brass,u,7.04,.091,4.22,.24)
    # The two glass office bays step independently along the south frontage.
    t=outline((-29.07,-10.91),(-29.07,18.36),(-4.99,18.36),(-4.99,23.11),
              (19.67,23.11),(19.67,-11.32))
    for k,f in enumerate(skin(m.ink,t,18.41,139.63)):
        curtain(m,f,18.46,139.57,30,1.46,m.silver,1.18,.24,True)
        n=max(1,round(f.w/16.44))
        fins(f,m.silver,n,18.49,141.27,.79,.07,.95)
        for u in row(max(1,round(f.w/3.47)),f.w):
            for y in np.linspace(19,135,30):
                f.ledge(m.grey,u,y,.071,1.24,.34,.21)
                f.ledge(m.silver,u,y+1.16,3.07,.063,.37,.18)
        f.course(m.silver,138.59,2.08,.45)
    for x,z in ((-16.68,4.28),(7.19,6.49)):
        roof(m,x,z,18.62,22.11,139.57,5.43,m.silver)
    m.plant(9.7,-16.24,18.49,4)


def iag(m):
    # 388 George Street, not the QVB. The replacement street pavilion follows
    # the rounded George/King corner. The tall elevation cuts diagonally behind.
    lobby(m,rect(-.72,.42,47.5,47.46),7.02,3,.42,m.lime,7.1,2.42)
    fs=skin(m.glass,ring(-4.58,2.23,42.12,47.23,9.19,8),6.96,28.71)
    for f in fs:
        curtain(m,f,7.03,28.46,5,1.5,m.lime,.75,.64,True)
        for y in np.linspace(7.1,28.45,6):
            f.course(m.lime,y,.63,.84,.062)
            f.course(m.light,y-.13,.11,.31)
    diag=outline((-24.79,-10.93),(-21.61,-10.14),(8.83,21.66),(12.43,21.66),
                 (14.61,19.66),(21.54,19.66),(21.43,-8.26),(26.24,-19.91),
                 (21.09,-25.92),(-22.88,-25.92))
    fs=skin(m.blue,diag,28.67,126.07)
    for i,f in enumerate(fs):
        curtain(m,f,28.86,126.02,26,1.32,m.grey,.58,.32,True)
        for v in (49.82,83.51,117.21):
            f.course(m.silver,v,1.58,.46)
            f.course(m.grey,v+.64,.15,.51)
        if i!=1:continue
        for s in (-1,1):
            f.block(m.lime,s*(f.w/2-1.19),28.7,2.18,101.69,1.42)
            for v in np.linspace(29.22,129.61,27):
                f.block(m.grey,s*(f.w/2-1.19),v,1.94,.11,1.51)
        for v in (48.93,82.54):
            f.course(m.lime,v,4.52,.93)
        f.course(m.lime,124.42,6.58,1.23)
        for u in row(24,f.w-4.49):
            for v in np.linspace(30.64,123.63,26):
                f.block(m.silver,u,v,.071,1.03,.43)
                f.ledge(m.grey,u,v+.91,1.31,.12,.39)
    roof(m,6,-10,18.22,19.81,126.07,4.69,m.lime)
    m.plant(-14,-19,126.09,4)


def sixty(m):
    # West office wall and the slanted southern reveal. At upper levels the
    # east face hangs above, and stays clear of, St Stephen's Church.
    lot=outline((-33.78,-18.49),(-33.78,15.26),(-26.39,15.26),(-26.39,18.21),
                (35.24,18.21),(35.24,-3.8),(30.12,-3.8),(30.12,-18.48))
    for k,f in enumerate(skin(m.ink,lot,-2.99,16.11)):
        curtain(m,f,1.22,16.08,3,1.43,m.grey,.23,.19)
        fins(f,m.lime,max(1,round(f.w/6.2)),.56,16.39,.72,0,.44)
        if k==3:
            m.entry(f,-5,.89,12.44,5.26,4,2.74)
            m.steps(f,-5,.89,13.96,6,1.36)
    # Continuous curved glass spanning a progressively cantilevered floor plate.
    def section(h):
        t=max(0,min(1,(h-37)/80))
        west=-32.24
        east=30.68+6.47*t
        south=17.89+1.27*t
        north=-17.76-9.26*t
        return [complex(west,south),complex(east,south),complex(east,north),complex(west,north)]
    for i in range(29):
        y=16.12+i*3.94
        low,high=section(y),section(y+3.94)
        for j,f in enumerate(sides(low)):
            h=sides(high)[j]
            n=round(f.w/1.56)
            for a in range(n):
                u,v=a/n-.5,(a+1)/n-.5
                m.glass.add_quad(f.p(u*f.w,y),f.p(v*f.w,y),h.p(v*h.w,y+3.94),h.p(u*h.w,y+3.94))
                width=.128 if j%2 else .092
                m.silver.add_tube(f.p(u*f.w,y,.15),h.p(u*h.w,y+3.94,.15),width,4)
                if (a*7+i*13)%17<4:
                    g=wall(f,(u+v)*f.w/2,f.w/n)
                    g.panel(m.glow,0,y+2.87,.76,.083,.35)
            f.course(m.silver,y,.32,.61)
            f.course(m.grey,y+.34,.12,.49)
            if i in (7,14,22,28):
                f.course(m.lime,y,.74,1.11)
                f.course(m.light,y-.079,.08,.83)
            if j in (1,3):
                for y0 in (1.61,2.59,3.38):
                    f.course(m.silver,y+y0,.127,.74)
    upper=section(131)
    for f in skin(m.grey,upper,130.33,130.52):
        f.course(m.silver,130.47,1.1,.23)
    roof(m,2,-7,36,23,130.48,6.57,m.lime)
    for x in (-24.46,27.53):
        for z in (-12.02,-5.02,2.21):
            m.plant(x,z,130.53,3)
    for x in np.arange(-27,26,4.3):
        box(m.silver,x,4.77,.18,12.46,130.53,131.14)


def one(m):
    # 1 Martin Place. Office slab is behind the post office, with a recessed
    # full-height bay, a glazed atrium below, and a lighter upper crown.
    lot=outline((-53.1,-16.39),(-53.1,-.44),(-39,.13),(-39,8.92),(-10.33,8.92),
                (-10.33,20.47),(40.46,20.47),(40.46,-16.07))
    fs=skin(m.ink,lot,-2.96,27.21)
    for k,f in enumerate(fs):
        if f.w<2:continue
        curtain(m,f,.83,27.12,7,1.37,m.grey,.67)
        fins(f,m.lime,max(1,round(f.w/5.35)),.08,27.36,.57,0,.47)
        if k==0:
            m.entry(f,0,.37,8.43,4.03,3,1.71)
            m.steps(f,0,.36,9.49,4)
    # George Street arcade and atrium are lower than the office tower.
    for i in range(12):
        box(m.glass,-34+i*1.85,-5.23,1.84,15.98,27.18,29.38)
        box(m.grey,-34+i*1.85,-5.23,.11,16.04,29.36,29.57)
    line=outline((-9.49,-14.77),(-9.49,19.48),(40.24,19.48),(40.24,-14.77),
                 (18.56,-14.77),(18.56,-13.54),(15.91,-13.54),(15.91,-14.77))
    for k,f in enumerate(skin(m.glass,line,27.12,116.37)):
        if f.w<3:continue
        curtain(m,f,27.21,116.32,27,1.28,m.silver,.71,.24,True)
        fins(f,m.silver,round(f.w/4.83),27.29,117.74,.53,0,.27)
        for y in np.linspace(27.92,114.51,14):
            f.course(m.silver,y,.21,.46)
            for u in row(round(f.w/2.54),f.w):
                f.block(m.silver,u,y,.09,1.16,.34)
        f.course(m.cream,117.47,.48,1.69,1.1,-.39)
        f.course(m.light,116.18,.13,.54)
    roof(m,14.69,2.25,29.66,17.74,116.31,3.69,m.silver)
    m.plant(9.5,-9.72,116.38,4)


def bnp(m):
    # Layered side wings and a taller glass bay above the central entrance.
    fs=lobby(m,rect(0,0,44.23,50.86),8.47,3,.63,m.lime,5.44,3.22)
    for f in shell(m.glass,0,0,44.1,50.49,8.39,22.73):
        curtain(m,f,8.51,22.67,4,1.93,m.lime,.79)
        fins(f,m.lime,round(f.w/5.58),8.49,22.91,.62,0,.37)
        f.course(m.stone,21.06,1.94,1.32,.74)
    f=fs[3]
    for u in row(12,8.71):
        for y in np.linspace(5.21,8,4):
            a=[f.p(u+.29*cos(t),y+.29*sin(t),.18) for t in np.linspace(0,2*pi,7)]
            m.brass.add_polyline_tube(a,.052,5)
    lot=outline((-17.77,-17.77),(-17.77,17.77),(-13.88,17.77),(-13.88,21.76),
                (13.88,21.76),(13.88,17.75),(17.77,17.75),(17.77,-17.66),
                (13.74,-17.66),(13.74,-21.58),(-13.74,-21.58),(-13.74,-17.77))
    for k,f in enumerate(skin(m.glass,lot,22.62,87.81)):
        if f.w<5:continue
        curtain(m,f,22.73,87.81,18,1.61,m.cream,.72,.37,True)
        fins(f,m.lime,round(f.w/6),22.74,89.06,.77,0,.53)
        for s in (-1,1):
            f.block(m.stone,5.56*s,22.72,.71,66.55,1.26)
        f.block(m.ink,0,22.77,8.86,65.91,.91)
        h=wall(f,0,8.86,.94)
        curtain(m,h,22.81,88.51,18,1.47,m.silver,.38,.17)
        h.course(m.lime,88.29,.61,.47)
        for u in row(6,h.w):
            for y in np.linspace(22.83,84.22,18):
                h.block(m.grey,u,y+.12,.18,.41,.28)
    # Elliptical component mapped above the square shaft.
    ellipse=[complex(17.38*cos(a),-20.67*sin(a)) for a in np.linspace(0,2*pi,36,endpoint=False)]
    for f in skin(m.glass,ellipse,87.79,101.01):
        curtain(m,f,87.82,101,4,1.69,m.lime,.47,.26)
        f.course(m.stone,100.84,.58,.51)
    roof(m,0,0,18.33,21.67,101,3)


def build(name,path):
    m=Palette()
    globals()[name](m)
    meshes=[v for v in vars(m).values() if isinstance(v,MeshBuilder) and v.vertex_count]
    return write_glb(path,meshes,scene_name=name)
