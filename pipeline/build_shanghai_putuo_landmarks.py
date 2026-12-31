#!/usr/bin/env python3
"""Putuo District's two cultural heritage landmarks, constructed in local ENU metres.

The west mountain of 1000 Trees is based on the 9m-grid, 9-floor phase I
as documented by Heatherwick/Arup. M50 represents the historic entrance-side
industrial blocks on selected OSM outlines. Heights not present in source
tags are visual estimates (see the building dossiers).
"""
import math
from pathlib import Path

import numpy as np

from build_region import _extrude_prism, triangulate_polygon_xz
from gltf_util import REPO_ROOT, MeshBuilder, write_glb

OUT = REPO_ROOT / "asia/china/shanghai/shanghai/putuo/landmarks"


def wall_quad(mb, a, b, y0, y1, d=0.0, col=None):
    e = b - a
    width = np.linalg.norm(e)
    if width < 0.01 or y1-y0 < 0.01:
        return
    normal = np.array([e[1], -e[0]]) / width
    a, b = a+normal*d, b+normal*d
    mb.add_quad((a[0],y0,a[1]), (a[0],y1,a[1]),
                (b[0],y1,b[1]), (b[0],y0,b[1]),
                (0,0),(0,(y1-y0)/3),(width/3,(y1-y0)/3),(width/3,0),
                color=col)


def beam(mb, a, b, y, height, depth, col=None):
    e = b-a
    length = float(np.linalg.norm(e))
    if length < 0.03:
        return
    c = (a+b)*0.5
    mb.add_box(c[0], y, c[1], length, height, depth, yaw=math.atan2(e[1],e[0]),
               color=col,cap_bottom=True)


def framed_bays(stone, glass, metal, warm, a, b, y0, y1,
                span=2.7, lower=0.7, upper=0.65, pilaster=0.42,
                warm_lamp=False, stone_col=None):
    """Build openings in the wall volume with a true recessed pane and reveal."""
    e = b-a
    width = float(np.linalg.norm(e))
    if width < 1.2:
        wall_quad(stone,a,b,y0,y1,col=stone_col)
        return
    normal = np.array([e[1], -e[0]])/width
    n = max(1,round(width/span))
    for i in range(n):
        aa,bb=a+e*i/n,a+e*(i+1)/n
        ledge=pilaster*n/width
        if ledge > 0.38: ledge=0.33
        c=aa+(bb-aa)*ledge/2
        d=bb-(bb-aa)*ledge/2
        bot=y0+lower
        top=y1-upper
        if top <= bot: continue
        # Windows occupy the opening; backing, lintels and piers remain separate.
        wall_quad(stone,aa,bb,y0,bot,col=stone_col)
        wall_quad(stone,aa,bb,top,y1,col=stone_col)
        wall_quad(stone,aa,c,bot,top,col=stone_col)
        wall_quad(stone,d,bb,bot,top,col=stone_col)
        setback=0.36
        wall_quad(glass,c,d,bot,top,-setback)
        # Render the 4 reveal surfaces with correct outward normals.
        cr,dr=c-normal*setback,d-normal*setback
        for p,q in ((c,cr),(dr,d)):
            wall_quad(stone,p,q,bot,top,col=stone_col)
        stone.add_quad((c[0],bot,c[1]),(d[0],bot,d[1]),(dr[0],bot,dr[1]),(cr[0],bot,cr[1]),color=stone_col)
        stone.add_quad((cr[0],top,cr[1]),(dr[0],top,dr[1]),(d[0],top,d[1]),(c[0],top,c[1]),color=stone_col)
        # Exposed thin steel mullions and horizontal transom divide each opening.
        mp=(c+d)*0.5-normal*(setback-0.055)
        tangent=e/width
        # Mullions have depth but omit the back face seated against the glass.
        # Thin strips on the two return faces are still visible at grazing angles.
        def frame_bar(pa,pb,low,high):
            wall_quad(metal,pa,pb,low,high,0.045)
            wall_quad(metal,pa-normal*0.045,pa+normal*.045,low,high)
            wall_quad(metal,pb+normal*.045,pb-normal*.045,low,high)
        frame_bar(mp-tangent*.038,mp+tangent*.038,bot,top)
        # One transom per bay on the same exterior plane.
        yy=bot+(top-bot)*.54
        pa,pb=cr+normal*.055,dr+normal*.055
        wall_quad(metal,pa,pb,yy-.043,yy+.043,.04)
        metal.add_quad((pa[0],yy+.043,pa[1]),(pb[0],yy+.043,pb[1]),
                       (pb[0]+normal[0]*.04,yy+.043,pb[1]+normal[1]*.04),
                       (pa[0]+normal[0]*.04,yy+.043,pa[1]+normal[1]*.04))
        if warm_lamp and i % 3 == 0:
            wall_quad(warm,c+(d-c)*.08,d-(d-c)*.08,bot+.12,bot+.26,-setback+.07)


def roof_quad(mb, corners, y, col=None):
    points=[(p[0],y,p[1]) for p in reversed(corners)]
    mb.add_quad(*points,color=col)


def cell_transform(corners, origin, yaw):
    rot = np.array([[math.cos(yaw), -math.sin(yaw)],
                    [math.sin(yaw), math.cos(yaw)]])
    return np.asarray(corners)@rot.T+origin


def planter(mb, soil, foliage, trunk, led, x, z, base, y, rng):
    # Horizontally grooved, rounded-square column and bulb-shaped planter.
    stem_y=max(base,y-18.0)
    if y-stem_y > .5:
        mb.add_box(x,(y+stem_y)*.5,z,1.02,y-stem_y,1.02,
                   yaw=0.66,uv_meter_tile=1.25,cap_bottom=True)
    radii=[(.52,0),(.89,.75),(1.28,1.23),(1.81,1.61),
           (2.06,1.90),(2.02,2.02),(1.80,2.02),(1.78,1.72)]
    angles=np.linspace(0,2*math.pi,13)
    sx=np.sign(np.cos(angles))*np.sqrt(np.abs(np.cos(angles)))
    sz=np.sign(np.sin(angles))*np.sqrt(np.abs(np.sin(angles)))
    rings=[]
    for rad,h in radii:
        rings.append(np.column_stack((x+rad*sx,np.full_like(sx,y+h),z+rad*sz)))
    # Outer walls lip and inner rim in one manifold profile.
    grid=np.stack(rings)
    mb.add_grid_surface(grid,u_scale=4,v_scale=1.6,flip_winding=False)
    # Thin grazing-light band approximates the documented warm illumination
    # of the underside of the sculpted planters. No lightmap/photo texture.
    glow=[]
    for rad,h in ((1.84,1.61),(1.875,1.65)):
        glow.append(np.column_stack((x+rad*sx,np.full_like(sx,y+h),z+rad*sz)))
    led.add_grid_surface(np.stack(glow),flip_winding=False)
    soil.add_cylinder(x,y+1.72,z,1.67,1.67,.1,segments=10)
    tree_h=float(rng.uniform(2.1,3.5))
    trunk.add_cylinder(x,y+1.8,z,.12,.08,tree_h*.75,segments=7)
    # Opaque sculpted tree canopies, multiple randomized lobes with realistic
    # leaf granularity from the standard foliage PBR material.
    for k in range(3):
        alpha=k*math.tau/3+rng.uniform(-.3,.3)
        cx=x+.68*math.cos(alpha)
        cz=z+.68*math.sin(alpha)
        cy=y+2.5+tree_h*.38+rng.uniform(-.3,.3)
        r=float(rng.uniform(.85,1.25))
        profile=[(.035,cy-r*.8),(r*.86,cy-r*.35),(r,cy+r*.25),(.04,cy+r*.92)]
        color=(float(rng.uniform(.56,.82)),float(rng.uniform(.74,.95)),float(rng.uniform(.48,.71)))
        foliage.add_lathe(cx,cz,profile,segments=7,flip_winding=False,color=color)


def build_thousand_trees():
    stone=MeshBuilder("mat_stone_granite_plaza",base_color=(.58,.61,.63,1))
    conc=MeshBuilder("mat_concrete_architectural",base_color=(.92,.91,.87,1))
    pale=MeshBuilder("mat_concrete_architectural",base_color=(.97,.95,.88,1))
    glass=MeshBuilder("mat_glass_clear_structural",base_color=(.78,.88,.96,1),emissive=(.18,.22,.26))
    metal=MeshBuilder("mat_metal_anodized_silver",base_color=(.18,.21,.22,1))
    bronze=MeshBuilder("mat_metal_champagne_bronze",base_color=(.52,.29,.16,1))
    led=MeshBuilder("mat_led_accent_secondary",base_color=(1.,.87,.57,1.),metallic=.1,roughness=.25,emissive=(1,.72,.34))
    soil=MeshBuilder("mat_concrete_architectural",base_color=(.23,.18,.11,1))
    trunk=MeshBuilder("tree_bark_brown",base_color=(.28,.17,.075,1),metallic=0,roughness=.9)
    foliage=MeshBuilder("mat_foliage_canopy_lush",use_vertex_color=True,metallic=0)
    rng=np.random.default_rng(310107)
    # Way 1078943456: long edge ~252m, narrow edge ~60m, azimuth -8°
    # in local XZ, while the 45-degree square columns follow a 9m grid.
    site_yaw=-0.129
    diag_yaw=site_yaw+math.pi/4
    width,length=60.0,250.0
    site_corners=cell_transform([[-length/2,-width/2],[length/2,-width/2],
                                [length/2,width/2],[-length/2,width/2]],np.zeros(2),site_yaw)
    ring=[tuple(x) for x in reversed(site_corners)]
    _extrude_prism(conc,conc,ring,triangulate_polygon_xz(ring),-2.8,3.0,
                   u_meters=4,v_meters=4)
    # Centre point in the site coordinate frame, no columns beyond the OSM envelope.
    to_site=np.array([[math.cos(site_yaw),-math.sin(site_yaw)],
                      [math.sin(site_yaw), math.cos(site_yaw)]])
    grid={}
    step=9.0
    for i in range(-17,18):
        for j in range(-17,18):
            center=cell_transform([[i*step,j*step]],np.zeros(2),diag_yaw)[0]
            u,v=center@to_site
            if abs(u)>length*.5-6.0 or abs(v)>width*.5-5.8: continue
            long_cap=2+math.floor((length*.5-abs(u))/6.5)
            river_cap=2+math.floor((v+width*.5)/6.0)
            # Tall south ridge and lowering external terraces toward the river,
            # either end and neighboring heritage district.
            south_cap=9 if v<width*.5-6 else 8
            level=int(max(1,min(9,long_cap,river_cap,south_cap)))
            grid[i,j]=level
    planted={}
    corners0=np.array([[-4.5,-4.5],[4.5,-4.5],[4.5,4.5],[-4.5,4.5]])
    delta=((0,-1),(1,0),(0,1),(-1,0))
    dy=5.72
    for (i,j),level in sorted(grid.items()):
        corners=cell_transform(corners0+np.array([i*step,j*step]),np.zeros(2),diag_yaw)
        h=3.0+dy*level
        roof_quad(conc,corners,h)
        for k,(di,dj) in enumerate(delta):
            a,b=corners[k],corners[(k+1)%4]
            adjacent=grid.get((i+di,j+dj),0)
            if adjacent>=level: continue
            for f in range(adjacent,level):
                bot=3.0+f*dy
                top=bot+dy
                framed_bays(stone,glass,metal,led,a,b,bot,top,
                            span=4.5,lower=.88,upper=.6,pilaster=.95)
                beam(bronze,a,b,top-.15,.12,.13)
                if f==level-1:
                    beam(led,a+(b-a)*.1,b-(b-a)*.1,top-.35,.06,.085)
            # Balcony guards and terrace border. Higher tiers expose real walls.
            beam(conc,a,b,h+.065,.17,.42)
            beam(metal,a,b,h+1.12,.067,.08)
            for t in np.linspace(.10,.90,4):
                c=a+(b-a)*t
                metal.add_box(c[0],h+.57,c[1],.085,1.1,.085)
            for p in (a,b):
                key=tuple(np.round(p,3))
                if planted.get(key,(0.,0.))[0]<h:
                    planted[key]=(h,3.0+adjacent*dy)
    # Topmost ridge columns on the central roof cells; no systematic bare crown.
    for i,j in sorted(grid):
        level=grid[i,j]
        if level>=8 and (i+j)%2==0:
            c=cell_transform([[i*step,j*step]],np.zeros(2),diag_yaw)[0]
            planted[tuple(np.round(c,3))]=(3.0+dy*level,3.0+dy*max(0,level-1))
    for (x,z),(h,base) in sorted(planted.items()):
        planter(pale,soil,foliage,trunk,led,x,z,base,h,rng)

    # Pedestrian stairs at north-west entry, promenade paving and warm door canopy.
    # Fixed coordinates avoid adding bulk geometry beyond the site's footprint.
    c=cell_transform([[-115,-15]],np.zeros(2),site_yaw)[0]
    for k in range(7):
        conc.add_box(c[0]+math.sin(site_yaw)*k*.52,.12+k*.16,
                     c[1]-math.cos(site_yaw)*k*.52,8.5,.24+k*.32,.56,yaw=site_yaw,cap_bottom=True)
    # Retain actual bronze/rust-colored vertical screen volume; original artworks
    # are deliberately absent. View-only photo reference.
    p=cell_transform([[106,9]],np.zeros(2),site_yaw)[0]
    bronze.add_box(p[0],9.8,p[1],5.8,13.6,8.4,yaw=site_yaw)
    for k in range(9):
        q=cell_transform([[103+k*.66,4.65]],np.zeros(2),site_yaw)[0]
        bronze.add_box(q[0],10.1,q[1],.18,13.8,.18,yaw=site_yaw)
    bronze.add_box(p[0],17.0,p[1],6.8,.36,9.3,yaw=site_yaw)
    stats=write_glb(OUT/"1000-trees.glb",[stone,conc,pale,glass,metal,bronze,led,soil,trunk,foliage],
                    scene_name="1000 Trees · Phase I")
    print("1000 Trees", len(grid),"9m bays,",len(planted),"planters,",stats)
    return stats


# OSM-derived entrance-side industrial compound polygons, metre offsets from
# 121.4444000E 31.2499500N. Positive X east, positive Z south.
M50_BLOCKS = (
    (206601794, [(-37.31,59.65),(-30.56,68.37),(-15.16,56.56),(-21.92,47.84)],2,"gate"),
    (356865077, [(-69.41,-2.43),(-30.16,50.04),(21.41,11.77),(-17.83,-40.69)],4,"cream"),
    (356865093, [(-9.74,-39.11),(26.99,7.35),(37.16,-.63),(23.07,-18.47),(33,-26.26),(10.37,-54.89)],3,"brick"),
    (698917394,[(12.71,22.52),(17.23,28.67),(32.67,17.43),(28.15,11.27)],2,"cream"),
    (698917396,[(7.01,41.76),(32.41,77.23),(60.01,57.61),(34.62,22.15)],4,"ochre"),
    (698917397,[(-26.15,68.51),(1.25,102.87),(27.6,82.64),(1.51,47.34)],3,"cream"),
    (698917395,[(3.01,106.29),(17.23,122.6),(46.45,100.23),(62.93,70.86),(61.01,68.38),(42.96,82.19),(39.82,78.11)],2,"brick"),
)


def build_m50():
    plaster=MeshBuilder("mat_concrete_architectural",base_color=(.83,.81,.73,1),use_vertex_color=True)
    brick=MeshBuilder("mat_concrete_architectural",base_color=(.69,.55,.47,1),use_vertex_color=True)
    roof=MeshBuilder("mat_concrete_architectural",base_color=(.54,.54,.50,1))
    glass=MeshBuilder("mat_glass_clear_structural",base_color=(.74,.8,.82,1),emissive=(.25,.18,.09))
    metal=MeshBuilder("mat_metal_anodized_silver",base_color=(.18,.18,.17,1))
    led=MeshBuilder("mat_led_accent_secondary",base_color=(1,.76,.42,1),metallic=.55,roughness=.3,emissive=(1,.64,.22))
    paving=MeshBuilder("mat_stone_granite_plaza",base_color=(.7,.69,.67,1))
    for oid,ring0,floors,style in M50_BLOCKS:
        ring=np.array(ring0,dtype=float)
        signed=float(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(ring,np.roll(ring,-1,axis=0))))
        if signed<0:ring=ring[::-1]
        reversed_ring=[tuple(p) for p in reversed(ring)]
        material=brick if style=="brick" else plaster
        tint=(.92,.88,.78) if style=="cream" else (.80,.76,.64) if style=="ochre" else (.82,.72,.65)
        dy=3.8 if style!="gate" else 3.5
        H=floors*dy
        _extrude_prism(material,roof,reversed_ring,triangulate_polygon_xz(reversed_ring),-2.6,0.0,
                       facade_col=tint,u_meters=3,v_meters=3)
        for a,b in zip(ring,np.roll(ring,-1,axis=0)):
            e=b-a
            length=float(np.linalg.norm(e))
            if length<.6:continue
            normal=np.array([e[1],-e[0]])/length
            a0,b0=a+normal*.18,b+normal*.18
            for f in range(floors):
                y0=f*dy
                framed_bays(material,glass,metal,led,a,b,y0,y0+dy,span=2.6,
                            lower=.56 if f==0 else .68, upper=.62,pilaster=.45,
                            warm_lamp=(f==0),stone_col=tint)
                beam(material,a0,b0,y0+.13,.17,.35,tint)
                if style=="ochre" and f>0:
                    # Photo-observed deep gallery balconies on one side of
                    # the tall factory block; steel railing has an actual depth.
                    if abs(e[0])>abs(e[1]):
                        aa,bb=a+normal*.95,b+normal*.95
                        beam(material,aa,bb,y0+.08,.2,1.9,tint)
                        beam(metal,a+normal*1.8,b+normal*1.8,y0+1.1,.08,.09)
                        for t in np.linspace(.07,.93,max(3,int(length/1.8))):
                            c=a+(b-a)*t+normal*1.8
                            metal.add_box(c[0],y0+.6,c[1],.075,1.,.075)
            beam(material,a,b,H+.25,.6,.32,tint)
            beam(roof,a0,b0,H+.55,.13,.48)
        verts=np.array([[x,H,z] for x,z in reversed_ring],dtype=np.float32)
        roof.add_mesh(verts,np.array(triangulate_polygon_xz(reversed_ring),dtype=np.uint32).ravel(),
                      uv=verts[:,[0,2]]/6)
        center=ring.mean(axis=0)
        # Rooftop vent and lintel, generic real-size service elements.
        for k in range(2):
            p=center+np.array([1.75*k-1.0,.25])
            roof.add_box(p[0],H+.5,p[1],1.4,.93,2.05)
            metal.add_box(p[0],H+.95,p[1],1.65,.10,2.2)
    # Industrial overhead entry bridge, based on the photographed lane and
    # associated factory geometry. Its central section clears pedestrians.
    a=np.array([-23.8,49.0]); b=np.array([-37.6,32.0])
    beam(plaster,a,b,4.6,1.4,2.4,(.93,.91,.84))
    beam(metal,a,b,5.65,.12,2.6)
    beam(led,a,b,3.8,.09,1.1)
    # Street-scale paving at the gate, recessed stair access and simple rails.
    p=np.array([-25.0,57.0])
    paving.add_box(p[0],.025,p[1],12,.18,8.0,yaw=.60)
    for k in range(3):
        paving.add_box(p[0]+k*.40,.10+k*.13,p[1]+2.0,5,.2+k*.26,.47,yaw=.60)
    stats=write_glb(OUT/"m50-creative-park.glb",[plaster,brick,roof,glass,metal,led,paving],
                    scene_name="M50 Creative Park · Historic entrance blocks")
    print("M50",stats)
    return stats


if __name__=="__main__":
    build_thousand_trees()
    build_m50()
