#!/usr/bin/env python3
"""Rebuild Leifeng's five-storey octagonal exterior from inspected camera references.

Source photos remain in ignored raw-sources; the distributed mesh uses shared
PBR materials only. Run after researching the dossier, never as a quota filler.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np

from gltf_util import MeshBuilder, write_glb

ROOT = Path(__file__).resolve().parent.parent
REGION = ROOT / 'asia/china/zhejiang/hangzhou/xihu'
SLUG = 'leifeng-pagoda'
HEIGHT = 71.679
TAU = 2 * math.pi


def slot(material, tint=None):
    return MeshBuilder(material, material_id=material,
                       base_color=(*tint, 1) if tint else (1, 1, 1, 1))


def ring(builder, radius, y, width, depth):
    """A closed octagonal horizontal rail, with consistent outward normals."""
    for k in range(8):
        a, b = k * TAU / 8, (k + 1) * TAU / 8
        p, q = np.array([radius*math.cos(a), y, radius*math.sin(a)]), np.array([radius*math.cos(b), y, radius*math.sin(b)])
        c = (p + q)/2
        builder.add_box(*c, float(np.linalg.norm(q-p))+.04, depth, width,
                        yaw=math.atan2(float(q[2]-p[2]), float(q[0]-p[0])))


def roof(builder, rib, inner, outer, y, rise, crown=False):
    """Eight planar sectors, concave section, relief seams and returned soffit.

    Only the observed roof profile and standing copper ribs are represented;
    no invented roof animals or miniature lanterns are attached.
    """
    for k in range(8):
        a, b = k*TAU/8, (k+1)*TAU/8
        def point(t, u):
            # Bilinear interpolation on an octagonal face preserves straight eaves.
            r = inner+(outer-inner)*t
            x = r*((1-u)*math.cos(a)+u*math.cos(b))
            z = r*((1-u)*math.sin(a)+u*math.sin(b))
            upturn = (.24+.85*(abs(u-.5)*2)**3)*max(0, (t-.70)/.30)**2
            yy = y+rise*(1-t)**1.8+upturn
            return x, yy, z
        grid=np.array([[point(t,u) for u in np.linspace(0,1,17)] for t in np.linspace(0,1,9)],dtype=np.float32)
        builder.add_grid_surface(grid, u_scale=2.5,v_scale=2,flip_winding=True)
        # The thin underside has its own outward orientation.
        underside=grid.copy();underside[:,:,1]-=.18
        builder.add_grid_surface(underside,u_scale=2.5,v_scale=2)
        for u in np.linspace(0,1,13):
            pts=[point(t,float(u)) for t in np.linspace(0,1,5)]
            for p,q in zip(pts,pts[1:]):
                rib.add_tube(np.array(p)+[0,.035,0],np.array(q)+[0,.035,0],.035 if not crown else .045,segments=4)


def railing(metal, r, y, count=12):
    ring(metal,r,y+.12,.14,.16)
    ring(metal,r,y+1.12,.13,.15)
    for k in range(8):
        a,b=k*TAU/8,(k+1)*TAU/8
        for u in np.linspace(0,1,count,endpoint=False):
            x=r*((1-u)*math.cos(a)+u*math.cos(b));z=r*((1-u)*math.sin(a)+u*math.sin(b))
            metal.add_box(x,y+.60,z,.10,1.10,.10)


def build():
    stone=slot('mat_stone_travertine_warm')
    concrete=slot('mat_concrete_architectural')
    glass=slot('mat_glass_clear_structural')
    roof_m=slot('mat_metal_champagne_bronze',(.105,.145,.145))
    roof_m.roughness=.78
    frame=slot('mat_metal_champagne_bronze',(.47,.20,.13))
    gold=slot('mat_metal_champagne_bronze')

    # Published octagonal 60 m podium, 9.7 m high, not the former square museum.
    concrete.add_cylinder(0,-3,0,30,30,3,segments=8,smooth=False,cap_bottom=True)
    stone.add_cylinder(0,0,0,30,30,1.1,segments=8,smooth=False)
    stone.add_cylinder(0,8.85,0,30,30,.85,segments=8,smooth=False)
    railing(stone,29.6,9.7,count=14)
    for k in range(8):
        a,b=k*TAU/8,(k+1)*TAU/8
        p=np.array([30*math.cos(a),0,30*math.sin(a)]);q=np.array([30*math.cos(b),0,30*math.sin(b)])
        along=(q-p)/np.linalg.norm(q-p);center=(p+q)/2
        width=float(np.linalg.norm(q-p));yaw=math.atan2(float(along[2]),float(along[0]))
        normal=np.array([center[0],0,center[2]]);normal/=np.linalg.norm(normal)
        # The old model invented a full-height glass curtain wall. Historical
        # external photography shows mostly white stone with small windows;
        # current base appearance remains pending in the dossier.
        for yy,hh in [(2.70,3.20),(7.25,3.20)]:
            stone.add_box(center[0],yy,center[2],width+.15,hh,.70,yaw=yaw)
        for bay in range(3):
            u=(bay+.5)/3; c=center+along*(u-.5)*width
            back=c-normal*.27
            glass.add_box(back[0],4.98,back[2],2.2,1.35,.12,yaw=yaw)
            # Stone piers separate the small glazed openings.
            for edge in [-1,1]:
                d=c+along*edge*(width/12+0.55)
                stone.add_box(d[0],4.98,d[2],width/6-1.1,1.36,.70,yaw=yaw)

    # Five visible storeys; the lower concealed/technical level is documented
    # separately and is never derived from a generic height / floor estimate.
    floors=[(10.8,9.2,18.2),(20.0,8.0,13.8),(28.0,8.0,13.4),(36.0,8.0,13.0),(44.0,7.2,12.6)]
    for idx,(y,h,r) in enumerate(floors):
        stone.add_cylinder(0,y-.20,0,r*1.04,r*1.04,.35,segments=8,smooth=False)
        ring(stone,r*1.02,y+.30,.22,.58)
        railing(frame,r*1.02,y,count=13)
        # Recessed cream wall panels, red bronze colonnade and clear windows.
        inner=r*.76
        for k in range(8):
            a,b=k*TAU/8,(k+1)*TAU/8
            p=np.array([inner*math.cos(a),0,inner*math.sin(a)]);q=np.array([inner*math.cos(b),0,inner*math.sin(b)])
            t=(q-p)/np.linalg.norm(q-p);c=(p+q)/2;w=float(np.linalg.norm(q-p));yaw=math.atan2(float(t[2]),float(t[0]))
            n=np.array([c[0],0,c[2]]);n/=np.linalg.norm(n)
            for bay in range(3):
                cc=c+t*((bay+.5)/3-.5)*w
                stone.add_box(cc[0],y+1.35,cc[2],w/3-.14,1.7,.28,yaw=yaw)
                back=cc-n*.32
                glass.add_box(back[0],y+h*.48,back[2],w/3-.25,h*.43,.10,yaw=yaw)
                # Three-dimensional frames/lattice, without any grid image.
                for u in np.linspace(-.42,.42,5):
                    d=cc+t*u*w/3
                    frame.add_box(d[0],y+h*.48,d[2],.07,h*.45,.12,yaw=yaw)
                for yy in np.linspace(y+h*.27,y+h*.69,5):
                    frame.add_box(cc[0],yy,cc[2],w/3-.18,.06,.12,yaw=yaw)
            for u in [0,1/3,2/3,1]:
                c=p+(q-p)*u
                frame.add_box(c[0],y+h*.45,c[2],.25,h*.90,.30,yaw=yaw)
            # Gallery corner columns and visible under-eave bracket outlines.
            x,z=math.cos(a)*r*.94,math.sin(a)*r*.94
            frame.add_cylinder(x,y,z,.23,.21,h*.81,segments=10)
            for level,span in [(h*.75,.65),(h*.80,1.05)]:
                frame.add_box(x,y+level,z,span,.18,.40,yaw=a)
        if idx<4:
            roof(roof_m,roof_m,r*.70,r*1.29,y+h*.76,1.55)
            # The smaller waist eave below the next gallery is a distinct roof.
            roof(roof_m,roof_m,r*.85,r*1.12,y+h-.75,.55)

    # Crown roof terminates at the documented 55.579 m spire base.
    roof(roof_m,roof_m,1.28,15.5,51.1,4.479,crown=True)
    gold.add_cylinder(0,55.579,0,1.28,1.28,1.0,segments=24)
    gold.add_cylinder(0,56.579,0,1.17,.88,1.6,segments=24)
    gold.add_cylinder(0,58.179,0,.28,.16,12.9,segments=16)
    # Nine separate rings and the open, elongated jewel visible in 2025 photos.
    for j in range(9):
        y=58.45+j*.62;r=1.16-j*.055
        gold.add_cylinder(0,y,0,r,r,.20,segments=32)
    for k in range(4):
        a=k*math.pi/2
        pts=[]
        for t in np.linspace(0,math.pi,16):
            pts.append([.65*math.sin(t)*math.cos(a),64.2+2.5*(1-math.cos(t))/2,.65*math.sin(t)*math.sin(a)])
        for p,q in zip(pts,pts[1:]):gold.add_tube(p,q,.045,segments=6)
    gold.add_cylinder(0,71.05,0,.18,0,HEIGHT-71.05,segments=16)
    # Fine stays from the spire down to roof corners are visible in the telephoto.
    for k in range(8):
        a=k*TAU/8
        pts=[[14.5*t*math.cos(a),62.4-11*t-1.45*math.sin(t*math.pi),14.5*t*math.sin(a)] for t in np.linspace(0,1,9)]
        for p,q in zip(pts,pts[1:]):gold.add_tube(p,q,.025,segments=5)

    path=REGION/'landmarks'/f'{SLUG}.glb'
    stats=write_glb(path,[stone,concrete,glass,roof_m,frame,gold],scene_name='LeifengPagodaReviewed2027')
    # Duplicate canonical slot IDs above intentionally share texture URIs but
    # retain independent tint factors for roof, columns and golden spire.
    regpath=REGION/'landmarks/registry.json';reg=json.loads(regpath.read_text())
    lm=next(x for x in reg['landmarks'] if x['id']==SLUG)
    lm.update(heightM=HEIGHT,floors=5,stats=stats,generator='pipeline/refine_xihu_leifeng_2027.py',
              description='根据实拍核对的五层八面铜塔，分列八角遗址保护台基、回廊栏杆、重檐及塔刹；未实测细部在档案中说明。',
              descriptionEn='Five-storey octagonal copper-clad pagoda, with an octagonal protective podium, open galleries, double eaves and finial; measured and inferred details are distinguished in the dossier.')
    regpath.write_text(json.dumps(reg,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'stats':stats,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()},indent=2))


if __name__=='__main__':
    build()
