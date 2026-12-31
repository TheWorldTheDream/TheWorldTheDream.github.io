"""Procedural exterior studies of Dadukou's former steel mill and public art museum.

Local coordinates in metres, yaw in the registry. See the district's building/
dossiers for the survey anchors, section drawings and visual approximations.
Run this before build_region.py to use the district's source-derived elevations.
"""
import argparse
import json
from math import cos, pi, radians, sin
from pathlib import Path

import numpy as np

from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, REPO_ROOT, write_glb

ROOT = REPO_ROOT / "asia/china/chongqing/chongqing/dadukou"
GROUND = REPO_ROOT / "raw-sources/dadukou/raster/ground.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sheet(mat, a, b, c, d, u=1, v=1):
    mat.add_quad(a, b, c, d, (0,v), (u,v), (u,0), (0,0))


class Site:
    """A local platform with retaining walls down to the sloping ground."""
    def __init__(self, entry, raster):
        self.info = entry
        self.enu = LocalENU(entry["lon"], entry["lat"])
        self.a = radians(-entry["yawDeg"])
        self.raster = raster
        self.base = round(self.sample(0, 0), 2)
        self.conc = MeshBuilder("mat_concrete_architectural")
        self.granite = MeshBuilder("mat_stone_granite_plaza")
        self.glass = MeshBuilder("mat_glass_clear_structural", base_color=(.45,.69,.86,1), emissive=(.11,.16,.2))
        self.stone = MeshBuilder("mat_stone_travertine_warm", base_color=(.97,.96,.98,1))
        self.al = MeshBuilder("mat_metal_anodized_silver")
        self.rust = MeshBuilder("mat_metal_champagne_bronze", base_color=(.58,.29,.16,1))
        self.oxide = MeshBuilder("mill_green", material_id="mat_metal_anodized_silver",base_color=(.12,.39,.34,1))
        self.black = MeshBuilder("mill_charcoal",material_id="mat_metal_anodized_silver",base_color=(.13,.14,.16,1))
        self.tile = MeshBuilder("mat_roof_clay_tile_jiangnan")
        self.leaf = MeshBuilder("mat_foliage_canopy_lush")
        self.white = MeshBuilder("mat_led_accent_primary", base_color=(.79,.82,.73,1), emissive=(.54,.84,.97))
        self.warm = MeshBuilder("mat_led_accent_secondary", base_color=(.73,.63,.39,1), emissive=(1,.58,.17))

    def sample(self,x,z):
        a = self.a
        lon = self.enu.lon0 + (x*cos(a)-z*sin(a))/self.enu.m_per_lon
        lat = self.enu.lat0 - (x*sin(a)+z*cos(a))/self.enu.m_per_lat
        return self.raster.sample(lon,lat)

    def grade(self,x,z):
        return self.sample(x,z)-self.base

    def slab(self,x,z,w,d,top):
        # Check the entire foundation footprint rather than its centroid.
        bottom = min(self.grade(u,v) for u in np.linspace(x-w/2,x+w/2,6)
                     for v in np.linspace(z-d/2,z+d/2,5))-2.8
        bottom = min(bottom,top-2.8)
        self.conc.add_box(x,(top+bottom)/2,z,w,top-bottom,d,cap_bottom=True)
        self.granite.add_box(x,top+.03,z,w+.08,.08,d+.08)

    def landscape(self,points):
        for i,(x,z) in enumerate(points):
            g = self.grade(x,z)
            k = 1 + .11*(i%4)
            self.rust.add_cylinder(x,g-1,z,.18,.14,3.5*k,8)
            self.leaf.add_lathe(x,z,[(r*k,g+y*k) for r,y in [(.12,1.8),(1.64,2.7),
                                  (1.92,3.5),(1.4,5.1),(.55,5.65),(.04,5.8)]],
                                  segments=12, u_scale=4, v_scale=2, flip_winding=False)
            self.black.add_cylinder(x+1.8,g-1,z,.09,.06,4.6,8)
            self.warm.add_cylinder(x+1.8,g+3.6,z,.27,.21,.55,10)

    def emit(self):
        builders = [m for m in vars(self).values() if isinstance(m,MeshBuilder) and m.vertex_count]
        self.info["baseAltM"] = self.base
        self.info["heightM"] = round(max(float(ar[:,1].max()) for m in builders for ar in m.positions),2)
        stats = write_glb(ROOT / self.info["file"], builders, self.info["nameEn"])
        print(self.info["id"], self.base, self.info["heightM"], stats)


class GasHolder(Site):
    """Cylindrical steel holder. The documented 38.2 m diameter is for the shell."""
    def build(self):
        self.base = round(max(self.sample(20*cos(t),20*sin(t)) for t in np.arange(0,2*pi,.2)),2)
        n = 28
        def p(a,r,y):
            t = a*2*pi/n
            return (r*cos(t),y,r*sin(t))
        def ring(mat,r,y,w,h):
            mat.add_lathe(0,0,[(r-w,y),(r,y),(r,y+h),(r-w,y+h)],84,flip_winding=False)
        self.conc.add_cylinder(0,-13,0,20.5,20.5,13.4,84,cap_bottom=True)
        self.granite.add_cylinder(0,.4,0,20.7,20.7,.35,84)
        self.al.add_cylinder(0,.75,0,19.1,19.1,35.7,84,uv_meter_tile=4)
        self.black.add_cylinder(0,36.45,0,19.1,2.6,1.3,84)
        for i in range(1,23):
            ring(self.rust if i%3 else self.black,19.26,.75+i*1.54,.2,.135)
        for y in (3,9,15,25,30,35):
            for j in range(n):
                for a,b in ((j,j+.5),(j+1,j+.5)):
                    self.rust.add_tube(p(a,19.37,y),p(b,19.37,y+.96),.078,5)
            ring(self.black,19.44,y,.39,.12)
            ring(self.black,19.44,y+.96,.39,.12)
        for y in (16.7,19.2,36.22):
            ring(self.black,20.25,y,1.25,.25)
            ring(self.warm,20.28,y+.06,.09,.095)
            for j in range(n):
                self.rust.add_tube(p(j,19.4,y-1.1),p(j,20.05,y),.09,5)
                for k in (0,.5):
                    a=j+k
                    self.black.add_tube(p(a,20.1,y+.16),p(a,20.1,y+1.24),.04,5)
                    for h in (.73,1.24):
                        self.black.add_tube(p(a,20.1,y+h),p(a+.5,20.1,y+h),.045,5)
        for j in range(n):
            self.rust.add_box(*p(j,19.32,18.69),.47,35.88,.32,yaw=j*2*pi/n)
            self.black.add_tube(p(j,19.15,36.56),p(j,2.6,37.78),.10,6)
            if j%2 == 0:
                for side in (-1,1):
                    self.black.add_tube(p(j+side*.21,19.7,36.5),p(j,19.7,38.65),.15,5)
                self.rust.add_box(*p(j,19.7,38.71),.96,.34,.89,yaw=j*2*pi/n)
        self.conc.add_cylinder(0,37.7,0,2.5,2.5,1.3,32)
        self.warm.add_cylinder(0,38.86,0,2.53,2.53,.12,32)
        # Rising access stairs, steel stringers and an external service pipe.
        for j in range(150):
            angle = 2.55+.018*j
            x,z=21.13*cos(angle),21.13*sin(angle)
            y=.84+j*.235
            self.black.add_box(x,y,z,1.46,.12,.49,yaw=angle)
            for r in (20.52,21.78):
                a=(r*cos(angle),y,r*sin(angle))
                b=(r*cos(angle+.018),y+.235,r*sin(angle+.018))
                self.rust.add_tube(a,b,.10,5)
                if j%3==0:
                    self.black.add_tube(a,(a[0],y+1,a[2]),.05,5)
                    self.black.add_tube((a[0],y+1,a[2]),(r*cos(angle+.054),y+1.705,r*sin(angle+.054)),.056,5)
        self.rust.add_cylinder(21,-5,0,.57,.57,42,16)
        self.al.add_cylinder(21,36.87,0,1.37,1.37,.18,20,cap_bottom=True)
        for h in range(3,36,4):
            self.black.add_cylinder(21,h,0,.67,.67,.19,16)
        self.landscape([(24*cos(t),24*sin(t)) for t in np.arange(.4,2.6,.26)])
        self.emit()


class Works(Site):
    """Rotate OSM 1562987784 into the mill grid. Long axis SE, transverse axis SW."""
    def monitor(self,left,right,mid,span,y,high,closed=False,old=False):
        # The clear central bays retain rectilinear roof monitors and crane beams.
        width=right-left
        x=(left+right)*.5
        h=y+high
        half=span/2
        ridge=span*.17
        divisions=round(width/9)
        for d in (-1,1):
            z=mid+d*half
            for u in np.linspace(left,right,divisions+1):
                self.conc.add_box(u,y+high*.45,z,.91,high*.9,.94)
                self.conc.add_box(u,y+high*.59,z-d*.41,1.14,1.12,1.47)
                self.oxide.add_box(u,h-.64,z,.4,1.7,.44)
            self.oxide.add_box(x,h-1.46,z,width,.84,.67)
            self.oxide.add_box(x,h-3.52,z-d*.52,width,.98,.68)
            self.warm.add_box(x,h-1.93,z,width,.11,.72)
            if closed:
                self.glass.add_box(x,y+.45*high,z-d*.64,width,.90*high,.26)
                for t in range(1,6):
                    self.al.add_box(x,y+high*t*.15,z-d*.4,width,.17,.24)
                for u in np.linspace(left,right,3*divisions+1):
                    self.al.add_box(u,y+high*.44,z-d*.42,.12,high*.88,.17)
            for u in np.linspace(left,right,divisions+1):
                self.oxide.add_polyline_tube([(u,h,z),(u,h+1.26,mid+d*ridge),
                                            (u,h+5.1,mid+d*ridge),(u,h+5.84,mid)],.14,5)
                if not closed:
                    self.oxide.add_tube((u,h-1.32,mid),(u,h-1.32,z),.13,5)
                    for j in range(3):
                        a=mid+d*half*j/3
                        b=mid+d*half*(j+1)/3
                        self.oxide.add_tube((u,h-1.32 if j%2 else h+.6,a),
                                            (u,h+.6 if j%2 else h-1.32,b),.105,4)
            self.glass.add_box(x,h+3.08,mid+d*ridge,width,3.71,.14)
            for v in (1.3,3.1,5):
                self.oxide.add_box(x,h+v,mid+d*ridge,width,.16,.29)
            self.white.add_box(x,h+4.8,mid+d*ridge,width,.1,.24)
            for z0,z1,y0,y1 in [(mid,mid+d*ridge,h+5.84,h+5.1),
                                (mid+d*ridge,mid+d*half,h+1.3,h)]:
                points=[(left,y0,z0),(left,y1,z1),(right,y1,z1),(right,y0,z0)]
                material=self.oxide if old else self.al
                sheet(material,*(points if d>0 else points[::-1]),abs(z1-z0)/5,width/6)
                for u in np.linspace(left,right,divisions*3+1):
                    self.oxide.add_tube((u,y0+.03,z0),(u,y1+.03,z1),.081,4)
            for u in (left,right) if d==1 else ():
                if closed:
                    self.oxide.add_box(u,h-1.7,mid,1,2.5,span)
                    self.al.add_box(u,h+2.2,mid,.16,5.6,ridge*2)
                    self.glass.add_box(u,y+.43*high,mid,.20,.86*high,span)
                    for l in range(-6,7):
                        self.oxide.add_box(u,y+.43*high,mid+l*span/13,.57,.86*high,.16)
        self.oxide.add_box(x,h+5.87,mid,width,.16,.55)

    def stack(self,x,z,h,diameter,material,number):
        level=self.grade(x,z)
        r=diameter/2
        material.add_cylinder(x,level-3,z,r*1.06,r*.50,h+3,40)
        self.granite.add_cylinder(x,level-4,z,r+1.1,r+1.1,4.5,36)
        # Masonry chimneys have compressive bands. The tallest shaft is plastered.
        for t in np.linspace(.07,.91,29 if number!=2 else 3):
            radius=r*(1.074-.58*t)
            self.black.add_cylinder(x,level+t*h,z,radius,radius,.108,32,cap_top=False)
        y=level+h
        self.black.add_cylinder(x,y-3.1,z,r*.91,r*.91,.28,36,cap_bottom=True)
        self.warm.add_cylinder(x,y-2.89,z,r*.92,r*.92,.12,36,cap_top=False)
        self.black.add_cylinder(x,y-1.92,z,r*.91,r*.91,.13,36,cap_top=False)
        for t in np.arange(16)*pi/8:
            self.black.add_cylinder(x+r*.884*cos(t),y-3,z+r*.884*sin(t),.037,.037,1.18,5)
        for d in (-.36,.36):
            self.black.add_tube((x+r*1.22,level,z+d),(x+r*.79,y-2.9,z+d),.066,5)
        for t in np.linspace(.03,.94,round(h/.62)):
            self.black.add_tube((x+r*(1.22-.45*t),level+t*h,z-.36),
                                (x+r*(1.22-.45*t),level+t*h,z+.36),.04,4)

    def build(self):
        # Exhibition halls on the old mill terrace and lower loading yard.
        self.slab(-18,1,74,40,1.42)
        self.slab(58,4,78,35,.28)
        self.slab(149,5,103,30,-3.81)
        self.monitor(-49,199,5.1,28.9,.75,14)
        self.slab(3,-39,111,41,2.72)
        self.slab(90,-39,70,42,-.45)
        self.monitor(-51,56,-44,27,2.78,17,True,True)
        self.monitor(58,124,-43,29,-.25,16,True,True)
        self.slab(143,-24,40,28,-4.31)
        self.monitor(126,163,-24,27,-4.15,14,True)
        self.slab(-161,-4,91,47,5.7)
        self.monitor(-205,-118,-4,43,5.78,14,True,True)
        self.slab(-100,20,95,38,2.61)
        self.monitor(-147,-54,17,31,2.78,13,False,True)
        # Concrete supports follow stepped yard grades under the common canopy.
        for x in np.linspace(-49,199,29):
            for z in (-9.35,19.55):
                bottom=min(-1,self.grade(x,z)-2.6)
                self.conc.add_box(x,(bottom+1)/2,z,.96,1-bottom,.98)
        for x,z,h,d,mat,k in [(-78,-10,46,5.6,self.darkbrick,1),
                               (71,32,68,6.5,self.oxide,2),(32,-19,58,5.6,self.redbrick,3)]:
            self.stack(x,z,h,d,mat,k)
        # Traveling bridge and a preserved locomotive beside the old hearth.
        for u in (-22,-20):
            self.oxide.add_box(u,11,5,.67,1.69,27)
        self.rust.add_box(-21,10.4,9,3.52,2.78,3.7)
        self.slab(102,30,36,12,-3.81)
        for z in (29.28,30.72):
            self.black.add_box(102,-3.52,z,32,.18,.18)
        for x in range(88,117):
            self.rust.add_box(x,-3.65,30,.21,.21,3.25)
        self.black.add_tube((94,-.62,30),(107,-.62,30),1.23,22)
        self.black.add_box(108,-.73,30,4,3.26,3.6)
        self.glass.add_box(108,-.23,30,2.9,1.3,3.68)
        self.black.add_cylinder(96,.35,30,.36,.56,1.28,16)
        for z in (29,31):
            self.rust.add_box(102,-2.58,z,15,.17,.46)
        for x in np.arange(95,109,1.67):
            for z in (29,31):
                self.rust.add_tube((x,-2.55,z-.15),(x,-2.55,z+.15),.81,18)
                self.black.add_cylinder(x,-2.65,z,.25,.25,.27,8)
        self.landscape([(88,42),(94,42),(100,42),(-154,52),(-140,52)])
        self.emit()

    def __init__(self,entry,raster):
        super().__init__(entry,raster)
        self.al.double_sided = self.oxide.double_sided = True
        self.screen=MeshBuilder("mat_shell_ptfe_perforated",base_color=(.32,.53,.57,1),double_sided=True)
        self.darkbrick=MeshBuilder("mill_brick",material_id="mat_concrete_architectural",base_color=(.51,.38,.31,1))
        self.redbrick=MeshBuilder("mill_red",material_id="mat_concrete_architectural",base_color=(.67,.24,.10,1))


class MainHall(Works):
    """WallaceLiu insertion at u=-9, v=49 in the mill grid.

    The 2019 museum occupies two separately roofed 30 m bays south of the
    crane gallery. The 1941 workshops start across the north edge of this site.
    """
    def build(self):
        self.slab(0,0,86,58,2.05)
        for z in (-14.35,14.35):
            self.monitor(-42,42,z,28.3,2.12,14.3)
            # Restored clerestory glazing bars and diagonal webs under both
            # monitor ridges. Each braced bay between bents has four lights.
            for side in (-1,1):
                wall=z+side*4.81
                for u in np.linspace(-42,42,37):
                    self.oxide.add_box(u,19.55,wall,.125,3.72,.24)
                for u in np.linspace(-42,42,10):
                    for section in range(3):
                        v0=z+side*4.81*section/3
                        v1=z+side*4.81*(section+1)/3
                        self.oxide.add_tube((u,17.86,v0),(u,22.22-.74*(section+1)/3,v1),.086,5)
                        self.oxide.add_tube((u,17.86,v1),(u,22.22-.74*(section+1)/3,v1),.083,5)
        # Four hanging metal galleries, two connecting bridges and a continuous
        # glazed recessed entrance. Cladding is folded in plan as photographed.
        self.glass.add_box(0,4.21,0,77.2,4.23,53.6)
        for x in (-23.9,23.9):
            for z in (-13.2,13.2):
                self.black.add_box(x,10.42,z,27.2,8.85,23.1,cap_bottom=True)
                for u in np.linspace(x-13.45,x+13.45,30):
                    for d in (-1,1):
                        self.al.add_box(u,10.41,z+d*11.62,.135,8.96,.19)
        for z,y in ((-8,12),(11,8)):
            self.glass.add_box(0,y,z,25.3,3.4,4.1)
            for sign in (-1,1):
                line=z+sign*2.15
                self.oxide.add_box(0,y-1.67,line,25,.24,.28)
                self.oxide.add_box(0,y+1.67,line,25,.24,.28)
                for j in range(-5,5):
                    self.oxide.add_tube((j*2.5,y-1.67,line),((j+1)*2.5,y+1.67,line),.12,6)
        for direction in (-1,1):
            # Folded aluminium veil 3 m clear of the platform.
            for end in (False,True):
                width=54 if end else 81
                depth=40.8 if end else 27.3
                def coord(u,y,d):
                    return (direction*d,y,u) if end else (u,y,direction*d)
                bays=round(width/1.06)
                for j in range(bays):
                    for side in (0,1):
                        a=depth+.59*side
                        b=depth+.59*(1-side)
                        p=width*((j+side*.5)/bays-.5)
                        q=p+.5*width/bays
                        pts=[coord(p,5.15,a),coord(q,5.15,b),coord(q,15.12,b),coord(p,15.12,a)]
                        sheet(self.screen,*(pts if (direction==-1)==end else pts[::-1]),1,4.7)
                    u=width*((j+.5)/bays-.5)
                    self.al.add_box(*coord(u,10.1,depth+.57),.08,10,.08)
                    # Split rails at the suspended galleries' intermediate floor.
                    for y in (8.42,11.79):
                        self.al.add_box(*coord(u,y,depth+.54),
                                        .19 if end else .35,.073,.35 if end else .19)
                    if j%3==0:
                        self.white.add_box(*coord(u,5,depth+.32),.25,.085,.25)
                for u in np.linspace(-width/2,width/2,round(width/1.5)):
                    self.oxide.add_box(*coord(u,3.58,38.65 if end else 26.88),.144,3.02,.15)
                for y in (2.3,4.85):
                    self.warm.add_box(*coord(0,y,38.7 if end else 26.87),
                                      .13 if end else width,.087,width if end else .13)
            for z in np.linspace(-27,27,9):
                self.conc.add_box(42.44*direction,8.81,z,.72,13.6,.79)
                self.oxide.add_tube((direction*42.45,15.1,z),(direction*42.44,12.45,z+3),.15,6)
            self.oxide.add_box(42.44*direction,14.4,0,.53,.36,56)
            self.rust.add_box(direction*42.5,4.93,0,4.15,.21,12)
            for k in range(14):
                self.granite.add_box(direction*(43+k*.36),-1.03-k*.075,0,1.3,6.18-k*.15,11.6)
            for side in (-1,1):
                for k in range(14):
                    self.al.add_cylinder(direction*(43+k*.36),1.49-k*.15,side*5.6,.046,.046,1.49,7)
                self.al.add_tube((direction*43,2.98,side*5.6),(direction*47.68,1.03,side*5.6),.064,8)
        self.landscape([(x,35) for x in range(-36,37,9)])
        self.emit()


class Gallery(Site):
    """Clifftop gallery, low western courtyard and a pair of tapering blades."""
    def block(self,x,z,w,d,floor,levels,bays):
        roof=floor+levels*3.64
        self.slab(x,z,w,d,floor)
        self.stone.add_box(x,(floor+roof)/2,z,w-.92,roof-floor,d-.92)
        for a,b,length,depth,count,angle in ((x,z,w,d,bays,0),(x,z,d,w,round(d/3.25),pi/2)):
            def place(u,h,v):
                return a+u*cos(angle)-v*sin(angle),h,b+u*sin(angle)+v*cos(angle)
            for side in (-1,1):
                for i in range(levels):
                    y=floor+i*3.64
                    self.granite.add_box(*place(0,y,side*depth/2),length+.15,.32,.92,yaw=angle)
                    self.stone.add_box(*place(0,y+2.96,side*(depth/2-.08)),length,1.23,.81,yaw=angle)
                    self.glass.add_box(*place(0,y+1.38,side*(depth/2-.38)),length-.14,2.4,.25,yaw=angle)
                    for j in range(count+1):
                        u=length*(j/count-.5)
                        self.stone.add_box(*place(u,y+1.34,side*(depth/2-.05)),.74,2.54,.83,yaw=angle)
                        if j<count:
                            self.black.add_box(*place(u+.5*length/count,y+1.34,side*(depth/2-.20)),
                                               .084,2.14,.16,yaw=angle)
                self.black.add_box(*place(0,roof+.81,side*depth/2),length+.25,.13,.13,yaw=angle)
                for u in np.linspace(-length/2,length/2,round(length/.93)):
                    self.black.add_box(*place(u,roof+.69,side*depth/2),.055,.27,.074,yaw=angle)
                self.stone.add_box(*place(0,roof+.3,side*depth/2),length+.15,.68,.38,yaw=angle)
                self.warm.add_box(*place(0,roof-.19,side*(depth/2+.39)),length,.095,.10,yaw=angle)
        self.conc.add_box(x,roof,z,w+.34,.16,d+.34)

    def blade(self,x,w,shoulder,crest):
        z=6
        base=13
        low=min(shoulder,crest)
        self.stone.add_box(x,(base+low)/2,z,w,low-base,13.8)
        a,b=x-w/2,x+w/2
        for side in (-1,1):
            u=z+side*6.9
            pts=[(a,low,u),(b,low,u),(a if shoulder>crest else b,max(shoulder,crest),u)]
            self.stone.add_mesh(pts,[0,1,2] if side==1 else [0,2,1],uv=[[0,0],[w/5,0],[0,2]])
            self.black.add_tube((a,shoulder,u),(b,crest,u),.19,6)
            self.white.add_tube((a,shoulder-.22,u),(b,crest-.22,u),.057,6)
            # Continuous shadow reveals with a narrow stone sill at each floor.
            btm=base+.52
            for i in range(int((low-btm)/3.23)):
                y=btm+i*3.23
                pos=x+(1 if shoulder<crest else -1)*1.47
                self.glass.add_box(pos,y+1.1,u+.05*side,1.77,2.2,.20)
                for dx in (-.95,.95):
                    self.stone.add_box(pos+dx,y+1.15,u+.23*side,.28,2.62,.55)
                for dy in (0,2.21):
                    self.stone.add_box(pos,y+dy,u+.38*side,2.35,.16,.87)
                self.black.add_box(pos,y+1.15,u+.17*side,.085,2.29,.14)
                self.warm.add_box(pos,y+.1,u+.22*side,1.92,.08,.21)
        for u,h in ((a,shoulder),(b,crest)):
            if h>low:
                self.stone.add_box(u,(low+h)/2,z,.11,h-low,13.8)
            self.stone.add_box(u,(base+h)/2,z,.47,h-base,14.28)
            outward=-1 if u==a else 1
            if (outward==-1)==(shoulder<crest):
                for row in range(int((h-14.8)/3.23)):
                    for offset in (-2.7,0,2.7):
                        y=14.8+row*3.23
                        self.glass.add_box(u+outward*.27,y,z+offset,.13,2.2,1.57)
                        for side in (-1,1):
                            self.stone.add_box(u+outward*.36,y,z+offset+side*.86,.49,2.36,.17)
                            self.black.add_box(u+outward*.36,y+side*1.12,z+offset,.56,.095,1.79)
                        self.al.add_box(u+outward*.38,y+.51,z+offset,.09,.072,1.57)
                        self.al.add_box(u+outward*.38,y,z+offset,.09,2.22,.065)
        sheet(self.granite,(a,shoulder,-1.2),(a,shoulder,13.2),(b,crest,13.2),(b,crest,-1.2),3,2)

    def build(self):
        # The rear wing is set into the slope. On the river side its foundation
        # is exposed as a retaining wall beneath the entrance terrace.
        self.block(-1,-21,41,18,3.9,3,13)
        self.block(-14.8,12.4,14.25,49.1,5.7,2,5)
        self.block(5.5,1.7,26.4,26.6,4.6,2,8)
        self.block(20,10.3,12,21,2.35,3,4)
        self.stone.add_cylinder(22,0,10.4,9,9,13.68,8,smooth=False)
        self.granite.add_cylinder(22,13.68,10.4,9.19,9.19,.25,8)
        self.black.add_cylinder(22,13.94,10.4,9.12,9.12,.13,8)
        self.blade(8.2,7.3,46.5,52.7)
        self.blade(21.5,5.85,44.6,39.4)
        self.glass.add_box(15.25,25.4,6,6.74,24.7,12.8)
        # Concave glass bridge between the two sloping tower crowns.
        for i in range(12):
            x=11.82+.58*i
            h=36.1+.06*(i-5.5)**2
            for z in (-.48,12.48):
                self.al.add_box(x,(h+13.2)/2,z,.068,h-13.2,.18)
                if i<11:
                    self.glass.add_box(x+.29,h-.3,z,.56,1.04,.13)
        for y in np.arange(13.7,37.6,1.17):
            for z in (-.55,12.55):
                self.al.add_box(15.23,y,z,6.87,.065,.14)
        # Abstract roof accent captures the silhouette, no reproduction of artworks.
        for x,d,h in ((7,-1,1.9),(8,1,3.1),(9,1,4),(10,-1,2.6)):
            self.rust.add_tube((x,48.75,5),(x+d*.54,51.3+h,4.5),.26,8)
            self.rust.add_tube((x,50.47,5),(x+d*1.06,52.3,5.6),.18,8)
        self.slab(4.5,18,19,8,6.1)
        for j in range(13):
            self.granite.add_box(5.5,3.21-.095*j,21.43+.37*j,13.9,5.78-.18*j,.42)
        for sign in (-1,1):
            for j in range(6):
                self.stone.add_cylinder(5.5+sign*6.95,4.1,21.4+j*.88,.22,.22,3.0-.39*j,8)
            self.granite.add_tube((5.5+sign*6.95,7.1,21.43),(5.5+sign*6.95,5.12,25.78),.16,8)
        # Recessed doors beneath two shallow tiled eaves.
        self.glass.add_box(5.6,7.92,15.48,8.5,3.5,.42)
        for u in np.arange(1.4,10,.98):
            self.black.add_box(u,7.92,15.84,.11,3.55,.21)
        for u in (-.5,1.1,10.3,11.9):
            self.stone.add_cylinder(u,6,17.3,.27,.26,4.4,12)
        for y in (10.4,15.5):
            self.tile.add_box(5.65,y,16.86,14.8,.44,4.25,cap_bottom=True)
            for x in np.linspace(-1.7,12.97,54):
                self.tile.add_tube((x,y+.12,19.05),(x,y+1.21,14.77),.138,8)
            self.warm.add_box(5.65,y-.29,18.79,14.66,.1,.13)
        # Short service rooms and a line of louvred roof monitors behind the parapet.
        for x in (-12,-4,4):
            self.stone.add_box(x,15.87,-22,6.1,2.1,6.1)
            self.oxide.add_box(x,16.95,-22,6.56,.2,6.56)
            for side in (-1,1):
                self.black.add_box(x,15.9,-22+side*3.09,4.75,1.39,.1)
                for y in np.arange(15.31,16.61,.14):
                    self.al.add_box(x,y,-22+side*3.16,4.9,.05,.16)
        for u in (-18.4,-11.4):
            for v in (-4,5,14,23,32):
                self.granite.add_box(u,13.16,v,4.4,.3,5.85)
                self.glass.add_box(u,13.39,v,3.9,.21,5.36)
                for j in np.linspace(-1.88,1.88,6):
                    self.al.add_box(u+j,13.54,v,.08,.10,5.4)
                for j in np.linspace(-2.64,2.64,5):
                    self.al.add_box(u,13.54,v+j,3.87,.10,.085)
        self.landscape([(-4,26),(13,26),(15,28),(-27,-7),(-24,-22),(24,-23),(30,-8),(32,22)])
        self.emit()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ground-json',type=Path,default=GROUND)
    args=parser.parse_args()
    raster=RasterGrid(read(args.ground_json))
    path=ROOT/'landmarks/registry.json'
    registry=read(path)
    models={'industrial-museum':MainHall,'steel-migration-workshop':Works,'steelworks-gasholder':GasHolder,'guo-xuanchang-gallery':Gallery}
    for item in registry['landmarks']:
        models[item['id']](item,raster).build()
    save(path,registry)


if __name__=='__main__':
    main()
