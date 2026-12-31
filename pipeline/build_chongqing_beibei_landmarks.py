"""Beibei's SWU campus. Plan dimensions in local metres, +Z towards each entrance.
Rotation and campus ground levels live in landmarks/registry.json.
"""
import math
import json

import numpy as np

from build_region import triangulate_polygon_xz
from gltf_util import MeshBuilder, REPO_ROOT, write_glb

ROOT = REPO_ROOT / 'asia/china/chongqing/chongqing/beibei'


def box(m, x, z, w, d, bottom, top):
    m.add_box(x, (bottom+top)/2, z, w, top-bottom, d, cap_bottom=True, uv_meter_tile=4)


def shell(m, x, z, width, depth, eave, bottom=-2.95):
    box(m, x, z, width, depth, bottom, eave)
    w, d = width/2, depth/2
    corners = [complex(x-w, z+d), complex(x+w, z+d), complex(x+w, z-d), complex(x-w, z-d)]
    return [Face(a, b) for a,b in zip(corners, corners[1:]+corners[:1])]


class Face:
    """Window and reveal coordinates relative to the outside face."""
    def __init__(self, start, end):
        self.origin = start
        self.width = abs(end-start)
        self.axis = (end-start)/self.width

    def p(self, u, v, relief=0):
        q = self.origin + self.axis*complex(u, relief)
        return (q.real, v, q.imag)

    def block(self, m, u, y, w, h, thickness, relief=0):
        m.add_box(*self.p(u, y+h/2, relief+thickness/2), w, h, thickness,
                  yaw=math.atan2(self.axis.imag, self.axis.real), cap_bottom=True, uv_meter_tile=4)

    def panel(self, m, u, y, w, h, depth=.01):
        a,b = u-w/2, u+w/2
        m.add_quad(self.p(a,y,depth),self.p(b,y,depth),self.p(b,y+h,depth),self.p(a,y+h,depth),
                   (0,h/4),(w/4,h/4),(w/4,0),(0,0))

    def course(self, m, y, h, d, lip=0):
        self.block(m, self.width/2, y, self.width+2*lip, h, d)


class Fabric:
    def __init__(self):
        self.stone=MeshBuilder('mat_stone_travertine_warm')
        self.wall=MeshBuilder('mat_concrete_architectural',base_color=(.96,.98,1,1))
        self.plinth=MeshBuilder('mat_stone_granite_plaza')
        self.glass=MeshBuilder('mat_glass_clear_structural',base_color=(.35,.57,.66,1))
        self.alu=MeshBuilder('mat_metal_anodized_silver')
        self.iron=MeshBuilder('mat_metal_anodized_silver',base_color=(.12,.14,.16,1))
        self.russet=MeshBuilder('mat_stone_granite_plaza',base_color=(.48,.105,.062,1))
        self.mint=MeshBuilder('mat_concrete_architectural',base_color=(.12,.76,.78,1))
        self.leaf=MeshBuilder('mat_foliage_canopy_lush')
        self.light=MeshBuilder('beibei_luminaires',emissive=(1,.61,.29))
        self.trim=MeshBuilder('mat_led_accent_primary',emissive=(.61,.72,.86))
        self.diode=MeshBuilder('mat_led_accent_secondary',emissive=(1,.64,.34))

    def glazing(self, f, x, y, w, h, bars=1, light=False):
        f.panel(self.glass,x,y,w,h,.022)
        for j in range(bars):
            f.block(self.iron,x+w*((j+1)/(bars+1)-.5),y,.055,h,.09,.023)
        f.block(self.iron,x,y+h*.71,w,.05,.085,.024)
        if light:
            f.panel(self.light,x,y+h*.89,w*.65,.065,.035)

    def crown(self, f, base, parapet=.6):
        f.course(self.wall,base-.2,parapet+.2,.2,.13)
        f.course(self.alu,base+parapet,.065,.29,.2)

    def service(self,x,z,y):
        box(self.iron,x,z,2.2,1.4,y,y+.15)
        box(self.alu,x,z,2,1.25,y+.15,y+1.24)
        for dx in (-.54,.54):
            self.iron.add_cylinder(x+dx,y+1.23,z,.4,.4,.08,segments=12)
            for j in range(-3,4):
                box(self.alu,x+dx,z+j*.088,.55,.025,y+1.31,y+1.34)
        for j in range(6):
            box(self.iron,x,z+.64,1.72,.04,y+.32+j*.12,y+.36+j*.12)

    def doors(self,f,c,y,span=12):
        for i in (-1,0,1):
            x=c+i*span/3
            self.glazing(f,x,y,span/3-.23,3.15,1)
            for s in (-1,1):
                f.block(self.russet,x+s*(span/6-.13),y,.095,3.2,.16,.10)
                f.block(self.alu,x+s*.09,y+.88,.035,.55,.13,.11)
            for dy in (0,2.3,3.12):
                f.block(self.russet,x,y+dy,span/3-.18,.09,.12,.07)
        for j in range(4):
            f.block(self.plinth,c,y-.17*(j+1),span+2+j*.27,.175,2.85+j*.36)
        f.block(self.iron,c,y+3.4,span+1.9,.48,3.4)
        f.block(self.diode,c,y+3.38,span+1.85,.045,.078,3.35)
        for i in range(4):
            f.block(self.stone,c+(i-1.5)*span/3,y,.55,3.4,.57,2)
            if i<3:
                f.block(self.light,c+(i-1)*span/3,y+3.32,1.4,.08,.18,1.9)

    def tree(self,x,z,y,h):
        self.russet.add_cylinder(x,y-2,z,.21,.13,h*.71+2,segments=7)
        self.leaf.add_lathe(x,z,[(.05,y+h*.41),(.19*h,y+h*.53),(.21*h,y+h*.71),
                                (.13*h,y+h*.91),(.025,y+h)],segments=12,flip_winding=False)

    def lamp(self,x,z,y):
        self.iron.add_cylinder(x,y-.48,z,.17,.08,3.8,segments=8)
        self.iron.add_tube((x-.52,y+3,z),(x+.52,y+3,z),.045)
        for dx in (-.47,.47):
            self.light.add_lathe(x+dx,z,[(.022,y+3),(.18,y+3.1),(.18,y+3.28),(.024,y+3.38)],
                                 segments=9,flip_winding=False)

    def inscription(self,face,word,x,y,size,depth,vertical=False):
        # Compact, hand-drawn stroke paths in a 10x10 square. No font assets.
        paths={
            '中':['12 92 97 17 12','50 59'],
            '心':['34 48 78 86','41 63','15 07','74 96'],
            '图':['00 90 99 09 00','31 13','32 62 54 25','23 75','45 56','36 57'],
            '书':['12 62 65','05 85 88 78','40 49','81 92'],
            '馆':['20 03','12 32 23','24 29 47','60 71','42 92 93','42 43','54 84 85 55','54 59 89 87 57'],
            '弘':['01 31 34 14 16 36 39 19','70 48 98 76'],
            '文':['40 51','02 92','23 46 89','73 56 19'],
        }
        for i,char in enumerate(word):
            u=x+(0 if vertical else size*1.52*(i-len(word)/2+.5))
            v=y-(size*1.65*i if vertical else 0)
            for path in paths[char]:
                pts=[face.p(u+(int(a)-4.5)*size/10,v+(9-int(b))*size/10,depth) for a,b in path.split()]
                self.iron.add_polyline_tube(pts,size*.039,segments=6)


def central(m):
    # Tower on the southwest corner of OSM 350242168. Projected onto its long southern edge.
    fronts=shell(m.wall,-21,35.5,50,26,61.2)
    for k,f in enumerate(fronts):
        span=42 if k%2==0 else 19.4
        left=1.2 if k==0 else f.width-span-1.2
        for i in range(15):
            y=1+4*i
            m.glazing(f,left+span/2,y,span,3.7,round(span/1.46),i%4==0)
            f.block(m.wall,left+span/2,y-.21,span+.2,.37,.68)
            # Stagger the deep reveal frames under the projecting sunshade.
            n=6 if k%2==0 else 3
            for j in range(n+1):
                u=min(left+span,left+(j+(.34 if i%2 else 0))*span/n)
                if i>8 and k==0 and u>left+span-8:
                    continue
                f.block(m.wall,u,y+.16,.37,3.63,.73)
            if k==0 and i>8:
                f.block(m.iron,left+span-4,y-.21,8,.39,.025,.69)
            if k==1:
                f.panel(m.glass,2,y+.53,1.13,2.98,.04)
        m.crown(f,61.2,.68)
        f.course(m.trim,61.75,.045,.025,.22)
    m.inscription(fronts[0],'中心图书馆',46.6,54.9,2.7,.125,True)
    for z in (22.5,48.5):
        box(m.alu,-21,z,49,.48,64.1,64.79)
        for x in np.linspace(-45,3,8):
            box(m.wall,x,z,.4,.48,61.2,64.18)
    for i in range(20):
        box(m.wall,-45.2+2.54*i,27.5,.27,10.2,64.32,64.8)
    box(m.wall,-21,32.4,49,.26,64.26,64.8)
    for x,w in [(-38,11),(-22,12),(-6,10)]:
        box(m.wall,x,38.2,w,10,61.1,63.8)
        box(m.plinth,x,38.2,w+.22,10.22,63.8,64)
    # Reading wing: complete polygon in OSM order, cut away at the tower.
    outline=[(4,49.8),(27.4,49.8),(27.6,13.9),(33.9,3.5),(37,-13.4),(34.1,-31.5),
             (27.9,-40.5),(28,-59.7),(8.6,-59.7),(8.6,-46.1),(2,-46.1),(2.1,-54),
             (-3.5,-54),(-11.7,-52.1),(-27.6,-40.3),(-32.3,-32.1),(-35.7,-17.4),
             (-29,-17.5),(-29,-7.3),(-6,-7.5),(-6,21),(4,21)]
    tris=np.array(triangulate_polygon_xz(outline))
    m.plinth.add_mesh([(x,21.8,z) for x,z in outline],tris.ravel(),uv=np.array(outline)/8)
    for i, (a,b) in enumerate(zip(outline,outline[1:]+outline[:1])):
        f=Face(complex(*a),complex(*b))
        f.panel(m.wall,f.width/2,-2.96,f.width,24.76,0)
        m.crown(f,21.8,.82)
        if i==1:
            m.doors(f,f.width*.62,1)
        if i in (6,8,9,17,20,21):
            continue
        for j in range(5):
            y=1.04+j*4.13
            if i==1 and j==0:
                continue
            m.glazing(f,f.width/2,y,f.width,3.95,round(f.width/1.4))
            f.course(m.iron,y-.16,.19,.25)
        for x in np.linspace(.08,f.width-.08,max(2,round(f.width/1.22))):
            f.block(m.alu,x,1,.097,20.58,.47)
        f.course(m.diode,21.57,.065,.1)
    # Exposed sloping skylight, warm horizontal light at the entrance.
    for x in np.arange(-3.6,17.6,1.2):
        m.glass.add_quad((x,22,14),(x,26,20),(x+1.2,26,20),(x+1.2,22,14))
        m.alu.add_tube((x,22,14),(x,26,20),.07)
    box(m.wall,7,20,22,.4,21.8,26)
    for x in (14,20):
        m.alu.add_lathe(x,-37,[(2,21.8),(2.6,22.5),(2.6,24),(2,24.6),(1,24.8)],segments=16,flip_winding=False)
        m.iron.add_cylinder(x,24.7,-37,.99,.99,.29,segments=16)
        for j in range(12):
            a=j*math.pi/6
            m.iron.add_cylinder(x+math.sin(a)*2.6,22.5,-37+math.cos(a)*2.6,.032,.032,1.5,segments=5)
    for j in range(5):
        m.service(19,-20+j*3,21.8)
    box(m.plinth,31,27,8,23,-2,1)
    for x,z in [(-42,12),(-17,3),(-33,-39),(41,2),(39,17),(38,34),(36,-41),(-7,55)]:
        m.tree(x,z,.8,7+abs(x)%5)
    for z in (15,36):
        m.lamp(34,z,1)


def hongwen(m):
    # A raised, thirteen-bay centre between lower shoulders. Old book stacks
    # are connected across two courts by a narrow perpendicular link.
    def gallery(x,z,w,d,levels,base,sides):
        height=base+levels*3.97
        faces=shell(m.stone,x,z,w,d,height)
        box(m.iron,x,z,w+.87,d+.87,height,height+.17)
        for k in sides:
            f=faces[k]
            bays=max(1,round((f.width-1.4)/2.11))
            if k==0 and x==0:
                bays=13
                m.doors(f,f.width/2,base,12.9)
            margin=(f.width-bays*2.11)/2
            for i in range(bays):
                u=margin+(i+.5)*2.11
                for j in range(levels):
                    y=base+3.97*j
                    if k==0 and x==0 and not j and abs(u-w/2)<7:
                        continue
                    m.glazing(f,u,y+.38,1.53,2.45,1,(j+i+k)%11==0)
                    for sign in (-1,1):
                        f.block(m.iron,u+.764*sign,y+.35,.074,2.59,.16,.04)
                    f.block(m.mint,u,y+2.86,1.58,1.5 if j<levels-1 else .18,.35)
                    f.block(m.wall,u-.995,y+.33,.49,3.98,.465)
                    f.block(m.alu,u,y+.31,1.6,.095,.405)
                    if j==1 and i%7==1:
                        f.block(m.wall,u,y-.56,.95,.73,.43,.4)
                        for h in range(5):
                            f.block(m.iron,u,y-.5+.114*h,.78,.04,.048,.831)
                if i==bays-1:
                    f.block(m.wall,u+.984,base,.47,height-base+.03,.46)
            f.course(m.iron,height-.1,.15,.7)
        return faces
    main=gallery(0,7.3,29,14.7,4,1.15,[0,1,3])
    gallery(-25.4,6.5,21.8,14,3,2.4,[0,2,3])
    gallery(26.6,6.8,24.2,13.5,3,.2,[0,1,2])
    gallery(1.7,-16.3,41.4,10.4,4,1.13,[1,2,3])
    gallery(1.95,-5.6,6.5,11.9,3,1.23,[1,3])
    m.inscription(main[0],'弘文图书馆',14.5,5.13,1.01,3.22)
    # Equipment, ridge and shed roofs. The raised strip and eave caps are
    # deliberately subdued in accordance with the street-facing photo.
    for i in range(6):
        m.service(-10+4*i,3,17.2)
    box(m.plinth,0,21,33,14,-2.96,.47)
    for i in range(13):
        box(m.iron,-14.4+2.4*i,21,.025,13,.47,.49)
    for z in (18,20.4,22.8,25.2,27.6):
        box(m.iron,0,z,30,.025,.472,.488)
    # Interpret the polished steel spiral as two tapered returning rolls.
    box(m.plinth,0,24,3,3,.47,.77)
    box(m.russet,0,24,1.65,1.65,.77,2.6)
    m.alu.add_lathe(-.16,24,[(.56*math.cos(a),5.64+.56*math.sin(a)) for a in np.linspace(-1.54,1.54,14)],
                    segments=20,flip_winding=False)
    for k in range(2):
        def curve(t):
            a=t*3.9+1.5*k
            radius=.2+1.03*math.sin(t*2.37)
            return (radius*math.cos(a),2.59+t*(4.58-k*1.2),24+radius*.75*math.sin(a))
        for t in np.linspace(0,1,25)[:-1]:
            m.alu.add_tube(curve(t),curve(t+1/24),.18+.16*math.sin(t*3),segments=8)
    for sign in (-1,1):
        m.lamp(8.8*sign,19,.51)
        for z in (21.4,25):
            x=10*sign
            m.leaf.add_lathe(x,z,[(.2,1),(1.27,2),(1.04,7),(.06,11.1)],segments=10,flip_winding=False)
            m.russet.add_cylinder(x,.45,z,.26,.22,1,segments=7)
        m.tree(13*sign,22,.42,9)
    for side in (main[1], main[3]):
        side.course(m.trim,16.88,.041,.68)
    main[0].course(m.diode,16.88,.041,.68)


def tin_ka_ping(m):
    def hooded(f,n,wall_y,front=False):
        step=(f.width-1.6)/n
        for i in range(n):
            x=.8+(i+.5)*step
            for j in range(7):
                if front and j<4 and abs(x-f.width/2)<5.7:
                    continue
                y=wall_y+j*4.07
                m.glazing(f,x,y+.79,1.78,1.99,1,(i+j*3)%13==0)
                for sign in (-1,1):
                    f.block(m.wall,x+.896*sign,y+.68,.095,2.27,.39)
                    f.block(m.stone,x+.996*sign,y+2.49,.135,.92,.89)
                for dy in (2.54,2.88,3.26):
                    f.block(m.wall,x,y+dy,1.98,.119,.93)
                f.block(m.plinth,x,y+.67,2,.11,.45)
        f.course(m.plinth,wall_y-.62,.92,.225)

    def entrance(f,c,scale=1):
        width=11.6*scale
        m.doors(f,c,1.35,width)
        for i in range(4):
            x=c+(i-1.5)*width/3
            f.block(m.russet,x,1.28,.89,12.4,1.21,2.48)
            f.block(m.iron,x,1.22,1.18,.66,1.49,2.36)
            f.block(m.mint,x,12.7,.64,11.4,1.22,2.46)
            f.block(m.alu,x,12.72,.065,11.2,.08,3.68)
            m.mint.add_tube(f.p(x,10.8,2.82),f.p(x,13.2,3.4),.32,segments=6)
            f.block(m.trim,x,12.99,.04,10.49,.06,3.76)
        for i in (-1,0,1):
            x=c+i*width/3
            for j in range(4):
                m.glazing(f,x,5.11+j*3.98,width/3-.14,3.57,3)
        f.block(m.stone,c,20.81,width+.9,.54,2.2)
        f.block(m.diode,c,20.67,width+.7,.09,.08,2.1)

    # Twin return wings frame a three-storey-high loggia. Roof bands are
    # inset beneath turquoise overhangs. The higher centre remains open.
    for x,z,w,d in [(-1.15,21.15,39.3,17.3),(-.29,-22.35,36.1,17.41)]:
        sides=shell(m.wall,x,z,w,d,30)
        for i,f in enumerate(sides):
            if (z>0 and i==2) or (z<0 and i==0):
                continue
            if i==1:
                hooded(f,5,1.2)
            elif i==3:
                hooded(f,5,2.15)
            else:
                hooded(f,11,1.46)
            m.crown(f,29.98)
        upper=shell(m.mint,x,z,w-1.4,d-1.3,34.5,29.92)
        for f in upper:
            for j in range(3):
                f.panel(m.glass,f.width/2,30.5+j*1.17,f.width-.9,.66)
                for i in range(1, round(f.width/3)):
                    f.block(m.mint,i*3,30.5+j*1.17,.17,.69,.23)
            f.course(m.trim,34.28,.04,.54)
        box(m.mint,x,z,w+.65,d+.43,34.47,35.13)
        box(m.plinth,x,z,w+.4,d+.22,35.13,35.28)
        for side in (-1,1):
            box(m.alu,x,z+side*(d/2-.21),w-.29,.062,35.53,35.6)
            for px in np.linspace(-w/2+.43,w/2-.43,11):
                box(m.alu,x+px,z+side*(d/2-.21),.06,.06,35.26,35.58)
        for k in range(4):
            m.service(x-5.4+k*3,z,35.3)
    central_faces=shell(m.stone,2.22,-.56,15.2,26.53,30.1)
    hooded(central_faces[1],8,1.46,True)
    entrance(central_faces[1],13.265)
    hooded(central_faces[3],8,1.7)
    for z in range(-11,12,4):
        for x in (8.5,-2.95):
            box(m.alu,x,z,.45,.45,30,34.8)
    box(m.mint,2.21,-.56,15,26.81,34.65,35.44)
    f=Face(20+12j,20-12j)
    f.block(m.plinth,12,-2.9,23,3.57,7.6,-8)
    f.block(m.plinth,12,-2.9,22,3.2,5.8,-.4)
    for i in range(2):
        m.lamp(20,(-1)**i*8.22,.78)
        m.tree(24,(-1)**i*11.46,.29,8.5)
        m.tree(22,(-1)**i*24,.15,7.9)


def build_landmarks(directory=ROOT):
    path=directory/'landmarks/registry.json'
    registry=json.loads(path.read_text(encoding='utf-8'))
    functions={'swu-central-library':central,'swu-hongwen-library':hongwen,
               'tin-ka-ping-education-college':tin_ka_ping}
    for lm in registry['landmarks']:
        model=Fabric()
        functions[lm['id']](model)
        mats=[m for m in vars(model).values() if m.vertex_count]
        stats=write_glb(directory/lm['file'], mats, scene_name=lm['id'])
        print(lm['id'],stats)
        lm['stats']=stats
    path.write_text(json.dumps(registry,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    build_landmarks()
