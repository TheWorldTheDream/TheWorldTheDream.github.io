"""Build the two Changning Road landmarks. All coordinates are local ENU metres.

The footprints, section assumptions and photo observations are recorded under
the district's building/ directory. Run build_shanghai_changning_siyan.py for
the riverside campus, and build_region.py for the surrounding city.
"""
import json
from math import cos, sin, pi, radians

import numpy as np

from build_jin_mao_tower import Wall, walls
from build_region import LocalENU, triangulate_polygon_xz
from gltf_util import MeshBuilder, REPO_ROOT, write_glb

OUT = REPO_ROOT / 'asia/china/shanghai/shanghai/changning/landmarks'


def roof(mat, ring, y, bottom=False):
    indices = np.array(triangulate_polygon_xz(ring))
    points = np.array([(x, y, z) for x, z in ring])
    mat.add_mesh(points, indices[:, ::-1] if bottom else indices, uv=points[:, [0, 2]] / 6)


def rectangle(x, z, width, depth):
    return [(x + a*width/2, z + b*depth/2) for a,b in [(-1,1), (1,1), (1,-1), (-1,-1)]]


class Scene:
    def __init__(self):
        self.glass = MeshBuilder("mat_glass_clear_structural", base_color=(.50, .69, .91, 1),
                                 emissive=(.12, .16, .19))
        self.silver = MeshBuilder("mat_metal_anodized_silver")
        self.copper = MeshBuilder("mat_metal_champagne_bronze", base_color=(.88, .52, .39, 1))
        self.conc = MeshBuilder("mat_concrete_architectural")
        self.granite = MeshBuilder("mat_stone_granite_plaza")
        self.stone = MeshBuilder("mat_stone_travertine_warm", base_color=(.68,.68,.66,1))
        self.tile = MeshBuilder("mat_roof_clay_tile_jiangnan", base_color=(1,.32,.18,1))
        self.trees = MeshBuilder("mat_foliage_canopy_lush")
        self.white = MeshBuilder("mat_led_accent_primary", base_color=(.6,.66,.72,1),
                                 emissive=(.65,.78,.95), metallic=.62, roughness=.25)
        self.amber = MeshBuilder("mat_led_accent_secondary", base_color=(.77,.65,.49,1),
                                 emissive=(1,.6,.22), metallic=.58, roughness=.28)
        self.lamp = MeshBuilder("changning_luminaires", base_color=(.78,.69,.56,1),
                                emissive=(1,.71,.38))

    def landscaping(self, coords, size):
        for x, z in coords:
            self.granite.add_box(x, .1, z, 2.2*size, .88, 2.2*size, uv_meter_tile=4)
            self.copper.add_cylinder(x,.52,z,.2*size,.13*size,2.8*size,8)
            self.trees.add_lathe(x,z,[(r*size,y*size) for r,y in [(.22,2.35),(1.46,2.8),
                                  (1.77,3.8),(1.37,5),(.43,5.5),(.05,5.56)]],
                                  segments=10, u_scale=5, v_scale=2, flip_winding=False)
            self.silver.add_cylinder(x+1.7*size,0,z,.08,.06,3.65*size,8)
            self.lamp.add_cylinder(x+1.7*size,3.65*size,z,.18,.27,.44,8)

    def write(self, slug, name):
        stats = write_glb(OUT / (slug+'.glb'), [m for m in vars(self).values()
                          if isinstance(m, MeshBuilder) and m.vertex_count], scene_name=name)
        print(slug,stats)


class CloudNine(Scene):
    """Cloud Nine mall with a curved tower on the southeast corner."""

    def hotel(self):
        # OSM parts 391521128 / 391385691. The outward (SE) face follows
        # the photographed arc. Side faces narrow towards the flat crown.
        a = radians(50.5)
        def plan(x,z):
            return (56.6+x*cos(a)+z*sin(a), 41.0-x*sin(a)+z*cos(a))

        def front(y):
            return 22.8 - 11.4*(y/238)**2

        def ring(y):
            return [plan(x,z) for x,z in [(-14.3,front(y)),(14.3,front(y)),(14.3,-12.5),(-14.3,-12.5)]]

        roof(self.granite,ring(0),-2.6,True)
        for face in walls(ring(0)):
            face.pane(self.granite,-2.6,.45)
        slabs = np.r_[np.linspace(.45,49,11), np.linspace(49,236,49)[1:]]
        for i,(lo,hi) in enumerate(zip(slabs,slabs[1:])):
            for low, high in zip(walls(ring(lo)),walls(ring(hi))):
                for mat,depth,base in [(self.glass,0,lo),(self.silver,.25,hi-.23)]:
                    u,v=low.width/4,(hi-base)/4
                    mat.add_quad(low.pt(0,base,depth),low.pt(low.width,base,depth),
                                 high.pt(high.width,hi,depth),high.pt(0,hi,depth),
                                 (0,v),(u,v),(u,0),(0,0))
                if i in (22,34,46,57):
                    low.beam(self.silver,lo+.34,.52,.5)
                    low.beam(self.white,lo+.6,.09,.53)
        # Projecting metal reveals are continuous along the curved elevation.
        for lo,hi in zip(slabs[:-1:3],np.r_[slabs[3::3],slabs[-1]]):
            for low, high in zip(walls(ring(lo)),walls(ring(hi))):
                for k in range(18):
                    def rib(w,y,d,offset):
                        return w.pt(w.width*(k+.5)/18+offset,y,d)
                    for v,w,mat in [((0,-.06),(.48,-.06),self.silver),
                                    ((.48,-.06),(.48,.06),self.white if k in (0,17) else self.silver),
                                    ((.48,.06),(0,.06),self.silver)]:
                        mat.add_quad(rib(low,lo,*v),rib(low,lo,*w),rib(high,hi,*w),rib(high,hi,*v),
                                     (0,3),(.1,3),(.1,0),(0,0))
        roof(self.conc,ring(236),236)
        for face in walls(ring(236)):
            face.beam(self.silver,237,2,.46)
            face.beam(self.white,237.8,.2,.54)
        self.plant(56.6,41,236,2)
        # Darker shoulder below the setback, with a narrow roof garden.
        wing=[plan(x,z) for x,z in [(-23,11),(5,11),(5,-21),(-23,-21)]]
        roof(self.conc,wing,117)
        for face in walls(wing):
            face.pane(self.granite,-2.5,.4)
            face.pane(self.glass,.4,117)
            for k in range(16):
                face.fin(self.silver,face.width*(k+.5)/16,.4,117,.1,.44)
            for y in np.linspace(5,117,29):
                face.beam(self.silver,y-.11,.22,.19)
            face.beam(self.white,117.1,.16,.36)
        for k in range(6):
            x,z=plan(-21,-14+4*k)
            self.granite.add_box(x,117.3,z,2,.6,2)
            self.trees.add_cylinder(x,117.6,z,1,.45,.86,10)

    def plant(self,x,z,y,count):
        for k in range(count):
            dz=z+4.15*(k-(count-1)/2)
            self.conc.add_box(x,y+.32,dz,8.2,.64,3.9)
            for dx in (-2,2):
                self.silver.add_cylinder(x+dx,y+.64,dz,1.75,1.68,.72,12)
                self.copper.add_cylinder(x+dx,y+1.36,dz,1.53,1.53,.06,12)
                for a in np.linspace(0,pi,8,endpoint=False):
                    self.silver.add_box(x+dx,y+1.44,dz,3.1,.06,.09,a)

    def mall(self):
        # Simplified plan of OSM way 45711546, preserving all three rounded corners.
        ring = [(-75,-16),(-69,20),(-59,51),(-49,68),(-37,72),(-35,84),(-11,83),
                (7,77),(22,69),(38,55),(61,26),(75,5),(80,-6),(86,-25),(86,-34),
                (85,-40),(77,-54),(69,-60),(60,-64),(41,-66),(-31,-60),(-48,-57),
                (-60,-52),(-69,-41),(-74,-27)]
        roof(self.granite,ring,-2.6,True)
        roof(self.conc,ring,48)
        for i,face in enumerate(walls(ring)):
            face.pane(self.granite,-2.6,.46)
            face.pane(self.glass,.46,48)
            count=max(3,round(face.width/2))
            for j in range(count):
                face.fin(self.silver,face.width*(j+.5)/count,.46,48,.105,.4)
            for y in np.linspace(5.8,47.6,10):
                face.beam(self.silver,y,.21,.42)
            face.beam(self.silver,48.35,1.1,.36)
            # Three rising copper screens with open glazed corners between them.
            index = next((k for k,start in enumerate((0,7,18))
                          if start <= i < (4,14,23)[k]),None)
            if index is None:
                continue
            j=(i-(0,7,18)[index])/(4,7,5)[index]
            y=42.4+6.6*j
            face.beam(self.copper,(y+6.1)/2,y-6.1,.72)
            face.beam(self.amber,y,.15,.86)
            for u in range(1,count):
                self.copper.add_box(*face.pt(face.width*u/count,(y+6)/2,.75),.04,y-6,.085,face.yaw)
            for level in range(9,42,3):
                self.copper.add_box(*face.pt(face.width/2,level,.764),face.width,.042,.07,face.yaw)
            if face.width > 16:
                # Recessed neutral display panels, without advertising bitmaps.
                self.silver.add_box(*face.pt(face.width/2,24,.87),face.width*.64,15,.38,face.yaw)
                self.glass.add_box(*face.pt(face.width/2,24,1.05),face.width*.61,14.5,.2,face.yaw)
                for y in (16.65,31.35):
                    self.white.add_box(*face.pt(face.width/2,y,1.12),face.width*.64,.13,.2,face.yaw)
        for x in (-39,25):
            self.plant(x,-20,48,5)
        self.glass.add_box(-4,48.72,-10,21,1.44,43,uv_meter_tile=4)
        for z in range(-31,12,2):
            self.silver.add_box(-4,49.52,z,21.4,.18,.17)
        entry=Wall((-35,84),(-11,83))
        def box(mat,s,y,d,w,h,depth):
            mat.add_box(*entry.pt(s,y,d),w,h,depth,entry.yaw,cap_bottom=True,uv_meter_tile=4)
        for step in range(4):
            box(self.granite,12,.19-.05*step,.45+.46*step,22,.54-.1*step,.47)
        box(self.silver,12,5.25,2.76,23,.32,5.65)
        box(self.amber,12,5.03,5.45,22,.13,.2)
        for x in range(2,24,2):
            box(self.copper,x,2.78,.49,.14,4.62,.46)
        for x in (5,9,13,17):
            for sign in (-1,1):
                box(self.copper,x+.15*sign,1.64,.69,.055,.79,.12)
        for x in (1.3,22.7):
            self.silver.add_tube(entry.pt(x,1.43,.22),entry.pt(x,1.04,2.13),.055)
            for d in (.22,2.13):
                self.silver.add_tube(entry.pt(x,.06,d),entry.pt(x,1.46-.20*d,d),.055)
        for x in (2,7,17,22):
            self.silver.add_tube(entry.pt(x,5.37,5.45),entry.pt(x,9.6,.15),.094)
        self.landscaping([(-52,68),(-44,74),(-9,85),(1,83),(13,78),(21,74)],1)

    def build(self):
        self.mall()
        self.hotel()
        self.write("cloud-nine","Cloud Nine")


class StMary(Scene):
    """Long gabled hall with a pierced two-tier belfry, west of the lawn."""

    def arch(self, wall, u, y, r, h, open_bay=False):
        # Voussoirs and the underside of a true 0.43 m arch reveal.
        depth = .43
        spring = y+h-r
        def point(t,rad,d):
            return wall.pt(u+rad*cos(t),spring+rad*sin(t),d)
        def box(mat,offset,mid,d,w,height,thickness):
            mat.add_box(*wall.pt(u+offset,mid,d),w,height,thickness,wall.yaw,
                        cap_bottom=True,uv_meter_tile=6)
        for sign in (-1,1):
            box(self.stone,sign*(r+.09),(spring+y)/2,depth/2,.18,spring-y,depth)
            box(self.conc,sign*(r+.09),spring,.24,.28,.16,.51)
        for j in range(14):
            a,b=pi*j/14,pi*(j+1)/14
            outer=r+.18
            self.stone.add_quad(point(a,r,depth),point(a,outer,depth),
                                point(b,outer,depth),point(b,r,depth))
            self.stone.add_quad(point(a,r,0),point(a,r,depth),point(b,r,depth),point(b,r,0))
            self.stone.add_quad(point(a,outer,depth),point(a,outer,0),point(b,outer,0),point(b,outer,depth))
            if open_bay:
                self.stone.add_quad(point(b,r,0),point(b,outer,0),point(a,outer,0),point(a,r,0))
                # Spandrel above the arch, open to the back of the belfry.
                p,q=point(a,outer,.38),point(b,outer,.38)
                self.conc.add_quad(p,(p[0],y+h+.38,p[2]),(q[0],y+h+.38,q[2]),q)
            else:
                self.glass.add_mesh(np.array([wall.pt(u,spring,.03),point(a,r,.03),point(b,r,.03)]),
                                    [0,1,2],uv=np.array([[0,0],[cos(a),sin(a)],[cos(b),sin(b)]])*.16)
            if j%2==0 and not open_bay:
                self.copper.add_tube(wall.pt(u,spring,.063),point(a,r,.063),.022,5)
        box(self.stone,0,y,.19,2*r+.54,.14,.61)
        if open_bay:
            box(self.amber,0,y+.1,.1,1.6*r,.05,.09)
        else:
            box(self.glass,0,(spring+y)/2,.01,2*r,spring-y,.04)
            for offset in (-r/2,0,r/2):
                box(self.copper,offset,(spring+y)/2,.06,.047,spring-y,.09)
            for mid in np.linspace(y+.28,spring,4):
                box(self.copper,0,mid,.09,2*r,.05,.085)
            box(self.lamp,0,y+.1,.08,r*1.5,.055,.07)

    def belfry(self):
        x,z=-12.1,-8.25
        ring=rectangle(x,z,5.45,5.45)
        roof(self.granite,ring,-2.6,True)
        for wall in walls(ring):
            wall.pane(self.conc,-2.6,10)
            for y in (10,13.9):
                wall.beam(self.stone,y+.29,.58,.5)
                for u in (1.73,3.72):
                    self.arch(wall,u,y+.58,.8,2.7,True)
                for u,w in ((.38,.77),(2.725,.05),(5.07,.77)):
                    self.conc.add_box(*wall.pt(u,y+1.9,.18),w,3,.38,wall.yaw)
                wall.beam(self.stone,y+3.7,.29,.61)
            for y in (9.85,13.81,17.56):
                wall.beam(self.conc,y,.17,.69)
                wall.beam(self.white,y-.105,.04,.66)
        self.conc.add_box(x,10,z,5.45,.34,5.45)
        self.copper.add_cylinder(x,14.8,z,1.18,.58,1.49,18,cap_bottom=True)
        self.copper.add_cylinder(x,16,z,.09,.09,1.8,9)
        self.stone.add_box(x,17.6,z,6.9,.26,6.9,cap_bottom=True)
        base=rectangle(x,z,7,7)
        tip=(x,20,z)
        for i,(ax,az) in enumerate(base):
            bx,bz=base[(i+1)%4]
            self.tile.add_mesh(np.array([(ax,17.72,az),(bx,17.72,bz),tip]),[0,1,2],
                               uv=np.array([[0,2],[3,2],[1.5,0]]))
            self.copper.add_tube((ax,17.72,az),(x,19.92,z),.086,7)
            for j in range(1,11):
                f=j/11
                y=17.72+f*2.28
                self.tile.add_tube((ax+(x-ax)*f,y,az+(z-az)*f),(bx+(x-bx)*f,y,bz+(z-bz)*f),.043,5)

    def slope(self,x,width,z0,z1,y0,y1,rows,cols):
        # Staggered, slightly lifted ceramic tiles; each bottom edge exposes a lip.
        def pt(u,t,lift=0):
            return (x+(u-.5)*width, y0+t*(y1-y0)+lift, z0+t*(z1-z0))
        def plane(a,b,c,d):
            points=(a,b,c,d) if z0>z1 else (b,a,d,c)
            self.tile.add_quad(*points,(0,0),(.15,0),(.15,.15),(0,.15))
        for j in range(rows):
            edges=[0]+[(i+.5*(j%2))/cols for i in range(1,cols)]+[1]
            for i,(a,b) in enumerate(zip(edges,edges[1:])):
                y=(j/rows)
                top=(j+1)/rows
                lift=.035+.006*((i+j)%3)
                plane(pt(a,y,lift),pt(b,y,lift),pt(b,top),pt(a,top))
                plane(pt(a,y),pt(b,y),pt(b,y,lift),pt(a,y,lift))

    def build(self):
        self.granite.add_box(0,-1.26,0,32,2.74,17.7,cap_bottom=True)
        ring=rectangle(0,0,29.4,11.2)
        self.conc.add_box(0,3.55,0,29.4,7.1,11.2)
        for i,wall in enumerate(walls(ring)):
            wall.beam(self.stone,6.97,.31,.39)
            wall.beam(self.granite,.42,.61,.24)
            if i in (0,2):
                for u in np.linspace(2.1,20,6):
                    self.arch(wall,u,4.55,.54,1.84)
                for u in np.linspace(2.1,26.6,8):
                    self.arch(wall,u,.85,.55,2.31)
            else:
                p,q=wall.pt(0,7.1,0),wall.pt(11.2,7.1,0)
                self.conc.add_mesh(np.array([p,q,wall.pt(5.6,9.9,0)]),[0,1,2],
                                   uv=np.array([[0,0],[2,0],[1,.5]]))
                self.arch(wall,5.6,3.5,.84,2.7)
        for side in (-1,1):
            self.slope(0,30,5.96*side,0,6.95,9.88,19,84)
        self.tile.add_tube((-15,9.88,0),(15,9.88,0),.12,10)
        self.belfry()
        # Side gallery and gabled entrance over the doors.
        self.stone.add_box(-2.4,1.93,6.6,24,3.72,2.25)
        self.stone.add_box(-9.8,1.9,8.05,9.1,3.72,2.8)
        self.slope(-2.35,24.8,8.02,5.45,3.55,4.4,8,70)
        self.slope(-9.8,9.55,9.84,7.91,3,3.58,6,27)
        gallery=Wall((-5.2,7.73),(9.6,7.73))
        for u in (1.85,5.32,8.79,12.26):
            self.arch(gallery,u,1.03,.6,1.91)
        for x in (-12.7,-10.7,-8.7):
            self.arch(Wall((x-1,9.45),(x+1,9.45)),1,1,.5,1.69)
        self.glass.add_box(-6.85,1.56,9.53,2.35,2.64,.32)
        for x in (-8.05,-6.85,-5.65):
            self.copper.add_box(x,1.56,9.77,.1,2.74,.14)
        for sign in (-1,1):
            a,b=-6.85+sign*1.75,-6.85
            pts=[(a,3,10.57),(b,3.86,10.57),(b,3.86,8.6),(a,3,8.6)]
            self.tile.add_quad(*(pts if sign<0 else pts[::-1]))
            self.stone.add_tube((a,3,10.57),(b,3.86,10.57),.12,7)
            self.stone.add_box(a,1.46,10.35,.21,2.99,.21)
        self.amber.add_box(-6.85,2.93,10.32,2.82,.07,.14)
        for j in range(3):
            self.granite.add_box(-6.85,-.9-j*.055,9.95+j*.4,3.36,2.44-j*.11,.41)
        self.landscaping([(-14,11),(9,10),(13,10),(-16,-4)],.76)
        self.write("st-marys-hall","St. Mary's Hall")


def trim_cruise_path():
    """Keep the ends of the Suzhou Creek run clear of the northern tile edge."""
    path = OUT.parent / "roads/ambient-paths.json"
    if not path.exists():
        return
    region = json.loads((OUT.parent / "manifest.json").read_text())
    enu = LocalENU(region["origin"]["lon"],region["origin"]["lat"])
    edge = enu.to_xz(enu.lon0,region["bounds"][3])[1]
    data = json.loads(path.read_text())
    # The SDK's 36 m vessels have a lateral offset of up to 5 m.
    data["riverPath"] = [p for p in data["riverPath"] if p[2] > edge+26]
    if len(data["riverPath"]) < 2:
        raise ValueError("No navigable reach in the Changning extract")
    path.write_text(json.dumps(data,separators=(",",":")))


if __name__ == '__main__':
    CloudNine().build()
    StMary().build()
    trim_cruise_path()
