#!/usr/bin/env python3
"""Generate the three original, photo-referenced Nan'an hero meshes.

Dimensions and source viewpoints are documented in building/*.json. The bridge
uses the published 858 m steel main span, 445 m centre span, 24 m upper deck
and two curved partial-stay pylons. All coordinates are local ENU Y-up metres.
"""
from pathlib import Path
from math import pi, sin, cos, atan2, hypot
import numpy as np
from gltf_util import MeshBuilder, write_glb

OUT = Path(__file__).resolve().parent.parent / "asia/china/chongqing/chongqing/nanan/landmarks"
# Global wet reference elevation 168 m; south approach DSM 230.6-237.1 m.
BRIDGE_DECK = 234.0
BRIDGE_BASE = BRIDGE_DECK - 76.21
BRIDGE_CENTRE = (106.5870195, 29.5606150)
# Alignment from actual OSM bridge carriageway coordinates.
BRIDGE_YAW = atan2((29.5615757-29.5595804)*110850, (106.5912828-106.5837388)*96840)
# Local X north-west orientation for the cableway. Both OSM way centre lines
# run from the station's NW portal to the Xinhua Road terminal.
CABLE_SOUTH = (106.5898241,29.5555702)
CABLE_NORTH = (106.5791358,29.5606102)
CABLE_DELTA = ((CABLE_NORTH[0]-CABLE_SOUTH[0])*96840,-(CABLE_NORTH[1]-CABLE_SOUTH[1])*110850)
CABLE_LENGTH = hypot(*CABLE_DELTA)
CABLE_YAW = atan2(CABLE_DELTA[1],CABLE_DELTA[0])
CABLE_BASE = 210.4


def mat(name, color=(1,1,1,1), **kw):
    return MeshBuilder(name, material_id=name if name.startswith("mat_") and not name.startswith("mat_led_") else None,
                       base_color=color, **kw)


def box(m,x,y,z,w,h,d,**kw):
    m.add_box(x,y,z,w,h,d,**kw)


def rotate(mesh, yaw):
    c,s=cos(yaw),sin(yaw)
    r=np.array([[c,0,-s],[0,1,0],[s,0,c]],np.float32)
    for m in mesh:
        m.positions=[p @ r.T for p in m.positions]
        m.normals=[n @ r.T for n in m.normals]


def loft_ellipses(m, x, sections, sides=24):
    """Smooth tower leg cross-sections, each (y, centerZ, radiusX, radiusZ)."""
    angle=np.linspace(0,2*pi,sides+1)
    grid=np.array([[(x+rx*cos(a),y,z+rz*sin(a)) for a in angle]
                   for y,z,rx,rz in sections],np.float32)
    # Rows rise; increasing angle runs East to South. Cross of rising edge
    # and circumferential edge yields the outward normal.
    m.add_grid_surface(grid,u_scale=5,v_scale=10)
    for row,sign in [(sections[0],-1),(sections[-1],1)]:
        y,z,rx,rz=row
        vertices=np.array([(x,y,z)]+[(x+rx*cos(a),y,z+rz*sin(a)) for a in angle[:-1]],np.float32)
        ids=[]
        for i in range(sides):
            k=(i+1)%sides
            ids.extend((0,k+1,i+1) if sign==1 else (0,i+1,k+1))
        m.add_mesh(vertices,np.array(ids),uv=vertices[:,[0,2]]/4)


def bridge():
    concrete=mat("mat_concrete_architectural",(.87,.90,.91,1))
    red=mat("bridge_red_steel",(.70,.10,.047,1),metallic=.52,roughness=.38)
    steel=mat("mat_metal_anodized_silver",(.76,.78,.80,1))
    road=mat("mat_asphalt_road_lanes",(.56,.58,.60,1))
    dark=mat("mat_concrete_architectural",(.57,.57,.56,1))
    light=mat("mat_led_accent_secondary",(1,.22,.13,1),emissive=(1,.055,.025))
    lamps=mat("bridge_luminaire",(1,.89,.72,1),emissive=(1,.73,.43))
    meshes=[concrete,red,steel,road,dark,light,lamps]
    start=-429; end=429
    deck=76.21; lower=deck-11.74
    # 858 m main span including side spans, steel double truss deck.
    box(dark,0,deck-.25,0,end-start,.40,24.0)
    road.add_quad((start,deck,-12),(start,deck,12),(end,deck,12),(end,deck,-12),
                  (0,0),(1,0),(1,(end-start)/20),(0,(end-start)/20))
    box(dark,0,lower-.40,0,end-start,.80,15.0)
    for z in (-11.5,11.5):
        red.add_tube((start,deck-.65,z),(end,deck-.65,z),.44,8)
        red.add_tube((start,lower+.1,z),(end,lower+.1,z),.48,8)
        light.add_tube((start,deck-.43,z+.18*np.sign(z)),(end,deck-.43,z+.18*np.sign(z)),.09,6)
        light.add_tube((start,lower+.18,z+.18*np.sign(z)),(end,lower+.18,z+.18*np.sign(z)),.08,6)
        for i in range(54):
            a=start+i*(end-start)/54; b=start+(i+1)*(end-start)/54
            y0,y1=(lower+.15,deck-.7) if i%2 else (deck-.7,lower+.15)
            red.add_tube((a,y0,z),(b,y1,z),.37,8)
            light.add_tube((a,y0,z+.20*np.sign(z)),(b,y1,z+.20*np.sign(z)),.062,4)
            steel.add_tube((a,lower,z),(a,deck,z),.145,6)
            box(red,a,(deck+lower)/2,z,.54,1.8,.54)
        for x in np.linspace(start,end,180):
            box(steel,x,deck+.72,z,.075,1.46,.075)
        for h in (.18,.58,1.04,1.41):
            steel.add_tube((start,deck+h,z),(end,deck+h,z),.055,6)
        for x in np.arange(start+11,end,24):
            steel.add_cylinder(x,deck,z,.15,.10,6.7,8)
            steel.add_tube((x,deck+6.65,z),(x,deck+6.3,z-np.sign(z)*1.1),.08,6)
            box(lamps,x,deck+6.23,z-np.sign(z)*1.10,.35,.11,.77)
    # Lower-level rail sleepers, paired rails and transverse girders. Track
    # centre separation is 6 m; gauge is 1.435 m.
    for x in np.arange(start+.4,end,.86):
        for z in (-3.,3.):
            box(dark,x,lower+.07,z,.29,.14,2.6)
    for z0 in (-3.,3.):
        for z in (z0-.7175,z0+.7175):
            box(steel,0,lower+.24,z,end-start,.16,.11)
    for x in np.linspace(start,end,55):
        box(red,x,lower-.8,0,.48,.7,24)
    # Main pier spacing follows the published three spans.
    pylons=[(-206.5,10.12), (238.5,0.)]
    # Each common lower base flares into two legs bracketing the road;
    # tapering toward the crest produces the open, curved shuttle profile.
    for x,base in pylons:
        loft_ellipses(concrete,x,[(base-2.6,0,9.5,8.9),(base+11,0,10.8,10.3),
                                  (28,0,9.1,7.9),(32,0,8.5,7.7)],28)
        for s in (-1,1):
            sections=[(30,s*3.3,7.2,4.5),(45,s*7.2,5.4,3.7),
                      (62,s*11.2,5.,3.5),(deck,s*12.3,4.5,3.0),
                      (92,s*11.3,4.,2.6),(112,s*8.2,3.7,2.3),
                      (131,s*5.6,3.4,2.1),(151,s*3.,3.1,1.9),
                      (163,s*1.4,2.8,1.6),(172.61,s*.45,2.4,1.3)]
            loft_ellipses(concrete,x,sections,22)
            # Tower footlight; red truss illumination is the visual signature.
            lamps.add_tube((x,43,s*7.1),(x,64,s*11.1),.085,6)
        box(concrete,x,lower-1.1,0,9.2,2.8,23)
        # Single plane fan, exactly nine stays each side, both pylons.
        for sign in (-1,1):
            for j in range(9):
                tx=x+sign*(54.5+16*j); sy=133.+j*4.15
                if not start<tx<end:
                    continue
                steel.add_tube((x,sy,0),(tx,deck+.45,0),.145,16)
                box(red,tx,deck+.28,0,1.7,.7,1.1)
            for x0 in np.arange(x-20,x+20,4):
                box(steel,x0,lower+6,11.7,.45,.40,.24)
    # Short, structurally independent reinforced-concrete landing beam at
    # each end. The terrain road profile handles the connecting approach.
    for x in (start,end):
        box(concrete,x,lower-6.5,0,5.5,11.5,21.)
    rotate(meshes,BRIDGE_YAW)
    return write_glb(OUT/"dongshuimen-bridge.glb",meshes,"Dongshuimen Bridge")


def pagoda():
    body=mat("mat_stone_travertine_warm",(.88,.84,.78,1))
    trim=mat("mat_stone_granite_plaza",(.62,.62,.60,1))
    dark=mat("mat_concrete_architectural",(.24,.20,.18,1))
    metal=mat("mat_metal_champagne_bronze",(.49,.47,.40,1))
    light=mat("baoen_luminaire",(1,.79,.45,1),emissive=(.8,.44,.12))
    meshes=[body,trim,dark,metal,light]
    angles=[pi/8+i*pi/4 for i in range(8)]
    def coords(r,y,ang):
        return (r*cos(ang),y,r*sin(ang))
    def ring(r,y):
        return [np.array(coords(r,y,a)) for a in angles]
    def oct_band(m,r0,r1,y0,y1):
        lower,upper=ring(r0,y0),ring(r1,y1)
        for i in range(8):
            j=(i+1)%8
            m.add_quad(lower[i],upper[i],upper[j],lower[j])
    def top_ring(m,r0,r1,y0,y1,corner_lift=0):
        a,b=ring(r0,y0),ring(r1,y1)
        for i in range(8):
            j=(i+1)%8
            # Midpoint is lower than corners, a shallow outward swept stone ledge.
            p,q=(a[i]+a[j])/2,(b[i]+b[j])/2;p[1]-=corner_lift
            m.add_quad(a[i],b[i],q,p)
            m.add_quad(p,q,b[j],a[j])
    body.add_cylinder(0,-2.6,0,7.48,7.48,3.35,8,smooth=False)
    # Base circumference 46 m, opening and gallery diminish in plan.
    # Taller lower floors are visible in valley photographs.
    courses=[5.6,5.1,4.7,4.55,4.4,4.25,4.1,3.85,3.75]
    y=.75
    for floor,h in enumerate(courses):
        r=6.95*(1-.061*floor)
        core=r*.75
        opening=h*.60
        for i in range(8):
            j=(i+1)%8
            face_start,face_end=ring(core,y)[i],ring(core,y)[j]
            v=face_end-face_start
            # Face quad subdivided into stone bays; doors have actual jamb
            # depth and a rounded lintel. Lowest six levels have one door,
            # three upper levels have four opposing entrances.
            hasdoor=i==1 if floor<6 else i%2==1
            def pt(t,hgt,offset=0):
                p=face_start+t*v
                p[1]=hgt
                radial=np.array([p[0],0,p[2]])
                return p+radial/np.linalg.norm(radial)*offset
            def quad(t0,t1,y0,y1,m=body,off=0):
                m.add_quad(pt(t0,y0,off),pt(t0,y1,off),pt(t1,y1,off),pt(t1,y0,off))
            if hasdoor:
                mid=.5; q=.21; yb=y+.30; yc=y+opening*.7; rad=opening*.31
                quad(0,1,y,yb)
                quad(0,mid-q,yb,y+h)
                quad(mid+q,1,yb,y+h)
                quad(mid-q,mid+q,yc+rad,y+h)
                # Dark recessed door opening, real arched spandrel masonry.
                for k in range(18):
                    t0,t1=mid-q+2*q*k/18,mid-q+2*q*(k+1)/18
                    a0=yc+rad*np.sqrt(max(0.,1-((t0-mid)/q)**2))
                    a1=yc+rad*np.sqrt(max(0.,1-((t1-mid)/q)**2))
                    points=np.array([pt(t0,a0),pt(t0,yc+rad),pt(t1,yc+rad),pt(t1,a1)],np.float32)
                    triangles=[]
                    for k0,k1,k2 in ((0,1,2),(0,2,3)):
                        vertex_a,vertex_b,vertex_c=points[[k0,k1,k2]]
                        if np.linalg.norm(np.cross(vertex_b-vertex_a,vertex_c-vertex_a))>1e-7:
                            triangles.extend((k0,k1,k2))
                    if triangles:
                        body.add_mesh(points,np.asarray(triangles,np.uint32),uv=points[:,[0,1]]/3)
                    dark.add_quad(pt(t0,yb,-.38),pt(t0,a0,-.38),pt(t1,a1,-.38),pt(t1,yb,-.38))
                for t in (mid-q,mid+q):
                    body.add_quad(pt(t,yb),pt(t,yc),pt(t,yc,-.38),pt(t,yb,-.38))
                    h0=np.array(pt(t,yb,.05));h1=np.array(pt(t,yc,.05))
                    trim.add_tube(h0,h1,.09,6)
                path=[]
                for k in range(19):
                    theta=k*pi/18;t=mid+q*cos(theta)
                    path.append(pt(t,yc+rad*sin(theta),.045))
                trim.add_polyline_tube(path,.08,6)
                midp=pt(.5,yc+rad+.19,.06)
                trim.add_box(*midp,.8,.27,.22,yaw=atan2(v[2],v[0]))
            else:
                quad(0,1,y,y+h)
            # Recessed, thin stone seam bands and real faceted corner pilasters.
            for yy in np.arange(y+.42,y+h-.2,.43):
                if hasdoor and yy<yc+rad:
                    ranges=[(0,.24),(.76,1)]
                else: ranges=[(0,1)]
                for t0,t1 in ranges:
                    trim.add_tube(pt(t0,float(yy),.015),pt(t1,float(yy),.015),.022,4)
            trim.add_cylinder(face_start[0],y,face_start[2],.19,.17,h-.22,8)
        # Gallery deck, cornice ring and upturned eaves as stone ledges.
        oct_band(trim,r,r,y+.05,y+.23)
        top_ring(trim,r,core,y+.23,y+.23)
        for i in range(8):
            j=(i+1)%8
            a,b=ring(r*.93,y+.23)[i],ring(r*.93,y+.23)[j]
            for u in np.linspace(0,.92,6):
                x,_,z=a+(b-a)*u
                trim.add_cylinder(x,y+.21,z,.09,.095,.82,8)
                trim.add_cylinder(x,y+1.03,z,.11,.06,.14,6)
            for yy in (y+.50,y+1.03):
                trim.add_tube((a[0],yy,a[2]),(b[0],yy,b[2]),.055,6)
        oct_band(body,core,core*1.10,y+h-.58,y+h-.20)
        top_ring(trim,r*1.04,core*1.08,y+h-.22,y+h+.12,.14)
        oct_band(trim,r*1.04,r*1.04,y+h-.35,y+h-.22)
        for i in range(8):
            j=(i+1)%8
            a,b=ring(r*1.028,y+h-.37)[i],ring(r*1.028,y+h-.37)[j]
            trim.add_tube(a,b,.075,6)
            # Concealed, tasteful simulated warm architectural floodlights;
            # not an assertion of actual lighting hardware.
            if floor%2==0:
                light.add_tube(a*.998+np.array([0,-.12,0]),b*.998+np.array([0,-.12,0]),.026,4)
        y+=h
    # Metal bottle-gourd finial above the octagonal cone.
    oct_band(trim,2.55,1.2,y-.15,43.8)
    metal.add_lathe(0,0,[(.69,43.8),(.78,44.08),(.56,44.35),(.27,44.60),(.11,44.88),(.04,45.0)],segments=32)
    # Entrance steps rise to the first gallery; their masonry footing reaches
    # the same underground plane as the shaft foundation on sloping terrain.
    for k in range(8):
        top=.98*(k+1)/8
        box(trim,0,(top-2.6)/2,7.65-k*.20,2.8,top+2.6,.32)
    for mesh in meshes:
        vertices=np.concatenate(mesh.positions,axis=0)
        if np.max(np.hypot(vertices[:,0],vertices[:,2]))>10:
            raise ValueError(f"Pagoda material {mesh.name} extends beyond its registered radius")
    return write_glb(OUT/"baoen-pagoda.glb",meshes,"Juelin Temple Baoen Pagoda")


def cableway():
    concrete=mat("mat_concrete_architectural",(.8,.79,.73,1))
    stone=mat("mat_stone_travertine_warm",(.75,.73,.68,1))
    glass=mat("mat_glass_clear_structural",(.72,.83,.83,1))
    steel=mat("mat_metal_anodized_silver",(.75,.77,.76,1))
    dark=mat("cableway_dark_steel",(.09,.105,.11,1),metallic=.55,roughness=.4)
    red=mat("cableway_red_paint",(.68,.10,.075,1),metallic=.1,roughness=.45)
    yellow=mat("cableway_yellow_paint",(.96,.74,.30,1),metallic=.14,roughness=.48)
    lamp=mat("cableway_luminaire",(1,.83,.57,1),emissive=(1,.67,.28))
    meshes=[concrete,stone,glass,steel,dark,red,yellow,lamp]
    # Ground connection fits OSM transportation footprint (roughly 34 x 31 m).
    # Viewed from gondola, the actual building has a broad rectangular upper
    # pulley portal, concrete piers, red-band middle floors and lower terraces.
    box(concrete,0,-.65,0,32,3.9,26)
    box(concrete,-3.5,3.2,0,25,6.4,27)
    for f in range(3):
        y0=.7+f*3.65;y1=y0+3.25
        for z in np.linspace(-12,12,13):
            box(stone,12.2,(y0+y1)/2,float(z),.70,3.65,.38)
            glass.add_quad((12.0,y0,z-.76),(12.0,y1,z-.76),(12.0,y1,z+.76),(12.0,y0,z+.76))
        box(concrete,12.2,y1+.14,0,1.15,.52,26.)
        for sgn in (-1,1):
            for x in np.linspace(-15,11,14):
                box(stone,float(x),(y0+y1)/2,sgn*12.75,.35,3.65,.86)
                z=sgn*12.45
                p=[(x-.75,y0,z),(x+.75,y0,z),(x+.75,y1,z),(x-.75,y1,z)]
                if sgn<0:p=p[::-1]
                glass.add_quad(*p)
            box(concrete,-2,y1+.14,sgn*12.75,27,.52,1.4)
    box(red,10.8,11.5,0,.7,.65,25.2)
    # Lower building has genuine window frames, balconies and perimeter
    # uprights discernible in the 2012 elevated view.
    for f in range(3):
        y0=.7+f*3.65; y1=y0+3.25
        for z in np.linspace(-12,12,13):
            for y in (y0+.7,y0+1.4,y0+2.1):
                steel.add_tube((12.13,y,z-.74),(12.13,y,z+.74),.038,6)
            steel.add_tube((12.13,y0,z),(12.13,y1,z),.046,6)
            for i in range(3):
                box(steel,13.05,y0+.44,z-.6+i*.50,.06,.84,.06)
        steel.add_tube((13.05,y0+.86,-12.7),(13.05,y0+.86,12.7),.048,8)
        box(concrete,12.90,y0-.12,0,1.4,.28,26.)
        for sign in (-1,1):
            z=sign*13.05
            for x in np.linspace(-15.,11.,14):
                for y in (y0+.7,y0+1.4,y0+2.1):
                    steel.add_tube((x-.75,y,z),(x+.75,y,z),.038,6)
                steel.add_tube((x,y0,z),(x,y1,z),.044,6)
            for x in np.linspace(-15.,11.,45):
                box(steel,x,y0+.42,z+sign*.36,.07,.84,.07)
            for h in (.35,.84):
                steel.add_tube((-15.45,y0+h,z+sign*.36),(11.45,y0+h,z+sign*.36),.046,6)
            box(concrete,-2,y0-.12,z,27.,.24,1.30)
    # Portal housing, front opening facing the NW span, no fake wall across
    # the cable track entrance.
    box(concrete,-3.3,13.0,0,26.8,1.2,25.)
    for z in (-10.5,10.5):
        box(concrete,3.2,16.8,z,15.5,8.0,2.6)
        box(concrete,-9.8,16.6,z,12.0,8.4,2.6)
    box(concrete,-13.6,16.6,0,2.5,8.4,22.5)
    box(concrete,-3.4,21.0,0,25.7,1.15,25.2)
    for z in (-7.,7.):
        for x in np.linspace(-12,10,13):
            box(steel,x,20.25,z,.18,.30,.24)
        steel.add_tube((-12,20.4,z),(10,20.4,z),.19,8)
        # Drive sheaves and steel wheel assemblies inside the open portal.
        for j in range(4):
            x=7-j*1.8
            dark.add_cylinder(x,14.9,z,1.05,1.05,.45,32)
            steel.add_cylinder(x,15.38,z,.29,.29,.35,16)
        for x in [1,7]:
            box(dark,x,14.8,z,3.4,.65,3.4)
    # Steel headhouse supporting two separate drive lines, open so a rider
    # sees pulley wheels instead of generic building mass.
    for z in (-7.,7.):
        for x in np.linspace(-10,8,10):
            dark.add_tube((x,13.9,z-1.6),(x+1.8,19.8,z+1.6),.08,6)
            dark.add_tube((x,19.8,z-1.6),(x+1.8,13.9,z+1.6),.08,6)
            for off in (-1.52,1.52):
                steel.add_tube((x,13.9,z+off),(x,19.8,z+off),.075,6)
        for x in (7,5.2,3.4,1.6):
            for angle in np.linspace(0,2*pi,16,endpoint=False):
                dark.add_tube((x,15.10,z),(x+.88*cos(angle),15.10,z+.88*sin(angle)),.042,4)
            for k in range(3):
                steel.add_cylinder(x,15.61+k*.11,z,.54-k*.11,.54-k*.11,.13,16)
    # Roofing machine-room, railings and vents.
    box(concrete,-8,22.15,0,8,1.3,13.)
    for z in (-5,-1.5,2,5.5):
        for x in np.linspace(-10,-6,6):
            box(steel,x,22.84,z,.1,.075,1.7)
    for z in (-12.3,12.3):
        for x in np.linspace(-15.4,9.2,20):
            box(steel,x,22.02,z,.07,.73,.07)
        steel.add_tube((-15.4,22.37,z),(9.2,22.37,z),.06,6)
    for z in np.linspace(-8,8,9):
        box(lamp,9.8,20.32,z,.12,.08,.40)
    for j in range(8):
        box(stone,-16.2-j*.18,j*.20,0,.44,.30,8.5)
    # Two cable tracks, each two carriers plus traction cable. Catenary fitted
    # to the published station elevations 225/267 and low point 215 m.
    def cable_height(t):
        return 225. +42*t-107.607*t*(1-t)-CABLE_BASE
    for track in (-3.2,3.2):
        for sep in (-.55,.55,0.):
            pts=[(CABLE_LENGTH*t,cable_height(t)-(.38 if sep==0 else 0),track+sep)
                 for t in np.linspace(0,1,90)]
            dark.add_polyline_tube(pts,.055 if sep else .045,8)
    # Gondolas at opposite positions on the two tracks. Cars have real
    # glass, separate structural pillars and wheel suspension, static exhibit.
    for t,track in [(.32,-3.2),(.68,3.2)]:
        x=CABLE_LENGTH*t; top=cable_height(t); y=top-5.6
        w,d,h=5.7,3.5,3.0
        box(yellow,x,y-h/2+.25,track,w,.5,d)
        box(yellow,x,y+h/2-.21,track,w,.41,d)
        for s in (-1,1):
            z=track+s*d/2
            # narrow windows individually framed on either side
            for j in range(7):
                p=x-w/2+j*w/7
                v=x-w/2+(j+1)*w/7
                pts=[(p+.06,y-h*.27,z),(v-.06,y-h*.27,z),(v-.06,y+h*.37,z),(p+.06,y+h*.37,z)]
                if s<0:pts=pts[::-1]
                glass.add_quad(*pts)
                box(yellow,p,y,z,.09,h-.20,.14)
            box(red,x,y-.94,z,w,.14,.14)
            box(yellow,x,y-1.1,z,w,.28,.14)
            box(steel,x,y-h*.24,z,w,.075,.10)
        for s in (-1,1):
            xx=x+s*w/2
            for z in np.linspace(track-d/2,track+d/2,5):
                box(yellow,xx,y,z,.13,h-.2,.10)
            pts=[(xx,y-h*.27,track-d/2),(xx,y+h*.37,track-d/2),
                 (xx,y+h*.37,track+d/2),(xx,y-h*.27,track+d/2)]
            if s<0:pts=pts[::-1]
            glass.add_quad(*pts)
            box(red,xx,y-.94,track,.12,.14,d)
        for x0 in (x-1.9,x+1.9):
            for z in (-1.2,1.2):
                dark.add_tube((x0,y+1.5,track+z),(x,top-.45,track+z*.30),.16,8)
        box(dark,x,top-.4,track,1.2,.7,1.2)
        for k in np.linspace(-.65,.65,8):
            dark.add_cylinder(x+k,top-.11,track,.25,.25,.29,12)
        for z in (-1.25,1.25):
            box(lamp,x-2.15,y+1.40,track+z,.22,.07,.18)
    rotate(meshes,CABLE_YAW)
    return write_glb(OUT/"yangtze-cableway-south.glb",meshes,"Yangtze River Cableway South Station")


if __name__ == "__main__":
    for build in (bridge,pagoda,cableway):
        print(build())
