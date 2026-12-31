#!/usr/bin/env python3
"""World Square and Liverpool Street, Sydney. Independent tall-building assets.

Run from the repository root after preparation of the shared Sydney inventories
and elevation grid. Curated photo records live in building/references/reviewed.json.
All dimensions are in metres. The horizontal profiles follow the local axes of
each measured parent or physical part, not a common street grid.
"""
from collections import Counter
import hashlib
import json
from math import cos, sin, radians, pi, hypot, ceil, atan2, degrees
from pathlib import Path
import subprocess
import sys
import zipfile

import numpy as np
from shapely.geometry import shape

from build_region import LocalENU, RasterGrid
from build_sydney_martin_place_landmarks import (
    Face, Palette, box, curtain, fins, lobby, outline, parapet, rect, ring, roof,
    rooms, row, service, shell, sides, skin, wall,
)
from gltf_util import MeshBuilder, write_glb

ROOT=Path('oceania/australia/new-south-wales/sydney/world-square-liverpool')
RAW=Path('raw-sources/sydney/world-square-liverpool')
REF=ROOT/'building/references'
SOURCE=RAW/'osm/world-square-liverpool.zip'
CREDIT='TheWorld contributors (Codex)'
LICENSE='TheWorld-Reciprocal-1.0 (PolyForm-Noncommercial-1.0.0 + CC-BY-NC-SA-4.0 / >=50%-City Commercial Grant; ODbL-1.0 §4.3 Produced Work)'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def balconies(m,f,b,t,n,count,trim=None,depth=1.31,glass=True,solid=False):
    """Continuous edge with recessed lights, two-part sliding doors and rails."""
    trim=trim or m.cream
    f.panel(m.ink,0,b,f.w,t-b,.026)
    pitch=(t-b)/count
    fins(f,m.grey,n*3,b,t,.16,.034,.073)
    fins(f,trim,n,b,t,max(.42,depth-.26),.04,.21)
    rooms(m,f,n*2,b,t,count,n,4)
    for y in np.linspace(b,t,count,endpoint=False):
        f.course(trim,y,.29,depth)
        if solid:
            f.ledge(trim,0,y+.26,f.w,1.03,depth+.03,depth-.16)
        elif glass:
            f.panel(m.glass,0,y+.32,f.w,.92,depth-.12)
        f.ledge(m.silver,0,y+1.25,f.w,.073,depth+.02,depth-.19)
        for x in row(n,f.w):
            f.ledge(m.grey,x,y+.31,.064,.92,depth-.027,depth-.18)
    f.course(trim,t-.19,.28,depth)


def apartments(m,f,b,t,n,count,glass=None,detail=True):
    glass=glass or m.ink
    pitch=(t-b)/count
    width=f.w/n
    for j,x in enumerate(row(n,f.w)):
        for k,y in enumerate(np.linspace(b,t,count,endpoint=False)):
            h=pitch*.6
            f.panel(glass,x,y+.72,width*.657,h,.031)
            f.ledge(m.grey,x,y+.72,.065,h,.112,.035)
            f.ledge(m.stone,x,y+.57,width*.71,.15,.22)
            if detail:
                f.ledge(m.grey,x,y+.72+h*.64,width*.67,.056,.129,.058)
            if (k*13+j*7)%19<4:
                f.panel(m.light,x,y+.59+h,width*.49,.079,.078)


def retail(m,plan,t,main=0,levels=4,trim=None):
    trim=trim or m.stone
    fs=skin(m.glass,plan,-2.98,t)
    for k,f in enumerate(fs):
        if f.w<3.51:continue
        curtain(m,f,.53,t,levels,1.85,trim,.76,.34)
        fins(f,trim,max(1,round(f.w/5.31)),.36,t,.79,0,.39)
        f.course(trim,t-.73,.88,.94)
        if f.w>11:
            f.course(m.dark,4.74,.37,1.81)
            for u in row(round(f.w/4.94),f.w):
                f.ledge(m.light,u,4.62,2.11,.138,1.74,1.66)
        if k==main:
            w=min(f.w*.79,11.03)
            m.entry(f,0,.53,w,4.02,3,3.61)
            m.steps(f,0,.52,w+.62,5)
    return fs


def world(m):
    # Twelve mapped parts describe one tower with recessing upper apartments.
    lot=outline((-30.21,-24.71),(-24.11,-.18),(-19.12,-.18),(-19.11,23.72),
                (-15.11,32.61),(-8.62,29.01),(22.63,28.83),(23.36,-26.53),
                (-21.01,-26.53),(-21.43,-23.13))
    front=retail(m,lot,20.85,7,5)[7]
    for u in row(16,front.w-.35):
        front.block(m.brass,u,7.26,1.94,11.41,.28,.43)
    for y in np.linspace(7.61,18.74,11):
        front.course(m.silver,y,.15,.24,0,.71)
    roof(m,-14.53,-11.26,11.27,16.55,20.83,4.19)
    m.plant(-14.47,11.01,20.85,3)
    for i,(b,t,w,d,n) in enumerate(((20.84,84.71,25.93,49.8,22),
            (84.71,147.12,25.82,49.37,21),(147.12,187.32,25.6,48.81,13),
            (187.32,203.92,22.44,45.44,6),(203.92,211.58,22.14,37.68,2))):
        fs=shell(m.blue,7.02,2.41,w,d,b,t)
        for k,f in enumerate(fs):
            curtain(m,f,b,t,n,1.78,m.grey,.37,.14,True)
            if i<3:
                if k in (1,3):
                    for s in (-1,1):
                        g=wall(f,s*14.57,11.11,.27)
                        balconies(m,g,b,t,3,n,m.silver,1.73)
                    for u in (-4.27,4.27):
                        f.block(m.silver,u,b,.73,t-b,2.43)
                else:
                    balconies(m,wall(f,0,13.12,.26),b,t,3,n,m.silver,1.22)
            if i<4:
                for u in (-1,1):f.block(m.cream,u*(f.w/2-.36),b,.79,t-b,.79)
            if i<3:
                f.course(m.silver,t-.54,.57,1.36,.42)
    # High service blade, stepped core and blue lantern on Liverpool Street.
    for x,z,w,d,b,t in [(7.02,.86,14.6,28.12,211.55,216.46),
                         (7.1,-7.81,6,17.53,216.41,222.72),(7.16,-20.41,5.82,7.52,20.84,226.05)]:
        for f in shell(m.blue,x,z,w,d,b,t):
            fins(f,m.silver,round(f.w/1.36),b,t,.154)
            for y in np.arange(b+2.7,t,3.11):f.ledge(m.grey,0,y,f.w,.29,.15)
    m.plant(7,9,216.47,4)
    m.lantern=MeshBuilder('mat_led_accent_secondary',emissive=(.04,.49,1))
    for f in shell(m.lantern,7.16,-20.41,5.87,7.58,225.94,230):
        fins(f,m.silver,6,225.94,230,.139)
        for y in (226.54,227.54,228.54,229.91):f.course(m.dark,y,.08,.11)


def latitude(m):
    retail(m,outline((-37.66,30.81),(42.91,30.58),(42.74,10.87),(34.41,10.55),
                     (34.4,-31.14),(10.41,-31.14),(10.41,-33.63),(-35.64,-33.28)),27.19,7,7,m.cream)
    for z in (-23.71,0,14.77):
        m.plant(28.42,z,27.19,3)
    # Interrupted white frame and deep horizontal plant strips.
    plan=outline((-33.87,-5.93),(-31.64,-5.93),(-31.64,3.71),(21.84,3.71),
                 (21.84,-31.1),(10.28,-31.1),(10.28,-33.4),(-33.87,-33.4))
    for k,f in enumerate(skin(m.blue,plan,27.16,186.64)):
        if f.w<3:continue
        curtain(m,f,27.24,186.51,39,1.39,m.silver,.49,.39,True)
        fins(f,m.silver,round(f.w/3.4),27.18,186.86,.64,0,.11)
        for v in (68.05,111.18,155.71):
            f.course(m.cream,v,.58,.81)
            for y in np.arange(v+.13,v+3.49,.49):
                f.ledge(m.silver,0,y,f.w,.17,.94,.56)
        for u in (-1,1):
            f.block(m.cream,u*(f.w/2-.39),27.17,.72,160.01,.9)
    for f in shell(m.glass,-2.31,7.81,48.72,7.85,27.17,164.64):
        curtain(m,f,27.22,164.62,34,1.22,m.grey,.53,.31,True)
        if f.w>20:
            for u in row(18,f.w):
                for v in np.arange(29.69,163.06,4.05):
                    f.block(m.silver,u,v,.083,.98,.48)
    for f in shell(m.grey,-4.69,-12.87,46,31.47,186.64,190.4):
        service(m,f,186.84,3.49)
    for x in (-28.03,-4.42,17.13):m.plant(x,-15,190.42,3)
    # A perforated metal sign frame, without tenant logos, ends below the mast.
    for f in sides(rect(-4.69,-13.33,51.16,36.34)):
        fins(f,m.silver,round(f.w/5.03),186.71,197.33,.39,0,.29)
        for y in [190.43,194.18,196.77]:f.course(m.silver,y,.56,.43)
        f.course(m.glow,196.67,.091,.37)
    m.silver.add_cylinder(-30.32,27.01,3.85,.61,.13,194.76,segments=12)
    m.beacon.add_sphere(-30.32,221.78,3.85,.17,.22,.17,4,7)


def hordern(m):
    # The long eastern footprint includes a nine-storey north wing and the
    # distinct twelve-storey south block. Keep the low roof between them.
    lot=outline((-30.2,71.76),(25.71,72.06),(29.92,-67.72),(-31.41,-67.42),
                (-31.31,-17.26),(-25.31,-17.07),(-24.41,51.88),(-29.76,51.88))
    retail(m,lot,15.64,1,4,m.sand)
    for x,z,w,d,t in ((3.26,38.68,46.05,66.47,43.12),(-.81,-56.9,60.07,20.32,32.11),
                      (21.01,-39.34,13.09,14.96,32.11)):
        fs=shell(m.glass,x,z,w,d,15.6,t)
        for f in fs:curtain(m,f,15.7,t,round((t-15.6)/3.52),1.67,m.stone,.78)
        parapet(m.lime,fs,t)
        if w>30:roof(m,x,z,w*.51,d*.59,t,4.26)
    # Narrow stepped west end, long balcony wall, high circular roof plant.
    plan=outline((-15.04,-13.91),(-10.82,-13.91),(-10.82,-10.31),(-6.01,-10.31),
                 (-6.01,-6.56),(26.76,-6.56),(27.62,-31.75),(-6.46,-31.75),
                 (-6.46,-27.23),(-11.17,-27.23),(-11.17,-22.71),(-15.04,-22.71))
    fs=skin(m.lime,plan,15.63,148.46)
    for j,f in enumerate(fs):
        if j in (4,6):
            for s in (-1,1):
                balconies(m,wall(f,8*s,7.91),16,147.68,2,42,m.sand)
            apartments(m,wall(f,0,7.21),16.01,147.64,2,42)
            for u in (-14.51,14.51):apartments(m,wall(f,u,3.42),16,147.62,1,42)
        elif j==5:
            balconies(m,wall(f,0,18.41),16,147.81,4,42,m.lime)
        else:
            apartments(m,f,16.03,147.66,max(1,round(f.w/4.91)),42,detail=False)
        f.course(m.lime,147.68,.94,.53)
    for f in shell(m.stone,10.91,-18.75,33.82,9.13,148.42,153.48):
        service(m,f,148.71,4.36,m.lime)
    m.silver.add_cylinder(12.24,150.23,-18.74,6.53,6.41,5.66,segments=28)
    m.grey.add_cylinder(12.24,155.79,-18.74,6.61,6.61,.21,segments=28)


def aspect(m):
    # Slim stair-like end returns and serrated balconies at 2A Cunningham.
    t=outline((-14.06,8.91),(-.46,9.36),(-.46,17.14),(6.46,17.18),(6.46,-19.18),
              (.31,-18.62),(-.66,-11.02),(-4.36,-9.34),(-9.39,2.75),(-11.97,3.39))
    retail(m,t,12.23,0,3,m.cream)
    fs=skin(m.cream,t,12.14,121.37)
    for j,f in enumerate(fs):
        if j==3:
            for i,u in enumerate(row(6,f.w)):
                g=wall(f,u,f.w/6-.46)
                if i in (0,5):
                    apartments(m,g,12.32,121.45,2,35)
                else:
                    p=g.at-g.dir*g.w/2
                    q=g.at+g.dir*g.w/2+g.dir*.69j
                    balconies(m,Face(p,q),12.44,121.41,1,35,m.lime,1.11)
        elif j in (0,7,9):
            balconies(m,f,12.44,121.39,max(2,round(f.w/4.01)),35,m.cream,1.22)
        elif f.w>3.14:
            apartments(m,f,12.51,121.37,max(1,round(f.w/3.91)),35)
        f.course(m.stone,120.97,.86,.61)
        if j in (2,4):
            for y in (38.49,85.1,110.55):
                f.course(m.lime,y,.52,1.27)
                f.course(m.grey,y+.74,.14,1.09)
    shell(m.stone,2.64,-3.26,6.48,20.71,121.38,125.21)
    for f in shell(m.ink,2.89,11.01,6.17,11.43,121.38,136.77):
        curtain(m,f,121.47,136.67,5,1.12,m.lime,.57)
        fins(f,m.cream,3,121.38,137.48,.37,0,.27)
    for y in np.arange(125.68,137.34,1.63):
        box(m.cream,2.74,15.77,7.43,3.08,y,y+.36)
    for u in row(4,20.78):
        for y in np.linspace(12.73,118.23,35):
            fs[3].block(m.silver,u,y,.105,1.16,1.57)
            fs[3].ledge(m.grey,u,y+1.13,4.57,.116,1.63,1.46)
    for s in [-1,1]:
        m.grey.add_cylinder(2.9+s*2.37,136.74,9.46,.14,.07,3.11,segments=8)
        m.beacon.add_sphere(2.9+s*2.37,139.85,9.46,.13,.15,.13,4,7)
    for u,v in [(2.43,-7),(-5.56,4.75)]:
        m.plant(u,v,125.23 if u>0 else 121.38,2)


def civic(m):
    # PTW addition atop the existing Sydney Masonic Centre. Exposed diagonal
    # concrete braces and a ribbed transition to the rounded upper plate.
    g=ring(.92,.57,46.9,38.54,4.29,5)
    fs=skin(m.glass,g,-3.27,16.93)
    for j,f in enumerate(fs):
        if f.w>5:
            curtain(m,f,.39,16.67,3,1.67,m.silver,.31)
            for i,u in enumerate(row(6,f.w-3.32)):
                for s in [-1,1]:
                    f.line(m.cream,u,.66,u+3.4*s,15.82,.84,1.53,10)
            if j==5:
                m.entry(f,0,.47,8.32,4.72,3,3.11)
                m.steps(f,0,.45,9.11,5)
    skin(m.cream,ring(1,.44,54.66,45.14,5.25,7),15.66,28.64)
    for f in sides(ring(1,.44,54.66,45.14,5.25,7)):
        f.course(m.stone,16.13,.35,.18)
        f.course(m.lime,28.46,.58,.32)
        f.course(m.light,15.94,.071,.12)
        if f.w>15:
            fins(f,m.stone,round(f.w/2.38),16.14,28.56,.064,.015,.063)
    x,z=-9.99,5.41
    box(m.stone,x,z,15.38,17.3,28.51,37.1)
    narrow=ring(x,z,16.03,18.02,2.1,7)
    broad=ring(x,z,33.26,35.09,3.56,7)
    for a,b in zip(sides(narrow),sides(broad)):
        m.cream.add_quad(a.p(-a.w/2,30.49),a.p(a.w/2,30.49),
                         b.p(b.w/2,40.92),b.p(-b.w/2,40.92))
        for u in np.linspace(-.5,.5,max(2,round(b.w/.67)),endpoint=False):
            m.stone.add_tube(a.p(u*a.w,30.49,.067),b.p(u*b.w,40.83,.067),.095,6)
    for f in skin(m.ink,broad,40.81,130.13):
        n=max(1,round(f.w/2.17))
        fins(f,m.cream,n,40.86,130.19,.41,0,.35)
        for y in np.linspace(40.9,126.49,24):
            f.ledge(m.cream,0,y,f.w+.054,.91,.41)
            f.ledge(m.stone,0,y+.85,f.w+.06,.16,.47)
            if f.w>5:
                for u in row(n,f.w):
                    f.panel(m.grey,u,y+2.88,f.w/n-.27,.067,.07)
                    f.ledge(m.silver,u,y+1.06,.063,2.56,.16)
        rooms(m,f,n,41,130,24,n)
        f.course(m.cream,129.36,2.64,.37)
    m.plant(-10.2,5.3,130.14,5)
    m.plant(14.06,-5.2,28.66,4)
    box(m.stone,-19.4,-19.21,15.6,14.03,-2.93,27.1)


def inmark(m):
    # Shared lot handled once. The second export owns the eastern Capitol.
    lot=outline((-26.9,-20.6),(-32.1,-3.1),(-15.9,-1.5),(-17.5,12.7),(-23.7,13.2),
                (-32.1,19.1),(-17.4,34.5),(-1.8,21.3),(9.1,21.1),(9.1,15.7),
                (16,14.1),(16.7,20.8),(32.5,20),(32,-16.7),(8,-19.9),(-6.1,-28))
    fs=retail(m,lot,23.88,5,6,m.silver)
    for u in row(13,16.21):
        fs[5].block(m.brass if int(u)%2 else m.rose,u,6.7,.54,16.79,.19,.78)
    lower=outline((-16.3,-27.76),(-26.28,-15.84),(-28.62,-3.04),(-10.24,-1.59),
                  (-9.68,-7.66),(5.01,-7.53),(7.43,-19.65),(-6.24,-27.7))
    for i,f in enumerate(skin(m.glass,lower,23.88,64.04)):
        if f.w<5:continue
        if i in (0,1,2,6):balconies(m,f,23.99,63.88,round(f.w/4.2),13,m.lime,1.21)
        else:curtain(m,f,23.91,63.91,13,1.36,m.silver,.32,.23,True)
        f.course(m.cream,63.74,.57,.51)
    roof(m,-11.98,-16.4,11.41,7.66,64.08,3.52)
    tall=outline((8.26,-19.58),(5.27,-2),(31.09,-4.43),(31.72,-16.54))
    for j,f in enumerate(skin(m.blue,tall,23.81,118.29)):
        curtain(m,f,23.89,118.17,29,1.26,m.silver,.29,.27)
        g=wall(f,-f.w*.211,f.w*.477,.21)
        balconies(m,g,24.02,118.18,3,29,m.lime if j==0 else m.grey,1.03,solid=j==0)
        for s in [-1,1]:f.block(m.silver,s*(f.w/2-.14),23.89,.27,95.12,.44)
    roof(m,20.11,-11.16,11.19,6.63,118.18,3.09,m.grey)
    # Rooftop signal frame above the glass blade.
    for x in (10.66,14.03):
        for z in (-12.84,-9.46):
            box(m.silver,x,z,.19,.19,118.22,128.7)
    for f in sides(rect(12.34,-11.15,3.43,3.45)):
        for y in (118.26,122.18,128.45):f.course(m.silver,y,.21,.21)
        f.line(m.silver,-1.72,122.28,1.72,128.63,.088,.06)
        f.line(m.silver,1.72,122.28,-1.72,128.63,.088,.06)
    m.beacon.add_sphere(12.44,128.83,-11.01,.17,.17,.17,4,7)
    box(m.grey,12.42,-11.01,3.47,3.52,128.62,128.75)


def capitol(m):
    # Separate 32-storey eastern component over the common podium. A narrow
    # buried core keeps independent placements rooted in ground.
    box(m.grey,22.81,6.62,4.81,5.34,-2.97,24.18)
    mid=outline((-17.38,12.84),(-5.73,24.57),(-1.91,21.27),(8.94,20.99),
                (8.95,15.58),(13.31,7.71))
    for i,f in enumerate(skin(m.glass,mid,23.84,64.26)):
        if f.w>6:
            curtain(m,f,23.97,64.26,13,1.18,m.dark,.71,.24,True)
            if i!=5:balconies(m,wall(f,0,f.w-.64,.39),24.16,63.73,max(1,round(f.w/4)),13,m.grey)
            f.course(m.cream,63.74,.71,.53)
    m.plant(1.73,15.26,64.26,4)
    east=outline((13.01,-2.34),(14.73,14.04),(16.11,13.92),(16.87,20.59),
                 (32.24,19.84),(31.09,-4.04))
    for k,f in enumerate(skin(m.ink,east,23.84,104.97)):
        curtain(m,f,23.95,104.76,25,1.18,m.grey,.44,.21,True)
        if f.w>5:
            g=wall(f,0,f.w*.79,.33)
            balconies(m,g,23.96,104.88,max(1,round(g.w/3.46)),25,m.cream,1.03)
            for u in [-1,1]:
                f.block(m.cream,u*(f.w/2-.51),23.96,.86,81.72,.71)
            for x in row(round(g.w/2.76),g.w):
                for v in np.linspace(24.23,102.1,25):g.block(m.grey,x,v,.13,1.16,1.09)
    roof(m,23.7,6.73,10.31,13,104.96,3.04)


def miramar(m):
    # Former warehouse frontage on Pitt Street. Double verandah and narrow
    # pitched pediment over the recessed ground entry.
    fs=shell(m.lime,.71,-.28,49.82,39.02,-2.97,16.54)
    for k,f in enumerate(fs):
        if k==3:
            for v in (.54,5.06,9.62):
                f.course(m.stone,v, .39,1.34)
                for u in row(9,f.w-2.31):
                    m.window(f,u,v+.49,1.39,2.56,1,m.stone,.24)
                    f.arc(m.grey,u,v+3,.68,.42,.098,.31,6)
            m.entry(f,0,.48,8.47,3.66,3,3.26)
            m.steps(f,0,.47,8.93,5)
            for u in row(8,f.w-1.76):
                f.block(m.stone,u,.39,.31,14.38,1.37)
            for y in (5.67,10.22):
                f.course(m.dark,y,.091,.14,0,1.19)
                f.course(m.dark,y+.92,.091,.14,0,1.19)
                for u in row(91,f.w-.44):
                    f.ledge(m.dark,u,y,.045,.93,1.29,1.21)
            for u in (-8,8):
                f.line(m.stone,u,13.94,0,16.29,.24,.94)
        else:
            apartments(m,f,.8,16.53,round(f.w/4.07),4)
        for y in (4.28,9.01,14.07,16.19):f.course(m.stone,y,.41,.47)
    # Sand-coloured side shafts step back from the red centre. Two slender
    # green columns are visible across the recessed mid-level balcony.
    axis=rect(.21,.79,22.11,35.41)
    for k,f in enumerate(skin(m.sand,axis,16.51,109.21)):
        if k%2:
            mid=wall(f,.12,13.52,.23)
            mid.block(m.brick,0,16.52,13.52,96.67,.48,-.27)
            g=wall(mid,0,13.48,.51)
            apartments(m,g,16.66,112.33,5,32,glass=m.blue)
            g.panel(m.ink,0,60.53,13.47,5.69,.35)
            for u in (-3.49,3.49):
                m.green.add_cylinder(*g.p(u,60.51,.63),.61,.54,5.66,segments=12)
                m.green.add_cylinder(*g.p(u,65.84,.63),.63,.89,.54,segments=12)
            for s in [-1,1]:
                h=wall(f,12.32*s,9.88)
                apartments(m,h,16.66,109.19,3,31)
                h.course(m.brick,60.46,3.02,.29)
                h.block(m.stone,2.32*s,16.63,.74,94.62,.59)
        else:
            apartments(m,f,16.68,109.17,7,31,detail=False)
            f.course(m.brick,60.46,3.02,.31)
        f.course(m.lime,108.97,.61,.57)
    roof(m,1.02,.58,15.76,11.43,109.16,6.84,m.brick)
    for x in (-17.62,19.51):m.plant(x,6.03,16.55,4)


def cutler(m):
    # Campbell Street block. Nearly unbroken rough stone at the two ends.
    lot=outline((-20.27,1.96),(-8.76,3.84),(-8.9,17.13),(18.23,17.13),
                (17.53,7.71),(13.12,7.47),(12.89,-1.11),(17.64,-1.11),(17.43,-13.78),(-20.76,-14.91))
    retail(m,lot,8.49,2,2,m.rose)
    for k,f in enumerate(skin(m.rose,lot,8.46,106.93)):
        if k in (2,8,9):
            g=wall(f,0,f.w-1.81)
            g.panel(m.ink,0,8.72,g.w,91.44)
            n=max(2,round(g.w/8.49))
            fins(g,m.rose,n,8.64,100.63,1.11,.03,.58)
            fins(g,m.dark,4*n,8.73,100.14,.16,.04,.11)
            rooms(m,g,n*4,8.74,100.28,23,k,4)
            for y in np.linspace(8.61,96.66,23):
                g.course(m.rose,y,1.72,.81)
                for u in row(n,g.w):
                    g.ledge(m.sand,u,y+.09,g.w/n-.36,.15,.92,.79)
                    for x in row(3,g.w/n,u):
                        g.block(m.grey,x,y+1.82,.081,1.77,.29)
                        g.ledge(m.grey,x,y+2.95,g.w/n/3,.076,.29)
                    for x in row(5,g.w/n,u):
                        g.ledge(m.stone,x,y,.055,1.77,.886,.8)
        else:
            for y in np.arange(9.82,100.1,3.99):
                f.ledge(m.sand,0,y,f.w,.065,.12)
            if f.w>7:
                for y in np.linspace(10.13,95.15,23):
                    f.panel(m.ink,-f.w*.22,y,1.11,2.43)
                    f.ledge(m.brick,-f.w*.22,y-.3,1.18,.34,.29)
            for u in row(max(1,round(f.w/2.96)),f.w):
                f.block(m.sand,u,8.61,.061,91.86,.172)
        f.course(m.rose,100.57,7.43,.46)
        fins(f,m.sand,max(1,round(f.w/.49)),100.68,107.93,.073,.43,.051)


def museum(m):
    # Restored red-brick street elevation. Round-arched top windows, stone
    # voussoirs, paired circular attic openings and a deep entrance cornice.
    fs=shell(m.brick,0,0,40.49,37.82,-3.08,22.38)
    for k,f in enumerate(fs):
        n=10 if k%2==0 else 9
        for y in (4.92,8.56,12.23,15.97,21.71):f.course(m.sand,y,.44,.51)
        for i,u in enumerate(row(n,f.w-1.74)):
            for y in (1.02,5.47,9.14,12.88,16.63):
                if k==1:
                    m.window(f,u,y,2.37,2.67,1,m.sand,.32,i%4==0)
                    if y>16:
                        f.arc(m.sand,u,y+2.66,1.21,1.32,.235,.52,10,glass=m.ink)
                    elif y>5:
                        for x in row(5,2.22,u):
                            f.block(m.sand,x,y-.48,.19,.41,.52)
                else:
                    f.panel(m.ink,u,y,2.61,2.46)
                    f.ledge(m.stone,u,y-.17,2.78,.18,.38)
            f.block(m.rose,u-f.w/n/2,4.41,.56,17.77,.42)
            if k==1 and i in (0,8):
                f.block(m.brick,u,17.05,3.06,4.37,.54)
                f.arc(m.sand,u,19.34,1.01,1.05,.214,.62)
                f.arc(m.sand,u,19.34,1.01,-1.05,.214,.62)
    m.entry(fs[1],0,.54,4.16,3.36,2,.98)
    m.steps(fs[1],0,.52,5.76,5)
    # The side wall is largely blind brick. Faceted glass bays and balconies
    # face Castlereagh Street. Keep the shallow mitres in the crown profile.
    top=outline((-5.26,-5.91),(-2.14,-5.39),(-2.12,19.81),(15.62,19.19),
                (15.89,6.55),(13.63,1.34),(11.46,-13.23),(8.52,-19.01),(-5.98,-18.97))
    for k,f in enumerate(skin(m.brick,top,22.37,105.58)):
        if k in (2,7):
            for y in np.linspace(22.87,104.61,27):
                f.course(m.stone,y,.123,.181)
            for v in (96.56,99.69,102.82):
                m.window(f,2.71,v,2.81,1.66,1,m.brick,.26)
            g=wall(f, f.w/2-1.48,2.96)
            curtain(m,g,22.76,105.52,27,1.36,m.stone,.54)
            g.panel(m.glass,0,22.78,g.w,82.8,.011)
        elif f.w>4.5:
            balconies(m,f,22.4,105.44,max(1,round(f.w/3.61)),27,m.rose,1.11)
            for u in row(max(1,round(f.w/3.41)),f.w):
                for y in np.linspace(23.11,102.83,27):
                    f.block(m.grey,u,y,.12,1.09,1.16)
                    f.ledge(m.silver,u,y+.33,2.57,.086,1.27,1.06)
        f.course(m.grey,105.41,.31,.46)
        f.course(m.dark,106.91,.09,.19)
        fins(f,m.grey,max(1,round(f.w/1.66)),105.59,106.99,.189)
    m.plant(-12.04,3.59,22.41,4)


def summit(m):
    # Staggered H seen behind the separate older George Street frontages.
    lot=outline((-27.87,22.81),(-14.37,22.78),(-11.91,6.13),(-3.67,7.31),(-4.23,11.86),
                (7.72,13.48),(8.46,8.81),(12.14,9.23),(11.43,13.92),(26.37,16.04),
                (31.44,-18.76),(16.98,-20.72),(14.69,-5.03),(9.01,-5.86),(9.23,-7.86),
                (-3.44,-9.61),(-3.63,-7.73),(-9.18,-8.7),(-7.52,-19.72),(-20.82,-20.66),
                (-22.66,-9.15),(-26.01,-9.54),(-28.74,10.18),(-25.88,10.56))
    retail(m,lot,14.74,9,4)
    for k,f in enumerate(skin(m.cream,lot,14.69,99.94)):
        if k in (9,21):
            balconies(m,wall(f,0,f.w*.84),14.82,99.86,5,28,m.lime,1.58)
            for s in (-1,1):
                u=s*f.w*.463
                apartments(m,wall(f,u,f.w*.069),14.91,99.84,1,28)
            f.course(m.stone,99.39,1.16,2.46)
        elif k in (4,11,14,17,1):
            balconies(m,f,14.82,99.74,max(2,round(f.w/4.16)),28,m.stone,.89)
        elif f.w>4.52:
            for v in np.linspace(15.41,99.49,28):
                f.ledge(m.stone,0,v,f.w,.073,.127)
            apartments(m,wall(f,-f.w*.28,1.78),15.23,99.66,1,28)
        f.course(m.cream,99.81,.53,.35)
    for u,v in [(-18,1.15),(21.4,-.81)]:
        roof(m,u,v,10.31,17.82,99.87,3.13)


def regis(m):
    # Historic corner retail base with masonry courses and a drum of glazing.
    base=ring(0,0,36.52,38.33,4.19,5)
    for k,f in enumerate(skin(m.sand,base,-3.01,14.73)):
        for v in np.arange(.28,14.36,.67):
            f.panel(m.lime,0,v,f.w,.043,.031)
        if f.w>4:
            for x in row(6,f.w):
                for v in (.64,5.26,9.44):
                    m.window(f,x,v,3.12,3.49,2,m.lime,.27)
            if k==11:m.entry(f,0,.58,9.62,4.19,3,2.51)
        else:
            for v in (.66,5.36,9.65):
                f.panel(m.glass,0,v,f.w-.12,3.81,.114)
        for y in (4.64,13.34,14.41):f.course(m.lime,y,.36,.61)
    for k,f in enumerate(skin(m.cream,ring(0,0,35.47,36.47,3.44,5),14.64,97.36)):
        if f.w<3:
            # Stacked curved balcony brows with narrow metal rails.
            f.panel(m.ink,0,14.92,f.w,82.42)
            for y in np.linspace(14.9,94.89,33):
                f.ledge(m.lime,0,y,f.w+.32,.43,1.04)
                f.ledge(m.silver,0,y+1.37,f.w+.27,.09,1.02,.83)
                f.panel(m.glass,0,y+.49,f.w+.27,.83,.89)
            continue
        if k in (5,17):
            apartments(m,f,14.96,97.13,9,33,detail=False)
            for s in (-1,1):
                f.block(m.stone,9.3*s,14.9,.53,82.44,.52)
        else:
            for u in [-8.5,0,8.5]:
                balconies(m,wall(f,u,6.58),14.87,97.31,2,33,m.lime,.83,solid=True)
                f.block(m.stone,u-3.41,14.84,.42,83.17,.89)
        f.course(m.lime,96.88,1.21,.68)
    roof(m,0,-.77,17.88,19.64,97.28,3.72,m.stone)


def goulburn(m):
    # A four-bay precast slab at an angle to the street.
    t=outline((-10.96,20.11),(11.63,19.93),(11.63,16.69),(12.77,16.69),
              (12.77,-16.86),(10.97,-16.86),(10.86,-20.01),(-10.91,-20.09),
              (-10.91,-17.51),(-12.76,-17.31),(-12.76,16.74),(-11.21,16.74))
    lobby(m,t,7.82,6,.41,m.stone,5.22,2.68)
    for i,f in enumerate(skin(m.ink,t,7.78,95.69)):
        if f.w<5:
            f.course(m.stone,7.79,87.9,.43)
            continue
        n=4 if f.w<25 else 6
        fins(f,m.stone,n,7.76,96.38,.68,.043,.48)
        fins(f,m.grey,n*3,7.76,95.56,.22,.036,.089)
        rooms(m,f,n*3,7.91,95.64,24,i)
        for y in np.linspace(7.97,92.01,24):
            f.course(m.stone,y,1.29,.51)
            f.course(m.lime,y+1.19,.18,.57)
            for u in row(n,f.w):
                f.block(m.grey,u,y+1.31,f.w/n-.44,.076,.71)
                for a in row(3,f.w/n,u):
                    f.ledge(m.lime,a,y+.28,.054,.92,.587,.51)
                    f.ledge(m.grey,a,y+2.79,f.w/n/3,.068,.22)
        f.course(m.lime,95.14,1.29,.64)
    for f in shell(m.stone,0,-.41,21.63,30.01,95.62,100):
        service(m,f,96.77,2.91,m.stone)


# CVU rank (as reconciled by the Sydney inventory), builder, slug, local title,
# completion, physical shaft part, heading, focus azimuth, reference keys.
PROJECTS={
    8:(world,'world-tower','世界塔',2004,581495845,-10.1,145,'r81 r84 r8c0 r8c2 r8c4 r8c6 r8c8 r52w5'),
    12:(latitude,'latitude','纬度大厦 · 安永办公楼',2004,547012467,-11.4,-58,'r120 r122 r12c0 r12c2 r12c6 r12c8'),
    36:(hordern,'hordern-towers','霍登公寓大楼',1999,538108139,-11.2,64,'r36c0 r36c2'),
    52:(aspect,'aspect-tower','世界广场奎斯特公寓',2008,None,-13.4,79,'r52c0 r52w0'),
    69:(civic,'civic-tower','市民塔与悉尼共济会中心',2004,232516676,-10.6,41,'r690 r691 r692 r69c0 r69c2 r69c4 r69c8'),
    76:(inmark,'inmark-tower','英马克大厦',2011,548836483,35.1,-96,'r76c0 r76c2 r76c4 r76c6 r76c8'),
    102:(miramar,'miramar-apartments','米拉马尔公寓',1993,538117159,-12.9,-114,'r102c0 r102c2 r102c4 r102c6 r102c8'),
    112:(capitol,'meriton-capitol','美利通国会公寓酒店',2011,548836482,35.1,59,'r112c0 r112c2 r112c4 r112c6 r112c8'),
    113:(cutler,'roden-cutler-house','罗登·卡特勒大厦',1975,None,-15.6,12,'r1130 r113c0 r113c4 r113c6 r113c8'),
    115:(museum,'museum-towers','博物馆公寓楼',1988,548836462,-6.4,123,'r115c0 r115c4 r115c6 r115c8 r115w3 r115w6'),
    121:(summit,'the-summit','峰景公寓',2000,None,-9.1,134,'r121c0 r121w1 r121w2 r121w3'),
    126:(regis,'regis-castlereagh','丽晶公寓 · 卡斯尔雷街塔楼',1998,None,-4.9,42,'r126c0 r126c2 r126c4 r126c6 r126c8'),
    131:(goulburn,'59-goulburn-street','古尔本街59号',1975,None,-36.4,164,'r131c0'),
}
AUDITS={
    8:('A series of blue glass setbacks rises above the white-framed balcony wings to a narrow service blade. The street facade has two projecting balcony banks and a lower yellow screen.',
       '蓝玻璃塔楼逐段内收，阳台由浅色框架围合。屋顶一侧设狭长竖井和蓝色灯箱。',
       'Twelve mapped parts describe one residential tower. The highest component is tagged as 83 levels, which includes the crown in this geometry. CVU lists 73 above-ground floors. The open room bays and step heights are inferred from photographs.',
       'A night photograph shows a distinctly blue rooftop lantern above scattered warm rooms.',[]),
    12:('Deep blue glass office planes meet a lighter vertical frame. The podium has greenish bands, projecting white floor edges and a thinner upper plate near a tall mast.',
        '绿蓝色条窗裙楼上方，办公塔身以浅色竖框分格。屋顶空框旁立有一根细长桅杆。',
        'The 45-storey mapped part anchors the tower on the seven-level parcel. The recessed upper roof and mast lengths follow image proportions. Tenant signage omitted.',
        'Crown frame and lobby strips interpreted from the daytime structure.',[]),
    36:('Cream residential walls, repeated central recesses and balcony stacks sit below a cylindrical silver plant enclosure. North and south wings are markedly lower.',
        '米色楼身中部设深凹阳台，屋顶带圆柱形机房。南北侧的商业翼楼明显较低。',
        'One tower above the elongated shared shopping parcel. The 48-level part sets the main plate and the 50-level strip informs the plant. The other two mapped wings are nine and twelve levels.',
        'Warm balcony interiors and shops inferred.',[]),
    52:('Angular cream balconies and staggered projecting end bays define a narrow wedge. The top tiers continue above the main parapet to short aerials.',
        '浅色转折阳台沿楔形塔身排布，端部高出屋面，分层退至小型天线。',
        'Listed by CVU as Quest World Square Apartments, tagged Aspect Tower on Cunningham Street. The tower and parcel are exceptionally narrow. Placement retains the triangular plan. Rear walls are estimates.',
        'Sparse rooms and warm entry accents inferred.',[]),
    69:('The Masonic Centre has a Brutalist concrete podium and sloping braces. A fan of narrow concrete ribs spreads out from the core into a rounded rectangular perimeter and close white window grid.',
        '会所的斜撑托起厚重混凝土基座，塔身由核心筒向外展开，圆角立面排列细密的浅色窗框。',
        'PTW identifies 24 levels of office space over the earlier hall. A contemporary property disclosure gives late 2004 completion. The tall-building database gives 1994 and 35 above-ground levels. Retain the total count and architectural height, modelling 24 upper office courses.',
        'Soft soffit, shop and room illumination inferred.',
        ['https://www.ptw.com.au/project/civic-tower','https://www.nsx.com.au/ftp/news/BSX.PFD.11.1437.1558.pdf#page=1',
         'https://www.cityofsydney.nsw.gov.au/-/media/corporate/files/2020-07-migrated/files_1/1-sydney-masonic-centre-279-283-castlereagh-st.pdf?download=true#page=4']),
    76:('The narrow blue glass tower has projecting white balcony slabs. Faceted lower balconies continue into a wider wing. A freestanding square metal frame stands above the roof.',
        '蓝色高层与较低的折面翼楼相连，白色阳台板向外挑出，屋顶另设方形金属框架。',
        'The common mapped podium belongs to this asset. The higher shaft is way 548836483, flanked by the 19-storey way 548836480. The adjoining Meriton tower and its own lower wing are exported separately. Roof frame ornament simplified. Both shafts are distinct. Small projecting window frames can intersect along the shared edge of the attached wings. The junction has not been surveyed.',
        'Shop canopy and scattered rooms inferred.',[]),
    102:('Warm red brick centre between light apartment wings. The recessed space at mid-height contains green columns. A pediment and two tiers of dark iron balconies face Pitt Street.',
         '红砖主立面夹在浅色翼楼之间，中部凹廊带绿色柱子，沿街旧楼保留两层铁栏阳台和三角门楣。',
         'Mapped 128 m parent conflicts with the 116 m CVU height. Main plate follows the 38-storey component. Ironwork spacing and the offset recess are photographic estimates.',
         'Entry and occupied apartment lighting inferred.',[]),
    112:('Stepped silver-grey rear walls flank dark recessed balconies with light projecting guardrails. Lower wing with a contrasting glazed frontage on Campbell Street.',
         '银灰墙板之间嵌着深色内凹阳台，栏板边线向外突出，低层翼楼朝向坎贝尔街。',
         'The eastern 32-storey component is way 548836482. Lower wing way 548836481. The shared podium is supplied by Inmark Tower, so only a support core descends below it here. Adjacent bank frontage excluded. Both shafts are distinct. Small projecting window frames can intersect along the shared edge of the attached wings. The junction has not been surveyed.',
         'Discrete balcony soffit and guest-room illumination inferred.',[]),
    113:('Brown precast street block with strong vertical divisions, recessed ribbon glazing, a deep blank parapet and vertical slots on the otherwise solid ends.',
         '棕色预制墙板与深凹横窗逐层交替，端墙以窄竖缝开窗，顶部由厚女儿墙收边。',
         'The tower inventory and OSM agree on 108 m and 30 levels. A leasing listing describes 19 storeys. Exterior courses are photo-derived and do not establish the internal floor plan.',
         'Soft street and office lights inferred.',
         ['https://www.realcommercial.com.au/for-lease/property-roden-culter-house-24-campbell-street-haymarket-nsw-2000-505258972']),
    115:('A red brick heritage street front has a row of arched upper windows and circular end openings. The new brick tower has a nearly blank flank, faceted corner glazing and projecting balconies.',
         '红砖旧楼顶层设拱窗和圆形开孔，上方公寓楼一侧大面积实墙与转角玻璃窗形成对照。',
         'Lowest six levels represent the retained frontage. Projecting mitres and transition to the newer tower are simplified. Ornament spacing approximates the photographs.',
         'Entrance and occupied rooms inferred.',[]),
    121:('Pale apartment slab with a projecting brow and a deep central stack of railed balconies. Secondary wings extend beyond the blank side walls.',
         '浅色公寓楼有突出的屋檐和连续内凹阳台，实墙两边的翼楼前后错落。',
         'Mapped stepped H footprint retained. The older commercial frontage on George Street is independently mapped. Its masonry belongs to the surrounding district.',
         'Lobby and apartment light estimated.',[]),
    126:('Pale apartment wings over a coursed sandstone-coloured base. Repeated rounded balcony corners turn the elevation toward the intersection.',
         '石材基座上升起浅色公寓楼，层叠的弧形阳台沿街角转折。',
         'This record covers only the Castlereagh Street tower. The lower Pitt Street and Campbell Street buildings remain in the background. Representative corner radii fitted from photographs.',
         'Entry and room light inferred.',[]),
    131:('Rectangular office slab at a diagonal to the street. Four precast bays with triple dark lights, projecting sill lines and a narrow offset rooftop enclosure.',
         '办公楼斜置于街边，窄面分四开间，内设三联深色窗和横向挑檐，屋顶设备间向内退进。',
         'Single available tower photograph. Base entry and reverse elevation are estimates. The 100 m architectural height is included at the threshold.',
         'Interior and entry light inferred.',[]),
}


def configure(ground,inventory):
    rs=load(RAW.parent/'planning/raster-summary-extensions.json')
    osm=inventory['sources'][0]
    credits=[dict(name='© OpenStreetMap contributors via BBBike Sydney',license='ODbL-1.0',
                  url=osm['attribution'],source=osm['url'],sha256=osm['sha256'],
                  notes='Building and road geometries and individual building parts. '+osm['timestamp']),
             *rs['sourceCredits'][:2],dict(name=CREDIT,license='CC-BY-4.0',url='https://creativecommons.org/licenses/by/4.0/',
                 notes='Original parametric models. Photographs used only as visual reference.')]
    save(REF/'footprint-inventory.json',dict(inventory,raster=rs['regions']['world-square-liverpool'],
         rasterMethod=rs['method'],scope='Named detail rectangle across the World Square and Liverpool Street precinct in City of Sydney LGA 17200.'))
    w,s,e,n=ground.bounds
    def route(name,a,b,alt=None,pitch=6):
        angle=degrees(atan2((b[0]-a[0])*cos(radians(a[1])),b[1]-a[1]))%360
        def h(p):
            return alt if alt is not None else round(ground.sample(*p)+.32,3)
        return dict(name=name,lon=a[0],lat=a[1],altM=h(a),endLon=b[0],endLat=b[1],
                    endAltM=h(b),headingDeg=round(angle,2),pitchDeg=pitch)
    points=dict(overview=dict(name='从东北俯瞰世界广场',lon=151.20917,lat=-33.87634,altM=322,
                              headingDeg=235,pitchDeg=-31,distanceM=402),
                walk=route('沿卡斯尔雷街向北',(151.208569,-33.878139),(151.208696,-33.877124)),
                drive=route('沿古尔本街向东',(151.20398,-33.877601),(151.20554,-33.877741)),
                drone=route('沿利物浦街飞向世界塔',(151.20892,-33.87681),(151.20621,-33.876398),91,-9))
    config=dict(schemaVersion='theworld.region/v1',id=str(ROOT),adcode='17200',
                name='悉尼 · 世界广场与利物浦街',nameEn='Sydney · World Square and Liverpool Street',
                description='从世界塔的蓝色灯箱和纬度大厦的细长桅杆，望向古尔本街的混凝土悬挑市民塔。',
                origin=dict(lon=(w+e)/2,lat=(s+n)/2,altM=0),bounds=ground.bounds,
                coordinateSystem=rs['coordinateSystem'],license=LICENSE,attribution=credits,
                spawnPoints=points,waterLevelM=.03,minimumBuildingAreaM2=.1,
                cbdBoxes=[ground.bounds],scenicBoxes=[],lighting=dict(glassGain=.155,facadeGain=.62,roadGain=.27))
    save(ROOT/'manifest.json',config)
    return [credits[0],credits[-1]]


def build_towers(ground,tall,credits):
    with zipfile.ZipFile(SOURCE) as archive:
        features=json.loads(archive.read('world-square-liverpool/building.geojson'))['features']
    sites={f['properties']['uid']:shape(f['geometry']) for f in features}
    parts={f['properties']['uid']:shape(f['geometry']) for f in load(RAW/'osm/building-parts.geojson')['features']}
    photos=load(REF/'reviewed.json')['photos']
    entries=[]
    for key,rec in sorted(tall.items()):
        fn,slug,cn,year,part,yaw,az,views=PROJECTS[key]
        summary,zh,model,night,extra=AUDITS[key]
        h=rec['heightM']
        uid=rec['uid']
        way=int(uid.split('/')[1])
        parent=sites[uid]
        src=[rec['osmUrl']]+rec['references']+extra
        tags={}
        if part:
            part_uid='way/'+str(part)
            assert part_uid in rec['parts']
            if rec.get('sharedPodium'):
                assert part_uid==rec['physicalTowerPart']
            src+=['https://www.openstreetmap.org/'+p for p in rec['parts']]
            pt=parts[part_uid].centroid
            tags.update(towerPartId=part_uid,focusLon=pt.x,focusLat=pt.y)
        # Both entries above the shared parent use the same vertical origin so
        # the two hotel wings meet its roof, but each has its own horizontal pivot.
        origin=parts[part_uid].centroid if key in (76,112) else parent.centroid
        lon,lat=origin.coords[0]
        frame=LocalENU(lon,lat)
        base=round(ground.sample(*parent.centroid.coords[0]),3)
        m=Palette()
        fn(m)
        meshes=[v for v in vars(m).values() if isinstance(v,MeshBuilder) and v.vertex_count]
        if rec.get('sharedPodium'):
            x,z=frame.to_xz(*parent.centroid.coords[0])
            a=radians(yaw)
            shift=np.array([x*cos(a)-z*sin(a),0,x*sin(a)+z*cos(a)])
            for mesh in meshes:
                for array in mesh.positions:array+=shift
        radius=max(hypot(*frame.to_xz(x,y)) for x,y in parent.convex_hull.exterior.coords)+5
        result=write_glb(ROOT/'landmarks'/(slug+'.glb'),meshes,scene_name=slug)
        print(slug,base,result,flush=True)
        assert 25000<=result['triangles']<=160000 and result['primitives']<=16 and result['bytes']<8*1024**2
        entry=dict(id=slug,name=cn,nameEn=rec['name'],category='tower',file='landmarks/'+slug+'.glb',
                   lon=lon,lat=lat,baseAltM=base,yawDeg=yaw,scale=1,heightM=h,floors=rec['referenceFloors'],
                   replacesOsmIds=[way],extentRadiusM=ceil(radius),cutoutRadiusM=0,tallBuildingRank=key,
                   focusYawDeg=az,focusPitchDeg=18,focusDistanceM=round(h*1.83,1),description=zh,descriptionEn=summary,
                   author=CREDIT,license='CC-BY-4.0',generator='pipeline/build_sydney_world_square_liverpool.py',**tags)
        audit=dict(officialName=rec['name'],yearBuilt=year,architecturalHeightM=h,floors=rec['referenceFloors'],
                   dimensionStatus='Council on Vertical Urbanism architectural height and above-ground levels. Discrepancies described in model assumptions.',
                   keyFeaturesVerified=[summary,zh],referenceSources=src,
                   photoReferences=[dict(photos[v],referenceId=v) for v in views.split()],
                   nightLighting=dict(signature=night,status='Photometric values and switching schedules are simulated.',
                      supportedModes=['daily','asian_games','golden_gala','cyber_pulse']),
                   modelAssumptions=[model,'Fitted to OSM exterior and part outlines. Exact bay spacing, ground detailing, rooftop equipment, unseen elevations and material tint are estimates. Interiors omitted.'])
        path=ROOT/'building'/(slug+'.json')
        dossier=load(path) if path.exists() else {}
        dossier['architecturalAudit']=audit
        save(path,dossier)
        entries.append(entry)
    save(ROOT/'landmarks/registry.json',dict(schemaVersion='theworld.landmarks/v1',regionId=str(ROOT),landmarks=entries,attribution=credits))


def run(script,*args):
    subprocess.run([sys.executable,'pipeline/'+script+'.py','--region-dir',str(ROOT),*map(str,args)],check=True)


def main():
    inventory=load(RAW/'osm/inventory.json')
    assert inventory['counts']['building']==161
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest()==inventory['sha256']
    ground=RasterGrid(load(RAW/'raster/ground.json'))
    tall={r['rank']:r for r in load(RAW/'osm/tall.json')['buildings']}
    assert set(tall)==set(PROJECTS)
    credits=configure(ground,inventory)
    build_towers(ground,tall,credits)
    run('scout_building_references','--osm-zip',SOURCE)
    styles=load(REF/'style-overrides.json')
    overrides=styles['overrides']
    for key,patch in load(RAW/'osm/height-overrides.json')['overrides'].items():
        overrides.setdefault(key,{}).update(patch)
    # The common broad-scale massing pass retains one volume per parent.
    for rec in sorted(tall.values(),key=lambda r:r['heightM']):
        uid=rec['uid'].split('/')[-1]
        overrides.setdefault(uid,{}).update(heightM=rec['heightM'],heightSource=rec['heightUrl'])
    for uid,height,code in [(173175331,88,19280),(538108151,87,19283),(547016488,94,19255)]:
        overrides.setdefault(str(uid),{}).update(heightM=height,heightSource=f'https://www.skyscrapercenter.com/building/id/{code}')
    for rec in inventory['candidates']:
        uid=rec['uid'].split('/')[-1]
        tag=rec['tags']
        v=overrides.setdefault(uid,{})
        if uid in ('547016487','553728602','538117158','553843800','553843804','553843827','569944392','232516681') or not v:
            v.update(archetype='civic_arena_hub' if uid in ('232516681','547016487') else 'academic_campus',
                     facadeMaterial='mat_facade_office_stone',roofShape='flat',roofMaterial='mat_concrete_architectural',
                     rationale='Estimated masonry frontage for the lower commercial and civic fabric with a flat service roof.')
            if not tag.get('height') and not tag.get('building:levels') and rec['approximateAreaM2']<140:
                v.update(heightM=4.2,heightSource='Small ancillary structure, estimated at one level.')
        elif tag.get('building') in ('apartments','residential'):
            v.update(archetype='residential_balcony_tower',facadeMaterial='mat_facade_residential_balcony',
                     roofShape='flat',roofMaterial='mat_concrete_architectural',
                     rationale='Balcony apartment type inferred from the mapped residential use and local tower examples.')
    styles['summary']=dict(totalOverrides=len(overrides),
        byArchetype=dict(Counter(v['archetype'] for v in overrides.values() if 'archetype' in v)))
    save(REF/'style-overrides.json',styles)
    run('build_region','--osm-zip',SOURCE,'--dem-json',RAW/'raster/dem.json',
        '--ground-json',RAW/'raster/ground.json','--landcover-json',RAW/'raster/landcover.json')
    run('sync_building_provenance')
    run('export_engine_package')


if __name__=='__main__':
    main()
