"""Union Square, San Francisco. Seven separately placeable high rises.

Run after the SF inventory and elevation import. The Union Square block builder
takes swfc-entries.json as one input when assembling its landmark registry.
"""
import json
import math
import zipfile
from math import cos, pi, sin

import numpy as np

from build_region import LocalENU, RasterGrid
from build_sf_transbay_north import (
    Face, Palette, box, dump, fins, lobby, parapet, rect, roof, rooms, row, shell, sides, skin,
)
from gltf_util import REPO_ROOT, MeshBuilder, write_glb

ROOT=REPO_ROOT/'north-america/united-states/california/san-francisco/union-square'
RAW=REPO_ROOT/'raw-sources/san-francisco/union-square'


def wall(f,x,w,r=0):
    c=f.at+f.dir*complex(x,r)
    return Face(c-f.dir*w/2,c+f.dir*w/2)


def outline(*pairs):
    return [complex(x,z) for x,z in pairs]


def arch(mat,f,x,y,r,w,d,offset=0,n=14):
    """Extruded voussoirs. Profile goes counter-clockwise in the wall plane."""
    for a,b in zip(np.linspace(0,pi,n+1),np.linspace(0,pi,n+1)[1:]):
        def p(angle,rad,v):
            return f.p(x+cos(angle)*rad,y+sin(angle)*rad,v+offset)
        for v,t in [(d,0),(0,d)]:
            if v==0 and offset==0: continue
            s,e=(a,b) if v else (b,a)
            mat.add_quad(p(s,r,v),p(s,r+w,v),p(e,r+w,v),p(e,r,v))
        mat.add_quad(p(a,r,0),p(a,r,d),p(b,r,d),p(b,r,0))
        mat.add_quad(p(a,r+w,d),p(a,r+w,0),p(b,r+w,0),p(b,r+w,d))


def hilton(m):
    # The original 1964 courtyard hotel and its low connector belong to this
    # entry only. The 1987 wing is a second export in this same parcel frame.
    x,z=-51.97,21.28
    outer=rect(x,z,20.98,40.56)
    skin(m.stone,outer,-3.72,136.1)
    for k,f in enumerate(sides(outer)):
        if k%2==0:
            for u in (-9.24,9.24):
                for i in range(42):
                    f.panel(m.ink,u,6.4+i*3.04,1.25,1.87,.028)
                    f.ledge(m.silver,u,6.1+i*3.04,1.29,.14,.13)
            fins(f,m.grey,5,.4,136,.039,0,.047)
            for y in np.arange(5.9,136,6.08):
                f.course(m.grey,y,.049,.041)
            continue
        g=wall(f,0,33.88)
        g.panel(m.ink,0,5.8,g.w,128.12)
        fins(g,m.silver,30,5.8,134,.11,.03)
        for a,b,n in [(5.8,61.2,18),(65.1,134,23)]:
            fins(g,m.cream,10,a,b,.46,.04,.135)
            rooms(m,g,20,a,b,n,k,4)
            for y in np.linspace(a,b,n+1):
                g.course(m.cream,y,.58,.59)
                g.course(m.silver,y+1.32,.076,.068,0,.46)
                # Each projecting deck carries a clear balustrade.
                g.panel(m.glass,0,y+.62,g.w,.63,.451)
                for u in row(10,g.w):
                    g.ledge(m.grey,u,y+.59,.06,.72,.498,.42)
        g.course(m.dark,61.74,3.26,.58)
        for y in np.arange(62,65,.38):
            g.course(m.grey,y,.11,.16,0,.55)
    fs=shell(m.ink,x,z,21.52,41.2,136.03,141.82)
    for f in fs:
        fins(f,m.silver,round(f.w/1.34),136,141.93,.139,0,.101)
        rooms(m,f,round(f.w/1.34),136,141.9,1,2,6)
    for f in shell(m.cream,x,z,21.94,41.86,141.8,145.27):
        for u in row(round(f.w/1.04),f.w-.27):
            f.panel(m.light,u,144.65,.46,.47)
    for s in (-1,1):
        roof(m,x,z+12.6*s,12.31,11.6,145.26,5.04)
    fs=shell(m.stone,-19.62,9.31,43.05,63.8,-3.82,23.88)
    for f in (fs[0],fs[3]):
        f.panel(m.ink,0,2,f.w,5)
        fins(f,m.stone,9,-.5,17,.3,.05,.7)
        f.panel(m.glass,0,15.87,f.w,7.6)
        fins(f,m.silver,19,15.8,23.52)
        f.course(m.silver,19.7,.11,.19)
    parapet(m.grey,fs,23.87)
    roof(m,-33,-8,10,14,23.86,6.96)
    for i in range(4): m.plant(-27,2+i*3.7,23.87,5)

    # Taylor Street exterior. Cut the pool court from the top four levels.
    hotel=shell(m.ink,32.45,0,60.67,82.32,-3.68,41.72)
    box(m.paving,32.45,0,60.78,82.42,41.68,41.79)
    for u,v,w,d in [(9.99,0,15.8,56),(56.86,0,11.19,56),
                    (32.4,-34.49,60.62,13.17),(32.4,34.49,60.62,13.17)]:
        for g in shell(m.ink,u,v,w,d,41.69,53.11):
            if g.w<20:continue
            fins(g,m.cream,round(g.w/3.36),41.79,53.12,.16,0,.25)
            rooms(m,g,round(g.w/3.36),41.79,53,4)
            for y in (41.94,44.75,47.56,50.37,52.78):
                g.course(m.cream,y,.43,.22)
    for k,g in enumerate(hotel):
        f=wall(g,0,g.w,.28)
        f.panel(m.ink,0,6,f.w,46.84,0)
        n=round(f.w/3.08)
        fins(f,m.grey,n*2,.06,48.6,.14,0,.083)
        fins(f,m.lime,n//2,48.15,53.36,.41,0,.54)
        rooms(m,f,n,6,52.7,16,k+7)
        for h in np.linspace(6.2,47.66,15):
            f.course(m.cream,h,.81,.39,.12)
            for s in (-1,1):
                f.ledge(m.copper,s*(f.w/2-7.62),h+.04,9.8,.6,.43,.39)
        f.course(m.cream,52.69,.81,.53,.13)
        for s in (-1,1):
            for v in (1.62,12.62):
                f.block(m.cream,s*(f.w/2-v),5.82,.68,47.6,.57)
            arch(m.lime,f,s*(f.w/2-7.37),52.91,2.43,1.06,1.23,-.6)
        fins(g,m.flint,n//2,-2.17,6.47,.99,0,.68)
    m.entry(hotel[1],0,-.82,10.59,4.37,4,4.4)
    # The visible pool surface is furniture-scale tinted glass, not mapped water.
    box(m.lime,35,1,13,22,41.79,42.22)
    box(m.blue,35,1,11.7,20.9,42.19,42.27)
    for s in (-1,1):
        for v in row(12,32):
            box(m.cream,35+s*9,v,2.08,1.07,41.81,42.11)
            box(m.grey,35+s*9.88,v,.42,1.07,42.06,42.52)
    m.lime.add_cylinder(35,41.77,17,3.7,3.7,.73,segments=24)
    m.blue.add_cylinder(35,42.41,17,3.21,3.21,.147,segments=24)
    roof(m,11,-8,10.77,18.2,53.11,5.41,m.lime)


def hilton_second(m):
    # One L-shaped second hotel wing with a copper-clad cylindrical corner.
    ring=outline((-63.13,-38.4),(-62.78,.25),(-44.95,.24),(-44.94,-22.93),
                 (1.76,-22.93),(1.78,-40.84),(-60.4,-41.87))
    fs=skin(m.ink,ring,-2.91,56.64)
    for k,f in enumerate(fs):
        n=max(1,round(f.w/3.44))
        fins(f,m.dark,n*2,1.3,56,.156)
        fins(f,m.cream,n,6.8,56.73,.46,0,.35)
        rooms(m,f,n,6.69,56.39,15,k+3,5)
        for j,y in enumerate(np.linspace(6.65,55.64,16)):
            f.course(m.copper if j<14 else m.lime,y,.85,.37)
            f.course(m.cream,y+.85,.16,.31)
            f.course(m.grey,y+1.88,.077,.27,0,.13)
            for u in row(n,f.w):
                f.panel(m.glass,u,y+1.12,f.w/n-.37,.69,.292)
        if f.w>15:
            fins(f,m.stone,n//2,-1,6.69,.57,.02,.58)
    m.entry(fs[5],-13,1.04,8.72,4.57,3,2.38)
    parapet(m.lime,fs,56.6,.71)
    roof(m,-18,-32,20,9,56.65,4.16,m.stone)
    roof(m,-53,-12,10.61,11.55,56.65,3.39,m.stone)
    x,z=-53.8,-31.7
    # Facets preserve the straight glazing bank between fluted copper corners.
    for w,d,b,t,n in [(19.18,19.85,6.3,87.54,20),(16.34,16.54,87.53,94.25,2),
                      (13.1,13.1,94.22,98.04,1)]:
        cham=w*.229
        ring=outline((-w/2,d/2-cham),(-w/2+cham,d/2),(w/2-cham,d/2),(w/2,d/2-cham),
                     (w/2,-d/2+cham),(w/2-cham,-d/2),(-w/2+cham,-d/2),(-w/2,-d/2+cham))
        for k,f in enumerate(skin(m.copper,[q+complex(x,z) for q in ring],b,t)):
            if k%2==0:
                for j,u in enumerate(row(5,f.w)):
                    f.block(m.copper,u,b,f.w/5-.12,t-b,.4-abs(2-j)*.084)
                for y in np.linspace(b+.05,t-.38,n+1):
                    f.course(m.brown,y,.31,.46)
            else:
                g=wall(f,0,f.w*.861)
                g.panel(m.ink,0,b,g.w,t-b)
                fins(g,m.dark,4,b,t,.15,.031,.115)
                rooms(m,g,4,b,t,n,k,4)
                for y in np.linspace(b,t-1.26,n+1):
                    f.course(m.copper,y,1.23,.27,.12)
                    f.course(m.brown,y,.139,.41)
            f.course(m.brown,t-.31,.31,.63,.34)
            if n<3:f.course(m.light,t-.47,.14,.42)
            fins(f,m.dark,5,t,t+.83,.08,0,.058)
            f.course(m.dark,t+.83,.071,.12)
    # Dark ribs outline the warm segmented dome against the skyline.
    radii=[(6.12*cos(a),98+6.31*sin(a)) for a in np.linspace(0,1.503,8)]
    m.light.add_lathe(x,z,radii,segments=32)
    for r,y in radii[:-1]:
        m.grey.add_lathe(x,z,[(r+.081,y-.094),(r+.08,y+.093)],segments=32)
    for a in np.linspace(0,2*pi,24,endpoint=False):
        m.grey.add_polyline_tube([(x+(r+.03)*cos(a),y,z+(r+.03)*sin(a)) for r,y in radii],.087,6)
    m.dark.add_lathe(x,z,[(.69,104.13),(.46,104.7),(.085,105.93)],segments=12)
    m.red.add_sphere(x,105.87,z,.117,.13,.117,rings=4,sectors=7)


def westin(m):
    # Tower on the west side, with a glass elevator bank facing Union Square.
    ring=outline((-49,-41.1),(-49,-29.2),(-43.4,-29.2),(-43.3,-11.8),(-48.9,-11.8),
                 (-48.9,.5),(-40.1,.5),(-39.9,42.8),(-22.3,42.8),(-24,-41.1))
    facades=skin(m.stone,ring,-3.7,118.23)
    for i,f in enumerate(facades):
        if f.w<9:continue
        g=wall(f,0,f.w-3.15)
        n=round(g.w/3.44)
        g.panel(m.glass,0,6.83,g.w,107.43)
        fins(g,m.cream,n,6.9,114.3,.37,0,.68)
        fins(g,m.grey,n*2,6.9,114.3,.13,.021,.08)
        rooms(m,g,n,6.9,114.3,29,i,6)
        for y in np.linspace(6.9,110.71,29):
            g.course(m.stone,y,1.24,.22)
            g.course(m.grey,y,.12,.27)
        f.panel(m.ink,0,114.16,f.w,2.57)
        fins(f,m.brass,max(n*2,3),114.2,116.86,.23,.07,.107)
        f.course(m.light,116.1,.19,.14)
        f.course(m.silver,116.73,1.5,.43)
    f=facades[8]
    g=wall(f,1.22,16.53,2.46)
    f.block(m.ink,1.22,13.4,16.52,105,2.41)
    fins(g,m.dark,5,13.4,118.42,.58,-.082,.42)
    fins(g,m.silver,5,13.4,118.5,.18,.5,.26)
    for v in np.arange(15.3,116.8,3.69):g.course(m.grey,v,.16,.21)
    for x,y in ((-6.61,101.2),(-3.31,63.2),(0,86.44),(3.31,73.2),(6.61,92.2)):
        g.block(m.glass,x,y,2.46,3,.21)
        g.block(m.glow,x,y+2.76,2.51,.16,.25)
    g.block(m.silver,0,116.63,16.92,5.27,5.1,-4.68)
    fins(g,m.grey,5,116.73,121.87,.14,.43)
    roof(m,-33.4,-18,12,16,118.2,3.51,m.stone)
    roof(m,-31,20,10.42,16,118.2,3.22,m.stone)
    # Powell Street streetwall and the two deep notches between the older wings.
    ring=outline((-7,3.4),(-7,18.9),(12,18.9),(12,26.5),(-7,26.5),(-7,42.6),
                 (43.4,42.6),(43.4,25.8),(27.7,25.8),(27.7,15.9),(43.4,15.9),
                 (43.4,-.6),(27.2,-.6),(27.2,-8.8),(43.4,-8.8),(43.4,-41.3),
                 (1.2,-41.3),(1.2,-25.2),(17.4,-25.2),(17.4,-20),(1.2,-20),
                 (1.2,-2.4),(11,-2.4),(11,3.4))
    fs=skin(m.lime,ring,-3.92,56.8)
    for k,f in enumerate(fs):
        n=round(f.w/4.42)
        for v,h,d in ((9.4,.56,.39),(44.7,.31,.44),(45.6,.65,.63),
                      (54.23,.3,.53),(55,.72,.87),(56.67,.64,1.23)):
            f.course(m.stone,v,h,d,d*.79)
        for v in np.arange(11.07,44.31,3.82):
            f.ledge(m.stone,0,v,f.w,.081,.12)
        if f.w<5:continue
        if k in (6,10,14): n=3 if f.w<20 else 6
        for i,x in enumerate(row(n,f.w-1.02)):
            for j,v in enumerate([11.3+3.82*a for a in range(9)]+[46.63,50.39]):
                f.panel(m.ink,x,v,1.94,2.41,.081)
                f.ledge(m.brass,x,v,.087,2.41,.19)
                f.ledge(m.stone,x,v-.14,2.24,.14,.31)
                if (k*13+i*11+j*7)%23<9:
                    f.panel(m.light,x,v+1.92,1.51,.19,.129)
                if j in (8,10):
                    f.block(m.stone,x,v+2.46,2.31,.21,.48)
            if k in (6,10,14,5,15):
                for u in (-.79,0,.79):
                    f.block(m.stone,x+u,55.98,.35,.62,.78)
        for s in (-1,1):
            f.block(m.stone,s*(f.w/2-.49),9.84,.85,45,.29)
            if f.w>10:
                for y in np.arange(10.8,45,1.78):
                    f.ledge(m.lime,s*(f.w/2-.49),y,1.14,.71,.39)
    for u,v,w,d in [(35.2,20.83,16.43,10.13),(35.24,-4.7,16.36,8.32)]:
        box(m.lime,u,v,w,d,-3.86,9.82)
    street=Face(complex(43.44,42.6),complex(43.44,-41.27))
    for i,u in enumerate(row(15,street.w-2)):
        if abs(u)<7:continue
        street.panel(m.ink,u,-2.57,3.51,9.57)
        arch(m.stone,street,u,6.2,1.79,.38,.34)
        # Bulging red quarter-dome awnings and projecting red cornice bands.
        for j in range(8):
            a,b=j*pi/8,(j+1)*pi/8
            for l in range(4):
                c,d=l*.33,l*.33+.33
                def p(s,t):
                    return street.p(u+1.85*cos(s)*cos(t),6.23+1.81*sin(s)*cos(t),1.84*sin(t)+.08)
                m.brown.add_quad(p(a,c),p(b,c),p(b,d),p(a,d))
        street.block(m.brown,u,6,3.71,.24,1.93)
        street.block(m.dark,u,3.6,3.69,.21,.27)
        street.panel(m.light,u,3.36,3.18,.17,.13)
    m.entry(street,0,-1.22,10.88,4.42,3,3.4)
    street.block(m.brown,0,3.16,11.5,.61,3.66)
    street.block(m.brown,0,3.78,10.6,.72,3.43)
    for u in (-7.5,-5.95,5.95,7.5):
        m.stone.add_cylinder(*street.p(u,-1.6,.76),.59,.49,10.59,segments=12)
        for y in (-1.1,-.62,8.24,8.77):
            m.lime.add_cylinder(*street.p(u,y,.76),.79,.7,.38,segments=12)
    for u in row(12,79):
        if abs(u)<6:continue
        m.dark.add_cylinder(*street.p(u,-3.89,2.69),.126,.093,7.45,segments=7)
        m.glow.add_sphere(*street.p(u,3.86,2.69),.38,.47,.38,5,8)
    for u in (-31,-11,11,31):
        m.brass.add_tube(street.p(u,50.62,.4),street.p(u,60.2,3.66),.105,7)
    box(m.stone,-7,0,32.1,82.32,-3.25,17.43)
    for x,z in ((-13.6,-11),(-12,11),(14,33),(29,-31)):
        m.plant(x,z,56.81 if x>0 else 17.43,4)


def hyatt(m):
    outer=rect(0,0,28.09,40.76)
    lobby(m,outer,9.86,1,.39,m.lime,6.27,2.39)
    fs=skin(m.ink,outer,9.52,104.67)
    for k,f in enumerate(fs):
        wide=k%2
        w=f.w-(7.01 if wide else 11.47)
        n=9 if wide else 5
        g=wall(f,0,w)
        for s in (-1,1):
            f.block(m.lime,s*(w+f.w)/4,-.34,(f.w-w)/2,108.54,.95,-.43)
            for y in np.linspace(10.03,107.6,33):
                f.ledge(m.stone,s*(w+f.w)/4,y,(f.w-w)/2,.071,.55,.51)
        fins(g,m.lime,n,9.79,96.41,.5,0,.33)
        fins(g,m.grey,n*2,9.83,96.41,.173,0,.067)
        rooms(m,g,2*n,10,96.41,31,k+12,6)
        for y in np.linspace(9.83,93.47,31):
            g.course(m.lime,y,.58,.72)
            g.course(m.silver,y+1.42,.087,.13,0,.65)
            g.panel(m.glass,0,y+.63,g.w,.72,.639)
            for u in row(n,g.w):
                g.ledge(m.grey,u,y+.59,.083,.84,.765,.571)
                for x in (-.62,.62):
                    g.ledge(m.silver,u+x,y+.59,.061,.84,.721,.66)
        # The dark restaurant and vent strip sit between the taller corner walls.
        g.course(m.cream,96.26,1.1,.76)
        g.course(m.cream,100.75,.62,.76)
        g.course(m.light,100.48,.117,.54)
        fins(g,m.silver,n*2,97.36,100.74,.19)
        g.course(m.dark,101.37,3.33,.15)
        for y in np.arange(101.49,104.62,.28):
            g.course(m.grey,y,.134,.11,0,.14)
        g.course(m.stone,104.6,1.04,.59)
    roof(m,0,1,14.72,19.37,104.62,2.92)
    for s in [-1,1]:
        m.plant(-.34,14.34*s,104.68,4)
    for i in range(7):
        fs[1].block(m.silver,i*1.41-4.24,4.47,.104,.22,4.21,-.97)


def prismatic(m,f,n,b,t,floors,finish,kind):
    """Glazing follows each crease around a projected bay. Normalized plan sections."""
    offsets={
        'marriott':[(-.5,0),(-.365,.81),(.28,.81),(.5,0)],
        'parc':[(-.5,0),(-.313,1.01),(.313,1.01),(.5,0)],
        'sutter':[(-.5,0),(0,.42),(.5,0)]}
    pitch=(t-b)/floors
    for i,u in enumerate(row(n,f.w)):
        w=f.w/n
        span=w*(.68 if kind=='sutter' else .96)
        knot=[f.at+f.dir*complex(u+x*span,z+.071) for x,z in offsets[kind]]
        for l,(a,c) in enumerate(zip(knot,knot[1:])):
            g=Face(a,c)
            g.panel(m.ink,0,b,g.w,t-b,0)
            g.block(finish,-g.w/2,b,.087,t-b,.091,0)
            if g.w>2.02:g.block(m.grey,0,b,.068,t-b,.076,0)
            for j in range(floors):
                v=b+j*pitch
                if kind=='sutter':
                    g.ledge(finish,0,v,g.w,1.58,.168)
                    g.panel(m.stone,0,v+.31,g.w,.102,.196)
                    g.ledge(m.stone,-.07,v+1.13,g.w*.65,.15,.198,.162)
                else:
                    g.ledge(finish,0,v,g.w,pitch*(.45 if kind=='parc' else .31),.18)
                    g.panel(m.grey,0,v+pitch*.949,g.w,.078,.087)
                if (i*7+j*3+l)%17<5:
                    g.panel(m.glow,0,v+pitch*.812,g.w*.76,.107,.035)
            g.course(finish,t-.26,.26,.19)
        if kind=='sutter':
            for s in [-1,1]:
                m.lime.add_cylinder(*f.p(u+s*span/2,b,.093),.153,.152,t-b,segments=7)


def sutter(m):
    # Medical offices above the garage. Sutter Street is several metres below
    # the centre of this sloping lot, so the front doors are the ground control.
    podium=shell(m.stone,.35,-.74,40.87,49.08,-2.99,24.1)
    for f in podium[1:]:
        for y in np.arange(8.19,23.7,3.04):
            f.panel(m.ink,0,y,f.w*.949,1.57)
            f.course(m.lime,y+1.61,.43,.31)
        fins(f,m.stone,round(f.w/4.2),7.91,24,.36,0,.59)
    ring=outline((-17.6,5.9),(-17.6,23.95),(18.8,24),(18.9,5.5),(8.5,5.4),
                 (8.5,-21.4),(-8.4,-21.6),(-8.4,5.8))
    fs=skin(m.lime,ring,-2.91,101.83)
    for k,f in enumerate(fs):
        n=round(f.w/3.31)
        b=12.55 if k==1 else 24.13
        prismatic(m,f,n,b,101.71,23 if k==1 else 20,m.lime,'sutter')
        for u in row(n,f.w):
            f.block(m.stone,u,101.67,1.93,.76,.37)
            f.block(m.lime,u,102.39,1.53,.51,.31)
            f.block(m.stone,u,102.86,.81,.56,.19)
    f=fs[1]
    for u in row(11,f.w):
        if abs(u)<6:continue
        m.window(f,u,.73,2.14,4.65,1,m.brass,.39,True)
        m.window(f,u,6.23,2.04,4.36,1,m.stone,.33)
        arch(m.stone,f,u,10.51,1.01,.29,.38)
    f.block(m.dark,0,.06,10.6,12.38,.12)
    m.entry(wall(f,0,10,.16),0,.34,8.1,4.41,3,3.06)
    for s in [-1,1]:
        f.block(m.brass,s*4.68,.22,1.03,5.37,1.27)
        g=Face(f.at+f.dir*complex(min(s*5.63,0),3.07),
               f.at+f.dir*complex(max(s*5.63,0),3.07))
        for i,u in enumerate(row(12,g.w)):
            g.block(m.brass,u,4.87,.476,.36+(i if s<0 else 11-i)*.08,3.37,-3.08)
            g.block(m.light,u,4.82,.38,.071,.21,.08)
    for u in row(11,9.82):
        f.block(m.brass,u,5.63,.113,6.37,.15,.14)
        for y in [6.3,7.94,9.58,11.22]:
            for s in (-1,1):
                m.brass.add_tube(f.p(u,y,.38),f.p(u+s*.45,y+.52,.38),.073,6)
                m.brass.add_tube(f.p(u,y+1.04,.38),f.p(u+s*.45,y+.52,.38),.073,6)
    for x,z in [(-14,-6),(14,-6)]:m.plant(x,z,24.11,3)
    roof(m,0,10,14,15,101.81,4.89,m.stone)


def parc(m):
    ring=outline((-30.8,-40.7),(-30,-12.1),(-3.6,-12.1),(-3.6,21.5),(-30.1,21.8),
                 (-30,43.1),(23,43.8),(23,-41.2))
    base=skin(m.ink,ring,-2.97,17.21)
    for i,f in enumerate(base):
        n=max(2,round(f.w/7.73))
        fins(f,m.dark,n*4,.33,16.3,.139)
        fins(f,m.stone,n,-1.09,16.99,.79,.048,.89)
        for u in row(n,f.w):
            arch(m.stone,f,u,6.87,f.w/n*.412,.56,.91)
        for y in (3.75,11.1,15.9):
            f.course(m.stone,y,.81,1.03)
        if i in (6,7):
            m.entry(f,0,.26,6.36,3.62,3,3.43)
            m.steps(f,0,.26,7.53,4)
    # Aerial profile. Split C-shaped base carries two descending flanks.
    specs=[(-16.48,-26.37,26.86,27.8,88.8),(9.88,-26.37,25.88,27.8,99.68),
           (9.88,1.91,25.88,28.91,92.64),(9.88,19.06,25.88,5.42,54.69),
           (9.88,32.43,25.88,21.32,43.66),(-16.47,32.43,26.82,21.3,33.12)]
    for k,(x,z,w,d,t) in enumerate(specs):
        fs=shell(m.lime,x,z,w,d,17.16,t)
        for j,f in enumerate(fs):
            if (k,j) in ((0,1),(1,3),(1,0),(2,2),(2,0),(3,2),(3,0),(4,2),(4,3),(5,1)):continue
            if (k,j)==(2,3):
                for y in np.arange(19,90,6):f.course(m.stone,y,.08,.17)
                continue
            prismatic(m,f,max(1,round(f.w/4.41)),17.21,t,round((t-17.21)/2.98),m.stone,'parc')
        parapet(m.stone,fs,t,.76)
        if k!=3:roof(m,x,z,w*.67,d*.58,t,7.02 if k==1 else 3.96,m.stone)
    for y,x,z,w,d in [(88.81,-10,-25.97,13.61,26.72),(92.67,9.8,-6.5,24.8,10.6)]:
        for f in shell(m.ink,x,z,w,d,y,y+4.47):
            f.course(m.stone,y,1.22,.23)
            f.course(m.stone,y+4.03,.57,.24)
            fins(f,m.silver,round(f.w/2.96),y,y+4.17)


def marriott(m):
    ring=rect(0,0,41.72,20.54)
    lobby(m,ring,7.18,0,-1.11,m.lime,4.19,2.91)
    for f in skin(m.lime,ring,6.52,96.77):
        for y in np.arange(7.15,11.51,1.32):
            f.course(m.stone,y,.067,.13)
        f.panel(m.dark,0,11.71,f.w,2.31)
        for y in np.arange(11.88,13.99,.24):
            f.course(m.grey,y,.078,.14)
        if f.w>25:
            prismatic(m,f,11,14.06,96.76,25,m.lime,'marriott')
            fins(f,m.cream,11,11.68,96.76,.43,0,.21)
            for u in row(11,f.w):
                for y in np.linspace(14.34,93.66,25):
                    for x in row(4,2.14,u):
                        f.panel(m.silver,x,y+.71,.039,.97,1.06)
                    f.ledge(m.silver,u,y+1.68,2.49,.052,1.07,.87)
        else:
            for u in (-7.63,7.63):
                prismatic(m,wall(f,u,4.63),1,14.06,96.76,25,m.lime,'marriott')
            for y in np.linspace(14.45,94.06,25):
                for x in (-2.07,2.07):
                    m.window(f,x,y,.91,2.37,0,m.lime,.18)
                f.course(m.stone,y-.23,.085,.11)
        f.course(m.cream,96.53,.77,.34)
    roof(m,0,0,27.71,11.61,96.76,3.54,m.lime)


VIEWS={
    'hilton1': {'author': 'Eric in SF', 'license': 'CC BY-SA 3.0', 'url': 'https://commons.wikimedia.org/wiki/File:Hilton_San_Francisco_and_Towers.jpg'},
    'hilton2': {'author': 'Dead.rabbit', 'license': 'CC BY-SA 4.0', 'url': 'https://commons.wikimedia.org/wiki/File:Hilton_San_Francisco_Union_Square_03.jpg'},
    'hilton3': {'author': 'Dead.rabbit', 'license': 'CC BY-SA 4.0', 'url': 'https://commons.wikimedia.org/wiki/File:Hilton_San_Francisco_Union_Square_Tower_I_02.jpg'},
    'hiltonw1': {'title': 'HILTON SAN FRANCISCO UNION SQUARE (CA): opiniones y precios 2026', 'url': 'https://www.tripadvisor.com.mx/Hotel_Review-g60713-d81295-Reviews-Hilton_San_Francisco_Union_Square-San_Francisco_California.html', 'image': 'https://dynamic-media-cdn.tripadvisor.com/media/photo-o/2f/2f/0f/0a/welcome-to-hilton-san.jpg?h=800&s=1&w=1400'},
    'hiltonw2': {'title': 'Hilton San Francisco Union Square - WestJet Vacations', 'url': 'https://westjetvacations.com/en/hotels/united-states/san-francisco/hilton-san-francisco-union-square', 'image': 'https://assets.vacationvaults.ca/image/upload/c_fill%2Cg_auto%2Ch_600%2Cw_600/f_auto/q_auto/v1/hotel-images/SFOHI3/001.jpg'},
    'hiltonw4': {'title': 'Two of S.F.’s biggest downtown hotels are being sold', 'url': 'https://www.sfchronicle.com/realestate/article/sf-hotels-sold-21026990.php', 'image': 'https://s.hdnux.com/photos/01/40/43/26/25310603/5/rawImage.jpg'},
    'hiltonw6': {'title': 'Hilton San Francisco Union Square | £19pp Deposits', 'url': 'https://www.onthebeach.co.uk/hotels/usa/san-francisco/union-square/hilton-san-francisco-union-square', 'image': 'https://bynder.onthebeach.co.uk/m/690677d68dab20dc/original/Hilton-San-Francisco-Union-Square-United-States-SAN-FRANCISCO-General-view-7.jpg'},
    'towerii0': {'title': 'Hilton San Francisco Union Square, Parc 55 hotels close in on buyer - San Francisco Business Times', 'url': 'https://www.bizjournals.com/sanfrancisco/news/2024/11/18/hilton-parc-55-hotel-unionsquare-eastdil-buy-offer.html', 'image': 'https://media.bizj.us/view/img/12860782/dji202409171846210046d%2A900xx5280-2963-0-90.jpg'},
    'westin4': {'author': 'Dietmar Rabich', 'license': 'CC BY-SA 4.0', 'url': 'https://commons.wikimedia.org/wiki/File:San_Francisco_(CA,_USA),_The_Westin_St._Francis_--_2022_--_2912.jpg'},
    'westin5': {'author': 'prayitno', 'license': 'CC BY 2.0', 'url': 'https://commons.wikimedia.org/wiki/File:The_Westin_St._Francis_Hotel_San_Francisco.jpg'},
    'westinw4': {'title': 'The Westin St. Francis San Francisco on Union Square | Wota Luxe | Club Wota', 'url': 'https://wota.co/ja/hotel/detail/the-westin-st-francis-san-francisco-on-union-square/san-francisco-us', 'image': 'https://travelport.leonardocontentcloud.com/imageRepo/6/0/101/52/664/sfouw-exterior-1716-hor-clsc_S.jpg'},
    'hyatt0': {'author': 'Michael Rivera', 'license': 'CC BY-SA 3.0', 'url': 'https://commons.wikimedia.org/wiki/File:Grand_Hyatt_Hotel_San_Francisco.JPG'},
    'hyattw4': {'title': 'Hotel in Union Square Downtown SFO | Grand Hyatt San Francisco', 'url': 'https://www.hyatt.com/en-US/hotel/california/grand-hyatt-san-francisco/sfous', 'image': 'https://assets.hyatt.com/content/dam/hyatt/hyattdam/images/2019/04/16/1015/Grand-Hyatt-San-Francisco-P419-Hotel-Exterior.jpg/Grand-Hyatt-San-Francisco-P419-Hotel-Exterior.4x3.jpg?imwidth=1280'},
    'parc1': {'author': 'mutante', 'license': 'CC BY-SA 4.0', 'url': 'https://commons.wikimedia.org/wiki/File:Parc_55_Hilton_Hotel.jpg'},
    'parc4': {'author': 'Stilfehler', 'license': 'CC BY-SA 4.0', 'url': 'https://commons.wikimedia.org/wiki/File:Parc_55_San_Francisco_02.jpg'},
    'parc5': {'author': 'Stilfehler', 'license': 'CC BY-SA 4.0', 'url': 'https://commons.wikimedia.org/wiki/File:Parc_55_San_Francisco_03.jpg'},
    'parcw0': {'title': 'Owner giving up 2 SF hotels expects city’s recovery to take 7 years', 'url': 'https://www.sfchronicle.com/sf/article/s-f-hotel-owner-city-recovery-to-take-7-years-18279484.php', 'image': 'https://s.hdnux.com/photos/01/33/15/23/23909587/3/rawImage.jpg'},
    'parcw4': {'title': 'Parc 55 San Francisco - a Hilton Hotel, 55 Cyril Magnin St, San Francisco, CA 94102, US - MapQuest', 'url': 'https://www.mapquest.com/us/california/parc-55-san-francisco-a-hilton-hotel-11750021', 'image': 'https://a.mktgcdn.com/p/EehcHCrlTx61yyNY0rUMtgeW3PrdD51i8M7WEQXHDkM/1890x3000.jpg'},
    'sutter1': {'author': 'BrokenSphere', 'license': 'CC BY 3.0', 'url': 'https://commons.wikimedia.org/wiki/File:450_Sutter_St._front_1.JPG'},
    'sutter4': {'author': 'The wub', 'license': 'CC BY-SA 4.0', 'url': 'https://commons.wikimedia.org/wiki/File:450_Sutter_Street,_San_Francisco_2023-07-20_(1).jpg'},
    'sutter5': {'author': 'Dead.rabbit', 'license': 'CC BY-SA 4.0', 'url': 'https://commons.wikimedia.org/wiki/File:450_Sutter_Street.jpg'},
    'sutter6': {'author': 'BriefEdits', 'license': 'CC BY-SA 4.0', 'url': 'https://commons.wikimedia.org/wiki/File:450_Sutter_Street,_architectural_detail,_San_Francisco_(April_2023).jpg'},
    'sutterw1': {'title': 'San Francisco Area Art Deco & Streamline Moderne Buildings | RoadsideArchitecture.com', 'url': 'https://www.roadarch.com/deco/casf4.html', 'image': 'https://www.roadarch.com/22/4/4503.jpg'},
    'marriott0': {'author': 'Stilfehler', 'license': 'CC BY-SA 4.0', 'url': 'https://commons.wikimedia.org/wiki/File:San_Francisco_Marriott_Union_Square_02.jpg'},
    'marriottw1': {'title': 'Review: San Francisco Marriott Union Square | Marriott Bonvoy | Milesopedia', 'url': 'https://milesopedia.com/en/reviews/hotels/san-francisco-marriott-union-square/', 'image': 'https://milesopedia.com/wp-content/uploads/2023/05/Marriott-Union-Square-San-Francisco-25.jpg'},
    'marriottw2': {'title': 'San Francisco Marriott Union Square | WestJet official site', 'url': 'https://www.westjet.com/en-kr/hotels/san-francisco/SFOMA3/san-francisco-marriott-union-square', 'image': 'https://www.westjet.com/content/dam/westjet/images/hotels/sfo/sfoma3-san-francisco-marriott-union-square/main/sfo-marriott-exterior-hero.jpg'},
}

RETURNS={'way/32863494': [1090.0, 108.54, 128.43, 129.53, 136.32], 'way/32946774': [570.0, 87.18, 95.14, 96.42, 98.15], 'way/288512967': [1859.0, 77.67, 95.13, 98.98, 105.19], 'way/435582543': [1885.0, 106.12, 119.32, 140.39, 187.14], 'way/1091967971': [1115.0, 53.54, 57.67, 58.48, 63.04], 'way/1091967972': [54.0, 46.77, 52.64, 53.13, 54.08], 'way/1091967973': [95.0, 43.38, 47.04, 52.65, 53.65], 'way/1091967974': [1258.0, 94.91, 127.59, 167.07, 191.05], 'way/332378158': [4407.0, 89.67, 117.43, 131.99, 188.81], 'relation/6483296': [687.0, 53.15, 58.22, 60.41, 67.33], 'way/79375244': [313.0, 50.8, 52.87, 55.06, 57.79], 'way/79375246': [940.0, 117.87, 145.86, 150.22, 153.13], 'way/436647632': [827.0, 71.23, 99.52, 125.28, 145.78], 'way/436647633': [1065.0, 89.0, 125.13, 140.77, 151.56], 'way/700791868': [3832.0, 77.61, 122.03, 140.77, 151.25], 'way/32946778': [874.0, 80.81, 94.31, 99.52, 101.96], 'way/1186086083': [349.0, 85.04, 96.68, 101.75, 109.72], 'way/1186086084': [267.0, 91.66, 100.25, 102.61, 109.82], 'way/1186086081': [1502.0, 86.0, 96.44, 100.6, 109.41]}

SITES={
    26:(hilton,'hilton-union-square-tower-i','联合广场希尔顿一期塔楼',1971,120,
        'hilton1 hilton3 hiltonw1 hiltonw2 hiltonw6 towerii0',
        'Thin balcony slab with a recessed service belt, end walls and a broad glazed restaurant under paired rooftop boxes. The 1964 hotel encloses a pool deck.',
        '窄板式塔楼的客房阳台分上下两段，顶层餐厅外挑。东侧旧楼环抱露天泳池。',
        'The two towers share one site. This asset owns the Taylor Street hotel and central link. Pool terrace, restaurant and podium heights are estimates from imagery, mapped parts and LiDAR.',
        'Dusk photographs show point lamps along the top fascia and sparse warm room lights.',
        ['https://en.wikipedia.org/wiki/Hilton_San_Francisco_Union_Square']),
    59:(westin,'westin-st-francis-tower','圣弗朗西斯威斯汀酒店塔楼',1972,83,
        'westin4 westin5 westinw4',
        'The long west tower carries projecting elevator shafts. The older Powell Street wings have deep courts, repeated cornices, pilasters, columns and red awnings.',
        '西侧高楼外置观景电梯面向广场，东侧历史翼楼保留凹院、石柱、红色穹篷和多层檐线。',
        'OSM parent height 60 m refers to the old hotel. The 32-storey western part rises above it. Upper lidar outliers are excluded from height selection.',
        'A dusk view shows amber glazing just under the crown and globes at the street entrance.',
        ['https://en.wikipedia.org/wiki/Westin_St._Francis']),
    81:(hyatt,'grand-hyatt-san-francisco','旧金山君悦酒店',1972,30,
        'hyatt0 hyattw4',
        'Deep concrete corner walls frame horizontal recessed balconies. A dark grille and glazed restaurant sit below the paired raised ends.',
        '四根实体角柱夹住内收阳台，楼顶餐厅及深色通风带低于两端墙顶。',
        'The source index and CVU list 108.2 m and 35 floors, versus OSM 94 m and 36. Some returns form a 129 m cluster. Attribution of those points is uncertain. Retain the architectural record.',
        'Hyatt dusk photograph supports warm glazing under the rooftop grille and intermittent room lighting.',[]),
    85:(sutter,'450-sutter-street','萨特街450号医疗大楼',1929,-18,
        'sutter1 sutter4 sutter5 sutter6 sutterw1',
        'Pflueger’s T-shaped office shaft above parking wings. Shallow V-shaped window bays alternate with rounded piers and stepped terra-cotta. A projecting gilded canopy fronts the grille.',
        '白釉陶板包覆丁字形塔身。折角窗与圆肋交替排列，入口上方是金色折檐与几何格栅。',
        'CVU 26 storeys versus 29 in OSM. South entrance grade controls the base on a steep lot. Geometric relief simplifies the original Mayan motifs. Two seven-level garage wings follow mapped parts.',
        'Inferred warm entry lighting behind the grille and under the folded canopy. No dependable night sequence.',
        ['https://450sutter.com/about','https://npgallery.nps.gov/NRHP/GetAsset/NRHP/09001118_text']),
    86:(parc,'parc-55-san-francisco','旧金山帕克55酒店',1984,131,
        'parc1 parc4 parc5 parcw0 parcw4',
        'Two uneven banks of angular projecting room bays meet at a raised corner. The south arm steps down to lower roofs. Deep stone arches line the street.',
        '折面凸窗沿两翼展开，在角部升高。南翼向低层退台，街面设置连续石拱。',
        'OSM 125 m differs from CVU 106.7 m. Profile fitted to an oblique photo and the roof clusters. Service volumes, steps and blind wall width are estimates.',
        'Warm light beneath the entry canopy and occasional guestroom lights are interpreted from the openings.',[]),
    90:(hilton_second,'hilton-union-square-tower-ii','联合广场希尔顿二期塔楼',1987,-132,
        'hilton2 hiltonw4 hiltonw6',
        'An L-shaped wing turns around the rose-coloured faceted shaft. Two railed retreats support a metal-ribbed dome and narrow finial.',
        '折角塔身包覆玫瑰铜色饰板，经两级带护栏的退台收至有肋穹顶。',
        'The 23-storey CVU entry controls over 26 levels on the OSM part. Height splits between wing, steps and dome are photo estimates. This model owns the northwest wing only.',
        'The dusk view supports a luminous gold dome, amber setbacks and dark ribs.',
        ['https://en.wikipedia.org/wiki/Hilton_San_Francisco_Union_Square']),
    98:(marriott,'marriott-union-square','旧金山联合广场万豪酒店',1972,-40,
        'marriott0 marriottw1 marriottw2',
        'Serrated bays project above a deep vent band. Nearly blind end walls have twin narrow slots. A projecting canopy shields the glazed Sutter Street entrance.',
        '萨特街一侧的折面凸窗连续排布，下设通风百叶、玻璃大堂和挑檐。侧墙留两列窄窗。',
        'CVU lists 29 floors and 100.3 m versus OSM 28 and 95 m. Top enclosure and end elevations fitted by proportion.',
        'A night street view shows brightly illuminated entrance glazing with dark upper bays. Brand lettering omitted.',[]),
}


def main():
    from shapely.geometry import shape
    tall={item['rank']:item for item in json.loads((RAW/'osm/tall.json').read_text())['buildings']}
    ground=RasterGrid(json.loads((RAW/'raster/ground.json').read_text()))
    with zipfile.ZipFile(RAW/'osm/union-square.zip') as archive:
        features=json.loads(archive.read('union-square/building.geojson'))['features']
    sites={f['properties'].get('osm_id'):shape(f['geometry']) for f in features}
    parts={f['properties']['uid']:shape(f['geometry']) for f in
           json.loads((RAW/'osm/building-parts.geojson').read_text())['features']}
    result=[]
    for rank,(fn,slug,zh,year,az,views,summary,cn,note,night,extra) in SITES.items():
        info=tall[rank]
        way=int(info['uid'].split('/')[-1])
        key=info['parts'][0] if info['parts'] else info['uid']
        geom=parts[key] if rank==90 else sites[way]
        lon,lat=geom.centroid.coords[0]
        local=LocalENU(lon,lat)
        a=math.radians(9)
        station=(lon,lat) if rank!=85 else (lon+23*sin(a)/local.m_per_lon,lat-23*cos(a)/local.m_per_lat)
        base=round(ground.sample(*station),3)
        m=Palette()
        m.copper=MeshBuilder('mat_stone_travertine_warm',base_color=(.87,.42,.28,1))
        m.brown=MeshBuilder('mat_stone_travertine_warm',base_color=(.54,.248,.16,1) if rank!=59 else (.52,.043,.037,1))
        fn(m)
        meshes=[mb for mb in vars(m).values() if mb.vertex_count]
        if rank==90:
            x,z=local.to_xz(*sites[way].centroid.coords[0])
            shift=np.array([x*cos(a)-z*sin(a),0,x*sin(a)+z*cos(a)])
            for mb in meshes:
                for p in mb.positions:p+=shift
        extent=max(math.hypot(*local.to_xz(x,y)) for x,y in geom.convex_hull.exterior.coords)
        entry=dict(id=slug,name=zh,nameEn=info['name'],category='tower',file='landmarks/'+slug+'.glb',
                   lon=lon,lat=lat,baseAltM=base,yawDeg=9,scale=1,
                   heightM=info['heightM'],floors=info['referenceFloors'],tallBuildingRank=rank,replacesOsmIds=[way],
                   extentRadiusM=math.ceil(extent+3),cutoutRadiusM=0,focusYawDeg=az,focusPitchDeg=19,
                   focusDistanceM=round(info['heightM']*1.97,1),description=cn,descriptionEn=summary,
                   author='TheWorld contributors (Codex)',license='CC-BY-4.0',generator='pipeline/build_sf_union_square_towers.py')
        if info['parts']:
            centre=parts[key].centroid
            entry.update(towerPartId=key,focusLon=centre.x,focusLat=centre.y)
        stats=write_glb(ROOT/entry['file'],meshes,scene_name=slug)
        print(slug,base,stats,flush=True)
        if not (25000<=stats['triangles']<=160000 and stats['primitives']<=16 and stats['bytes']<8*1024**2):
            raise ValueError(f'Out of budget: {slug} {stats}')
        n,q75,q90,q95,q99=RETURNS[key]
        audit=dict(officialName=info['name'],yearBuilt=year,architecturalHeightM=info['heightM'],
                   floors=info['referenceFloors'],structuralSystem='Steel per CVU' if rank==26 else 'Only exterior geometry represented. Internal frame not established by photographs.',
                   dimensionStatus='Architectural height, above-ground floors and completion per CVU.',
                   keyFeaturesVerified=[summary,cn],referenceSources=info['references']+[info['osmUrl']]+extra+
                   ['https://www.openstreetmap.org/'+part for part in info['parts']],
                   photoReferences=[dict(**VIEWS[k],use='Visual reference only. No pixels distributed. Camera height unknown.') for k in views.split()],
                   heightCrossCheck=dict(source='https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23/ept.json',
                       credit='USGS 3DEP, public domain. San Francisco B23.',
                       sampleSha256='3b43f486d376fab3dee91ce6bf37616e1f46631934ce7eefd2ebba10891fae8e',
                       points=int(n),footprint=key,p75M=q75,p90M=q90,p95M=q95,p99M=q99,
                       method='Returns within this OSM polygon less parent centroid terrain, excluding classes 7/18 and points below grade minus 1 m. Includes adjacent clutter and aerials.',
                       baseSampleLonLat=station,baseAltM=base),
                   nightLighting=dict(signature=night,status='No measured photometry or verified operating schedules.',
                                      supportedModes=['daily','asian_games','golden_gala','cyber_pulse']),
                   modelAssumptions=[note,'Bay counts, relief depths, inaccessible roofs and mechanical details estimated.'])
        ledger=ROOT/'building'/(slug+'.json')
        record=json.loads(ledger.read_text()) if ledger.exists() else {}
        record['architecturalAudit']=audit
        dump(ledger,record)
        result.append(entry)
    dump(RAW/'swfc-entries.json',{'landmarks':result})


if __name__=='__main__':
    main()
