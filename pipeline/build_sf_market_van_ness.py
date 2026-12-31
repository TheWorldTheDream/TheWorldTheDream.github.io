#!/usr/bin/env python3
"""Market Street and Van Ness, SF. Run in repo root after OSM and terrain prep.

python pipeline/prepare_san_francisco_extensions.py --slug market-van-ness
python pipeline/prepare_san_francisco_raster.py --district market-van-ness --lidar-support
python pipeline/build_sf_market_van_ness.py

Requires Shapely >= 2.1. All dimensional offsets are metres in local XZ.
Measured OSM outlines are retained. Crown and podium outlines below use local
sections through USGS B23 returns and visual corrections from the cited views.
The compiler alone generates the background, roads, water and terrain.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path
import subprocess
import sys
import zipfile
import numpy as np
import shapely as sh
from shapely.geometry import Polygon, shape
from build_region import LocalENU, RasterGrid
from build_sf_golden_gate_south import (
    edge, face_box, facade_quad, material, plain, pt, quad, ring_band, roof_cap, skirt,
)
from gltf_util import write_glb
from sync_building_provenance import inspect_glb_provenance

ROOT = Path(__file__).resolve().parents[1]
CITY = Path('north-america/united-states/california/san-francisco')
RAW = ROOT / 'raw-sources/san-francisco'
SOURCE = 'https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23/ept.json'
AUTHOR = 'TheWorld contributors'
CC = 'https://creativecommons.org/licenses/by/4.0/'


def load(p):
    return json.loads(p.read_text(encoding='utf-8'))


def save(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)+'\n', encoding='utf-8')


def photo(file, date, observation):
    url = 'https://commons.wikimedia.org/wiki/File:' + file
    return dict(title='File:' + file.replace('_', ' '), date=date, source=url, descriptionUrl=url,
                author='Dead.rabbit', artistHtml='Dead.rabbit', license='CC BY-SA 4.0',
                licenseUrl='https://creativecommons.org/licenses/by-sa/4.0/', observation=observation,
                viewpoint='Street level looking up', cameraHeightAGLM=None,
                heightEvidence='No measured camera height above ground.')


def view(source, credit, angle, observation):
    return dict(source=source, descriptionUrl=source, author=credit, artistHtml=credit,
                license='Reference only. Copyright retained by the source. No pixels redistributed.',
                viewpoint=angle, observation=observation, date=None, cameraHeightAGLM=None,
                heightEvidence='Capture date and camera AGL unconfirmed. No drone or flight-height claim.')


SOM = 'https://www.som.com/projects/1550-mission/'
SCB = 'https://scb.com/project/100-van-ness/'
FOX = 'https://www.saifulbouquet.com/portfolio/fox-plaza-tower/'
NEMA = 'https://www.sgh.com/project/nema-at-10th-and-market-streets/'
COMPUTER = 'https://www.skyscrapercenter.com/building/1455-market-street/32372'
CHRONICLE = 'https://www.sfchronicle.com/sf/article/market-street-city-building-17850485.php'
MARKET_PART = 'https://www.openstreetmap.org/way/308162685'
PHOTOS = {
    'mission': photo('Fifteen_Fifty_San_Francisco.jpg', '2021-04-11',
        'White punched masonry grids frame a much darker, folded blue glass recess. The projecting side screens continue past the occupied roof. The ground floor has tall glazing.'),
    'fox': photo('Fox_Plaza_San_Francisco.jpg', '2021-06-17',
        'Twilight view shows stacked open balconies above framed office strips, a recessed blue transfer level and pink-violet light down the return beside the narrow end tower.'),
    'van': photo('100_Van_Ness.jpg', '2021-04-19',
        'White vertical outlines turn into stepped horizontal bands on the dark curtain glazing. The rooftop has a projecting open steel frame around the service penthouse.'),
    'market': photo('NEMA_San_Francisco.jpg', '2021-06-17',
        'Angled glazed planes meet at a recessed vertical slot with narrow balconies. Silver blade edges, stepped parapets and charcoal mid-rise frontage enclose a warmly luminous portal.'),
    'centre':dict(photo('1455marketstreet.jpg','2021-02-27',
        'The cream octagonal tower has broad blind returns with horizontal joints. Three smoked-glass bays span each long elevation, with a dark louvred mechanical level beneath a solid parapet. Inverted triangular windows mark the base of the clipped corners.'),
        author='Coolcaesar',artistHtml='Coolcaesar'),
}
PROJECT = {
    'centre': [],
    'mission': [view(SOM, "Jason O’Rear / SOM", 'High oblique view of the crown',
                     'The pale grid rounds the western corner while the opposite edge extends as a thin screen above the faceted curtain wall.'),
                view(SOM, "Jason O’Rear / SOM", 'Pavement at number 1550',
                     'Stone portals, vertical bronze grilles, a projecting canopy and two planters articulate the lobby.')],
    'van': [view(SCB, 'Bruce Damonte / SCB', 'Elevated views across Civic Center',
                 'The roof terraces have an open perimeter frame and a narrow equipment enclosure. Floor bands are staggered around a vertical white bay.')],
    'fox': [view(FOX, 'Saiful Bouquet Structural Engineers', 'Street and close views of the lower bays',
                 'Regular structural columns separate eight broad bays on the long elevation. Inverted V bracing sits just inside low office windows above the planted curb.')],
    'market': [view(NEMA, 'Simpson Gumpertz & Heger', 'Intersection looking upward and deck level',
                    'A glazed fin stands above the angular tower. The dark annex has light, square cut-in windows and a retreating glass corner. The rooftop terrace has a perimeter parapet.')],
}
MARKET = {
    '693627612': ('fifteen-fifty','使命街1550号','Fifteen Fifty','mission','SOM with HKS',39,128.6,
        'Concrete residential tower with a white masonry grid and recessed curtain glazing.',
        'The architect lists 382 ft and 39 stories. The high-rise index gives 422 ft and 37 floors. B23 upper returns support an outer screen near 128.6 m. The occupied mass and the screen are distinguished here. The exact floor counting convention is unresolved.',
        'Warm recessed entrance light and dispersed occupied units. No claim of an illuminated exterior grid.',(283,23,18)),
    '35174722': ('100-van-ness','范尼斯大道100号','100 Van Ness Avenue','van','SCB, conversion',29,122.,
        'Former office frame retained and reclad with a blue glass residential curtain wall.',
        'SCB reports 29 stories. The skyline index counts 30. OSM and the published tower height agree at 122 m. Higher LiDAR returns include rooftop equipment.',
        'Warm occupied window groups below the pale open frame. No documented crown light show.',(277,242,21)),
    '285840933': ('nema-north-tower','NEMA 北塔','NEMA North Tower','market','Handel Architects',37,118.,
        'Residential glass tower with angled perimeter screens and a connected lower wing.',
        'SGH describes a north tower near 390 ft. The index reports 118 m, consistent with upper B23 returns. The south tower has its own footprint and is kept separate.',
        'Warm lobby lamps and occasional occupied bays, inferred from the twilight approach.',(247,132,19)),
    '33790323': ('fox-plaza','福克斯广场大厦','Fox Plaza','fox','Victor Gruen Associates',29,107.9,
        'Steel moment frame over basement parking, with a lower office stack and upper residential balconies.',
        'The architectural index gives 107.9 m. Measured broad upper returns agree. The higher OSM value of 126 m resembles the roof elevation above datum.',
        'Pink and violet light washes beside the end stair and warm entrance lamps reproduce the June 2021 dusk observation. Timing and colours of other displays are unknown.',(252,126,20)),
    '103538672': ('1455-market-street','市场街1455号','1455 Market Street','centre','Skidmore, Owings & Merrill',21,96.,
        'Chamfered office tower with precast panel bands over a long former computer-processing centre. The concealed frame is unverified.',
        'CVU lists 21 floors and 96 m. OSM part 308162685 lists 22 floors and 112 m, close to the B23 absolute roof elevation in NAVD88, while the terrain around the tower is about 16 m. The podium is six levels. Lidar shows the broad roof about 28–30 m above grade with a raised service enclosure at its southeast end.',
        'Individual warm offices and entrance lamps. No measured façade lighting installation.',(247,235,23)),
}


def ring(xz):
    """Clockwise as plotted in X/Z keeps outward facing wall quads."""
    return np.array(sh.orient_polygons(Polygon(xz), exterior_cw=True).exterior.coords[:-1])


def rectangle(w, d, angle=-9, center=(0,0)):
    t = math.radians(angle)
    return np.array([[x*math.cos(t)-z*math.sin(t),x*math.sin(t)+z*math.cos(t)]
                     for x,z in [(-w/2,-d/2),(-w/2,d/2),(w/2,d/2),(w/2,-d/2)]])+center


def faces(outline):
    for a,b in zip(outline,np.roll(outline,-1,axis=0)):
        yield edge(a,b)


class Tower:
    """Separate light and material groups for night, architectural and roof geometry."""
    def __init__(self, ground, geom, center, base, key):
        self.enu = LocalENU(*center)
        self.ground, self.base = ground, base
        # Local Z reflects latitude, so orient *after* applying the ENU transform.
        self.ring = ring([self.enu.to_xz(*p) for p in geom.exterior.coords[:-1]])
        self.stone = material('mat_stone_travertine_warm',(.96,.94,.93))
        self.concrete = material('mat_concrete_architectural',(.71,.73,.76))
        self.sill = material('mat_metal_anodized_silver',(.85,.88,.94))
        self.bronze = material('mat_metal_champagne_bronze',(.60,.50,.38))
        self.plaza = material('mat_stone_granite_plaza',(.75,.74,.73))
        tone = {'van':(.33,.57,.78),'fox':(.44,.47,.50),'mission':(.55,.69,.81),
                'market':(.47,.68,.74)}.get(key,(.47,.61,.68))
        self.glass = material('mat_glass_clear_structural',tone,roughness=.69)
        self.tint = plain('glass_shadow_reveal',(.065,.108,.14),roughness=.3,metallic=.3)
        self.dark = plain('dark_anodized',(.067,.091,.102),metallic=.53)
        self.offwhite = plain('pale_enamel',(.75,.77,.72),metallic=.24)
        self.lit = plain('occupied_suites',(.26,.36,.39),(.45,.259,.10))
        self.lamp = plain('entrance_lighting',(.97,.80,.47),(.95,.63,.27))
        self.pink = plain('led_rose',(.84,.27,.19),(.96,.063,.095))
        self.violet = plain('led_violet',(.43,.21,.79),(.37,.08,.86))
        self.leaf = material('mat_foliage_canopy_lush',(.51,.65,.29),double_sided=True)
        self.meshes = [self.stone,self.concrete,self.sill,self.bronze,self.plaza,self.glass,self.tint,
                       self.dark,self.offwhite,self.lit,self.lamp,self.pink,self.violet,self.leaf]
        r = np.column_stack([self.ring,[self.alt(q) for q in self.ring]])
        skirt(self.plaza,[r],.42)

    def alt(self,p):
        return self.ground.sample(self.enu.lon0+p[0]/self.enu.m_per_lon,
                                  self.enu.lat0-p[1]/self.enu.m_per_lat) - self.base

    def cap(self,r,y,material=None):
        roof_cap(material or self.concrete,[r],y)

    def plinth(self,r,y0,y1,mat=None):
        ring_band(mat or self.concrete,[r],y0,y1)
        self.cap(r,y1)

    def tree(self,p):
        h = self.alt(p)
        x,z = p
        self.plaza.add_box(x,h+.08,z,1.28,.62,1.15,cap_bottom=True)
        self.bronze.add_cylinder(x,h+.3,z,.099,.072,2.04,9)
        for dx,dy,dz in [(.3,2.6,.2),(-.28,2.75,-.29),(0,3.3,.1)]:
            self.leaf.add_sphere(x+dx,h+dy,z+dz,.79,.99,.70,5,9)

    def entry(self,F,x,w,top):
        a,u,n,L = F
        w=min(L*.83,w)
        for sign in (-1,1):
            face_box(self.stone,a,u,n,x+sign*w/2,top/2,.42,top,1.16,.17)
            face_box(self.lamp,a,u,n,x+sign*(w/2-.33),1.94,.054,2.85,.08,.31)
            self.tree(a+(x+sign*(w/2+.83))*u+2.62*n)
        for j in range(4):
            pos=a+x*u+n*(.83+j*.36)
            z0=self.alt(pos)-.43
            z1=.56-j*.14
            if z1>z0:
                face_box(self.plaza,a,u,n,x,(z1+z0)/2,w+.68+j*.45,z1-z0,.78,.83+j*.36)
        face_box(self.bronze,a,u,n,x,top-.55,w+1,.27,2.75,1.13)
        face_box(self.lamp,a,u,n,x,top-.70,w,.055,.09,2.30)
        for dx in [-.88,0,.88]:
            face_box(self.sill,a,u,n,x+dx,1.85,.061,2.75,.08,.18)
        for i in range(11):
            face_box(self.bronze,a,u,n,x+(i-5)*w/11,top-.23,.046,.4,.41,.35)

    def bays(self,F,y0,y1,levels,spacing,style='glass',bays=None,seed=0):
        """A glazed backing, deep projecting frame, returns and individual spandrels."""
        a,u,n,L=F
        count=bays or max(1,round(L/spacing))
        pitch=L/count
        dh=(y1-y0)/levels
        masonry=style in ('grid','office','stone','balcony')
        depth=.46 if masonry else .34
        trim=self.stone if masonry else (self.sill if style=='silver' else self.dark)
        pier=min(pitch*.28,.50 if masonry else .092)
        for k in range(count+1):
            shift=pier*.5 if k==0 else -pier*.5 if k==count else 0
            face_box(trim,a,u,n,k*pitch+shift,(y0+y1)/2,pier,y1-y0,depth+.08,-depth/2)
        for j in range(levels):
            h=y0+j*dh
            band=.51 if masonry else .19
            face_box(trim,a,u,n,L/2,h+band/2,L,band,depth+.02,-depth/2)
            for k in range(count):
                x0=k*pitch; x1=x0+pitch
                occupied=(j*31+k*17+seed*11)%29 in (2,10,24)
                pane=self.lit if occupied else self.glass
                facade_quad(pane,a,u,n,x0,x1,h+band,h+dh,-depth)
                if style=='balcony':
                    face_box(self.stone,a,u,n,x0+pitch/2,h+.14,pitch,.26,1.34,.18)
                    face_box(self.dark,a,u,n,x0+pitch/2,h+1.12,pitch,.064,.10,.77)
                    facade_quad(self.tint,a,u,n,x0+.14,x1-.14,h+.26,h+1.08,.73)
                    for t in (.08,.50,.92):
                        face_box(self.sill,a,u,n,x0+pitch*t,h+.69,.048,.93,.054,.76)
                if style=='silver':
                    for i in range(2):
                        if (i+k*3+j*5)%9 not in (1,4,7):
                            facade_quad(self.sill,a,u,n,x0+i*pitch/2+.03,x0+(i+1)*pitch/2-.03,h+dh*.74,h+dh-.07,-depth+.045)
                if style in ('glass','silver','shop'):
                    facade_quad(self.tint,a,u,n,x0,x1,h+band,h+dh*.24,-depth+.02)
                bars = 4 if style in ('office','balcony') else max(1,round(pitch/1.65)-1)
                for col in range(1,bars+1):
                    pos=x0+col*pitch/(bars+1)
                    face_box(self.dark if masonry else self.sill,a,u,n,pos,h+dh*.51,.055,dh-.11,.104,-depth+.05)
                if style in ('office','shop','glass'):
                    face_box(self.dark,a,u,n,x0+pitch/2,h+.76*dh,pitch,.056,.083,-depth+.054)
        face_box(trim,a,u,n,L/2,y1-.09,L,.18,depth+.06,-depth/2)

    def glass_loop(self,r,lo,hi,floors,spacing,style):
        for i,F in enumerate(faces(r)):
            self.bays(F,lo,hi,floors,spacing,style,seed=i)
        self.cap(r,hi)

    def plant(self,center,y,rows=2,columns=3,angle=-.16):
        c=np.array(center)
        u=np.array([math.cos(angle),math.sin(angle)])
        n=np.array([-u[1],u[0]])
        for row in range(rows):
            for col in range(columns):
                x,z=c+u*((col-(columns-1)/2)*3.3)+n*((row-(rows-1)/2)*3.8)
                self.sill.add_box(x,y+.47,z,2.3,.94,2.9,yaw=angle)
                self.dark.add_cylinder(x,y+.93,z,.86,.86,.14,14)
                for i in range(5):
                    self.sill.add_box(x,y+1.09,z,.13,.06,1.48,yaw=angle+.23*i)

    def export(self,path,title):
        result=write_glb(path,[m for m in self.meshes if m.positions],scene_name=title)
        print(path.name,result,flush=True)
        return inspect_glb_provenance(path)


def mission(t):
    # OSM's four parts retain the 10-, 4- and 1-storey wings. Upper returns
    # on the 39-storey part reveal an inset façade and a rounded west corner.
    t.glass_loop(t.ring,.42,6.3,1,3.4,'shop')
    t.entry(list(faces(t.ring))[2],20,5.6,5.8)
    for uid,floors,height in [(945365789,9,36.),(945365791,3,15.3)]:
        wing=t.parts[uid]
        t.glass_loop(wing,6.3,height,floors,3.15,'grid')
        for a,u,n,L in faces(wing):
            face_box(t.stone,a,u,n,L/2,height+.4,L,.82,.22,0)
    t.plant((24,-3),36,2,4,-.8)
    t.glass_loop(t.parts[945365790],6.3,15.3,3,3.35,'grid')
    r=ring([(-27.35,21.3),(-27.0,18.7),(-25.7,16.55),(-10.0,.0),
            (-5.,3.),(-.8,.3),(12.9,13.6),(11.2,19.3),(2.8,23.2),
            (-1.6,37.2),(-10.1,44.9),(-15.,45.7),(-20.8,44.2),(-22.7,41.3)])
    for i,F in enumerate(faces(r)):
        a,u,n,L=F
        cut=(a[0]>-4 and a[1]>19) or (a[0]<-4 and a[1]<3)
        top=121.3 if cut else 128.6
        t.bays(F,15.3,121.3,35,3.45,'glass' if cut else 'grid',seed=i)
        if not cut:
            for dx in np.linspace(.1,L-.1,max(2,round(L/1.69)+1)):
                face_box(t.offwhite,a,u,n,dx,124.95,.14,7.3,.28,.06)
            face_box(t.offwhite,a,u,n,L/2,top-.15,L,.30,.46,0.)
            face_box(t.offwhite,a,u,n,L/2,124.9,L,.23,.32,0.)
            facade_quad(t.glass,a,u,n,0,L,121.30,128.35,-.31)
        if L>12:
            for j in range(18):
                dx=L*(j+.5)/18
                face_box(t.sill,a,u,n,dx,6.3,.064,.38,1.57,.52)
    t.cap(r,121.3)
    t.plinth(rectangle(12,18,-43,(-8,19)),121.3,125.6,t.sill)
    t.plant((-8,19),125.6,3,3,-.75)
    for j in range(6):
        t.leaf.add_sphere(10+2.6*j,6.9,-22-2.65*j,1.5,1.1,1.5,5,8)


def van(t):
    r=rectangle(29.4,46.1)
    t.glass_loop(r,.42,6.6,1,3.2,'shop')
    t.entry(list(faces(r))[0],24,6.,5.65)
    for i,F in enumerate(faces(r)):
        a,u,n,L=F
        t.bays(F,6.6,115.3,28,2.95,'silver',seed=i)
        # Two different-height white framed strips, both interrupt spandrels.
        x=L*(.37 if i%2==0 else .79)
        top=114.2 if i%2==0 else 74.3
        for dx in (-1.66,1.66):
            face_box(t.offwhite,a,u,n,x+dx,(6.6+top)/2,.45,top-6.6,.42,.16)
        for y in np.arange(6.6,top,108.7/28):
            face_box(t.offwhite,a,u,n,x,y+.16,3.4,.35,.39,.15)
        face_box(t.offwhite,a,u,n,x,top,3.75,.5,.42,.15)
        face_box(t.offwhite,a,u,n,L/2,115.6,L,.83,.2,.05)
        for j in np.linspace(.15,L-.15,round(L/2.8)+1):
            face_box(t.dark,a,u,n,j,116.5,.08,1.74,.08,-.35)
        face_box(t.dark,a,u,n,L/2,117.3,L,.10,.11,-.35)
    t.cap(r,115.3)
    t.plinth(rectangle(10.6,26.5,-9,(4.9,-.5)),115.3,121.8,t.sill)
    t.plant((-6.,-4.),115.3,4,2,-.16)
    # Open canopy sits over the amenity deck, leaving a clear roof garden.
    for i,(a,u,n,L) in enumerate(faces(r)):
        face_box(t.offwhite,a,u,n,L/2,121.73,L+.8,.54,.82,.34)
        for j in np.linspace(.45,L-.45,6 if i%2==0 else 4):
            face_box(t.sill,a,u,n,j,118.52,.24,6.44,.32,-.32)
            if i==0:
                face_box(t.offwhite,a,u,n,j,121.7,.24,.34,29.5,-14.4)


def nema(t):
    t.glass_loop(t.ring,.42,5.6,1,3.45,'shop')
    t.entry(list(faces(t.ring))[-1],22,6.6,5.38)
    wing=t.parts[397183505]
    t.glass_loop(wing,5.6,39.,11,3.67,'stone')
    t.plant((-23,3),39.,2,2,-.79)
    r=t.parts[679283973]
    for i,F in enumerate(faces(r)):
        a,u,n,L=F
        t.bays(F,5.6,110.2,36,2.87,'glass',seed=i)
        cap=118.-(0,2.,1.,5.,0.,1.,3.,1.5,5.)[i]
        facade_quad(t.glass,a,u,n,0,L,110.2,cap,-.27)
        for x in np.linspace(0,L,max(3,round(L/1.4)+1)):
            face_box(t.sill,a,u,n,x,(cap+110.2)/2,.072,cap-110.2,.18,-.12)
        face_box(t.sill,a,u,n,L/2,cap-.12,L,.24,.33,-.14)
        face_box(t.dark,a,u,n,.16,(cap+5.6)/2,.35,cap-5.6,.48,.16)
        if L>10:
            face_box(t.sill,a,u,n,L*.58,57.9,.45,104.6,.36,.01)
            if i%2==0:
                for j in range(4,36):
                    y=5.6+j*(104.6/36)
                    face_box(t.dark,a,u,n,2,y,3.9,.23,1.16,.31)
                    face_box(t.sill,a,u,n,2,y+1.04,3.9,.08,.1,.82)
                    facade_quad(t.tint,a,u,n,.18,3.82,y+.08,y+.96,.78)
                    for dx in [.2,2.,3.8]:
                        face_box(t.dark,a,u,n,dx,y+.56,.06,1.04,.09,.81)
    t.cap(r,110.2)
    t.plinth(rectangle(12,20,-8,(12,2)),110.2,115.9,t.sill)
    t.plant((12,2),115.9,3,3,-.14)


def fox(t):
    r=rectangle(23.55,69.1)
    for i,F in enumerate(faces(r)):
        a,u,n,L=F
        if i%2:
            # Solid stair returns with projecting, windowed stair/service ends.
            facade_quad(t.stone,a,u,n,0,L,.34,104.62)
            for x in (.4,L-.4,L/2-5.4,L/2+5.4):
                face_box(t.stone,a,u,n,x,52.5,.41,104.2,.28,.03)
            for sign in [-1,1]:
                pos=L/2+sign*4.35
                face_box(t.stone,a,u,n,pos,54.1,.67,107.6,4.95,2.4)
                for j in range(20):
                    face_box(t.pink if 4<=j<14 else t.violet,a,u,n,pos+sign*.39,4.1+4.9*j,.12,4.9,.12,1.89)
            front=a+u*(L/2-4.1)+4.85*n
            short=front,u,n,8.2
            t.bays(short,.34,45.1,12,7.8,'office',1)
            t.bays(short,45.1,103.6,17,7.8,'balcony',1)
            facade_quad(t.tint,front,u,n,0,8.2,103.6,107.82,-.5)
            face_box(t.stone,front,u,n,4.1,107.47,8.3,.86,.98,-.06)
            for dx in [-4.18,4.18]:
                face_box(t.stone,a,u,n,L/2+dx,54.1,.56,107.6,4.8,2.1)
            for sign in [-1,1]:
                pos=L/2+sign*4.29
                facade_quad(t.stone,a+n*2.4,u,n,pos-.36,pos+.36,.34,107.9)
            if i==1:t.entry(short,4.1,4.6,4.2)
            continue
        t.bays(F,.34,5.9,1,4.3,'shop')
        t.bays(F,5.9,44.2,11,8.6,'office',8)
        for j in range(8):
            x=L*(j+.5)/8
            if j in (1,6):
                for k in range(5):
                    for sign in [1,-1]:
                        p=a+u*x-.10*n
                        q=p+sign*u*3.67
                        t.sill.add_tube(pt(p[0],9.25+3.48*k,p[1]),pt(q[0],6.05+3.48*k,q[1]),.17,6)
        facade_quad(t.tint,a,u,n,0,L,44.2,48.6,-.8)
        for x in np.linspace(.2,L-.2,9):
            face_box(t.stone,a,u,n,x,46.4,.53,4.4,.9,-.35)
        t.bays(F,48.6,104.6,16,8.6,'balcony',8)
        face_box(t.stone,a,u,n,L/2,104.36,L,.7,1.34,.24)
        for j in [1,4,7]:
            t.tree(a+u*L*j/8+n*1.93)
    t.cap(r,104.6)
    t.plinth(rectangle(9.2,36.),104.6,106.45,t.concrete)
    t.plant((0,0),106.45,6,2)


def add_centre_part(parts):
    """Include an under-100m part excluded from the city tall-parts query."""
    if any(f['properties']['uid']=='way/308162685' for f in parts['features']):
        return parts
    # Exact OSM coordinates in the same BBBike extract as the tall-parts query.
    xy=[[-122.418203,37.775522],[-122.4182008,37.7754028],[-122.4179496,37.7752129],
        [-122.4178119,37.7752042],[-122.4175651,37.7753977],[-122.4175585,37.7755427],
        [-122.4177814,37.7757154],[-122.4179605,37.7757119],[-122.418203,37.775522]]
    props={'parentUid':'way/103538672','uid':'way/308162685','building:levels':'22',
           'height':'112 m','building:part':'yes','source':MARKET_PART}
    parts['features'].append(dict(type='Feature',properties=props,
                                  geometry=dict(type='MultiPolygon',coordinates=[[xy]])))
    return parts


def centre(t):
    """1455 Market. Six-storey processing block and separate chamfered tower."""
    r=t.parts[308162685]
    dark=plain('smoked_vision_glass',(.055,.058,.078),metallic=.32,roughness=.26)
    t.meshes.append(dark)
    for i,F in enumerate(faces(t.ring)):
        a,u,n,L=F
        # Six lower levels with recessed service grilles, a glazed street
        # frontage and staggered pilasters, following the two mapped streets.
        if i==5:
            t.bays(F,.42,5.7,1,4.8,'shop')
            t.entry(F,L*.54,8.,5.15)
        else:
            facade_quad(t.concrete,a,u,n,0,L,.42,5.7,-.02)
            count=max(1,round(L/7.5))
            for k in range(count):
                x=(k+.5)*L/count
                face_box(t.stone,a,u,n,x,2.9,L/count-.07,5.6,.28,-.02)
                if i==0 and k%4==1:
                    facade_quad(t.dark,a,u,n,x-2.1,x+2.1,.3,3.8,.14)
                    for h in np.arange(.4,3.7,.23):
                        face_box(t.sill,a,u,n,x,h,4.13,.042,.06,.16)
        bays=max(1,round(L/7.8))
        for j in range(5):
            y=5.7+j*4.69
            face_box(t.stone,a,u,n,L/2,y+.90,L,1.8,.59,-.19)
            for k in range(bays):
                x0=k*L/bays
                x1=(k+1)*L/bays
                face_box(t.stone,a,u,n,x0+.6,y+3.245,1.23,2.89,.62,-.21)
                facade_quad(dark,a,u,n,x0+1.14,x1,y+1.8,y+4.69,-.47)
                if j==4 or (i==0 and k%3==1):
                    for h in np.arange(2,4.68,.36):
                        face_box(t.dark,a,u,n,(x0+x1+1.14)/2,y+h,x1-x0-1.14,.12,.17,-.32)
                else:
                    for dx in (.36,.68):
                        face_box(t.sill,a,u,n,x0+(x1-x0)*dx,y+3.245,.086,2.89,.15,-.35)
        face_box(t.stone,a,u,n,L/2,29.42,L,.58,.8,-.13)
        if L>40:
            for x in np.arange(9,L-5,15):t.tree(a+u*x+n*2.6)
    t.cap(t.ring,29.15)
    # Independently visible service enclosures in B23 roof returns. The long
    # axis follows 11th Street. Elevations are relative to the building datum.
    t.plinth(rectangle(60.,32.,45.1,(18.4,29.6)),29.15,34.55,t.concrete)
    t.plinth(rectangle(33.,27.,45.1,(29.3,41.5)),34.55,42.45,t.concrete)
    t.plant((29.3,41.5),42.45,5,6,.786)
    for i,(a,u,n,L) in enumerate(faces(r)):
        if L<20:
            # V-shaped recessed glazing at the foot of each solid chamfer.
            facade_quad(t.stone,a,u,n,0,L,29.05,95.88)
            p=a+u*L/2+n*.075
            v=np.array([pt(b[0],h,b[1]) for b,h in
                [(p,30.2),(p+u*(L/2-.22),40.33),(p-u*(L/2-.22),40.33)]])
            t.tint.add_mesh(v,np.array([0,1,2]))
            for j in range(7):
                h=30.2+(40.33-30.2)*(j+1)/7
                face_box(t.sill,a,u,n,L/2,h,(L-.44)*(j+1)/7,.111,.18,.138)
            for fraction in np.linspace(-.45,.45,9):
                q=p+u*L*fraction
                t.sill.add_tube(pt(p[0],30.2,p[1]),pt(q[0],40.33,q[1]),.052,6)
            for h in np.arange(40.33,95.4,1.9):
                face_box(t.dark,a,u,n,L/2,h,L,.042,.036,.006)
        else:
            for j in range(15):
                y=29.15+j*3.8
                face_box(t.stone,a,u,n,L/2,y+.84,L,1.68,.69,-.22)
                for k in range(3):
                    x=k*L/3
                    face_box(t.stone,a,u,n,x+.37,y+2.74,.78,2.12,.61,-.20)
                    for col in range(6):
                        dx=(L/3-.78)/6
                        start=x+.78+col*dx
                        mat=t.lit if (j*7+k*11+col+i*3)%21==0 else dark
                        facade_quad(mat,a,u,n,start,start+dx,y+1.68,y+3.8,-.50)
                        face_box(t.dark,a,u,n,start,y+2.74,.079,2.12,.095,-.43)
            face_box(t.stone,a,u,n,L/2,86.94,L,1.58,.83,-.24)
            facade_quad(dark,a,u,n,0,L,87.73,91.64,-.49)
            for h in np.arange(87.78,91.61,.22):
                face_box(t.dark,a,u,n,L/2,h,L,.123,.22,-.28)
            for k in range(3):
                face_box(t.stone,a,u,n,L*k/3+.38,89.685,.78,3.91,.81,-.21)
            face_box(t.stone,a,u,n,L/2,93.76,L,4.24,.86,-.21)
            for h in (93.4,95.04):
                face_box(t.dark,a,u,n,L/2,h,L,.055,.048,.22)
        face_box(t.stone,a,u,n,L/2,95.88,L,.24,.7,-.12)
    t.cap(r,95.82)
    for x,z,h in [(-24,-29,4.3),(-29,-34,3.5),(-40,-39,2.9)]:
        t.sill.add_cylinder(x,95.82,z,.13,.066,h,8)
        for j in (1.,2.):
            t.sill.add_box(x+.27,95.82+j,z,.49,.78,.3)


def anchor(ground,name,xy,agl,heading,pitch,end=None,distance=None):
    def y(q):
        return round(ground.sample(*q)+agl,3)
    rec=dict(name=name,lon=xy[0],lat=xy[1],altM=y(xy),headingDeg=heading,pitchDeg=pitch)
    if end:rec.update(endLon=end[0],endLat=end[1],endAltM=y(end))
    if distance:rec['distanceM']=distance
    return rec


def market_cameras(g):
    return dict(
        overview=anchor(g,'俯瞰市场街与范尼斯大道',(-122.42009,37.77306),275,33,-32,distance=375),
        drone=anchor(g,'沿市场街东北行',(-122.4186749,37.7755496),78,45,-12,(-122.4174466,37.7765092)),
        drive=anchor(g,'沿范尼斯大道北行',(-122.4191829,37.7753209),.42,350,-2,(-122.4194167,37.7763933)),
        walk=anchor(g,'沿福克斯广场临街面步行',(-122.41799,37.77640),.18,41,-3,(-122.41756,37.77674)))


def run(tool,*args):
    subprocess.run([sys.executable,'pipeline/'+tool+'.py',*map(str,args)],cwd=ROOT,check=True)


def compile_district(slug,title,title_en,description,models,photos,project,builders,cameras,extra_refs=None,
                     bases=None, cloud_name=None,context=None):
    raw=RAW/slug
    out=ROOT/CITY/slug
    ref=out/'building/references'
    archive=raw/'osm'/f'{slug}.zip'
    inventory=load(raw/'osm/inventory.json')
    credits=load(raw/'osm/attribution.json')['sources']
    ranks={f['uid']:f for f in load(raw/'osm/tall.json')['buildings']}
    cloud=RAW/'planning/elevation-core-ept'
    cloud_meta=load(cloud/((cloud_name or slug)+'.json'))
    samples=np.load(cloud/((cloud_name or slug)+'.npz'))
    g=RasterGrid(load(raw/'raster/ground.json'))
    credits += [load(raw/'raster'/f'{f}.json')['attribution'] for f in ('dem','landcover')]
    credits += [dict(name='USGS 3DEP CA San Francisco 1 B23 point cloud',source=SOURCE,
                     url='https://www.usgs.gov/3d-elevation-program',license='Public Domain (USGS)',
                     notes='2023 lidar. Class 1 samples within mapped outlines were checked for roof and setback estimates.'),
                dict(name=AUTHOR,license='CC-BY-4.0',url=CC,
                     notes='Original architecture in metres. Photo observations only. No reference photographs embedded.')]
    w,s,e,n=g.bounds
    cfg=dict(schemaVersion='theworld.region/v1',id=(CITY/slug).as_posix(),name=title,nameEn=title_en,
             adcode='06075',description=description,origin=dict(lon=round((w+e)/2,8),lat=round((s+n)/2,8),altM=0),
             bounds=g.bounds,waterLevelM=.969,minimumBuildingAreaM2=.1,
             coordinateSystem=dict(frame='ENU-Y-UP',units='meters',crs='EPSG:4326',verticalDatum='NAVD88 orthometric'),
             lighting=dict(glassGain=.24,facadeGain=.70,roadGain=.39),spawnPoints=cameras(g),attribution=credits)
    with zipfile.ZipFile(archive) as z:
        features={f['properties']['uid']:f for f in json.loads(z.read(slug+'/building.geojson'))['features']}
    assert len(features)==inventory['counts']['building']
    parts=load(raw/'osm/building-parts.geojson')
    if '103538672' in models:
        parts=add_centre_part(parts)
    entries=[]; overrides=context(features) if context else {}; views={}; external={}
    supplemental=load(raw/'osm/height-overrides.json')['overrides']
    x,y,z,c=(samples[k] for k in 'xyzc')
    for f in features.values():
        p=f['properties']
        uid=str(p.get('osm_id') or p.get('id') or p['uid']).split('/')[-1]
        if p.get('height') or p.get('building:levels') or uid in supplemental or uid in models:continue
        # Estimate only otherwise unlabelled small roofs, never the large towers.
        roof=z[sh.contains_xy(shape(f['geometry']),x,y)&(c==1)]
        if len(roof)<20:continue
        h=round(float(np.percentile(roof,80))-g.sample(p['centroidLon'],p['centroidLat']),2)
        if 2.<h<22.:
            supplemental[uid]=dict(heightM=h,heightSource='USGS 3DEP B23 Class 1 P80 inside footprint minus 1 m DTM at centroid. This roof candidate can include vegetation.',
                                   sampleCount=len(roof))
    for uid,(lid,cn,en,key,arch,floors,height,structure,h_note,night,focus) in models.items():
        way='way/'+uid
        f=features[way]
        feat=f['properties']
        geom=shape(f['geometry'])
        center=(feat['centroidLon'],feat['centroidLat'])
        perimeter=np.array([g.sample(*q) for q in geom.exterior.coords[:-1]])
        assert np.all(perimeter>0), 'Check full footprint coverage'
        base=round(float(np.median(perimeter)),3)
        base_method='Median USGS 1 m terrain height at perimeter.'
        if key in (bases or {}):
            base,base_method=bases[key](g,center,perimeter)
        t=Tower(g,geom,center,base,key)
        t.parts={}
        for part in parts['features']:
            meta=part['properties']
            if meta['parentUid']!=way:continue
            part_geom=max(sh.get_parts(shape(part['geometry'])),key=lambda q:q.area)
            t.parts[int(meta['uid'].split('/')[-1])]=ring([t.enu.to_xz(*a) for a in part_geom.exterior.coords[:-1]])
        builders[key](t)
        file='landmarks/'+lid+'.glb'
        stats=t.export(out/file,en)
        rank=ranks.get(way)
        record=dict(id=lid,name=cn,nameEn=en,category='tower' if rank else 'civic',file=file,lon=center[0],lat=center[1],
                    baseAltM=base,yawDeg=0,scale=1,heightM=height,cutoutRadiusM=0,replacesOsmIds=[int(uid)],
                    focusDistanceM=focus[0],focusYawDeg=focus[1],focusPitchDeg=focus[2],description=structure,
                    descriptionEn=structure,author=AUTHOR,license='CC-BY-4.0',generator='pipeline/'+builders[key].__module__.split('.')[-1]+'.py',
                    stats=stats)
        if builders[key].__module__=='__main__':
            record['generator']='pipeline/'+Path(sys.argv[0]).name
        if rank:
            record['tallBuildingRank']=rank['rank']
            if len(rank['parts'])==1:record['towerPartId']=rank['parts'][0]
        if key=='centre':
            record.update(category='tower',towerPartId='way/308162685',focusLon=-122.41787609,focusLat=37.7754661)
        entries.append(record)
        views[lid]=[key] if key in photos else []
        external[lid]=project[key]
        observed=[photos[v] for v in views[lid]]+project[key]
        useful=[row['observation'] for row in observed]
        sources=[SOURCE,'https://www.openstreetmap.org/way/'+uid]
        if rank:sources+=[rank['index'],*rank['references']]
        sources+=list(dict.fromkeys(p['descriptionUrl'] for p in observed))
        sources+=(extra_refs or {}).get(key,[])
        pos=rank['ref'] if rank else center
        if key=='centre':pos=[record['focusLon'],record['focusLat']]
        near=sh.contains_xy(geom,x,y)&(c==1)&(((x-pos[0])*88000)**2+((y-pos[1])*111000)**2<23**2)
        samples_used=z[near]
        evidence=dict(sampleLocation=pos,groundM=round(g.sample(*pos),3),points=int(near.sum()),
                      zNAVD88P90P95P99P995MaxM=np.round(np.percentile(samples_used,[90,95,99,99.5,100]),3).tolist(),
                      method='USGS 3DEP B23 Class 1 returns in footprint within 23 m of the reference point. Returns can include antennas, plant and vegetation. Absolute elevations differ from architectural height.')
        audit=dict(officialName=cn,officialNameEn=en,architect=arch,architecturalHeightM=height,heightNote=h_note,
                   floors=floors,structuralSystem=structure,keyFeaturesVerified=useful,
                   materialIds=stats['materialSlots'],referenceSources=sources,photoReferences=observed,
                   lidarEvidence=evidence,nightLighting=dict(signature=night,supportedModes=['daily','asian_games','golden_gala','cyber_pulse']),
                   coordinateAudit=dict(osmUid=way,pivotWGS84=center,baseAltM=base,groundDatum='NAVD88',
                      perimeterGroundM=dict(min=round(float(perimeter.min()),3),max=round(float(perimeter.max()),3)),
                      method=base_method+' Foundation follows the ground at every mapped vertex with a skirt extending at least 2.6 m below grade.'),
                   modelAssumptions=['Facade module spacing, rooftop plant, lighting and entrance landscaping are estimates from the cited views. Rear openings are inferred where hidden.',
                                     'Original geometry. Source images remain at their respective publishers.'])
        save(out/'building'/f'{lid}.json',dict(architecturalAudit=audit))
        if key in photos:
            overrides[uid]=dict(reference=key,archetype='modern_curtain_tower',facadeMaterial='mat_glass_curtain_sky',
                                roofMaterial='mat_concrete_architectural',roofShape='stepped_parapet',heightM=height,
                                heightSource='See building/'+lid+'.json for the height evidence.')
            if key=='centre':
                overrides[uid].update(heightM=29.3,heightSource='USGS 3DEP B23 broad podium return cluster. The low proxy retains the podium. The high model includes the 96 m tower and replaces the parent once.',
                    architecturalHeightM=96,source=COMPUTER,sourceIds=['way/103538672','way/308162685'])
    assert set(ranks)=={f'way/{row["replacesOsmIds"][0]}' for row in entries if 'tallBuildingRank' in row}
    save(out/'landmarks/registry.json',dict(schemaVersion='theworld.landmarks/v1',regionId=cfg['id'],landmarks=entries,attribution=credits))
    save(ref/'reviewed.json',dict(usage='Direct observations from the credited open photographs and design documentation. Reference imagery is excluded from all assets.',
                                  photos=photos,landmarkViews=views,externalReferencePhotos=external,overrides=overrides))
    save(ref/'footprint-inventory.json',inventory)
    save(ref/'building-parts.geojson',parts)
    save(ref/'source-lineage.json',dict(vectorArchiveSha256=inventory['sha256'],raster=load(raw/'raster/sources.json'),
              lidar=cloud_meta,attribution=credits,footprints=inventory['counts']['building'],landmarks=len(entries),
              water='No open harbour polygon in this inland area. The city static sea level is 0.969 m NAVD88.'))
    save(out/'manifest.json',cfg)
    save(raw/'region-config.json',cfg)
    run('scout_building_references','--region-dir',out,'--osm-zip',archive,'--online')
    scouted=load(ref/'scouted-references.json')
    for item in scouted['landmarks']:
        # Do not retain geosearch hits showing unrelated buildings or scenes.
        item['wikimediaCommonsPhotos']=[photos[k] for k in views[item['id']]]
        item['externalReferencePhotos']=external[item['id']]
    save(ref/'scouted-references.json',scouted)
    styles=load(ref/'style-overrides.json')
    for uid,spec in overrides.items():
        styles['overrides'].setdefault(uid,{'osmId':uid}).update(spec)
    for uid,info in supplemental.items():
        if uid not in models:styles['overrides'].setdefault(uid,{}).update(info)
    styles['summary']=dict(totalOverrides=len(styles['overrides']),byArchetype=dict(Counter(
        style.get('archetype','heightOnly') for style in styles['overrides'].values())))
    save(ref/'style-overrides.json',styles)
    run('build_region','--region-dir',out,'--osm-zip',archive,'--config-json',raw/'region-config.json',
        '--dem-json',raw/'raster/dem.json','--ground-json',raw/'raster/ground.json','--landcover-json',raw/'raster/landcover.json')
    run('sync_building_provenance','--region-dir',out)
    run('export_engine_package','--region-dir',out)
    print(load(out/'manifest.json')['stats'])


if __name__=='__main__':
    compile_district('market-van-ness','旧金山市 · 市场街与范尼斯大道','San Francisco · Market and Van Ness',
        '沿市场街穿过 NEMA 与福克斯广场，向南可见使命街1550号的白色塔冠。市场街1455号的八角办公塔坐落在原银行数据中心的宽大裙楼上。',
        MARKET,PHOTOS,PROJECT,dict(mission=mission,market=nema,van=van,fox=fox,centre=centre),market_cameras,
        dict(market=['https://www.rentnema.com/building'],fox=['https://www.usmodernist.org/AF/AF-1966-10.pdf#page=73'],
             centre=[COMPUTER,CHRONICLE,MARKET_PART]))
