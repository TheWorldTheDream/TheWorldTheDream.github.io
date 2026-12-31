#!/usr/bin/env python3
"""Hongyadong (洪崖洞), cliff-side stepped timber-and-masonry street complex.
The footprint follows OSM way 939578294; terraced floor/roof heights are
visual estimates tied to the surveyed 30m ground model and the public levels.
"""
import math
from pathlib import Path

import numpy as np

from gltf_util import REPO_ROOT, MeshBuilder, write_glb

OUT=REPO_ROOT/'asia/china/chongqing/chongqing/yuzhong/landmarks/hongyadong.glb'
ORIGIN=(106.5753389,29.5650514)
BASE_ALT=192.0
ANGLE=-.352
COS,SIN=math.cos(ANGLE),math.sin(ANGLE)


def xyz(u,y,v):
    return (u*COS-v*SIN,y,u*SIN+v*COS)


def box(m,u,y,v,w,h,d):
    x,yy,z=xyz(u,y,v)
    m.add_box(x,yy,z,w,h,d,yaw=ANGLE,uv_meter_tile=2.8,cap_bottom=False)


def quad(m,a,b,c,d):
    m.add_quad(xyz(*a),xyz(*b),xyz(*c),xyz(*d))


def beam(m,a,b,r=.1,segments=4):
    m.add_tube(xyz(*a),xyz(*b),r,segments=segments)


def panel(m,u0,u1,y0,y1,v,front=True):
    # North-facing wall has the outward normal toward negative v.
    pts=[(u1,y0,v),(u0,y0,v),(u0,y1,v),(u1,y1,v)]
    if not front:pts.reverse()
    quad(m,*pts)


def handrail(wood,light,u0,u1,base,v):
    box(wood,(u0+u1)/2,base+1.0,v,u1-u0,.16,.18)
    box(wood,(u0+u1)/2,base+.30,v,u1-u0,.13,.14)
    n=max(2,round((u1-u0)/1.25))
    for i in range(n+1):
        u=u0+(u1-u0)*i/n
        box(wood,u,base+.55,v,.15,1.1,.15)
    box(light,(u0+u1)/2,base+.12,v,u1-u0,.065,.075)


def lantern(red,light,u,y,v):
    x,yy,z=xyz(u,y,v)
    red.add_lathe(x,z,[(.16,yy-.45),(.30,yy-.26),(.35,yy),(.29,yy+.28),(.15,yy+.40)],segments=8)
    light.add_cylinder(x,yy-.34,z,.12,.12,.08,segments=8)


def tiled_roof(tile,wood,light,u,v,y,w,d,gable=False):
    """Curved profile pitched roof with shaped eaves, ridges and real tile ribs."""
    hu=w/2+.67; hv=d/2+.80; peak=min(3.8,1.9+d*.12)
    uu=np.linspace(-hu,hu,9)
    ss=np.linspace(-1.,1.,13)
    def surface(x,t):
        # Eaves sweep upward near the building corners. Gable end roofs are
        # long, while hip ridges contract on their upper slope.
        ridge_end=1.0 if gable else 1.-.18*(1-abs(t))
        yv=y+peak*(1-abs(t))**1.4+.34*abs(t)**10+.32*(abs(x)/hu)**7*abs(t)**4
        return (u+x*ridge_end,yv,v+t*hv)
    grid=np.array([[xyz(*surface(x,t)) for x in uu] for t in ss])
    tile.add_grid_surface(grid,u_scale=w/2,v_scale=d/2,flip_winding=False)
    # Rafter fascia and thin amber illumination trace the visible roof silhouette.
    for t in (-1,1):
        eaves=[surface(x,t) for x in uu]
        for a,b in zip(eaves,eaves[1:]):
            beam(wood,a,b,.13)
            beam(light,(a[0],a[1]-.02,a[2]+.035*t),(b[0],b[1]-.02,b[2]+.035*t),.12)
    for end in (-hu,hu):
        edge=[surface(end,t) for t in ss]
        for a,b in zip(edge,edge[1:]):
            beam(wood,a,b,.15)
            if abs(end)==hu:beam(light,(a[0],a[1]+.02,a[2]),(b[0],b[1]+.02,b[2]),.055)
    ridge=[surface(x,0.) for x in uu]
    for a,b in zip(ridge,ridge[1:]):beam(wood,a,b,.15)
    # Real rounded tile courses and warm groups of downlighting, approximating
    # the documented tiled Hongyadong eaves. Tile grooves continue on each slope.
    rows=max(4,round(w/2.4))
    for i in range(rows+1):
        x=-hu+2*hu*i/rows
        samples=[surface(x,t) for t in (-1.,-.48,0.,.48,1.)]
        for j,(a,b) in enumerate(zip(samples,samples[1:])):
            beam(tile,(a[0],a[1]+.065,a[2]),(b[0],b[1]+.065,b[2]),.06,4)
            if i%2==0 and j in (0,3):
                beam(light,(a[0],a[1]+.055,a[2]),(b[0],b[1]+.055,b[2]),.09,4)
    # An independently illuminated eave strip represents the warm grazing
    # light seen in the bridge-view night photographs.
    for t0,t1 in ((-.98,-.91),(.91,.98)):
        band=np.array([[xyz(x0,y0+.065,z0) for x0,y0,z0 in [surface(x,t) for x in uu]] for t in (t0,t1)])
        light.add_grid_surface(band,u_scale=w/2,v_scale=1)
    # Seal ends of the roof with plaster-colored timber panel below the hip.
    for x in (-hu+.5,hu-.5):
        for a,b in zip(ss,ss[1:]):
            p,q=surface(x,a),surface(x,b)
            quad(wood,(p[0],y-.18,p[2]),p,q,(q[0],y-.18,q[2]))


def timber_block(stone,white,wood,glass,light,red,tile,u,v,base,w,d,n,floor_h,balconies=True,gable=False,roof_light=None,rear_public=False):
    """Tiers of white infill, posts, recessed shopfronts, 3D gallery railings."""
    vfront=v-d/2; vback=v+d/2
    top=base+n*floor_h
    box(stone,u,base-.26,v,w+.35,.52,d+.3)
    # Stone or plaster back faces left embedded in the cliff-side rows.
    if not rear_public:
        box(white,u,(base+top)/2,vback-.35,w,n*floor_h,.65)
    box(white,u-w/2+.25,(base+top)/2,v,.5,n*floor_h,d)
    box(white,u+w/2-.25,(base+top)/2,v,.5,n*floor_h,d)
    nbay=max(2,round(w/4.6));bay=w/nbay
    for floor in range(n):
        y0=base+floor*floor_h;y1=y0+floor_h
        box(wood,u,y0+.24,vfront,w+.45,.47,.65)
        box(wood,u,y1-.25,vfront,w+.42,.5,.66)
        # Pale spandrels and metal glazing recessed into the 0.42m reveal.
        for k in range(nbay):
            a=u-w/2+bay*k;b=a+bay;c=(a+b)/2
            panel(white,a,b,y0+.44,y0+1.06,vfront+.12)
            panel(white,a,b,y1-.74,y1-.48,vfront+.12)
            panel(white,a+.04,a+.39,y0+1.06,y1-.74,vfront+.12)
            panel(white,b-.39,b-.04,y0+1.06,y1-.74,vfront+.12)
            panel(glass,a+.39,b-.39,y0+1.06,y1-.74,vfront+.51)
            # Inward-facing side reveals frame each glass window group.
            for x in (a+.39,b-.39):
                quad(white,(x,y0+1.06,vfront+.12),(x,y0+1.06,vfront+.51),
                     (x,y1-.74,vfront+.51),(x,y1-.74,vfront+.12))
            box(wood,a,y0+(y1-y0)/2,vfront,.30,floor_h,.35)
            box(wood,c,(y0+1.06+y1-.74)/2,vfront+.42,.12,y1-y0-1.8,.15)
            box(wood,c,(y0+1.06+y1-.74)/2,vfront+.41,b-a-.78,.11,.14)
            if (k+floor)%3==0:
                panel(light,a+.52,b-.52,y0+1.16,y0+1.27,vfront+.49)
        box(wood,u+w/2,y0+floor_h/2,vfront,.30,floor_h,.35)
        if rear_public:
            # The rear of the highest street-level row opens onto Cangbai Road.
            box(wood,u,y0+.23,vback,w+.2,.46,.36)
            box(wood,u,y1-.23,vback,w+.2,.46,.36)
            for k in range(nbay):
                a=u-w/2+bay*k;b=a+bay;c=(a+b)/2
                panel(white,a,b,y0+.42,y0+.85,vback-.10,False)
                panel(white,a,b,y1-.69,y1-.42,vback-.10,False)
                panel(white,a,a+.4,y0+.85,y1-.69,vback-.10,False)
                panel(white,b-.4,b,y0+.85,y1-.69,vback-.10,False)
                panel(glass,a+.4,b-.4,y0+.85,y1-.69,vback-.45,False)
                box(wood,a,(y0+y1)/2,vback,.28,floor_h,.22)
                box(wood,c,(y0+.85+y1-.69)/2,vback-.36,.13,y1-y0-1.54,.13)
                box(wood,c,(y0+.85+y1-.69)/2,vback-.36,b-a-.8,.13,.13)
            box(wood,u+w/2,(y0+y1)/2,vback,.28,floor_h,.22)
        # Side-facing timber framed panels, wood gallery posts and knee braces.
        for side in (-1,1):
            x=u+side*w/2
            box(wood,x,y0+.28,v,.45,.43,d+.2)
            box(wood,x,y1-.22,v,.42,.40,d+.2)
            for k in range(1,3):
                vv=vfront+d*k/3
                box(wood,x,y0+floor_h*.5,vv,.32,floor_h,.28)
                # Inset black window well on the flank and its two mullions.
                if k<3:
                    box(glass,x+side*.028,y0+floor_h*.53,vv+d/6,.10,floor_h*.53,d/3-.48)
        if balconies and floor>0:
            deck=vfront-1.02
            box(wood,u,y0+.10,deck,w+.4,.32,1.85)
            handrail(wood,light,u-w/2,u+w/2,y0+.14,vfront-1.87)
            for k in range(nbay+1):
                a=u-w/2+bay*k
                if k%2==0 or k==nbay:
                    box(wood,a,y0+floor_h/2,vfront-1.80,.17,floor_h,.17)
                if k<nbay and k%2==0:
                    beam(wood,(a,y0+.2,vfront+.02),(a,y0-.52,vfront-.77),.10)
                    beam(wood,(a,y1-.17,vfront-1.80),(a+.53,y1-.68,vfront-1.80),.10)
            box(light,u,y1-.47,vfront-1.8,w+.15,.071,.10)
            for k in range(nbay):
                if (k+floor)%3==0:lantern(red,light,u-w/2+(k+.5)*bay,y1-.75,vfront-1.64)
    box(wood,u,top-.08,v,w+.65,.48,d+.45)
    tiled_roof(tile,wood,roof_light or light,u,v,top,w,d,gable)


def gate(stone,shadow,wood,light,u,v,y,w):
    # Masonry arched arcade with radial geometry and real recessed portal.
    r=min(3.0,w*.29);spring=y+2.8; h=spring+r
    box(stone,u-w/2+.55,y+2.1,v,1.1,4.2,2.4)
    box(stone,u+w/2-.55,y+2.1,v,1.1,4.2,2.4)
    panel(shadow,u-r,u+r,y,h-.12,v+1.8)
    steps=16
    for i in range(steps):
        a=math.pi*i/steps;b=math.pi*(i+1)/steps
        p=(u+r*math.cos(a),spring+r*math.sin(a),v-1.25)
        q=(u+r*math.cos(b),spring+r*math.sin(b),v-1.25)
        pp=(u+(r+.56)*math.cos(a),spring+(r+.56)*math.sin(a),v-1.25)
        qq=(u+(r+.56)*math.cos(b),spring+(r+.56)*math.sin(b),v-1.25)
        quad(stone,p,q,qq,pp)
        quad(stone,p,(p[0],p[1],v+1.7),(q[0],q[1],v+1.7),q)
        beam(light,p,q,.035)
    box(stone,u-r-.36,(spring+y)/2,v,.72,spring-y,2.4)
    box(stone,u+r+.36,(spring+y)/2,v,.72,spring-y,2.4)
    box(stone,u,h+.72,v,w,.72,2.5)
    box(wood,u,h+1.13,v,w+.5,.16,2.8)


def build():
    stone=MeshBuilder('mat_stone_granite_plaza',base_color=(.56,.55,.51,1))
    white=MeshBuilder('mat_concrete_architectural',base_color=(.91,.90,.84,1))
    wood=MeshBuilder('timber_dark_oiled',base_color=(.235,.122,.064,1),metallic=0.,roughness=.73)
    glass=MeshBuilder('mat_glass_clear_structural',base_color=(.41,.47,.47,1),emissive=(.20,.14,.07))
    roof=MeshBuilder('mat_roof_clay_tile_jiangnan',base_color=(.34,.36,.33,1),metallic=.0,double_sided=True)
    led=MeshBuilder('mat_led_accent_primary',base_color=(1.,.74,.26,1),emissive=(1.,.68,.18))
    warm=MeshBuilder('hongyadong_eaves_luminaire',base_color=(1.,.74,.25,1),emissive=(1.,.68,.18))
    red=MeshBuilder('lantern_red',base_color=(.65,.10,.041,1),emissive=(.35,.08,.02),metallic=0.)
    shadow=MeshBuilder('portal_shade',base_color=(.09,.07,.05,1),roughness=1.,metallic=0.)
    lift=MeshBuilder('mat_glass_clear_structural',base_color=(.40,.63,.62,1),emissive=(.08,.16,.15))
    silver=MeshBuilder('mat_metal_anodized_silver',base_color=(.54,.55,.49,1))
    # OSM's long shore-facing side is nearly 190m. At each uphill terrace,
    # lower retaining walls embed into the sampled slope, allowing upper-street
    # access to the public 11th floor around 241m (EGM2008).
    # Foundation spans the lowest street alongside the actual riverfront road.
    box(stone,0.,5.65,-24.,184.,16.9,16.)
    # Continuous masonry riverfront retaining wall is a structural part of
    # the complex. The front row is placed at the mapped north perimeter.
    for u in [-79.,-59.,-39.,-19.,1.,21.,41.,61.,81.]:
        gate(stone,shadow,wood,led,u,-31.0,8.7,17.)
    for i,u in enumerate([-79.,-59.,-39.,-19.,1.,21.,41.,61.,81.]):
        # Lower street frontage, galleries, stepped block heights, and portals.
        if i in (2,6):
            gate(stone,shadow,wood,led,u,-29.,10.2,18.)
            box(stone,u,17.2,-23.,19.5,4.7,14.0)
            timber_block(stone,white,wood,glass,led,red,roof,u,-23.7,19.55,19.1,14.,3,3.4,True,False,roof_light=warm)
        else:
            timber_block(stone,white,wood,glass,led,red,roof,u,-24.,10.2,19.2,14.5,6 if i%3 else 5,3.45,True,i%3==1,roof_light=warm)
    # Continuous accessible intermediate terrace across the first row roofs.
    box(stone,-2.,23.6,-6.5,180.,6.5,10.8)
    handrail(wood,led,-91.,89.,26.85,-11.9)
    for i,u in enumerate([-76.,-54.,-32.,-10.,12.,34.,56.,78.]):
        if i==3:continue     # the glass lift core is a separate volume
        y=26.5+(1.5 if i%3==1 else 0.)
        timber_block(stone,white,wood,glass,led,red,roof,u,-1.3,y,21.1,14.5,3 if i%2==0 else 4,3.4,True,i%2==0,roof_light=warm)
    # Third terrace and upper street backed by the hill. Staggered gables,
    # lanes and tall rear pavilions create the layered profile in the photos.
    box(stone,-2.,35.4,14.5,176.,6.5,14.8)
    handrail(wood,led,-89.,85.,38.65,6.95)
    for i,u in enumerate([-76.,-49.,-23.,5.,31.,57.,80.]):
        if i==2:continue
        timber_block(stone,white,wood,glass,led,red,roof,u,15.7,38.65,25.4 if i!=6 else 14.,12.9,3 if i%2==0 else 2,3.4,True,i%3==0,roof_light=warm)
    # Upper road level. Terraces and arcade are level with Cangbai Road.
    box(stone,-2.,47.0,29.,171.,6.0,12.)
    handrail(wood,led,-85.,81.,50.,23.25)
    for u,w,h in [(-72.,18.,2),(-42.,18.,2),(13.,23.,2),(48.,20.,3),(77.,15.,2)]:
        timber_block(stone,white,wood,glass,led,red,roof,u,29.,50.,w,10.4,h,3.45,True,True,roof_light=warm,rear_public=True)
    # Doorways and viewing pavilion in the upper stone arched street wall.
    for u in [-61.,-19.,22.,67.]:gate(stone,shadow,wood,led,u,24.8,43.2,12.)
    # Lift tower with green-blue glass and vertical metal shafts, distinctive
    # in the elevated east-side photo. Its top opens to the upper road plaza.
    box(lift,-10.,39.6,2.2,8.4,26.4,9.)
    box(silver,-10.,53.15,2.2,9.2,.86,9.8)
    for u in [-14.2,-11.4,-8.6,-5.8]:box(silver,u,39.6,-2.4,.18,26.4,.28)
    for v in [-2.3,.7,3.7,6.7]:box(silver,-14.3,39.6,v,.25,26.4,.2)
    for y in np.linspace(27.0,51.6,9):box(silver,-10.,y,2.2,8.65,.13,9.2)
    # Several open stair flights connect the north-facing terraces and upper
    # public street. A stepped stone/stringer arrangement avoids terrain gaps.
    for u,y0,v0,direction in [(-87.,1.1,-20.,1),(24.,20.8,-6.,1),(0.,34.8,10.,1)]:
        for i in range(26):
            y=y0+(i+1)*.51
            v=v0+(i+.5)*.37*direction
            box(stone,u,y-.16,v,2.8,.32,.41)
        beam(wood,(u-1.35,y0+.8,v0),(u-1.35,y0+14.1,v0+9.7),.085)
        beam(wood,(u+1.35,y0+.8,v0),(u+1.35,y0+14.1,v0+9.7),.085)
    print(write_glb(OUT,[stone,white,wood,glass,roof,led,warm,red,shadow,lift,silver], 'Hongyadong'))


if __name__=='__main__':build()
