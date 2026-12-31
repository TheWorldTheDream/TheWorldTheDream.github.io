#!/usr/bin/env python3
"""Rebuild three Jing'an core landmarks with OSM-aligned metre dimensions.

Footprint dimensions and centers are from the 2026-12-30 Geofabrik snapshot.
Architectural/photo observations and model approximations are recorded in the
three per-landmark building dossiers. All geometry is newly generated.
"""
import math
from pathlib import Path

import numpy as np

from gltf_util import MeshBuilder, write_glb
from build_region import triangulate_polygon_xz

OUTPUT = Path(__file__).resolve().parent.parent / "asia/china/shanghai/shanghai/jingan/landmarks"


def mat(name, color=(1, 1, 1, 1), **kw):
    return MeshBuilder(name, material_id=name if name.startswith("mat_") and
                       not name.startswith("mat_led_") else None,
                       base_color=color, **kw)


def box(m, x, y, z, w, h, d, **kwargs):
    m.add_box(x, y, z, w, h, d, **kwargs)


def transform(meshes, angle, offset=(0, 0, 0)):
    """Rotate local mesh coordinates around the ground pivot, then translate."""
    c, s = math.cos(angle), math.sin(angle)
    rot = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]], dtype=np.float32)
    for m in meshes:
        m.positions = [p @ rot.T + np.asarray(offset, np.float32) for p in m.positions]
        m.normals = [n @ rot.T for n in m.normals]


def merge(dest, source):
    for d, src in zip(dest, source):
        offset = 0
        for i, pts in enumerate(src.positions):
            d.add_mesh(pts, src.indices[i] - offset, nor=src.normals[i], uv=src.uvs[i])
            offset += len(pts)


def wheelock():
    glass = mat("mat_glass_clear_structural", (.57, .79, .84, 1))
    metal = mat("mat_metal_anodized_silver", (.73, .82, .86, 1))
    vents = mat("mat_metal_anodized_silver", (.27, .34, .37, 1))
    stone = mat("mat_stone_travertine_warm", (.8, .82, .82, 1))
    led = mat("mat_led_accent_primary", (.8, .94, 1, 1), emissive=(.4,.69,1))
    inside = mat("wheelock_luminaire", (.96,.8,.52,1), metallic=.05,
                 emissive=(.8,.58,.28))
    meshes = [glass, metal, vents,stone,led,inside]
    half = 24.8
    box(stone, 0, -0.6, 0, 51, 4.0, 51)
    # A square plan with a sculpted diagonal corner. Insets and outward folds
    # at the base create the entrance canopy shown in KPF's tower photographs.
    footprint = [(-half, -half), (half-3.3, -half), (half,-half+3.3),
                 (half,half), (-half,half)]
    core = footprint
    for i, (x0,z0) in enumerate(core):
        x1,z1=core[(i+1)%len(core)]
        length=math.hypot(x1-x0,z1-z0)
        ux,uz=(x1-x0)/length,(z1-z0)/length
        nx,nz=uz,-ux
        count=max(2,round(length/1.85))
        # Tower perimeter is divided by real, narrow vertical metal fins and
        # individually inset glass panes; no window-grid image.
        height0=11.4
        def pt(u,y,off=0):
            return (x0+(x1-x0)*u+nx*off, y, z0+(z1-z0)*u+nz*off)
        for level in range(52):
            a=height0+level*4.48
            b=a+4.48
            if level in (17,35,48):
                vents.add_quad(pt(0,a),pt(0,b),pt(1,b),pt(1,a))
                for h in np.linspace(a+.3,b-.35,8):
                    metal.add_tube(pt(0,h,.06),pt(1,h,.06),.045,4)
                continue
            for j in range(count):
                q0,q1=(j+.04)/count,(j+.96)/count
                pane = inside if ((j*53+level*29+i*7)%97==0) else glass
                pane.add_quad(pt(q0,a+.25,-.28),pt(q0,b-.17,-.28),pt(q1,b-.17,-.28),pt(q1,a+.25,-.28))
            metal.add_tube(pt(0,a,.015),pt(1,a,.015),.095,4)
            for j in range(count+1):
                u=j/count
                a0,b0=pt(u,a,.02),pt(u,b,.02)
                metal.add_tube(a0,b0,.10 if j in (0,count) else .065,4)
        top=height0+52*4.48
        def crown(u):
            # Each glass plane rises away from the notched corner.
            x,z=x0+(x1-x0)*u,z0+(z1-z0)*u
            dist=math.hypot(x-half,z+half)
            return 259+11.38*min(1.,dist/50.)
        for j in range(count):
            u0,u1=j/count,(j+1)/count
            glass.add_quad(pt(u0,top,-.16),pt(u0,crown(u0),-.16),
                           pt(u1,crown(u1),-.16),pt(u1,top,-.16))
            metal.add_tube(pt(u0,top),pt(u0,crown(u0)),.075,4)
            metal.add_tube(pt(u0,crown(u0)),pt(u1,crown(u1)),.13,6)
        # Ground floor double-height glass lobby with folded glazing.
        glass.add_quad(pt(0,.95,1.2),pt(0,height0,0),pt(1,height0,0),pt(1,.95,1.2))
        for j in range(count+1):
            metal.add_tube(pt(j/count,1,1.26),pt(j/count,height0,.08),.12,4)
        metal.add_tube(pt(0,4.1,1.0),pt(1,4.1,1.0),.19,4)
        led.add_tube(pt(0,4.05,1.15),pt(1,4.05,1.15),.045,4)
    # Walled mechanical deck and plant within the sculpted roof screen.
    box(stone,0,249.6,0,47.4,.8,47.4)
    box(vents,-9,253,2,14,6,16)
    box(vents,10,253,2,14,6,16)
    for x in (-13,-6,7,14):
        for z in (-4,4):
            vents.add_cylinder(x,256,z,2.2,2.2,.65,24)
            for k in range(6):
                box(metal,x,256.75,z,3.2,.08,.2,yaw=k*math.pi/6)
    for k in range(6):
        box(stone,0,.19*k,half+3.2-k*.40,20,.28,.48)
    # Warm entrance lights inside the glazing; thin metal canopy above the steps.
    box(metal,0,7.2,half+1.6,20,.5,4.4)
    for x in np.linspace(-9,9,9):
        inside.add_cylinder(float(x),6.89,half+2,.13,.13,.12,12)
    transform(meshes,math.radians(26.4))
    return write_glb(OUTPUT / "wheelock-square.glb", meshes, "Wheelock Square")


def polygon_prism(m, poly, y0, y1):
    vertices=np.asarray([(x,y1,z) for x,z in poly],np.float32)
    idx=np.asarray(triangulate_polygon_xz(poly),np.uint32).reshape(-1)
    m.add_mesh(vertices,idx,uv=vertices[:,[0,2]]/6)
    area=sum(x*poly[(i+1)%len(poly)][1]-z*poly[(i+1)%len(poly)][0]
             for i,(x,z) in enumerate(poly))
    if area<0:
        poly=poly[::-1]
    for a,b in zip(poly,poly[1:]+poly[:1]):
        m.add_quad((a[0],y0,a[1]),(a[0],y1,a[1]),(b[0],y1,b[1]),(b[0],y0,b[1]))


def paramount():
    stone=mat("mat_stone_travertine_warm",(.68,.68,.61,1))
    silver=mat("mat_metal_anodized_silver",(.66,.70,.65,1))
    bronze=mat("mat_metal_champagne_bronze",(.71,.70,.55,1))
    glass=mat("mat_glass_clear_structural",(.51,.65,.56,1))
    dark=mat("mat_concrete_architectural",(.32,.32,.31,1))
    lamp=mat("mat_led_accent_secondary",(1,.86,.48,1),emissive=(1,.56,.18))
    ruby=mat("paramount_luminaire_red",(1,.3,.23,1),emissive=(1,.07,.035))
    meshes=[stone,silver,bronze,glass,dark,lamp,ruby]
    # Simplified OSM L-outline includes concave service yard on the west side.
    poly=[(-26.2,23.2),(-17.8,33),(19.5,12.7),(24.9,4.6),(24.4,-3),
          (19.4,-11),(-10,-31.7),(-23.4,-12.3),(3.6,6.8)]
    polygon_prism(dark,poly,-2.6,.5)
    area=sum(x*poly[(i+1)%len(poly)][1]-z*poly[(i+1)%len(poly)][0] for i,(x,z) in enumerate(poly))
    if area<0: poly=poly[::-1]
    def inward_offset(points, distance):
        lines=[]
        for a,b in zip(points,points[1:]+points[:1]):
            a,b=np.array(a),np.array(b)
            v=b-a
            normal=np.array([-v[1],v[0]])/np.linalg.norm(v)
            lines.append((a+distance*normal,v))
        out=[]
        for i,(q,v) in enumerate(lines):
            p,u=lines[i-1]
            h=np.linalg.solve(np.column_stack((u,-v)),q-p)[0]
            out.append(tuple(p+h*u))
        return out
    polygon_prism(stone,inward_offset(poly,.48),.5,17.8)
    polygon_prism(stone,poly,17.8,18.0)
    for index,(a,b) in enumerate(zip(poly,poly[1:]+poly[:1])):
        x0,z0=a; x1,z1=b
        dx,dz=x1-x0,z1-z0
        L=math.hypot(dx,dz); nx,nz=dz/L,-dx/L; ux,uz=dx/L,dz/L
        n=max(2,round(L/.95))
        front=x0>16 and x1>16
        ny=18.8 if front else 17.8
        def pt(t,y,off=0):
            return(x0+t*dx+off*nx,y,z0+t*dz+off*nz)
        # Actual narrow vertical ribs, windows, recessed central bay and corner fins.
        for j in range(n):
            t0,t1=(j+.09)/n,(j+.91)/n
            for y0,y1 in [(1.1,4.5),(5.15,9.6),(10.16,14.5),(15.0,ny-.5)]:
                glass.add_quad(pt(t0,y0,-.30),pt(t0,y1,-.30),pt(t1,y1,-.30),pt(t1,y0,-.30))
                for yy in np.linspace(y0+.23,y1-.2,7):
                    silver.add_tube(pt(t0,yy,-.24),pt(t1,yy,-.24),.027,4)
                silver.add_tube(pt((t0+t1)/2,y0,-.24),pt((t0+t1)/2,y1,-.24),.028,4)
            t=j/n
            x,y,z=pt(t,ny/2,.09)
            box(bronze,x,y,z,.22,ny,.72,yaw=math.atan2(dz,dx))
            # Vertical neon runs on the historically fluted facade.
            if front and j%2==0:
                lamp.add_tube(pt(t,5.1,.28),pt(t,ny-.3,.28),.045,6)
        for y in [4.8,9.9,14.8,ny]:
            silver.add_tube(pt(0,y,.13),pt(1,y,.13),.105,6)
    # Stepped round corner crown with a nine metre glass tower. Offset east;
    # the outer lantern becomes a conspicuous beacon above the historic entrance.
    x,z=17.5,1.2
    for y0,r0,r1,h,material in [(17.2,7.2,7.0,2.7,bronze),(19.9,5.6,5.3,2.0,bronze),
                                (21.9,2.3,2.1,6.6,glass),(28.5,2.1,.85,1.7,silver),
                                (30.2,.85,.65,.8,silver)]:
        material.add_cylinder(x,y0,z,r0,r1,h,48)
        for ang in np.linspace(0,2*math.pi,48,endpoint=False):
            u,v=math.cos(ang),math.sin(ang)
            (lamp if material is glass else bronze).add_tube((x+(r0+.04)*u,y0,z+(r0+.04)*v),
              (x+(r1+.04)*u,y0+h,z+(r1+.04)*v),.065,6)
    silver.add_cylinder(x,31.,z,.075,.075,1,10)
    # Entrance marquee and lit vertical sign bands. No copied photographic text.
    box(dark,25.4,4.6,0,2.5,.65,10)
    for z in [-4,-2,0,2,4]:
        lamp.add_cylinder(25.8,4.22,z,.14,.14,.10,12)
    for z in [-5.8,7.4]:
        box(stone,23.2,12,z,.33,13,1.15)
        for y in np.linspace(6.5,17.5,8):
            box(ruby,23.4,y,z,.08,.68,.74)
    for x in [-10,-3]:
        box(dark,x,18.65,-4,5,1.65,5)
        for u in np.linspace(-2,2,9):
            box(silver,x+u,19.49,-4,.09,.07,4.7)
    return write_glb(OUTPUT/"paramount-ballroom.glb",meshes,"The Paramount")


# OSM component centroids and projected rectangles, rotated -28.5 degrees.
# Roof profiles are independently constructed; courtyard remains open.
TEMPLE_COMPONENTS=[
    (1246090668,121.4406555,31.2254134,33.9,28.2,26,2),
    (1246090669,121.4410007,31.2249181,18.1,7.8,13.0,2),
    (1246090670,121.4411949,31.2250325,12.2,12.5,15.2,2),
    (1246090671,121.4407875,31.2248415,12.5,12.6,15.2,2),
    (1246090672,121.4408966,31.2248491,6.7,3.7,6.5,1),
    (1246090673,121.4411304,31.2249537,7.3,3.2,6.5,1),
    (1246090674,121.4411498,31.2251874,16.4,10.1,12.0,2),
    (1246090675,121.4410746,31.2253052,16.5,19.6,14.0,2),
    (1246090676,121.4405739,31.2250529,16.6,19.6,14.0,2),
    (1246090677,121.4406488,31.2249362,16.3,10.1,12.0,2),
    (1246090678,121.4402079,31.2257334,12.2,13.3,48.0,7),
    (1246090679,121.4404619,31.2258899,28.9,19.7,21,3),
    (1246090680,121.4402977,31.2257902,9.2,4.4,8.5,1),
    (1246090681,121.4403381,31.2253607,16.6,20.3,14,2),
    (1246090682,121.4408704,31.2256134,17.2,19.6,15,2),
    (1246090683,121.4404566,31.2252045,13.4,20.9,14,2),
    (1246090684,121.4409558,31.2254525,13.8,20.1,14,2),
    (1246090685,121.4407681,31.2257338,12.8,13.6,17,2),
    (1246090686,121.4402668,31.2255014,13.6,13.7,17,2),
    (1246090687,121.4404831,31.2256698,29.3,19.2,32.22,4),
    (1246090688,121.4406653,31.2257614,13.8,12.2,16,2),
]


def temple_slots():
    return [mat("mat_stone_granite_plaza",(.91,.90,.84,1)),
            mat("mat_stone_travertine_warm",(.98,.94,.89,1)),
            mat("jingan_teak",(.35,.145,.059,1),metallic=.02,roughness=.66),
            mat("mat_metal_champagne_bronze",(1,.92,.48,1),roughness=.8,emissive=(.055,.029,.008)),
            mat("mat_roof_clay_tile_jiangnan",(.75,.72,.68,1)),
            mat("mat_concrete_architectural",(.50,.35,.22,1)),
            mat("jingan_luminaire_warm",(1,.78,.34,1),emissive=(1,.54,.14))]


def roof(meshes,w,d,y,rise,copper,ridge_ratio=.23,detail=True):
    stone,white,wood,gold,tile,wall,led=meshes
    material=gold if copper else tile
    # Four concave hip faces, with surface and physical standing rib geometry.
    # Each slope is parameterized from eave to the short central ridge.
    corners=np.array([[-w/2,-d/2],[w/2,-d/2],[w/2,d/2],[-w/2,d/2]])
    top=np.array([[-w*ridge_ratio,-d*.055],[w*ridge_ratio,-d*.055],
                  [w*ridge_ratio,d*.055],[-w*ridge_ratio,d*.055]])
    for k in range(4):
        a,b=corners[k],corners[(k+1)%4]
        c,e=top[k],top[(k+1)%4]
        def rp(t,u):
            p=(1-t)*((1-u)*a+u*b)+t*((1-u)*c+u*e)
            lift=rise*.20*abs(2*u-1)**5*(1-t)**2
            return (float(p[0]),y+rise*(.22*t+.78*t*t)+lift,float(p[1]))
        grid=np.array([[rp(t,u) for u in np.linspace(0,1,13 if detail else 7)] for t in np.linspace(0,1,5 if detail else 3)],np.float32)
        # corners run positive signed xz area; slope direction is inward.
        material.add_grid_surface(grid,u_scale=w/2.4,v_scale=d/2.4,flip_winding=False)
        for u in np.linspace(.025,.975,max(3,int(np.linalg.norm(b-a)/(1.6 if detail else 4.0)))):
            gold.add_polyline_tube([rp(float(t),float(u)) for t in np.linspace(0,1,3)],
                                   .045 if w<15 else .065,4)
        gold.add_polyline_tube([rp(0,float(u)) for u in np.linspace(0,1,10 if detail else 4)],.14,6 if detail else 4)
        gold.add_polyline_tube([rp(float(t),0) for t in np.linspace(0,1,7 if detail else 3)],.15,6 if detail else 4)
        # Warm under-eave light through a continuous concealed band.
        led.add_polyline_tube([(x,y1-.18,z) for x,y1,z in [rp(0,float(u)) for u in np.linspace(.04,.96,6 if detail else 3)]],.075,4)
    box(gold,0,y+rise,0,w*ridge_ratio*2+.6,.23,d*.115)
    for sign in (-1,1):
        gold.add_cylinder(sign*w*ridge_ratio,y+rise,.0,.34,.18,.68,8)


def temple_floor(meshes,w,d,bottom,top,balcony=True,gate=False,detail=True):
    stone,white,wood,gold,tile,wall,led=meshes
    box(white,0,bottom+.20,0,w,.40,d)
    if not gate:
        box(wall,0,(bottom+top)/2,0,w*.70,top-bottom,d*.70)
    for face in range(4):
        long=face%2==0
        span=w if long else d
        dep=d if long else w
        sign=1 if face<2 else -1
        n=max(2,round(span/(3.3 if detail else 4.5)))
        def pt(x,z):
            return (x,sign*z) if long else (sign*z,x)
        for x in np.linspace(-span/2+.35,span/2-.35,n+1):
            xx,zz=pt(float(x),dep/2-.45)
            if detail:
                white.add_cylinder(xx,bottom+.18,zz,.43,.37,.35,8)
                wood.add_cylinder(xx,bottom+.52,zz,.28,.25,top-bottom-.68,8)
            else:
                box(white,xx,bottom+.3,zz,.76,.35,.76)
                box(wood,xx,(bottom+top)/2,zz,.5,top-bottom-.35,.5)
            if detail:
                box(wood,xx,top-.22,zz,.74,.44,.74)
            # Ribbed dougong blocks supporting projecting eaves.
            for v in ((-1,1) if detail else ()):
                box(wood,xx+(v*.43 if long else 0),top+.04,zz+(v*.43 if not long else 0),.46,.24,.46)
        if not gate:
            for i in range(n if detail else max(2,n//2)):
                bays = n if detail else max(2,n//2)
                lo=-span*.35+i*span*.70/bays
                hi=lo+span*.70/bays
                for t in np.linspace(lo+.13,hi-.13,4 if detail else 2):
                    xx,zz=pt(float(t),dep*.353)
                    box(wood,xx,(bottom+top)/2,zz,.09 if long else .11,(top-bottom)*.80,.11 if long else .09)
                for y in [bottom+.7,top-1.0]:
                    x,z=pt((lo+hi)/2,dep*.357)
                    box(wood,x,y,z,hi-lo if long else .14,.14,.14 if long else hi-lo)
        if balcony:
            # Concealed linear lighting below the timber soffit and floor
            # mouldings is visible in the courtyard night photograph.
            xx,zz=pt(0,dep/2-.32)
            box(led,xx,top-.50,zz,span*.92 if long else .095,.095,.095 if long else span*.92)
            nrail=max(3,int(span/(2.3 if detail else 4.3)))
            for t in np.linspace(-span/2+.12,span/2-.12,nrail+1):
                xx,zz=pt(float(t),dep/2-.12)
                box(white,xx,bottom+.77,zz,.19,.94,.19)
                if detail:
                    white.add_cylinder(xx,bottom+1.23,zz,.13,.06,.16,6)
            xx,zz=pt(0,dep/2-.12)
            box(white,xx,bottom+1.13,zz,span if long else .14,.12,.14 if long else span)
            box(white,xx,bottom+.55,zz,span if long else .08,.11,.08 if long else span)
        xx,zz=pt(0,dep/2-.25)
        box(wood,xx,top-.25,zz,span if long else .28,.42,.28 if long else span)


def temple():
    scene=temple_slots()
    origin=(121.4406555,31.2254134)
    for ident,lon,lat,w,d,height,floors in TEMPLE_COMPONENTS:
        meshes=temple_slots()
        stone,white,wood,gold,tile,wall,led=meshes
        box(stone,0,-1.1,0,w,3,d)
        if ident==1246090678:
            # Seven-tier square pagoda with bronze five-stupa crown.
            for i in range(7):
                s=1-.055*i
                y=.40+i*5.05
                temple_floor(meshes,w*s*.78,d*s*.78,y,y+3.75,detail=False)
                roof(meshes,w*s,d*s,y+3.7,1.35,True,.06,detail=False)
            box(gold,0,36.0,0,7.1,2.2,7.1)
            for x,z,h in [(0,0,11),(-2.35,-2.35,6.7),(2.35,-2.35,6.7),
                          (-2.35,2.35,6.7),(2.35,2.35,6.7)]:
                gold.add_cylinder(x,37,z,1.6 if x==0 else .75, .42 if x==0 else .27,h*.76,20)
                for k in range(9):
                    r=(1.15 if x==0 else .55)*(1-.08*k)
                    gold.add_cylinder(x,37+h*.62+k*h*.035,z,r,r*.8,h*.018,16)
                gold.add_cylinder(x,37+h*.92,z,.24,.09,h*.08,12)
        elif ident in (1246090668,1246090669,1246090670,1246090671):
            # Main Hall: two open gallery levels and double hip roof. Bell/drum
            # towers and mountain gate share the same traditional cornice family.
            major=ident==1246090668
            low=height*.24
            high=height*.55
            gate=ident==1246090669
            temple_floor(meshes,w*.92,d*.91,.4,low,False,gate=gate)
            temple_floor(meshes,w*.92,d*.91,low,high,True,gate=gate)
            roof(meshes,w,d,high,height*.15,True)
            temple_floor(meshes,w*.73,d*.73,high+height*.12,height*.78,False)
            roof(meshes,w*.89,d*.9,height*.78,height*.218,True)
            if major:
                for k in range(12):
                    box(white,0,.14+k*.34,d/2+3.1-k*.25,w*.64,.26,.34)
                for sign in (-1,1):
                    for k in range(10):
                        white.add_cylinder(sign*w*.34,.24+k*.34,d/2+3.1-k*.25,.07,.07,.85,8)
        else:
            # Lower gallery buildings use slate-coloured roofs around the
            # copper-roofed main volumes. Layering approximates photo proportions.
            deck=height*.77
            for i in range(floors):
                bottom=.4+i*(deck-.4)/floors
                temple_floor(meshes,w*.91,d*.91,bottom,bottom+(deck-.4)/floors,
                             i>0,gate=ident in (1246090672,1246090673,1246090680),detail=False)
            roof(meshes,w,d,deck,height*.224,ident in (1246090679,1246090687),detail=False)
        transform(meshes,math.radians(-28.5),((lon-origin[0])*95290,0,-(lat-origin[1])*110860))
        merge(scene,meshes)
    # Central courtyard burner, bronze-tiered silhouette and white stone base
    # below the 10.23-metre historic new incense burner.
    x,z=10.,19.
    stone,white,wood,gold,tile,wall,led=scene
    stone.add_cylinder(x,0,z,2.4,2.4,.7,8)
    gold.add_cylinder(x,.7,z,1.5,2.0,2.1,24)
    for i in range(3):
        y=2.8+i*2.05
        r=1.75-i*.32
        gold.add_cylinder(x,y,z,r*.75,r*.75,1.05,12)
        gold.add_cylinder(x,y+1.05,z,r,r*.48,.71,12)
    gold.add_cylinder(x,8.9,z,.45,.06,1.33,12)
    return write_glb(OUTPUT/"jingan-temple.glb",scene,"Jing'an Temple")


if __name__ == "__main__":
    for generate in (wheelock,paramount,temple):
        print(generate())
