#!/usr/bin/env python3
"""Central Station and Atlassian Central: source-bound, exterior ENU reconstructions."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import math
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import numpy as np
import shapely as sh

from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, write_glb
from build_san_francisco_transamerica import Model, band, beam, edges, normal, oriented, roof, solid, unit, wall, xyz

SLUG = 'central-station-atlassian'
RAW = Path('raw-sources/sydney') / SLUG
OUT = Path('oceania/australia/new-south-wales/sydney') / SLUG
SOURCE = RAW / 'osm' / f'{SLUG}.zip'
REF = OUT / 'building/references'
AUTHOR = 'TheWorld contributors (Codex)'
CLOCK = 'way/506597798'
CLOCK_DOC = 'https://www.transport.nsw.gov.au/system/files/media/documents/2017/201602-Running-on-time-Report.pdf#page=12'
HERITAGE = 'https://www.sydneymetro.info/sites/default/files/2021-09/Consistency%2520Assessment%2520-%2520Central%2520Station%2520Northern%2520Concourse.pdf#page=30'
CANOPY = 'https://www.sydneymetro.info/article/new-roof-changing-centrals-skyline'
DEXUS = 'https://www.dexus.com/news-insights/insights/atlassian-central-building-worlds-tallest-hybrid-timber-tower.html'
SHED = 'https://www.dexus.com/news-insights/insights/building-still-connects-sydney.html'


def load(p):
    return json.loads(p.read_text())


def save(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')


def get_sources():
    with zipfile.ZipFile(SOURCE) as z:
        buildings = json.loads(z.read(f'{SLUG}/building.geojson'))['features']
        roads = json.loads(z.read(f'{SLUG}/road.geojson'))['features']
    excluded = load(RAW / 'osm/excluded.geojson')['features']
    return {f['properties']['uid']: f for f in buildings}, {f['properties']['uid']: f for f in excluded}, roads


def rectangle_axes(g):
    p = np.asarray(g.minimum_rotated_rectangle.exterior.coords)[:4]
    lens = np.linalg.norm(np.roll(p, -1, axis=0)-p, axis=1)
    p = np.roll(p, -int(np.argmax(lens)), axis=0)
    u, v = unit(p[1]-p[0]), unit(p[3]-p[0])
    return p.mean(axis=0), u, v, float(max(lens)), float(min(lens))


def at(c, u, v, x, z):
    return c + u*x + v*z


def roof_box(m, a, b, lo, hi, depth=.5):
    band(m, a, b, (lo+hi)/2, hi-lo, depth)


class Station(Model):
    def __init__(self, feat, grid):
        super().__init__(feat, grid)
        self.stone = MeshBuilder('mat_stone_travertine_warm', base_color=(.90,.76,.56,1), normal_scale=.22)
        self.pale = MeshBuilder('mat_stone_travertine_warm', base_color=(.99,.88,.69,1), normal_scale=.18)
        self.rust = MeshBuilder('mat_stone_travertine_warm', base_color=(.71,.55,.39,1), normal_scale=.30)
        self.brick = MeshBuilder('mat_facade_brick_academic', base_color=(.78,.61,.47,1), normal_scale=.15)
        self.dark = MeshBuilder('mat_metal_anodized_silver', base_color=(.16,.22,.20,1), roughness=.58)
        self.roofing = MeshBuilder('mat_metal_anodized_silver', base_color=(.30,.32,.30,1), roughness=.72)
        self.glass = MeshBuilder('mat_glass_clear_structural', base_color=(.24,.31,.30,1), emissive=(.035,.035,.025))
        self.lightglass = MeshBuilder('mat_glass_clear_structural', base_color=(.67,.52,.32,1), emissive=(.55,.28,.09))
        self.clock = MeshBuilder('mat_led_accent_secondary', base_color=(1.,.93,.71,1), emissive=(1.,.89,.58))
        self.steel = MeshBuilder('mat_metal_anodized_silver', base_color=(.69,.72,.69,1))
        self.paving = MeshBuilder('mat_stone_granite_plaza', base_color=(.76,.71,.63,1))
        self.warm = MeshBuilder('mat_led_accent_secondary', base_color=(1.,.75,.32,1), emissive=(1.,.52,.12))
        self.platform = 19.3 - self.base


def arch_window(m, a, b, y0, y1, recess=.48, arch=True, pane=None, material=None):
    """Masonry face cut into voussoir surround, projected sill and recessed opening."""
    material = material or m.stone
    pane = pane or m.glass
    n, t = normal(a,b), unit(b-a)
    length = np.linalg.norm(b-a)
    span = length*.60
    c = (a+b)/2
    l, r = c-t*span/2, c+t*span/2
    sill = y0 + (y1-y0)*.16
    top = y1 - (y1-y0)*.14
    spring = top-span*.5 if arch else top
    if spring <= sill+.25:
        spring = top
        arch = False
    wall(material,a,l,y0,y1)
    wall(material,r,b,y0,y1)
    wall(material,l,r,y0,sill)
    wall(material,l,r,top,y1)
    wall(pane,l,r,sill,spring,-recess)
    # Full-depth jambs, sill and soffit.
    for q,d in ((l,t),(r,-t)):
        oriented(m.pale,[xyz(q,sill),xyz(q-n*recess,sill),xyz(q-n*recess,spring),xyz(q,spring)],xyz(d,0))
    oriented(m.pale,[xyz(l,sill),xyz(r,sill),xyz(r-n*recess,sill),xyz(l-n*recess,sill)],(0,1,0))
    band(m.pale,l+n*.13,r+n*.13,sill-.06,.19,.41)
    if arch:
        for j in range(8):
            th0,th1=math.pi*j/8,math.pi*(j+1)/8
            q0,q1=c+t*(math.cos(th0)*span/2),c+t*(math.cos(th1)*span/2)
            h0,h1=spring+math.sin(th0)*span/2,spring+math.sin(th1)*span/2
            if top-max(h0,h1)>1e-5:
                oriented(material,[xyz(q0,h0),xyz(q1,h1),xyz(q1,top),xyz(q0,top)],xyz(n,0))
            else:
                qtop=q0 if h0<h1 else q1
                ht=min(h0,h1)
                oriented(material,[xyz(qtop,ht),xyz(q1 if qtop is q0 else q0,top),xyz(qtop,top)],xyz(n,0))
            oriented(pane,[xyz(c-n*recess,spring),xyz(q0-n*recess,h0),xyz(q1-n*recess,h1)],xyz(n,0))
            oriented(m.pale,[xyz(q0,h0),xyz(q1,h1),xyz(q1-n*recess,h1),xyz(q0-n*recess,h0)],(0,-1,0))
            outer=span/2+.18
            P0,P1=c+t*(math.cos(th0)*outer),c+t*(math.cos(th1)*outer)
            oriented(m.pale,[xyz(q0+n*.07,h0),xyz(q1+n*.07,h1),xyz(P1+n*.07,spring+math.sin(th1)*outer),xyz(P0+n*.07,spring+math.sin(th0)*outer)],xyz(n,0))
        for q in (l,r):
            beam(m.pale,xyz(q+n*.07,sill),xyz(q+n*.07,spring),.17,.19)
    else:
        band(m.pale,l+n*.075,r+n*.075,top,.20,.25)
    mid=(l+r)/2
    if spring-sill>.4:
        m.dark.add_box(*xyz(mid-n*(recess-.05),(sill+spring)/2),.07,spring-sill,.07,cap_bottom=True)
        band(m.dark,l-n*(recess-.05),r-n*(recess-.05),(sill+spring)/2,.075,.08)


def pitched_hip(m, g, eave, top):
    """Inset hipped roof facets respecting the exact complex plan and mapped eaves."""
    inner = g.buffer(-3.2, join_style=2)
    if inner.is_empty:
        roof(m.roofing,g,eave)
        return
    for tri in sh.constrained_delaunay_triangles(g.difference(inner)).geoms:
        pts=np.asarray(tri.exterior.coords)[:3]
        oriented(m.roofing,[xyz(p,top if inner.boundary.distance(sh.Point(p))<.015 else eave) for p in pts],(0,1,0))
    roof(m.roofing,inner,top)
    for a,b in edges(inner):
        band(m.dark,a,b,top+.07,.14,.14)


def vault(m, g, y0, rise, material, rib, spacing=4.0, floor=None):
    """Barrel roof strip, end arches, truss ribs and daylight seams.

    The fitted roof rectangle remains in the original perimeter for the near-
    rectangular historic train shed. Modern canopy plan is clipped to its ring.
    """
    c,u,v,L,W = rectangle_axes(g)
    def point(x,z,y): return xyz(at(c,u,v,x,z),y)
    def h(z): return y0 + rise*math.sqrt(max(0,1-(2*z/W)**2))
    # Intersect each folded roof ribbon with the actual mapped polygon.
    segments=12 if rise>3 else 6
    for j in range(segments):
        z0,z1=-W/2+W*j/segments,-W/2+W*(j+1)/segments
        pts=[at(c,u,v,x,z) for x,z in ((-L/2,z0),(L/2,z0),(L/2,z1),(-L/2,z1))]
        strip=sh.Polygon(pts).intersection(g)
        if strip.is_empty:continue
        coat=m.glass if j in (8,9,14,15) and rise>3 else material
        for p in getattr(strip,'geoms',[strip]):
            if p.geom_type!='Polygon':continue
            for tri in sh.constrained_delaunay_triangles(p).geoms:
                coords=np.asarray(tri.exterior.coords)[:3]
                def y(q):
                    z=float(np.dot(q-c,v)); t=np.clip((z-z0)/(z1-z0),0,1)
                    return h(z0)*(1-t)+h(z1)*t
                oriented(coat,[xyz(q,y(q)) for q in coords],(0,1,0))
    for x in np.linspace(-L/2+.3,L/2-.3,max(2,round(L/spacing)+1)):
        for j in range(segments):
            z0,z1=-W/2+W*j/segments,-W/2+W*(j+1)/segments
            q0,q1=at(c,u,v,x,z0),at(c,u,v,x,z1)
            if g.buffer(.3).covers(sh.Point((q0+q1)/2)):
                rib.add_tube(point(x,z0,h(z0)-.08),point(x,z1,h(z1)-.08),.085,4)
        if floor is not None:
            for z in (-W*.47,W*.47):
                if g.buffer(.15).covers(sh.Point(at(c,u,v,x,z))):
                    rib.add_tube(point(x,z,floor),point(x,z,y0+.18),.13,8)
            if round(x/spacing)%2==0:
                band(m.warm,at(c,u,v,x,-W*.32),at(c,u,v,x,W*.32),y0-.27,.06,.07)
    for a,b in edges(g):
        band(rib,a,b,y0-.07,.16,.15)


def station(feature, parts, buildings, grid):
    m=Station(feature,grid)
    g=m.poly.simplify(.16,preserve_topology=True)
    pl=m.platform
    # Ground facade stretches down toward Eddy Avenue. The mapped five-level
    # exterior envelope is 20 m; the central concourse floor is higher.
    skirt=min(-3., min(m.grade(*q) for q in np.asarray(g.exterior.coords))-1.8)
    roof(m.paving,g,pl-.1)
    for i,(a,b) in enumerate(edges(g)):
        ln=np.linalg.norm(b-a); count=max(1,round(ln/3.8))
        for j in range(count):
            u=a+(b-a)*j/count;v=a+(b-a)*(j+1)/count
            street=min(pl-.1,m.grade(*((u+v)/2))-.20)
            wall(m.rust,u,v,skirt,street)
            if pl-street>2.8 and ln/count>1.9:
                arch_window(m,u,v,street,pl-.1,.52,True,m.glass,m.rust)
            else:
                wall(m.rust,u,v,street,pl-.1)
            if ln/count<1.15:
                wall(m.stone,u,v,pl-.1,16.2);continue
            for k,(lo,hi) in enumerate(((pl-.06,pl+5.0),(pl+5.,pl+8.95),(pl+8.95,16.4))):
                arch_window(m,u,v,lo,hi, .5 if k==0 else .32,k==0,
                            m.lightglass if (i*7+j*13+k)%17==0 else m.glass,
                            m.rust if k==0 else m.stone)
            # Individual rusticated courses, projecting pilasters and sill cornices.
            n=normal(u,v); t=unit(v-u)
            for h in np.arange(pl+.35,pl+4.95,1.23):
                for p,q in ((u,u+t*.48),(v-t*.48,v)):
                    band(m.rust,p+n*.1,q+n*.1,float(h),.15,.20)
            if j%2==0:
                p=u+t*.13+n*.18
                m.pale.add_box(*xyz(p,(pl+5.1+16.1)/2),.24,16.1-(pl+5.1),.35,math.atan2(t[1],t[0]),cap_bottom=True)
        n=normal(a,b)
        for h in (pl+.08,pl+4.93,pl+8.94,16.29):
            band(m.pale,a+n*.12,b+n*.12,h,.21,.39)
    pitched_hip(m,g,16.42,20.0)
    # Main Concourse, front and western grand awnings, Northern Concourse
    # and four mapped island platform shelters. The original barrel vault is
    # 26 m wide and 107 m long, its span taken from the actual roof ring.
    vault(m,m.local(parts['way/808966807']['geometry']),pl+10.0,7.1,m.roofing,m.dark,5.8,pl)
    for oid in ('way/400070125','way/400070129','way/400070134','way/400071806'):
        vault(m,m.local(parts[oid]['geometry']),pl+3.8,1.8,m.roofing,m.dark,6.0,pl)
    vault(m,m.local(parts['way/1116430704']['geometry']),pl+7.0,9.0,m.steel,m.steel,6.5,pl)
    for oid in ('way/399938804','way/399938806','way/399938808','way/399938810'):
        p=m.local(parts[oid]['geometry']); roof(m.paving,p,pl+.03)
        vault(m,p,pl+4.65,.92,m.roofing,m.dark,11.,pl)
    # Adjacent Central Electric part is a Neo-Classical sandstone hall, not
    # a second unrelated block. Preserve its own mapped ground outline.
    p=m.local(buildings['way/144553809']['geometry']).simplify(.13)
    solid(m.rust,m.paving,p,-4.5,pl)
    for a,b in edges(p):
        count=max(1,round(np.linalg.norm(b-a)/3.6))
        for j in range(count):
            arch_window(m,a+(b-a)*j/count,a+(b-a)*(j+1)/count,pl,pl+7.2,.47,True)
    pitched_hip(m,p,pl+7.2,pl+9.)
    # Clock dome is 85.6 m above historical mean sea level, rather than
    # 85.6 m above station ground. Preserve dial size and crown dimensions.
    delta=m.base+82.8-85.6
    clock=m.local(parts[CLOCK]['geometry'])
    c,u,v,L,W=rectangle_axes(clock)
    span=min(L,W)
    solid(m.stone,m.stone,clock.buffer(-.04),14.,57.6-delta)
    for a,b in edges(clock):
        n=normal(a,b); tang=unit(b-a); length=np.linalg.norm(b-a)
        if length<2:continue
        for side in (-1,1):
            p=(a+b)/2+tang*side*length*.37+n*.11
            beam(m.pale,xyz(p,21),xyz(p,57.5-delta),.31,.36)
        for y in (24.0,50.15-delta,57.45-delta):
            band(m.pale,a+n*.13,b+n*.13,y,.3,.43)
        # Narrow vertical windows and the dark high belfry recesses.
        for y in (31.4-delta*.35,45.5-delta*.75):
            cc=(a+b)/2
            wall(m.glass,cc-tang*.32,cc+tang*.32,y,y+3.5,.11)
            band(m.pale,cc-tang*.50+n*.14,cc+tang*.50+n*.14,y,.16,.26)
        for j in range(3):
            arch_window(m,a+(b-a)*j/3,a+(b-a)*(j+1)/3,57.6-delta,64.3-delta,.39,True,m.glass)
    base_cornice=clock.buffer(.34,join_style=2)
    for y in (57.7-delta,64.48-delta,66.0-delta,74.0-delta,75.1-delta):
        for a,b in edges(base_cornice):band(m.pale,a,b,y,.43,.57)
    box=clock.buffer(-.17,join_style=2)
    solid(m.stone,m.roofing,box,64.3-delta,74.7-delta)
    # Four exactly 4.8 m diameter luminous dials with individual ticks and
    # three-dimensional dark hands. Clock time is representative.
    for d,t,radius in ((u,v,L/2),(-u,-v,L/2),(v,-u,W/2),(-v,u,W/2)):
        face_center=c+d*(radius+.11)
        cy=69.9-delta; r=2.4
        for j in range(48):
            ang0,ang1=2*math.pi*j/48,2*math.pi*(j+1)/48
            p=lambda angl,rad: xyz(face_center+t*math.cos(angl)*rad,cy+math.sin(angl)*rad)
            oriented(m.clock,[xyz(face_center,cy),p(ang0,r),p(ang1,r)],xyz(d,0))
            m.dark.add_tube(p(ang0,r+.13),p(ang1,r+.13),.13,6)
        for j in range(12):
            angle=math.pi/2-j*math.pi/6
            P=face_center+d*.045+t*math.cos(angle)*2.08
            Q=face_center+d*.045+t*math.cos(angle)*1.78
            beam(m.dark,xyz(P,cy+math.sin(angle)*2.08),xyz(Q,cy+math.sin(angle)*1.78),.12,.08)
        for angle,rr in ((math.pi/2-.55,1.75),(math.pi/2-5.30,1.24)):
            beam(m.dark,xyz(face_center+d*.09,cy),xyz(face_center+d*.09+t*math.cos(angle)*rr,cy+math.sin(angle)*rr),.14,.09)
    # Corner urn finials and open classical lantern beneath dark convex dome.
    for a,b in edges(box):
        q=(a+b)/2
        for p in (a,q):
            if np.linalg.norm(p-c)>span*.38:
                m.pale.add_lathe(*p,[(.39,74.8-delta),(.54,75.2-delta),(.30,75.8-delta),(.16,76.3-delta)],12)
    m.stone.add_lathe(*c,[(3.12,74.6-delta),(3.05,75.6-delta),(2.40,76.0-delta)],24)
    for j in range(8):
        q=c+2.25*np.array([math.cos(j*math.pi/4),math.sin(j*math.pi/4)])
        m.pale.add_cylinder(*xyz(q,76.0-delta),.25,.22,3.95,12,cap_bottom=True)
    m.dark.add_lathe(*c,[(2.68,79.8-delta),(2.65,80.2-delta),(2.22,80.7-delta),(1.55,81.5-delta),(.72,82.45-delta),(.23,82.8-delta)],32)
    m.pale.add_lathe(*c,[(.35,82.65-delta),(.22,83.45-delta),(.09,84.1-delta),(.028,85.0-delta)],12)
    for j in range(4):
        p=c+1.95*np.array([math.cos(j*math.pi/2),math.sin(j*math.pi/2)])
        m.warm.add_cylinder(*xyz(p,76.4-delta),.12,.12,.2,8,cap_bottom=True)
    # A few actual-street-interface warm downlights on the entry portico.
    for a,b in edges(g):
        if np.linalg.norm(b-a)>6:
            for q in np.linspace(a,b,max(2,round(np.linalg.norm(b-a)/5.0)+1))[1:-1]:
                p=q+normal(a,b)*.35
                m.warm.add_cylinder(*xyz(p,pl+4.8),.10,.10,.11,8)
    return m


class Atlassian(Model):
    def __init__(self, feature, grid):
        super().__init__(feature,grid)
        self.steel=MeshBuilder('mat_metal_anodized_silver',base_color=(.88,.94,.94,1))
        self.glass=MeshBuilder('mat_glass_clear_structural',base_color=(.31,.58,.74,1),emissive=(.025,.07,.10))
        self.blue=MeshBuilder('mat_glass_clear_structural',base_color=(.20,.35,.49,1),emissive=(.025,.055,.07))
        self.lightglass=MeshBuilder('mat_glass_clear_structural',base_color=(.54,.64,.65,1),emissive=(.58,.35,.13))
        self.timber=MeshBuilder('mat_metal_champagne_bronze',base_color=(.73,.46,.21,1),roughness=.66)
        self.brick=MeshBuilder('mat_facade_brick_academic',base_color=(.79,.51,.34,1),normal_scale=.3)
        self.stone=MeshBuilder('mat_concrete_architectural',base_color=(.77,.79,.75,1))
        self.dark=MeshBuilder('mat_metal_anodized_silver',base_color=(.32,.37,.39,1))
        self.foliage=MeshBuilder('mat_foliage_canopy_lush',base_color=(.57,.76,.41,1))
        self.warm=MeshBuilder('mat_led_accent_secondary',base_color=(.94,.82,.62,1),emissive=(.75,.38,.12))


def atlassian(feature,grid):
    m=Atlassian(feature,grid)
    g=m.poly
    c,u,v,L,W=rectangle_axes(g)
    # The surveyed OSM construction parent is a rectangle. Topping-out photos
    # show the wider glazed shell has rounded corners, an open screened crown,
    # and stacked habitats with a structural steel perimeter diagrid.
    shell=g.buffer(-7.3,join_style=2).buffer(7.3,quad_segs=5)
    inner=shell.buffer(-1.35)
    zmin=min(-3.0, min(m.grade(*q) for q in np.asarray(g.exterior.coords))-1.8)
    solid(m.stone,m.stone,g,zmin,0.)
    # The preserved Inwards Parcels Shed is a low brick-and-timber heritage
    # building beneath the cantilever. Its detailed plan is approximate inside
    # the single OSM development outline.
    shed=sh.Polygon([at(c,u,v,x,z) for x,z in ((-L*.45,-W*.42),(L*.15,-W*.42),(L*.15,-W*.14),(-L*.45,-W*.14))])
    for a,b in edges(shed):
        nn=normal(a,b);ln=np.linalg.norm(b-a);count=max(1,round(ln/3.2))
        for j in range(count):
            p=a+(b-a)*j/count;q=a+(b-a)*(j+1)/count
            mid=(p+q)/2; tangent=unit(q-p)
            wall(m.brick,p,q,0,1.6);wall(m.brick,p,q,4.55,5.5)
            wall(m.brick,p,mid-tangent*(ln/count*.32),1.6,4.55)
            wall(m.brick,mid+tangent*(ln/count*.32),q,1.6,4.55)
            wall(m.blue,mid-tangent*(ln/count*.32),mid+tangent*(ln/count*.32),1.6,4.55,-.38)
            band(m.timber,p+nn*.09,q+nn*.09,5.35,.20,.23)
    roof(m.dark,shed,5.5)
    for x in (-L*.31,L*.32):
        p=at(c,u,v,x,W*.11)
        m.stone.add_cylinder(*xyz(p,-.30),1.72,1.39,22.8,20,cap_bottom=True)
    core=sh.Polygon([at(c,u,v,x,z) for x,z in ((-L*.11,-W*.24),(L*.15,-W*.24),(L*.15,W*.17),(-L*.11,W*.17))])
    solid(m.stone,m.stone,core,-2.8,173.0)
    # Open lobby below transfer deck and 39 vertically repeated storeys with
    # warm timber slabs and glass panels set behind deep metallic glazing rails.
    solid(m.glass,m.stone,shell.buffer(-2.5),5.6,18.8)
    height=182.6; first=18.8; deck_top=172.0; floors=36
    dy=(deck_top-first)/floors
    ed=list(edges(shell)); base_ed=list(edges(inner))
    for f in range(floors):
        lo=first+f*dy; hi=lo+dy; mega=(f%4==0)
        slab=m.steel if mega else m.timber
        roof(slab,inner,lo+.20)
        for j,(a,b) in enumerate(ed):
            n,t=normal(a,b),unit(b-a);ln=np.linalg.norm(b-a)
            count=max(1,round(ln/2.28));pane_width=ln/count
            # Horizontal exterior ribbons are continuous curved metal rails.
            band(m.steel,a+n*.09,b+n*.09,lo+.32,.17 if not mega else .44,.32)
            band(m.dark,a+n*.02,b+n*.02,hi-.23,.16,.14)
            for k in range(count):
                p=a+t*pane_width*k;q=a+t*pane_width*(k+1)
                mtl=m.lightglass if (f*19+k*11+j*31)%31<4 else m.glass
                wall(mtl,p+t*.065,q-t*.065,lo+.43,hi-.25,-.43)
                # Deep vertical aluminium mullions and sill reveals.
                center=p+n*.015
                m.steel.add_box(*xyz(center,(lo+hi+.14)/2),.12,hi-lo-.43,.47,math.atan2(t[1],t[0]),cap_bottom=True)
                if mega and j%4==1 and k%2==0:
                    wall(m.blue,p,q,lo+.46,hi-.22,-1.19)
                if mega and ln>8 and k%4==2:
                    qplant=(p+q)/2-n*1.5
                    m.stone.add_cylinder(*xyz(qplant,lo+.21),.46,.35,.48,10)
                    m.foliage.add_sphere(*xyz(qplant,lo+1.35),.61,.9,.61,8,5)
        if mega:
            # Tall exposed white diagonal members within the outer envelope,
            # repeated at the actual four-storey mega-floor intervals.
            for a,b in ed:
                ln=np.linalg.norm(b-a)
                if ln<6.0:continue
                n=normal(a,b);t=unit(b-a);count=max(1,round(ln/9.0))
                for k in range(count):
                    p=a+t*ln*k/count-n*.57;q=a+t*ln*(k+.5)/count-n*.57;r=a+t*ln*(k+1)/count-n*.57
                    hh=min(lo+4*dy,deck_top)
                    beam(m.steel,xyz(p,lo+.4),xyz(q,hh-.35),.54,.74)
                    beam(m.steel,xyz(r,lo+.4),xyz(q,hh-.35),.54,.74)
    # Open sky terraces photographed from the July topping-out view.
    for i,( inset,y ) in enumerate(((0.,172.0),(4.2,175.1),(9.0,178.0))):
        p=inner.buffer(-inset)
        if p.is_empty:continue
        roof(m.dark,p,y)
        for a,b in edges(p):
            wall(m.stone,a,b,y-.35,y+.40)
            wall(m.glass,a,b,y+.42,y+1.35)
            band(m.steel,a,b,y+1.39,.14,.15)
    for j,(a,b) in enumerate(ed):
        n=normal(a,b);ln=np.linalg.norm(b-a); count=max(1,round(ln/2.1));t=unit(b-a)
        # Outer rooftop screening rises on different façades, enclosing the
        # terraces with the real rounded silhouette. Height maximum is CVU.
        top=height-.18 if np.dot((a+b)/2-c,v)>0 else height-2.5
        for k in range(count):
            p=a+t*ln*k/count; q=a+t*ln*(k+1)/count
            wall(m.glass,p+t*.08,q-t*.08,172.,top,-.25)
            beam(m.steel,xyz(p,172.),xyz(p,top+.12),.17,.27)
        for y in np.arange(173.0,top,.95):band(m.dark,a,b,float(y),.09,.10)
        band(m.steel,a,b,top+.1,.16,.21)
    return m


def export(m,slug):
    path=OUT/'landmarks'/f'{slug}.glb';path.parent.mkdir(exist_ok=True,parents=True)
    mats=[v for v in vars(m).values() if isinstance(v,MeshBuilder) and v.vertex_count]
    for mat in mats:
        data=mat.build_arrays(); idx=data['idx'].reshape(-1,3);p=data['pos'][idx]
        cross=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
        if not np.all(np.isfinite(p)) or np.min(np.linalg.norm(cross,axis=1))<1e-7 or np.min(np.einsum('ij,ij->i',cross,data['nor'][idx[:,0]]))<-.001:
            raise ValueError(f'Invalid geometry in {slug}: {mat.name}')
    stats=write_glb(path,mats,slug)
    print(slug,stats,flush=True)
    return stats


def photo(title, url, artist, license, date, observed, view, image=None):
    record=dict(title=title,descriptionUrl=url,artistHtml=artist,license=license,
                date=date,discoveryMode='visualReview',observation=observed,cameraView=view,cameraHeightAGLM=None)
    if image:record['thumbUrl']=image
    return record


def commons(title,author,lic,date,obs,view):
    name=title.replace(' ','_')
    return photo(title,'https://commons.wikimedia.org/wiki/File:'+name,author,lic,date,obs,view,
                 'https://commons.wikimedia.org/wiki/Special:FilePath/'+name)


STATION_PHOTOS=[
    commons('Central railway station, Sydney, 2022 (01).jpg','Bahnfrend','CC BY-SA 4.0','2022-11-21 08:26:22',
            'View from Pitt St/Eddy Avenue shows rusticated lower arches and recessed windows, pale sandstone cornices, thin clock-tower shaft, four-dial crown and small dark cupola.',
            'Street-level, EXIF camera position -33.881444, 151.205750. AGL unknown.'),
    commons('Central Railway Station clock tower and full moon Railway Square George St and Lee St Haymarket City of Sydney L1000452.jpg','John Robert McPherson','CC BY-SA 4.0','2015-02-03 19:33:11',
            'Amber ground floodlight on the stone shaft and illuminated cream-white clock face. Upper cupola is dark.',
            'Night street view across Belmore Park, camera AGL unknown.'),
    commons('Aerial view of Central Railway Station, Sydney (NSW) (8123486154).jpg','State Archives and Records Authority of New South Wales','CC BY 2.0','circa 1947-12-31',
            'Historic aerial distinguishes the U-shaped main terminus, grand concourse and parallel railway platform shelters. Used only for historic massing; the modern canopy is supported by later references.',
            'Historical aerial from above, platform roof extent and terminal relationship visible. Camera height unknown.'),
    commons('Central Railway exterior 001.jpg','Sardaka','CC BY-SA 4.0','2019-11-01',
            'Dark painted arched metal trusses, curved roof panels and open daylight beneath sandstone arch.',
            'Ground-up concourse exterior, actual AGL unknown.'),
    photo('New roof changing Central’s skyline',CANOPY,'Sydney Metro','Public agency reference, photo rights retained','Publication 2020-09-08; capture date unknown',
          'Actual construction photo shows the wide pale metallic canopy arc, large perforated curved girders and diamond daylight opening.',
          'Elevated construction viewpoint, AGL unknown; reference only, pixels not reused.'),
]
TOWER_PHOTOS=[
    photo('Atlassian Central topping-out July 2026, actual aerial',DEXUS,'Dexus / project photography','Public developer reference, photo rights retained','Publication 2026-07-23; capture date unknown',
          'Actual construction photograph shows the rounded rectangular glazing envelope, white steel diagonal bracing, stacked intersecting roof decks and enclosing high glass screen at the top.',
          'Elevated construction aerial looking down onto 180 m tower roof; flight height AGL unknown and probably above low-altitude threshold.',
          'https://s7ap1.scene7.com/is/image/dexusholdingsstage/atlassian_central_toppingout_4:dexus1392x783'),
    photo('Atlassian Central actual street-side façade 13 July 2026',DEXUS,'Dexus / project photography','Public developer reference, photo rights retained','2026-07-13',
          'Ground-up photograph confirms continuous horizontal silver glazing tracks, blue glass, rounded corner radius, partial upper timber/steel and curved façade perimeter.',
          'Actual ground-up exterior, AGL unknown.',
          'https://s7ap1.scene7.com/is/image/dexusholdingsstage/260713_atlassian_central_0242:dexus686x514'),
    photo('Atlassian Central timber and glass construction 13 July 2026',DEXUS,'Dexus / project photography','Public developer reference, photo rights retained','2026-07-13',
          'Interior elevated photograph shows spruce timber ceiling boards, thick white structural diagonal and horizontal façade louvers behind glazing.',
          'Inside high tower construction floor, AGL unknown.',
          'https://s7ap1.scene7.com/is/image/dexusholdingsstage/260713_atlassian_central_0325:dexus686x514'),
    photo('Atlassian Central topping-out upper screen and planter',DEXUS,'Dexus / project photography','Public developer reference, photo rights retained','Publication 2026-07-23; capture date unknown',
          'High angle photograph shows steel and glass roof screen, open terraces and actual planter/tree lifted into place at topping-out.',
          'High construction-site viewpoint. No verifiable camera AGL.',
          'https://s7ap1.scene7.com/is/image/dexusholdingsstage/atlassian_central_tree_install1:dexus686x514'),
]


def register(models, buildings, parts, grid):
    inv=load(RAW/'osm/inventory.json'); rs=load(RAW.parent/'planning/raster-summary-extensions.json')
    tall=load(RAW/'osm/tall.json'); source=tall['buildings'][0]
    assert inv['counts']['building']==27 and inv['sha256']==hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    assert source['rank']==139 and source['heightM']==182.6 and source['status']=='topped-out'
    save(REF/'footprint-inventory.json',dict(inv,raster=rs['regions'][SLUG],rasterMethod=rs['method']))
    save(REF/'tower-inventory.json',tall)
    part_ids=[CLOCK,'way/808966807','way/400070125','way/400070129','way/400070134','way/400071806','way/1116430704','way/399938804','way/399938806','way/399938808','way/399938810']
    save(REF/'station-components.geojson',dict(type='FeatureCollection',features=[parts[k] for k in part_ids]))
    attr=[*load(RAW/'osm/attribution.json')['sources'],*rs['sourceCredits'][:2],
          dict(name=AUTHOR,url='https://creativecommons.org/licenses/by/4.0/',license='CC-BY-4.0',notes='Original parametric geometry. Photographic references used for factual visual observation only.')]
    w,s,e,n=grid.bounds
    def route(name,a,b,alt,pitch):
        heading=math.degrees(math.atan2((b[0]-a[0])*math.cos(math.radians(a[1])),b[1]-a[1]))%360
        def height(p):return alt if alt else round(grid.sample(*p)+.4,3)
        return dict(name=name,lon=a[0],lat=a[1],altM=height(a),endLon=b[0],endLat=b[1],endAltM=height(b),headingDeg=heading,pitchDeg=pitch)
    spawn=dict(overview=dict(name='铁路广场与中央车站',lon=151.20123,lat=-33.8795,altM=194,headingDeg=139,pitchDeg=-13,distanceM=530),
               walk=route('皮特街北侧步行',(151.205257,-33.882238),(151.20464,-33.882722),None,6),
               drive=route('乔治街至铁路广场',(151.204277,-33.88265),(151.203962,-33.88323),None,3),
               drone=route('中央站俯瞰',(151.20478,-33.88451),(151.20717,-33.88249),103,-9))
    cfg=dict(schemaVersion='theworld.region/v1',id=str(OUT),name='悉尼 · 中央车站与 Atlassian Central',
             nameEn='Sydney · Central Station and Atlassian Central',adcode='17200',bounds=grid.bounds,
             description='位于铁路广场的历史砂岩车站、钟塔、现代拱顶站厅和混合木结构高塔。',
             coordinateSystem=rs['coordinateSystem'],origin=dict(lon=(w+e)/2,lat=(s+n)/2,altM=0),
             license='CC-BY-4.0',attribution=attr,waterLevelM=.03,minimumBuildingAreaM2=.1,
             spawnPoints=spawn,cbdBoxes=[grid.bounds],scenicBoxes=[],lighting=dict(glassGain=.18,facadeGain=.66,roadGain=.25))
    save(OUT/'manifest.json',cfg)
    station_model=models['central-station']; tower=models['atlassian-central']
    station_height=round(87.8-station_model.base,3)
    station_keys=['way/16748116','way/144553809']
    station_extent=math.ceil(max(math.hypot(*station_model.enu.to_xz(*tuple(p))) for k in part_ids for p in parts[k]['geometry']['coordinates'][0]))+4
    station_entry=dict(id='central-station',name='悉尼中央车站',nameEn='Central Railway Station, Sydney',category='hub',file='landmarks/central-station.glb',
          lon=station_model.lon,lat=station_model.lat,baseAltM=station_model.base,yawDeg=0,scale=1.,cutoutRadiusM=0,
          replacesOsmIds=[16748116,144553809],heightM=station_height,extentRadiusM=station_extent,focusYawDeg=218,focusDistanceM=370,focusPitchDeg=17,
          description='1906 年砂岩主站房、1921 年钟塔、历史桶形拱顶与现代北站厅。站台雨棚沿实测 OSM 轮廓延伸。',
          descriptionEn='1906 sandstone terminal, 1921 four-face clock tower, grand barrel-vaulted concourse, and modern northern concourse.',author=AUTHOR,generator='pipeline/build_sydney_central_station.py',license='CC-BY-4.0')
    tower_entry=dict(id='atlassian-central',name='Atlassian Central 木结构塔楼',nameEn='Atlassian Central',category='tower',
         file='landmarks/atlassian-central.glb',lon=tower.lon,lat=tower.lat,baseAltM=tower.base,yawDeg=0,scale=1.,cutoutRadiusM=0,
         replacesOsmIds=[188105513],heightM=182.6,tallBuildingRank=139,constructionStatus='topped-out',extentRadiusM=42,
         focusYawDeg=252,focusDistanceM=440,focusPitchDeg=13,description='2026 年 7 月实封顶，182.6 米混合木结构与双层玻璃幕墙；尚待正式竣工。',
         descriptionEn='Structurally topped out in July 2026, 182.6 m mass timber and steel high-rise, with final commissioning underway.',author=AUTHOR,generator='pipeline/build_sydney_central_station.py',license='CC-BY-4.0')
    save(OUT/'landmarks/registry.json',dict(schemaVersion='theworld.landmarks/v1',regionId=str(OUT),landmarks=[station_entry,tower_entry],attribution=attr))
    heritage_height='https://www.sydneymetro.info/sites/default/files/2021-09/Consistency_Assessment-Central_Station_re-purposing_of_rooms.pdf#page=33'
    audit={
      'central-station':dict(officialName='Central Railway Station, Sydney',architect='Walter Liberty Vernon and Gorrie McLeish Blair; modern concourse Woods Bagot / John McAslan + Partners',architecturalHeightM=station_height,floors=5,
         structuralSystem='Load-bearing sandstone terminal, open iron barrel-vaulted grand concourse, four-faced stone clock tower and modern steel northern concourse canopy.',
         keyFeaturesVerified=['Exact 78-node main station polygon and mapped clock part 506597798, native station and Central Electric building footprints.',
          'TfNSW report verifies 4.8 m clock diameter, illuminated from behind; 1921 four-face clock and dark convex lantern cupola. Day and dusk imagery confirms amber shaft lighting.',
          'Historical aerial matches station outline, original grand concourse and platforms. Sydney Metro documentation specifies the wide barrel roof and more than 16 m tall new northern concourse roof.'],
         modelAssumptions=['Heritage assessment places the dome 85.6 m above mean sea level and 64.3 m above concourse. This exterior model uses approximate AHD dome 85.6 m and 2.2 m representative finial. TfNSW historical report says 85 m above street, OSM part says height=85, and 2021 planning discussion cites RL95.37. These conflicting values are retained here instead of treating all as relative heights.',
           'The DTM sampled station centroid is 16.954 m, boundary varies 13–21 m. Representative platform and concourse datum 19.3 m. Recessed lower arcade and below-grade skirt follow measured ground samples, not a surveyed facade elevation.',
           'Clock faces, arch and facade bay spacing, hipped roof section rise, metal ribs, stone ornament, platform canopy heights and clock time are approximate. Modern curved canopy uses the verified OSM plan. The mapped island canopies extend past the district’s south edge.',
           'Buildings covered: Main Terminal and Central Electric hall. Adjacent independent luggage and Eastern Terrace buildings remain as their own source outlines. Rail yard track hardware and interiors are outside this exterior reconstruction.'],
         sourceFootprint='way/16748116',componentSourceIds=[*station_keys,*part_ids],photoReferences=STATION_PHOTOS,
         referenceSources=[CLOCK_DOC,HERITAGE,heritage_height,CANOPY,'https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=SSD-10405%2120210713T004613.979+GMT#page=79','https://www.openstreetmap.org/way/16748116','https://www.openstreetmap.org/way/506597798'],
         nightLighting=dict(signature='Warm amber reported floodlighting and luminous cream clock dials, subtle warm concourse entry lamps.',supportedModes=['daily','asian_games','golden_gala','cyber_pulse'],emissiveMaterials=['mat_led_accent_secondary','mat_glass_clear_structural'])),
      'atlassian-central':dict(officialName='Atlassian Central',architect='SHoP Architects and BVN',architecturalHeightM=182.6,floors=42,constructionStatus='topped-out',tallBuildingRank=139,
         structuralSystem='Hybrid mass timber, steel and concrete; stacked four-storey habitats with steel mega-floors, white diagonal steel exterior and curved blue glazed facade.',
         keyFeaturesVerified=['CVU records 182.6 m and 42 floors. Dexus and WIEHAG confirm structural topping out above 180 m in July 2026; Dexus describes a 39-level office tower and seven office habitats. OSM tags 40 levels.',
          'Actual topping-out image shows rounded glazed perimeter, high rooftop screen with open and terraced internal roof decks and white steel diagonals. July ground-up photo shows narrow horizontal rails and large radius corners.',
          'Two major structural columns and core elevate the tower above the heritage Inwards Parcels Shed. Dexus documents reassembly of the original brick and timber shed; the tower is still in commissioning.'],
         modelAssumptions=['Approximate rounded tower envelope fitted within the single mapped OSM construction parent, no separate surveyed tower part. Three lower levels and 36 typical upper structural rows approximate the developer 39-level scheme; differences with CVU 42 and OSM 40 are explicitly retained.',
          'Parametric radius, canopy/shaft details, terrace screen heights by facade and historic shed dimensions are photo-based estimates. No cranes or construction machinery. Model represents structurally topped-out massing with finished glass envelope, based on late December commissioning report.',
          'Warm interior lamp distribution and illuminated lobbies approximate late December report of commissioning lights; exact nighttime appearance and operating night schedules are unverified.'],
         sourceFootprint=source['uid'],componentSourceIds=[source['uid']],photoReferences=TOWER_PHOTOS,
         referenceSources=[source['heightUrl'],DEXUS,SHED,*source['additionalSources'],'https://www.openstreetmap.org/way/188105513'],
         nightLighting=dict(signature='Subtle warm-white occupied/commissioning glazing and faint canopy lighting, representative daytime/nighttime material response.',supportedModes=['daily','asian_games','golden_gala','cyber_pulse'],emissiveMaterials=['mat_led_accent_secondary','mat_glass_clear_structural']))}
    photos={};views={};style={}
    for entry in (station_entry,tower_entry):
        name=entry['id']; ar=audit[name];views[name]=[]
        for j,p in enumerate(ar['photoReferences']):
            key=f'{name}-{j+1}';photos[key]=p;views[name].append(key)
        save(OUT/'building'/f'{name}.json',dict(schemaVersion='theworld.building-provenance/v1',buildingId='17200-'+name,slug=name,tier='LoD3-Hero',regionId=str(OUT),adcode='17200',name=entry['name'],nameEn=entry['nameEn'],category=entry['category'],location=dict(crs='EPSG:4326',**{k:entry[k] for k in ('lon','lat','baseAltM','yawDeg','cutoutRadiusM','replacesOsmIds')}),architecturalAudit=ar,modelArtifact=dict(file=entry['file']),provenance=dict(author=AUTHOR,generator=entry['generator'],skill='.agent/skills/craft-landmark-lod3/SKILL.md',license='CC-BY-4.0')))
    style['16748116']=dict(reference='central-station-1',heightM=20.,heightSource='OSM way/16748116 parent height=20; clock is separately mapped building part',archetype='civic_arena_hub',facadeMaterial='mat_facade_office_stone',roofMaterial='mat_metal_anodized_silver',roofShape='hipped')
    style['144553809']=dict(reference='central-station-1',heightM=9.,heightSource='2019 OCP Architects HIA exterior photograph, estimated low sandstone hall height',archetype='civic_arena_hub',facadeMaterial='mat_facade_office_stone',roofMaterial='mat_metal_anodized_silver',roofShape='hipped')
    style['188105513']=dict(reference='atlassian-central-1',heightM=182.6,heightSource=source['heightUrl'],archetype='tech_headquarters',facadeMaterial='mat_glass_curtain_sky',roofMaterial='mat_concrete_architectural',roofShape='flat')
    style['188112693']=dict(reference='central-station-3',heightM=7.5,heightSource='2019 OCP Architects heritage assessment and historical aerial of low station service and platform roofs. Approximate two-level envelope.',archetype='academic_campus',facadeMaterial='mat_facade_brick_academic',roofMaterial='mat_metal_anodized_silver',roofShape='flat')
    style['6007444']=dict(reference='central-station-3',additionalReference='https://www.youtube.com/watch?v=Lvu9X8sdeZc',heightM=2.5,heightSource='Transport for NSW Sydney Terminal Building Revitalisation Stage 1, 2026-12-17, identifies the Eastern Terrace as an outdoor plaza. Approximate terrace structure.',archetype='civic_arena_hub',facadeMaterial='mat_facade_office_stone',roofMaterial='mat_concrete_architectural',roofShape='flat')
    style['175378655']=dict(reference='atlassian-central-1',additionalReference='https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/getContent?AttachRef=SSD-33258337%2120220802T082054.060+GMT#page=32',archetype='academic_campus',facadeMaterial='mat_facade_brick_academic',roofMaterial='mat_concrete_architectural',roofShape='flat',rationale='Former Parcels Post Office, documented red face brick with sandstone details; preserve OSM floor count.')
    save(REF/'reviewed.json',dict(photos=photos,landmarkViews=views,overrides=style,financialGlass='mat_glass_curtain_sky',usage='Verified visual observation of actual photographs. Photographic pixels are not redistributed.'))


def compile_region():
    def run(script,*args):
        subprocess.run([sys.executable,'pipeline/'+script+'.py','--region-dir',str(OUT),*map(str,args)],check=True)
    run('scout_building_references','--osm-zip',SOURCE)
    scouted=load(REF/'scouted-references.json')
    for record in scouted['landmarks']:
        refs=record['wikimediaCommonsPhotos']
        record['wikimediaCommonsPhotos']=[p for p in refs if 'commons.wikimedia.org' in p['descriptionUrl']]
        record['professionalPhotoReferences']=[p for p in refs if 'commons.wikimedia.org' not in p['descriptionUrl']]
    save(REF/'scouted-references.json',scouted)
    styles=load(REF/'style-overrides.json')
    for cid,val in load(RAW/'osm/height-overrides.json')['overrides'].items():
        styles['overrides'].setdefault(cid,{}).update(val)
    inventory=load(RAW/'osm/inventory.json')
    for item in inventory['candidates']:
        key=item['uid'].split('/')[-1]; tags=item['tags']; ov=styles['overrides'].setdefault(key,{})
        if ov.get('reference') or ov.get('heightM') or tags.get('height') or tags.get('building:levels'):continue
        area=item['approximateAreaM2']
        if area < 250:
            ov.update(heightM=3.8 if area<100 else 6.0,heightSource='Approximate one-to-two-storey railway/service footprint; no surveyed height',archetype='academic_campus',facadeMaterial='mat_facade_brick_academic',roofMaterial='mat_concrete_architectural',roofShape='flat')
    styles['summary']=dict(totalOverrides=len(styles['overrides']),byArchetype=dict(Counter(x['archetype'] for x in styles['overrides'].values() if 'archetype' in x)))
    save(REF/'style-overrides.json',styles)
    run('build_region','--osm-zip',SOURCE,'--dem-json',RAW/'raster/dem.json','--ground-json',RAW/'raster/ground.json','--landcover-json',RAW/'raster/landcover.json')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--all',action='store_true');args=parser.parse_args()
    buildings,parts,roads=get_sources();grid=RasterGrid(load(RAW/'raster/ground.json'))
    models={'central-station':station(buildings['way/16748116'],parts,buildings,grid),
            'atlassian-central':atlassian(buildings['way/188105513'],grid)}
    for slug,m in models.items():
        stats=export(m,slug)
        assert 25000<=stats['triangles']<=160000 and stats['bytes']<=8*1024*1024 and stats['primitives']<=16
    register(models,buildings,parts,grid)
    if args.all:compile_region()


if __name__=='__main__':main()
