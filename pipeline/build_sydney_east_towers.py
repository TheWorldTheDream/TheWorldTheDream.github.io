#!/usr/bin/env python3
"""Three individually shaped eastern Sydney towers. Run from the repository root.

python pipeline/build_sydney_east_towers.py --all
Requires NumPy and Shapely 2. The three district ZIPs and terrain rasters are
the original frozen Sydney inputs. No reference photograph is embedded.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys
import zipfile

import numpy as np
import shapely as sh

from build_region import LocalENU, RasterGrid, triangulate_polygon_xz
from build_sydney_kirribilli import (
    AUTH, Face, PI, box, material, photo, read, route, run, save,
)
from gltf_util import MeshBuilder, write_glb

CITY = Path('oceania/australia/new-south-wales/sydney')
RAW = Path('raw-sources/sydney')
GEN = 'pipeline/build_sydney_east_towers.py'


class Tower:
    def __init__(self):
        self.render = material('mat_concrete_architectural', (1, .985, .965))
        self.stone = material('mat_stone_travertine_warm', (1, .87, .695))
        self.base = material('mat_stone_granite_plaza', (.46, .46, .45))
        self.trim = material('mat_metal_anodized_silver', (.92, .95, .98), metallic=.13)
        self.bronze = material('mat_metal_anodized_silver', (.24, .19, .17), metallic=.34)
        self.dark = material('mat_metal_anodized_silver', (.07, .09, .12), metallic=.25)
        self.gold = material('mat_metal_anodized_silver', (1, .71, .32), metallic=.55)
        self.glass = material('mat_glass_clear_structural', (.25, .39, .52), metallic=.5)
        self.rail = material('mat_glass_clear_structural', (.42, .6, .65), metallic=.3,
                             double_sided=True)
        self.warm = MeshBuilder('mat_window_warm',base_color=(.23,.34,.45,1),
                                metallic=.4,roughness=.3,emissive=(.19,.105,.034))
        self.lamp = MeshBuilder('mat_led_accent_secondary',base_color=(1,.74,.38,1),
                                metallic=0,roughness=.6,emissive=(1,.59,.18))
        self.leaf = material('mat_foliage_canopy_lush', (.28,.49,.255))

    def pane(self, i, floor):
        code=(i+17)*73856093^(floor+71)*19349663
        return self.warm if (code^(code>>9))%100<19 else self.glass

    def write(self, path):
        slots=[v for v in vars(self).values() if v.vertex_count]
        stat=write_glb(path,slots,scene_name=path.stem)
        print(path.stem,stat['triangles'],'triangles',stat['bytes'],'bytes',
              stat['primitives'],'primitives',flush=True)
        assert 25_000<=stat['triangles']<=160_000 and stat['bytes']<=8_000_000
        assert stat['primitives']<=16
        return round(max(float(np.vstack(v.positions)[:,1].max())for v in slots),3)


def edges(ring):
    return zip(ring, np.roll(ring, -1, axis=0))


def facade(s,a,b):
    x,z=(a+b)*.5
    return Face(s,x,z,math.atan2(*(b-a)[::-1])),math.dist(a,b)


def panel(f, m, u, y, d, width, height):
    x0,x1=u-width/2,u+width/2
    y0,y1=y-height/2,y+height/2
    m.add_quad(f.p(x0,y0,d), f.p(x1,y0,d), f.p(x1,y1,d), f.p(x0,y1,d))


def surround(m, pts, y0, y1):
    for a,b in edges(pts):
        length=math.dist(a,b)/3
        m.add_quad((a[0],y0,a[1]),(b[0],y0,b[1]),(b[0],y1,b[1]),(a[0],y1,a[1]),
                   (0,0),(length,0),(length,(y1-y0)/3),(0,(y1-y0)/3))


def cap(m, pts, y, bottom=False):
    tris=np.array(triangulate_polygon_xz(pts))
    pos=np.column_stack((pts[:,0],np.full(len(pts),y),pts[:,1]))
    m.add_mesh(pos,tris[:,::-1] if bottom else tris,uv=pts/4)


def prism(m, pts, y0, y1, base=False):
    surround(m,pts,y0,y1)
    cap(m,pts,y1)
    if base:
        cap(m,pts,y0,True)


def arcade(s, ring, low, high, finish, dark=False):
    for i,(a,b) in enumerate(edges(ring)):
        f,w=facade(s,a,b)
        n=max(1,round(w/4))
        bay=w/n
        for j in range(n):
            u=-w/2+bay*(j+.5)
            panel(f,s.pane(i*7+j,0),u,(low+high)/2,0,bay,high-low)
            f.box(finish,u-bay/2,(low+high)/2,.21,.4,high-low,.62)
            f.box(s.dark,u,(low+high)/2,.025,.12,high-low,.11)
            f.box(s.dark,u,low+(high-low)*.63,.065,bay,.135,.15)
            f.box(s.lamp,u,high-.22,.15,bay*.54,.07,.095)
        f.box(finish,0,high-.08,.29,w+.12,.32,.85)
        if dark:
            f.box(s.dark,0,low+(high-low)*.66,.95,w,.16,2.24)


def twin_frame(f,u,mid,w,h,idx,group):
    """Deep paired windows with a rounded inner aperture and an exposed bronze return."""
    s=f.s
    def ring(t,r,d):
        out=[]
        for quadrant in range(4):
            x=(1 if quadrant in (0,3) else -1)*(w/2-t-r)
            y=(1 if quadrant<2 else -1)*(h/2-t-r)
            for k in range(4):
                a=(quadrant+k/3)*PI*.5
                out.append(f.p(u+x+r*math.cos(a),mid+y+r*math.sin(a),d))
        return np.array(out+[out[0]])
    outer=ring(0,.025,.095)
    inner=ring(.21,.59,.26)
    back=ring(.22,.54,-.19)
    s.bronze.add_grid_surface(np.stack((outer,inner)),flip_winding=True)
    s.dark.add_grid_surface(np.stack((inner,back)),flip_winding=True)
    for sign in (-1,1):
        panel(f,s.pane(idx,2*group+sign),u,mid+sign*h*.25,-.185,w,h*.5)
    panel(f,s.dark,u,mid,-.165,w-.38,.94)
    for v in (-1,1):
        f.box(s.bronze,u+v*w*.15,mid,-.114,.065,h-.4,.13)
    f.box(s.dark,u,mid,-.086,w-.37,.115,.14)
    panel(f,s.trim,u-w*.5,mid,.115,.058,h)


def williams(s, rings, y0):
    # Use the OSM 27-level wing to derive the true street rotation and depth.
    body=rings[547836217]
    angle=math.atan2(*(body[1]-body[0])[::-1])
    def aligned(pts):
        rot=np.array([[math.cos(angle),-math.sin(angle)],[math.sin(angle),math.cos(angle)]])
        return pts@rot
    def rectangle(pts):
        x0,z0=pts.min(axis=0)
        x1,z1=pts.max(axis=0)
        return np.array([[x0,z1],[x1,z1],[x1,z0],[x0,z0]])
    main=rectangle(aligned(body))
    panel_wing=rectangle(aligned(rings[387790592])[[0,1,7,8]])
    prism(s.base,main,y0,.75,True)
    arcade(s,main,.75,8.3,s.render)
    prism(s.render,main,8.3,9.65)
    # 24 office levels in pairs above a double-height arcade and a shorter sill floor.
    for i,(a,b) in enumerate(edges(main)):
        f,w=facade(s,a,b)
        for j in range(9):
            u=(j-4)*w/9
            panel(f,s.dark,u,10.68,-.04,w/9,2.06)
            panel(f,s.glass,u,10.68,.01,w/9-.48,1.76)
            for k in range(12):
                twin_frame(f,u,11.71+(k+.5)*7.47,w/9,7.47,i*9+j,k)
            f.box(s.trim,u-w/18,55.57,.18,.085,91.95,.18)
            f.box(s.dark,u,101.78,.01,.102,1.84,.14)
        f.box(s.trim,0,101.82,.05,w+.22,.94,.51)
        f.box(s.trim,0,102.8,-.055,w+.09,.08,.09)
        if i==0:
            f.box(s.render,0,8.89,.56,w+1,1.59,1.27)
            for col in range(9):
                f.box(s.lamp,(col-4)*w/9,8.081,.91,1.23,.062,.15)
            # Three dimensional brass street numerals above the colonnade.
            f.box(s.gold,-.94,8.87,1.26,.071,.83,.09)
            f.rod(s.gold,(-1.15,9.2,1.26),(-.94,9.25,1.26),.046,8)
            for o in (-.37,.415):
                pts=[f.p(o+.423*math.cos(k*PI/12),8.87+.445*math.sin(k*PI/12),1.28)
                     for k in range(25)]
                s.gold.add_polyline_tube(pts,.042,6)
    prism(s.dark,main,101.37,101.58)
    box(s.base,10.7,.2,12,11,101.58,103.)
    # The shorter western façade has a comb of metal half-round sunshades
    # above every level. These are distinct from the deep paired apertures.
    prism(s.base,panel_wing,y0,.6,True)
    arcade(s,panel_wing,.6,8.3,s.render)
    prism(s.render,panel_wing,8.3,9.65)
    for i,(a,b) in enumerate(edges(panel_wing)):
        if i==1:
            continue
        f,w=facade(s,a,b)
        n=10 if i in (0,2) else 7
        for j in range(n):
            u=(j+.5)*w/n-w*.5
            for k in range(17):
                btm=9.65+k*3.41
                panel(f,s.pane(i*11+j,k),u,btm+1.705,-.03,w/n,3.41)
                f.box(s.bronze,u,btm+1.705,.03,.06,3.41,.11)
                f.box(s.dark,u,btm+.34,.09,w/n,.68,.26)
                def lip(theta,y):
                    return f.p(u+w*.497/n*math.cos(theta),y,.125+.99*math.sin(theta))
                hood=np.array([[lip(jj*PI/7,yy)for jj in range(8)]
                               for yy in (btm+3.21,btm+3.41)])
                s.bronze.add_grid_surface(hood)
                s.dark.add_mesh(hood[0],[(0,kk,kk+1)for kk in range(1,7)])
                s.trim.add_mesh(hood[1],[(0,kk+1,kk)for kk in range(1,7)])
            f.box(s.trim,u-w/(2*n),39.5,.14,.14,59.7,.32)
    prism(s.dark,panel_wing,67.5,67.94)
    rot=np.array([[math.cos(angle),0,math.sin(angle)],[0,1,0],[-math.sin(angle),0,math.cos(angle)]])
    for m in vars(s).values():
        m.positions=[(p@rot).astype(np.float32) for p in m.positions]
        m.normals=[(n@rot).astype(np.float32) for n in m.normals]


def horizon(s,rings,y0):
    """Seidler's curved balconies move across the face on successive levels."""
    outline=rings[232516678]
    assert len(outline)==54
    # Keep all 45 survey vertices along the three north-west scallops and
    # subdivide the longer rear segments for ribbon windows.
    points=[]
    spans=[]
    for i,(a,b) in enumerate(edges(outline)):
        n=max(1,math.ceil(math.dist(a,b)/2.17))
        for j in range(n):
            points.append(a+(b-a)*j/n)
            spans.append(i+j/n)
    pts=np.array(points)
    k=np.array(spans)
    # The OSM outline follows one balcony edge. Use a smoothed inset for the
    # private walls. Shift the crescents every second storey between fixed fins.
    smooth=pts.copy()
    for _ in range(18):
        smooth=np.where((k[:,None]>=9),.5*smooth+.25*(np.roll(smooth,1,0)+np.roll(smooth,-1,0)),pts)
    front=k>=9
    closed=smooth*np.where(front,.797,.922)[:,None]
    prism(s.base,closed,y0,1.15,True)
    arcade(s,closed,1.15,5.86,s.render)
    floor_h=(137.1-5.86)/42
    divisions=np.array([9,15,22,29,35,41,47,54])
    phase=np.interp(k,divisions,np.arange(len(divisions))*PI)
    fins=[i for i,v in enumerate(k) if v in divisions[:-1] or v in (0,3,6)]
    for i in fins:
        a=closed[i]
        v=smooth[i]*1.03-a
        w=math.hypot(*v)
        mid=a+v*.5
        s.render.add_box(mid[0],65.78,mid[1],w+.32,119.84,.28,
                         yaw=math.atan2(v[1],v[0]),cap_bottom=True)
    for floor in range(42):
        y=5.86+floor*floor_h
        upper=floor>=38
        private=closed*(.96 if upper else 1.)
        wave=np.sin(phase)*(-1)**floor
        wave=np.where(front,wave,0)
        if upper:
            outer=pts*.945
        elif floor<4:
            outer=pts*.975
        else:
            outer=smooth*(1.+.158*wave)[:,None]
        # Each balcony has a continuous curved soffit, a white exposed edge
        # and a distinct dark blue balustrade above. The rear has broad bands.
        layers=[(private,y),(outer,y),(outer,y+.575),(private,y+.575)]
        for (p,low),(q,high) in zip(layers,layers[1:]):
            x=np.vstack((p,p[0]))
            z=np.vstack((q,q[0]))
            ring1=np.column_stack((x[:,0],np.full(len(x),low),x[:,1]))
            ring2=np.column_stack((z[:,0],np.full(len(z),high),z[:,1]))
            s.render.add_grid_surface(np.stack((ring1,ring2)),u_scale=31,v_scale=.35,flip_winding=True)
        surround(s.rail,outer*.996,y+.575,y+1.23)
        surround(s.trim,outer*.998,y+1.23,y+1.297)
        for j,(a,b) in enumerate(edges(private)):
            f,w=facade(s,a,b)
            blind=front[j] and ((j+2*(floor%2))%11<3) and not upper
            height=.685 if front[j] else 1.54
            panel(f,s.render,0,y+height/2,0,w,height)
            panel(f,s.render if blind else s.pane(j//3,floor),0,
                  y+(height+floor_h)*.5,0,w,floor_h-height)
            if j%3==0:
                f.box(s.dark,-w*.5,y+(height+floor_h)*.5,.015,.06,floor_h-height,.08)
            if j%4==0:
                a1=outer[j]*.994
                s.trim.add_box(a1[0],y+.926,a1[1],.047,.72,.047)
    # A double swept cornice overhangs the last stepped-back residential floors.
    prism(s.render,pts*1.017,137.1,137.82,True)
    prism(s.dark,pts*.996,137.82,138.23)
    prism(s.render,pts*1.008,138.23,138.84)
    prism(s.render,smooth*.725,138.84,140.15)
    s.render.add_lathe(2.,2.,[(7.7,140.15),(7.67,143.47),(7.49,144.),(.001,144.)],44,1.35,.88)
    for i in range(9):
        a=i*PI/4.5
        s.dark.add_box(2+9*math.cos(a),141.05,2+7*math.sin(a),1.,1.8,.6,yaw=a)


def elan_bays(s, ring, first, count):
    # Tan piers, alternating glazed bedroom windows and projecting balcony bays.
    for i,(a,b) in enumerate(edges(ring)):
        f,w=facade(s,a,b)
        north=max(a[1],b[1])<-14.5 and min(a[0],b[0])>-23.5
        n=max(1,round(w/3.7))
        bay=w/n
        for j in range(n):
            u=(j+.5)*bay-w*.5
            balcony=north or (n>1 and (j==n//2 or (n>=4 and j==n-1)))
            base=7.95+first*3.23
            depth=.87 if balcony else .31
            if not north:
                f.box(s.stone,u-bay/2,base+count*1.615,.20,min(bay*.26,.82),
                      count*3.23,.74)
            for k in range(first,first+count):
                y=7.95+k*3.23
                if bay<1.6 and not north:
                    panel(f,s.stone,u,y+1.615,.025,bay,3.23)
                elif balcony:
                    panel(f,s.pane(i+j,k),u,y+1.615,-.19,bay,3.23)
                    f.box(s.stone,u,y+.115,depth*.5-.1,bay,.23,depth+.36)
                    f.box(s.trim,u,y+1.18,depth-.03,bay,.087,.08)
                    f.box(s.trim,u,y+.68,depth-.03,.063,1.,.065)
                    panel(f,s.rail,u,y+.67,depth-.08,bay,.94)
                    panel(f,s.dark,u,y+1.68,-.15,.11,3.)
                else:
                    panel(f,s.stone,u,y+.402,.104,bay,.809)
                    panel(f,s.stone,u,y+2.85,.104,bay,.76)
                    f.box(s.stone,u,y+2.471,.054,bay,.067,.19)
                    panel(f,s.pane(i+j,k),u,y+1.636,-.025,bay,1.72)
                    f.box(s.trim,u,y+1.636,.03,.071,1.68,.08)
                    panel(f,s.trim,u,y+1.36,.045,bay,.08)
                    f.box(s.trim,u,y+.819,.155,bay,.087,.29)


def elan(s,rings,y0):
    # These are the real connected wing traces, including a 15-storey sliver
    # tagged building=* instead of building:part. It shares the north walls.
    def united(*ids):
        polygon=sh.unary_union([sh.Polygon(rings[i]) for i in ids]).simplify(.08)
        if polygon.geom_type!='Polygon':
            raise ValueError('Unexpected Elan tower topology')
        ring=np.array(polygon.exterior.coords[:-1])
        return ring[::-1] if polygon.exterior.is_ccw else ring
    podium=rings[537572662]
    core=(579774272,579774273,579774274)
    low=united(*core,579774269,579774270,579774271)
    high=united(*core)
    prism(s.base,podium,y0,.74,True)
    arcade(s,podium,.74,7.16,s.base,True)
    prism(s.stone,podium,7.16,7.95)
    elan_bays(s,low,0,13)
    prism(s.stone,low,49.58,49.94)
    elan_bays(s,high,13,23)
    prism(s.stone,high,123.95,125.13)
    crown=rings[579774274]
    prism(s.base,crown,125.13,127.14)
    prism(s.stone,crown,127.14,127.95)
    # The oval metal hood is traced from the 42-level OSM top part.
    oval=rings[579774272]
    center=np.array([-30.4,-10.61])
    dome=[]
    for v in np.linspace(0.,PI*.499,13):
        ring=center+(oval-center)*math.cos(v)
        dome.append([(x,124.98+10.39*math.sin(v),z)for x,z in np.vstack((ring,ring[0]))])
    s.trim.add_grid_surface(np.array(dome),flip_winding=True)
    for j in range(0,len(oval),2):
        s.base.add_polyline_tube([p[j]for p in dome],.043,5)
    # Lattice aerial, paired dishes and stacked antenna brackets.
    x,z=-36.27,-14.54
    for j in range(3):
        a=j*PI*2/3
        b=a+PI*2/3
        x1,z1=x+.54*math.cos(a),z+.54*math.sin(a)
        x2,z2=x+.54*math.cos(b),z+.54*math.sin(b)
        s.dark.add_cylinder(x1,124.85,z1,.077,.051,13.26,7)
        for k in range(12):
            s.trim.add_tube((x1,125.+k,z1),(x2,125.96+k,z2),.056,5)
            if k in (3,5,9):
                s.trim.add_sphere(x1+.43*math.cos(a),125+k,z1+.43*math.sin(a),.32,.34,.19,5,7)
    s.trim.add_cylinder(x,135.7,z,.175,.108,3.24,8)
    s.lamp.add_sphere(x,138.9,z,.094,.1,.094,5,8)
    # The end of the west concourse carries a barrel-vaulted glass canopy.
    f,w=facade(s,podium[-1],podium[0])
    vault=[]
    for depth in (-8.,.25):
        arc=[f.p(.475*w*math.cos(t),8.19+2.21*math.sin(t),depth)
             for t in np.linspace(0,PI,21)]
        vault.append(arc)
    s.rail.add_grid_surface(np.array(vault),flip_winding=True)
    for j,depth in enumerate(np.linspace(-8.,.25,5)):
        arc=[f.p(.475*w*math.cos(t),8.19+2.21*math.sin(t),depth)
             for t in np.linspace(0,PI,21)]
        s.dark.add_polyline_tube(arc,.105,6)
        if j==4:
            for i in (3,7,10,13,17):
                s.dark.add_tube(f.p(0,8.02,depth),arc[i],.067,6)
    f.box(s.dark,0,7.86,.21,w*.974,.73,.42)
    for i in range(0,21,4):
        s.dark.add_tube(vault[0][i],vault[1][i],.05,6)
    f.box(s.stone,0,(.83+y0)/2,.4,w+.33,.83-y0,.89)
    for j in range(11):
        top=.83-.17*j
        f.box(s.stone,0,(top+y0)/2,1.+.326*j,w+.33,top-y0,.327)


def street_trees(s,rank,enu,ground,anchor):
    """Small groups beside the photographed footpaths. Heights and locations estimated."""
    sites={
        123:[(-30.,12.,7.),(-22.,14.,7.8),(-11.,16.,6.2),(21.,27.,6.75)],
        47:[(-20.,-13.,9.),(-22.,-3.,7.),(-23.,8.,7.4),(-14.,-34.,10.),
            (-1.,-31.,8.),(7.,-35.,10.),(19.,-25.,7.3),(24.,-14.,9.),(22.,-.5,8.3)],
        54:[(-41.,-25.,6.7),(-32.,-31.,6.6),(-19.,-26.,7.),(-10.,-23.,7.1),(-43.,7.,5.3)]
    }
    for i,(x,z,h) in enumerate(sites[rank]):
        y=ground.sample(enu.lon0+x/enu.m_per_lon,enu.lat0-z/enu.m_per_lat)-anchor
        s.bronze.add_cylinder(x,y-.6,z,.182,.102,h*.61+.6,8)
        for j in range(9):
            a=i+2.4*j
            r=h*(.211-j*.013)
            dx,dz=r*math.cos(a),r*math.sin(a)
            top=y+h*(.587+j*.036)
            s.bronze.add_tube((x,y+h*(.293+.03*j),z),(x+dx,top,z+dz),.063,6)
            s.leaf.add_sphere(x+dx,top,z+dz,.168*h,.15*h,.18*h,5,7)
            s.leaf.add_sphere(x+dx*.56,top+.069*h,z+dz*.56,.142*h,.121*h,.14*h,4,6)


PHOTOS={
    'west10':photo(
        'https://www.colliers.com.au/en-au/properties/cost-effective-fitted-offices-with-harbour-views/aus-100-william-street-woolloomooloo-nsw-2011/aus66027342',
        'Colliers Australia, photographer uncredited', 'Street corner with both wings',
        'A tall square tower rises above the pale street arcade. The lower wing on the left has its own scalloped profile.',
        image='https://listingsprod.blob.core.windows.net/ourlistings-aus/d4e2715c-5c4e-4e50-a274-d48773960cc2/1971766b-9d93-49f6-8294-bca299b2b0e7-672-404'),
    'west3':photo(
        'https://www.prospergroup.com.au/tenant-representation-portfolio',
        'Prosper Group, photographer uncredited', 'Looking up from William Street',
        'Paired storeys share rounded corners. Three panes span each bay, with a dark band at intermediate floor level and gold street numerals on the canopy.',
        image='https://www.prospergroup.com.au/imagecache/fitwithin/960x960/_files/screenshot-2026-02-03-at-12.34.30-pm.png'),
    'west0':photo(
        'https://australien.diplo.de/au-en/ueber-uns/consulate-general-sydn',
        'German Consulate General Sydney, photographer uncredited', 'Low angle view of office façade',
        'Nine larger bays across the main frontage sit next to a narrow sequence of strongly projecting shade hoods on the lower western wing.',
        image='https://australien.diplo.de/resource/blob/2077600/c4b8aee6f90edec829f361377d1b25d1/gk-william-street-data.jpg'),
    'horizon1':photo(
        'https://www.skyscrapercenter.com/pdf/building/4200',
        'Antony Wood / CTBUH', 'Street-level upward view',
        'Balconies project alternately around thin white fins. White slab edges carry a dark glass balustrade. Upper windows form a continuous band below the undulating roof.',
        image='https://images.skyscrapercenter.com/building/horizon_viewup1_aw.jpg'),
    'horizon4':photo(
        'https://www.realestatesource.com.au/packers-sell-landmark-sydney-penthouse/',
        'Realestatesource, photographer uncredited', 'Elevated oblique view at sunset',
        'The rear steps in and out around curved corners. Horizontal strips of glazing run below the broad pale parapet and rounded penthouse enclosure.',
        image='https://www.realestatesource.com.au/wp-content/uploads/2024/10/Horizon-penthouse-exterior.jpg'),
    'elan8':photo(
        'https://sydney-city.blogspot.com/2012/08/kings-cross-elan.html',
        'Sydney City and Suburbs, photographer unconfirmed', 'Upper west façade and crown',
        'The top of the tower steps below an oval silver hood. A slender aerial supports an array of dishes above the uppermost balconies.',
        image='https://3.bp.blogspot.com/-xBhRGGH-53A/UCO0tmJeJVI/AAAAAAAALsE/ztXmAw_EhFs/w1200-h630-p-k-no-nu/Kings%2BCross%2Btower.JPG'),
    'elan4':photo(
        'https://www.rwebay.com.au/2387923/apartment-for-sale-darlinghurst-nsw/',
        'Ray White Elizabeth Bay, photographer uncredited', 'Full height from the west concourse',
        'Above the stairs a glazed barrel roof marks the entrance. Recessed balconies and paired windows alternate on the tower. The lower wing ends at a setback.',
        image='https://img.agentaccount.com/6bc254e2d2cd0bf820bc53452a57c7156834e689'),
    'elan0':photo(
        'https://www.realestate.com.au/sold/property-apartment-nsw-darlinghurst-142710648',
        'Realestate.com.au, listing photographer uncredited', 'Street entrance on Kings Cross Road',
        'Thin metal canopies project over a dark stone entrance with pale piers and recessed glazing.',
        image='https://i2.au.reastatic.net/800x600/d0c7f1811185c44111ae3cfa3b31548b943b0781da6e327c7c6c1ce221be9989/image.jpg'),
}

BLOCKS={
    'darlinghurst-west': dict(
        key='westfield-towers', model=williams, name='威廉街100号', title='威廉街西段',
        en='William Street West', angle=19, photos=['west10','west3','west0'],
        roads=('William Street','Robinson Street'),
        cn='主楼深色圆角窗框跨越两层，西翼层层挑出弧形遮阳板，沿街入口饰有金色门牌。',
        desc='A nine-bay frame wraps paired office levels. The lower western wing has single-storey curved sunshades. Brass numerals mark the pale arcade on William Street.',
        note='The OSM main part has 27 floors. The parent tag of 25 is superseded by the main part and CTBUH. The western wing height of 67.94 m and the short level above the arcade are estimates from the relative heights seen in the street views.',
        structure='Exposed arcade, deep rounded metal frames and recessed office glazing. The internal load path is not surveyed.'),
    'darlinghurst-horizon':dict(
        key='horizon-apartments', model=horizon, name='地平线公寓', title='福布斯街地平线公寓',
        en='Forbes Street · Horizon', angle=-134, photos=['horizon1','horizon4'],
        roads=('Forbes Street','Clapton Place'),
        cn='哈里·赛德勒设计的波浪形阳台逐层错开，浅色竖肋穿过楼板，屋顶收成曲线挑檐。',
        desc='Harry Seidler’s alternating crescent balconies sweep between vertical fins. Broad white bands wrap the rear and a projecting cornice shelters the top apartments.',
        note='The 54-point OSM outline fixes the balcony envelope. The alternate offsets, rail spacing, last four floors and swept roof are fitted to the two cited exterior views. Their exact profiles are estimates.',
        structure='Concrete floor plates with projecting curvilinear balconies and glazed balustrades.',
        refs=['https://seidler.net.au/?id=12','https://thehorizonsydney.com/features/']),
    'kings-cross-elan':dict(
        key='elan-apartments', model=elan, name='伊兰公寓', title='国王十字路口伊兰公寓',
        en='Kings Cross · The Elan', angle=-136, photos=['elan4','elan8','elan0'],
        roads=('Kings Cross Road','Royston Street'),
        cn='浅褐色塔楼临街处有拱形玻璃雨棚。北面弧形阳台与西侧的成对窗扇相接，银色椭圆塔冠旁立有天线。',
        desc='Long curved balconies meet paired windows under a rounded metal crown and lattice aerial. A glazed barrel vault spans the western concourse.',
        note='The parent describes the two-level podium. Five OSM parts at 15, 38, 40 and 42 levels describe different upper profiles. A separate 53 m² attached 15-storey sliver, way/579774271, has shared walls with those wings. It is included in the high-detail shell and remains a source footprint. CTBUH supplies the 38 occupied floors. The metal hood and aerial fit within the 139 m visual envelope. A separate surveyed antenna-tip height was not available.',
        structure='Stepped residential slabs, balcony stacks and a metal barrel canopy. Internal framing has not been independently surveyed.',
        refs=['https://www.openstreetmap.org/way/579774271']),
}


def prepare(slug, details, build_all):
    raw=RAW/slug
    root=CITY/slug
    ref=root/'building/references'
    src=raw/f'osm/{slug}.zip'
    inventory=read(raw/'osm/inventory.json')
    raster=read(RAW/'planning/raster-summary-extensions.json')
    tall=read(raw/'osm/tall.json')['buildings']
    assert len(tall)==1 and tall[0]['district']==slug
    t=tall[0]
    key=details['key']
    lon,lat=t['parent']
    enu=LocalENU(lon,lat)
    ground=RasterGrid(read(raw/'raster/ground.json'))
    anchor=round(ground.sample(lon,lat),3)
    with zipfile.ZipFile(src) as z:
        buildings=json.loads(z.read(f'{slug}/building.geojson'))['features']
        roads=json.loads(z.read(f'{slug}/road.geojson'))['features']
    parts=read(raw/'osm/building-parts.geojson')['features']
    polygons={int(f['properties']['uid'].split('/')[1]):f['geometry']['coordinates'][0][:-1]
              for f in buildings+parts}
    rings={k:np.array([enu.to_xz(*x) for x in ring]) for k,ring in polygons.items()}
    oid=int(t['uid'].split('/')[1])
    perimeter=[ground.sample(*xy) for xy in polygons[oid]]
    foundation=round(min(perimeter)-anchor-2.7,3)
    radius=math.ceil(max(math.hypot(*p)for p in rings[oid]))+5
    replaced=[oid]+([579774271]if slug=='kings-cross-elan'else [])
    s=Tower()
    details['model'](s,rings,foundation)
    street_trees(s,t['rank'],enu,ground,anchor)
    (root/'landmarks').mkdir(exist_ok=True, parents=True)
    h=s.write(root/f'landmarks/{key}.glb')
    assert abs(h-t['heightM'])<.01
    yaw=details['angle']
    flon,flat=t['referencePoint']
    focus_alt=round(anchor+h*.5,3)
    def street(name):
        segments=[(a,b)for f in roads if f['properties'].get('name')==name
                  for a,b in zip(f['geometry']['coordinates'],f['geometry']['coordinates'][1:])]
        a,b=max(segments,key=lambda ab:math.dist(*ab))
        return route(ground,name,a,b)
    dist=h*1.72
    pitch=26.
    offset=dist*math.cos(math.radians(pitch))
    overview=dict(name=details['title'], headingDeg=-yaw%360, pitchDeg=-pitch, distanceM=round(dist,2),
        lon=round(flon+offset*math.sin(math.radians(yaw))/enu.m_per_lon,8),
        lat=round(flat-offset*math.cos(math.radians(yaw))/enu.m_per_lat,8),
        altM=round(focus_alt+dist*math.sin(math.radians(pitch)),3))
    west,south,east,north=inventory['bounds']
    cfg=dict(schemaVersion='theworld.region/v1',id=str(root),adcode='17200',
        name='悉尼 · '+details['title'],nameEn='Sydney · '+details['en'],
        description=details['cn'],descriptionEn=details['desc'],
        origin=dict(lon=round((west+east)/2,7),lat=round((south+north)/2,7),altM=0.),
        coordinateSystem=raster['coordinateSystem'],bounds=inventory['bounds'],waterLevelM=.03,
        minimumBuildingAreaM2=.1,lighting=dict(glassGain=.12,facadeGain=.53,roadGain=.22),
        spawnPoints=dict(overview=overview,drive=street(details['roads'][0]),walk=street(details['roads'][1]),
            drone=route(ground,'塔顶上空航段',(west+.00009,south+.0001),(east-.00009,north-.0001),round(anchor+h+31,2),-39)),
        attribution=[*inventory['sources'],*raster['sourceCredits'],
            dict(name=AUTH,license='CC-BY-4.0',url='https://creativecommons.org/licenses/by/4.0/',
                 notes='Original architectural geometry. Cited photographs are reference-only and are not distributed.')])
    save(raw/'region-config.json',cfg)
    if not (root/'manifest.json').exists():
        save(root/'manifest.json',cfg)
    lm=dict(id=key,name=details['name'],nameEn=t['name'],category='office' if t['rank']==123 else 'residential',
            file=f'landmarks/{key}.glb',lon=lon,lat=lat,baseAltM=anchor,
            yawDeg=0,scale=1.,cutoutRadiusM=0,replacesOsmIds=replaced,countsTowardBuildingCoverage=True,
            heightM=h,extentRadiusM=radius,tallBuildingRank=t['rank'],focusYawDeg=yaw,
            focusPitchDeg=9.,focusDistanceM=round(h*1.47,2),focusAltM=focus_alt,focusLon=flon,focusLat=flat,
            description=details['cn'],descriptionEn=details['desc'],author=AUTH,generator=GEN,license='CC-BY-4.0')
    save(root/'landmarks/registry.json',dict(schemaVersion='theworld.landmarks/v1',regionId=str(root),
         landmarks=[lm],attribution=[cfg['attribution'][0],cfg['attribution'][-1]]))
    photos=[PHOTOS[p] for p in details['photos']]
    audit=dict(officialName=t['name'],streetAddress=t['address'],architecturalHeightM=h,
        tallBuildingRank=t['rank'],floors=t['referenceFloors'],heightSource=t['heightUrl'],
        structuralSystem=details['structure'],keyFeaturesVerified=[details['cn'],details['desc']],
        modelAssumptions=[details['note'],'The terrain anchor samples the Sydney 5 m bare-earth grid in approximate AHD71. Slab thicknesses, concealed elevations, street trees, lighting and rooftop details are visual approximations. No interior or surveyed façade drawings were used.'],
        terrain=dict(baseAltM=anchor,perimeterAltM=[round(min(perimeter),3),round(max(perimeter),3)],
                     localFoundationBaseM=foundation),
        referenceSources=[t['osmUrl'],t['heightUrl']]+['https://www.openstreetmap.org/'+v for v in t['parts']]+details.get('refs',[]),
        photoReferences=photos,
        nightLighting=dict(signature='Selected warm windows and entrance lighting are estimated. No confirmed night view established the installed fixtures or their output.',
                           supportedModes=['daily','asian_games','golden_gala','cyber_pulse'],
                           emissiveMaterials=['mat_led_accent_secondary','mat_window_warm']))
    path=root/f'building/{key}.json'
    dossier=read(path)if path.exists()else {}
    dossier['architecturalAudit']=audit
    save(path,dossier)
    save(ref/'footprint-inventory.json',inventory)
    save(ref/'elevation-reference.json',dict(source=raster['sourceCredits'][0],
        method=raster['method'],region=raster['regions'][slug]))
    run(sys.executable,'pipeline/scout_building_references.py','--region-dir',root,'--osm-zip',src)
    scout=read(ref/'scouted-references.json')
    scout['landmarks'][0]['additionalPhotoReferences']=photos
    save(ref/'scouted-references.json',scout)
    style=read(ref/'style-overrides.json')
    overrides=style['overrides']
    for v in inventory['candidates']:
        n=v['uid'].split('/')[1]
        tags=v['tags']
        levels=int(tags.get('building:levels',0))
        if t['rank']==123 and int(n)==oid:
            style_name,finish='modern_curtain_tower','mat_glass_curtain_charcoal'
        elif levels<3:
            style_name,finish='academic_campus','mat_facade_brick_academic'
        else:
            style_name='residential_balcony_tower'
            finish='mat_facade_residential_modern' if levels>=7 else 'mat_facade_residential_warm'
        override=overrides.setdefault(n,dict(osmId=n,name=tags.get('name','')))
        override.update(archetype=style_name,facadeMaterial=finish,
                        reference='OSM structure and storey tags, and the cited district street photographs.')
        if int(n)==oid:
            override.update(heightM=h,heightSource=t['heightUrl'])
    style['summary']=dict(totalOverrides=len(overrides),byArchetype=dict(Counter(v['archetype']for v in overrides.values())))
    save(ref/'style-overrides.json',style)
    if build_all:
        run(sys.executable,'pipeline/build_region.py','--region-dir',root,'--osm-zip',src,'--dem-json',raw/'raster/dem.json',
            '--ground-json',raw/'raster/ground.json','--landcover-json',raw/'raster/landcover.json',
            '--config-json',raw/'region-config.json')
        run(sys.executable,'pipeline/sync_building_provenance.py','--region-dir',root)
        run(sys.executable,'pipeline/export_engine_package.py','--region-dir',root)
        run('node','pipeline/validate_region.mjs',root)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all',action='store_true',help='Compile, audit and export district packages.')
    parser.add_argument('--district',choices=list(BLOCKS),help='Build just one of the three districts.')
    args=parser.parse_args()
    for slug,details in BLOCKS.items():
        if not args.district or args.district==slug:
            prepare(slug,details,args.all)
