#!/usr/bin/env python3
"""Raffles City Chongqing: eight geographically aligned curved towers, podium,
landscaped roof, four support towers and the 300m crystalline sky conservatory.
All dimensions are in metres; see the region building dossier for sources.
"""
import argparse
import json
import math
import zipfile
from pathlib import Path

import numpy as np

from build_region import LocalENU, triangulate_polygon_xz, _extrude_prism
from gltf_util import MeshBuilder, REPO_ROOT, write_glb

OUT = REPO_ROOT / 'asia/china/chongqing/chongqing/yuzhong/landmarks/raffles-city.glb'
ORIGIN = (106.5834826, 29.5677634)
BASE_ALT = 195.0  # estimated public tower entrance level in EGM2008
SITE_LOW = 185.0  # lower edge of the mall basement on sloping terrain
TOWER_DATUM = BASE_ALT - SITE_LOW  # work in low-site coordinates until export
TOWERS = {
    748910920: ('T1', 228., False), 661717190: ('T2', 256., True),
    661717191: ('T3S', 256., True), 748910918: ('T4S', 256., True),
    748910919: ('T5', 256., True), 748910921: ('T6', 228., False),
    748910916: ('T3N', 354.5, False), 748910917: ('T4N', 354.5, False),
}


def load_outlines(path):
    enu = LocalENU(*ORIGIN)
    with zipfile.ZipFile(path) as archive:
        data = json.loads(archive.read(next(n for n in archive.namelist() if n.endswith('/building.geojson'))))
    rings = {}
    for f in data['features']:
        oid = int(f['properties']['osm_id'])
        if oid not in (*TOWERS, 1307164454, 661717188):
            continue
        coordinates = f['geometry']['coordinates'][0]
        if isinstance(coordinates[0][0], list):
            coordinates = coordinates[0]
        ring = np.array([enu.to_xz(*p[:2]) for p in coordinates[:-1]])
        following = np.roll(ring,-1,axis=0)
        area = np.sum(ring[:,0]*following[:,1]-ring[:,1]*following[:,0])
        if area > 0:
            ring = ring[::-1]
        rings[oid] = ring
    return rings


def xyz(p, y):
    return (float(p[0]), float(y), float(p[1]))


def wall(mb, a, b, y0, y1, offset=0, color=None):
    vec = b-a
    length = np.linalg.norm(vec)
    if length < .08 or y1-y0 < .04:
        return
    outward = np.array([-vec[1],vec[0]])/length
    p,q = a+outward*offset,b+outward*offset
    mb.add_quad(xyz(p,y0),xyz(q,y0),xyz(q,y1),xyz(p,y1),
                (0,0),(length/5,0),(length/5,(y1-y0)/5),(0,(y1-y0)/5),color=color)


def beam(mb, a,b, y, h, depth):
    v=b-a
    center=(a+b)/2
    if np.linalg.norm(v)>.08:
        mb.add_box(center[0],y,center[1],np.linalg.norm(v),h,depth,
                   yaw=math.atan2(v[1],v[0]),cap_bottom=True)


def ribbon(mb, a,b,c,d, color=None):
    mb.add_quad(a,b,c,d,color=color)


def tower(metal, dark, glass, glow, exact, height, support, name):
    center=exact.mean(axis=0)
    ring=exact-center
    top=TOWER_DATUM + (250.0 if support else height)
    lower=24.0
    # Bow toward the river follows the public elevated photos. Ground and top
    # point alignment are tied to actual OSM polygons; exact curvature estimated.
    outward=(center-np.array([-15.,80.]))
    outward/=np.linalg.norm(outward)
    direction=outward*(7.0 if support else 9.0)
    def section(y, inset=0):
        f=np.clip((y-lower)/(top-lower),0.,1.)
        curve=1.-(1.-f)**2
        taper=1.-.035*f
        return ring*(taper-inset)+center+direction*curve

    levels=max(31,round((top-lower)/4.5))
    ys=np.linspace(lower,top,levels+1)
    # Sloping side curtains, horizontal spandrels and full length standing fins.
    for edge in range(len(ring)):
        j=(edge+1)%len(ring)
        count=max(3,round(np.linalg.norm(ring[j]-ring[edge])/4.7))
        for row,(y0,y1) in enumerate(zip(ys[:-1],ys[1:])):
            r0,r1=section(y0),section(y1)
            # Recess all glass 0.48m behind the facade fins and slab edge.
            g0,g1=section(y0,.022),section(y1,.022)
            a,b=g0[edge],g0[j]; c,d=g1[edge],g1[j]
            span=np.linalg.norm(b-a)
            col=(.62,.68,.72) if row%9==0 else (.81,.87,.91)
            glass.add_quad(xyz(a,y0+.45),xyz(b,y0+.45),xyz(d,y1-.26),xyz(c,y1-.26),
                           (0,0),(span/4,0),(span/4,1),(0,1),color=col)
            # Spandrel has angled shell, not a window-grid texture.
            ribbon(dark,xyz(r0[edge],y0),xyz(r0[j],y0),xyz(g0[j],y0+.45),xyz(g0[edge],y0+.45))
            if row%4==2:
                va=r0[edge]+(r0[j]-r0[edge])*.1
                vb=r0[edge]+(r0[j]-r0[edge])*.9
                wall(glow,va,vb,y0+.13,y0+.22,.055)
        # Fins built as one connected extruded profile along each tower side.
        # Architectural photographs show solid white paired vertical piers.
        for k in range(count+1):
            t=k/count
            outer=[]
            fin_w=1.1 if k in (0,count) else (.64 if k%3==0 else .27)
            for y in np.linspace(lower,top,25):
                s=section(y)
                a,b=s[edge],s[j]; v=b-a; l=np.linalg.norm(v); v/=l
                n=np.array([-v[1],v[0]])
                p=a+(b-a)*t
                h=.35 if k not in (0,count) else .62
                cross=[p-v*fin_w/2-n*.38,p-v*fin_w/2+n*h,p+v*fin_w/2+n*h,p+v*fin_w/2-n*.38]
                outer.append([xyz(q,y) for q in cross])
            metal.add_grid_surface(np.array(outer),u_scale=1,v_scale=(top-lower)/4,flip_winding=True)
        # Full-height silver end piers and selective gold strips are lit in the evening.
        for t in (.16,.84):
            points=[]
            for y in np.linspace(ys[3],ys[-3],17):
                s=section(y); a,b=s[edge],s[j]; v=b-a; n=np.array([-v[1],v[0]])/np.linalg.norm(v)
                p=a+v*t+n*.07
                points.append(xyz(p,y))
            glow.add_polyline_tube(points,.055,segments=4)
    upper=section(top)
    if not support:
        _extrude_prism(metal,dark,[tuple(p) for p in upper],triangulate_polygon_xz(upper.tolist()),top-1.25,top-.4)
        inside=section(top,.14)
        for edge in range(len(inside)):
            beam(metal,upper[edge],upper[(edge+1)%len(inside)],top-.35,.7,.7)
            beam(glow,inside[edge],inside[(edge+1)%len(inside)],top-.12,.13,.22)
        # Mechanical roof screens and sloped roof fins, below published height.
        for t in np.linspace(.14,.86,6):
            a=upper[0]*(1-t)+upper[1]*t
            b=upper[3]*(1-t)+upper[2]*t
            beam(metal,a,b,top-.32,.4,.35)
    return center + direction


def build(path):
    rings=load_outlines(path)
    silver=MeshBuilder('mat_metal_anodized_silver',base_color=(.98,.97,.94,1))
    dark=MeshBuilder('mat_metal_anodized_silver',base_color=(.34,.39,.45,1))
    glass=MeshBuilder('mat_glass_clear_structural',base_color=(.61,.76,.84,1),emissive=(.12,.18,.24),use_vertex_color=True)
    podium=MeshBuilder('mat_stone_granite_plaza',base_color=(.73,.72,.69,1))
    led=MeshBuilder('mat_led_accent_primary',base_color=(1.,.82,.51,1),emissive=(1.,.7,.36))
    shell=MeshBuilder('mat_glass_clear_structural',base_color=(.72,.86,.9,1),emissive=(.16,.22,.29),double_sided=True)
    foliage=MeshBuilder('mat_foliage_canopy_lush',base_color=(.66,.82,.54,1),metallic=0)
    concrete=MeshBuilder('mat_concrete_architectural',base_color=(.82,.82,.79,1))
    mall=rings[1307164454]
    # The mapping includes the mall's underground perimeter. Generate a low
    # retaining foundation along it and an articulated roof following the hill.
    def roof_height(p):
        return 30+np.clip((p[1]+70)*.105,0.,23.)
    roof_y=np.array([roof_height(p) for p in mall])
    for i,a in enumerate(mall):
        b=mall[(i+1)%len(mall)]
        v=b-a; length=np.linalg.norm(v)
        n=np.array([-v[1],v[0]])/length
        h0,h1=roof_y[i],roof_y[(i+1)%len(mall)]
        podium.add_quad(xyz(a,-2.8),xyz(b,-2.8),xyz(b,5.),xyz(a,5.))
        steps=max(1,round(length/8.0))
        for k in range(steps):
            t0=k/steps; t1=(k+1)/steps
            p=a+v*t0;q=a+v*t1
            hy0=h0+(h1-h0)*t0; hy1=h0+(h1-h0)*t1
            for level in range(5):
                y0=5+level*(hy0-5)/5; y1=5+(level+1)*(hy0-5)/5
                yy0=5+level*(hy1-5)/5; yy1=5+(level+1)*(hy1-5)/5
                pa=p+v*(t1-t0)*.10-n*.40;pb=q-v*(t1-t0)*.10-n*.40
                glass.add_quad(xyz(pa,y0+.55),xyz(pb,yy0+.55),xyz(pb,yy1-.8),xyz(pa,y1-.8))
                podium.add_quad(xyz(p,y0),xyz(q,yy0),xyz(q,yy0+.55),xyz(p,y0+.55))
                podium.add_quad(xyz(p,y1-.8),xyz(q,yy1-.8),xyz(q,yy1),xyz(p,y1))
                beam(silver,p,p+v/steps*.12,(y0+y1)/2,y1-y0,.7)
                if level in (1,4):
                    wall(led,p+v/steps*.14,q-v/steps*.14,min(y1,yy1)-.95,min(y1,yy1)-.83,.08)
        podium.add_quad(xyz(a,h0),xyz(b,h1),xyz(b,h1+1.),xyz(a,h0+1.))
        podium.add_quad(xyz(a,h0+1.),xyz(b,h1+1.),xyz(b-n*.55,h1+1.),xyz(a-n*.55,h0+1.))
    pos=np.array([xyz(p,h) for p,h in zip(mall,roof_y)])
    concrete.add_mesh(pos,np.asarray(triangulate_polygon_xz(mall.tolist())).reshape(-1),uv=mall/4)
    # Planted roof planters along the perimeter, interspersed with open hardscape.
    for k in range(0,len(mall),2):
        a=mall[k];b=mall[(k+1)%len(mall)];v=b-a;l=np.linalg.norm(v)
        if l<9:continue
        n=np.array([-v[1],v[0]])/l;x,z=(a+b)/2-n*5.2;y=(roof_y[k]+roof_y[(k+1)%len(mall)])/2
        podium.add_box(x,y+.42,z,3.7,.78,3.7,cap_bottom=True)
        foliage.add_lathe(x,z,[(.18,y+.8),(1.55,y+2.4),(2.1,y+3.1),(.75,y+4.7),(.12,y+5.1)],segments=9)
    tower_centres={}
    for oid,(name,h,support) in TOWERS.items():
        tower_centres[name]=tower(silver,dark,glass,led,rings[oid],h,support,name)
    # Fit the smooth curving Crystal spine through four rooftop centres. The
    # prototype is 300 x 32.5 x 26.5m, mounted at the 250m reference level.
    support=np.array([tower_centres[k] for k in ('T2','T3S','T4S','T5')]); middle=support.mean(axis=0)
    u=support[-1]-support[0];u/=np.linalg.norm(u);v=np.array([-u[1],u[0]])
    ss=(support-middle)@u;ts=(support-middle)@v
    coeff=np.polyfit(ss,ts,2)
    def spine(s):return middle+u*s+v*np.polyval(coeff,s)
    def section(s,rad=1.):
        tangent=u+v*(2*coeff[0]*s+coeff[1]); tangent/=np.linalg.norm(tangent)
        across=np.array([-tangent[1],tangent[0]])
        c=spine(s);a=np.linspace(0,math.tau,25)
        # Ellipsoidal-shaped ends soften over last 8m while preserving length.
        taper=1.0 if abs(s)<140 else max(.22,math.sqrt(max(0.0,1-((abs(s)-140)/10)**2)))
        return np.array([xyz(c+across*16.25*rad*taper*math.cos(t),TOWER_DATUM+263.25+13.25*rad*taper*math.sin(t)) for t in a])
    svals=np.linspace(-150,150,61)
    grid=np.array([section(s) for s in svals]);shell.add_grid_surface(grid,u_scale=24,v_scale=60)
    for i,s in enumerate(svals):
        # Real proud elliptical steel ribs at regular 5m spacing.
        r0=section(max(-150,s-.22),1.018);r1=section(min(150,s+.22),1.018)
        if i==0:r1=section(-149.65,1.012)
        if i==len(svals)-1:r0=section(149.65,1.012)
        silver.add_grid_surface(np.stack([r0,r1]),u_scale=12)
        if i in (0,len(svals)-1):
            end=section(s); center=np.mean(end[:-1],axis=0)
            # Flat glazed cap enclosed by terminating metal cage.
            pts=np.concatenate([end[:-1],center[None]],axis=0)
            inds=[]
            for k in range(24):inds.extend([24,k,(k+1)%24] if i==0 else [24,(k+1)%24,k])
            shell.add_mesh(pts,np.array(inds))
    # Diagonal braces and longitudinal rail lines on the ribbed conservatory.
    for j in range(0,24,3):
        silver.add_polyline_tube([tuple(row[j]) for row in grid],.15,segments=5)
    for j in (0,12,18):
        led.add_polyline_tube([tuple(row[j]) for row in grid],.095,segments=4)
    for i in range(0,len(svals)-1,2):
        for j in range(0,24,3):
            silver.add_tube(grid[i,j],grid[i+1,(j+1)%24],.13,segments=4)
    # Covered links transfer visitors from the two taller north towers.
    for south,north in [('T3S','T3N'),('T4S','T4N')]:
        a,b=tower_centres[south],tower_centres[north]
        vec=b-a; length=np.linalg.norm(vec);d=vec/length
        h=TOWER_DATUM+250.
        beam(concrete,a,b,h+1.3,2.6,8.5)
        for j in range(5):
            pa=a+vec*j/5;pb=a+vec*(j+1)/5
            n=np.array([-d[1],d[0]])
            for side in (-1,1):
                p,q=pa+n*side*4.,pb+n*side*4.
                wall(shell,p,q,h+2.6,h+8.2)
                beam(silver,p,q,h+8.3,.5,.4)
                beam(led,p,q,h+2.6,.13,.16)
                silver.add_box(p[0],h+5.4,p[1],.4,5.7,.4)
            beam(silver,pa+n*4.,pa-n*4.,h+8.1,.5,.4)
        beam(shell,a,b,h+8.2,.5,8.4)
    builders=[silver,dark,glass,podium,concrete,led,shell,foliage]
    # Use the published tower-height reference as the landmark origin; the
    # lower podium reaches the measured valley-side ground ten metres below.
    for builder in builders:
        for positions in builder.positions:
            positions[:,1] -= TOWER_DATUM
    print(write_glb(OUT,builders, 'Raffles City Chongqing'))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--osm-zip',type=Path,default=REPO_ROOT/'raw-sources/yuzhong/osm/yuzhong.zip')
    build(parser.parse_args().osm_zip)
