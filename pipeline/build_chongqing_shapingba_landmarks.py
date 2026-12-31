#!/usr/bin/env python3
"""Photo-informed landmark geometry for Ciqikou, in metre-local ENU coordinates.

The OSM outlines and filtered Copernicus surface determine position, orientation
and foundations. No photograph or architect's drawing enters a material map.
"""
from __future__ import annotations
import json
import math
import zipfile
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.geometry import Polygon, shape
from shapely.geometry.polygon import orient
from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, REPO_ROOT, write_glb, encode_png_rgba

REGION = REPO_ROOT / 'asia/china/chongqing/chongqing/shapingba'
RAW = REPO_ROOT / 'raw-sources/shapingba'


def box(m,x,y,z,w,h,d,**kwargs):
    m.add_box(x,y,z,w,h,d,cap_bottom=True,**kwargs)


def transform(meshes, angle):
    c,s=math.cos(angle),math.sin(angle)
    rot=np.array([[c,0,-s],[0,1,0],[s,0,c]],dtype=np.float32)
    for m in meshes:
        m.positions=[p@rot.T for p in m.positions]
        m.normals=[n@rot.T for n in m.normals]


def prism(m, poly, bottom, top):
    poly=orient(poly,sign=1)
    for ring in [poly.exterior,*poly.interiors]:
        for a,b in zip(ring.coords[:-1],ring.coords[1:]):
            m.add_quad((a[0],bottom,a[1]),(a[0],top,a[1]),(b[0],top,b[1]),(b[0],bottom,b[1]),(0,0),(0,1),(1,1),(1,0))
    for tri in sh.get_parts(sh.constrained_delaunay_triangles(poly)):
        p=np.array(tri.exterior.coords[:-1])
        if len(p)!=3:continue
        v=np.column_stack((p[:,0],np.full(3,top),p[:,1]))
        if np.cross(v[1]-v[0],v[2]-v[0])[1]<0:v=v[::-1]
        m.add_mesh(v,[0,1,2],uv=v[:,(0,2)]/3)


def foundation(stone,poly,terrain_delta,top):
    prism(stone,poly,min(-2.6,terrain_delta-2.6),top)


def slots():
    return {
        'stone':MeshBuilder('mat_stone_granite_plaza',base_color=(.81,.83,.80,1)),
        'wall':MeshBuilder('mat_concrete_architectural',base_color=(.84,.82,.76,1)),
        'tile':MeshBuilder('mat_roof_clay_tile_jiangnan',base_color=(.80,.76,.69,1)),
        'rib':MeshBuilder('ciqikou_clay_tiles',base_color=(.28,.27,.25,1),roughness=.82),
        'wood':MeshBuilder('ciqikou_timbers',base_color=(.22,.105,.070,1),metallic=.02,roughness=.74),
        'red':MeshBuilder('ciqikou_oxblood',base_color=(.33,.09,.063,1),metallic=.02,roughness=.7),
        'glass':MeshBuilder('mat_glass_clear_structural',base_color=(.32,.40,.42,1)),
        'light':MeshBuilder('ciqikou_warm_luminaire',base_color=(.93,.69,.27,1),emissive=(.9,.45,.1),emissive_png=encode_png_rgba(np.full((2,2,4),[255,140,42,255],dtype=np.uint8))),
    }


def tiled_hip(s,w,d,eave,rise,ridge=.24):
    corners=np.array([[-w/2,-d/2],[w/2,-d/2],[w/2,d/2],[-w/2,d/2]])
    upper=np.array([[-w*ridge,-d*.025],[w*ridge,-d*.025],[w*ridge,d*.025],[-w*ridge,d*.025]])
    for k in range(4):
        a,b=corners[k],corners[(k+1)%4];c,v=upper[k],upper[(k+1)%4]
        def p(t,u):
            x,z=(1-t)*((1-u)*a+u*b)+t*((1-u)*c+u*v)
            y=eave+rise*(.25*t+.75*t*t)+rise*.32*abs(2*u-1)**6*(1-t)**2
            return float(x),float(y),float(z)
        grid=np.array([[p(t,u) for u in np.linspace(0,1,25)] for t in np.linspace(0,1,9)],np.float32)
        s['tile'].add_grid_surface(grid,u_scale=w/2.5,v_scale=d/2.5)
        for u in np.linspace(.008,.992,round(np.linalg.norm(b-a)/.34)+1):
            s['rib'].add_polyline_tube([p(float(t),float(u)) for t in np.linspace(0,1,8)],.065,5)
        s['rib'].add_polyline_tube([p(0,float(u)) for u in np.linspace(0,1,25)],.13,8)
        s['rib'].add_polyline_tube([p(float(t),0) for t in np.linspace(0,1,12)],.17,8)
        # Discrete small under-eaves lantern fixtures, rather than an invented luminous roof.
        if k==2:
            for u in [.18,.38,.62,.82]:
                x,y,z=p(0,u); box(s['light'],x,y-.24,z,.20,.12,.20)
    box(s['rib'],0,eave+rise,0,w*ridge*2+.34,.26,d*.055+.12)
    for sign in [-1,1]:
        x=sign*w*ridge
        s['rib'].add_polyline_tube([(x,eave+rise,0),(x+sign*.42,eave+rise+.55,0),(x+sign*.26,eave+rise+.89,0)],.14,8)
        s['rib'].add_cylinder(x,eave+rise,0,.22,.08,.52,10)
    s['rib'].add_cylinder(0,eave+rise,0,.26,.08,.76,14)


def hall_frames(s,w,d,y0,y1,bays=5,front=True):
    for face in range(4):
        long=face in [0,2]; span=w if long else d; depth=d if long else w; sign=1 if face in [0,1] else -1
        num=bays if long else 3
        def pt(u,v):return (u,sign*v) if long else (sign*v,u)
        def panel(m,u,y,v,sw,sh,sd):
            x,z=pt(u,v);box(m,x,y,z,sw if long else sd,sh,sd if long else sw)
        for i,u in enumerate(np.linspace(-span/2+.18,span/2-.18,num+1)):
            x,z=pt(float(u),depth/2-.16)
            s['stone'].add_cylinder(x,y0,z,.39,.32,.24,12)
            s['wood'].add_cylinder(x,y0+.24,z,.24,.20,y1-y0-.36,14)
            panel(s['wood'],u,y1-.3,depth/2-.18,.50,.38,.44)
            for j in range(3):
                panel(s['wood'],u,y1-.21+j*.13,depth/2-.15+j*.18,.78-j*.11,.16,.50+j*.25)
                panel(s['wood'],u,y1-.21+j*.13,depth/2-.15,.42+j*.15,.16,.83-j*.12)
        panel(s['wood'],0,y1-.12,depth/2-.19,span,.24,.40)
        recess=depth*.5-.70
        # Recessed timber bays; main front three portals remain open.
        for i in range(num):
            step=(span-.36)/num; c=-span/2+.18+(i+.5)*step
            opening=(face==0 and front and 1<=i<=num-2)
            if not opening:
                panel(s['red'],c,(y0+y1)/2,recess,step-.23,y1-y0-.49,.13)
                for x in np.linspace(c-step*.31,c+step*.31,7):
                    panel(s['wood'],float(x),(y0+y1)/2+.18,recess+.09,.073,(y1-y0)*.62,.09)
                for y in np.linspace(y0+.62,y1-.65,6):
                    panel(s['wood'],c,float(y),recess+.11,step*.71,.065,.10)
            if opening:
                for off in [-1,1]:
                    panel(s['red'],c+off*(step*.5-.2),(y0+y1)/2,recess,.25,y1-y0-.40,.20)
                panel(s['red'],c,y1-.35,recess,step-.2,.28,.2)
        for edge in np.linspace(-span/2+.18,span/2-.18,round(span/.35)+1):
            panel(s['wood'],float(edge),y1+.06,depth/2+.07,.105,.16,.80)


def temple(poly,w,d,angle,delta):
    s=slots()
    local=sh.affinity.rotate(poly,-math.degrees(angle),origin=(0,0))
    foundation(s['stone'],local,delta,.35)
    # Two-tier raised platform and double-eave, five bay Ming-style main hall.
    box(s['stone'],0,.42,0,w*.90,.48,d*.90)
    box(s['wall'],0,.77,0,w*.84,.22,d*.84)
    for k in range(7):
        box(s['stone'],0,.10+k*.11,d*.44+1.2-k*.25,w*.43,.23,.28)
    hall_frames(s,w*.80,d*.80,.9,5.35,5)
    tiled_hip(s,w,d,5.28,2.85,.27)
    hall_frames(s,w*.68,d*.54,6.55,8.37,5,False)
    tiled_hip(s,w*.93,d*.86,8.35,3.05,.28)
    # Central plaque and raised entry beams, without imitating exact calligraphy.
    box(s['wood'],0,4.88,d*.41,3.15,.82,.18)
    box(s['red'],0,4.88,d*.42,2.8,.55,.08)
    transform(s.values(),angle)
    return s,12.35


def museum(poly,w,d,angle,delta,high):
    s=slots();s['wall'].base_color=[.73,.72,.67,1]
    local=sh.affinity.rotate(poly,-math.degrees(angle),origin=(0,0));base=max(.25,high-.4)
    foundation(s['stone'],local,delta,base)
    x0=w*.48; z0=d*.46; h=7.1
    # Inset elevations assembled from actual solid piers and window recesses.
    for face in range(4):
        long=face in [0,2]; sign=1 if face in [0,1] else -1; span=(x0 if long else z0)*2; depth=z0 if long else x0
        num=9 if long else 4
        def panel(m,u,y,v,sw,sh,sd):
            x,z=(u,sign*v) if long else (sign*v,u)
            box(m,x,y,z,sw if long else sd,sh,sd if long else sw)
        pitch=span/num
        for level in range(2):
            y=base+level*3.55
            panel(s['wall'],0,y+.3,depth,span,.60,.46)
            panel(s['wall'],0,y+3.18,depth,span,.74,.46)
            for i in range(num+1):
                u=-span/2+i*pitch
                panel(s['wall'],u,y+1.75,depth,.65,2.46,.46)
                panel(s['stone'],u,y+1.78,depth+.24,.12,3.48,.12)
            for i in range(num):
                u=-span/2+(i+.5)*pitch
                door=face==0 and level==0 and i==num//2
                ww=pitch-.88; wh=2.44 if door else 2.08; yy=y+1.73
                panel(s['glass'],u,yy,depth-.20,ww,wh,.10)
                for dx in np.linspace(-ww/2,ww/2,5):panel(s['wood'],u+float(dx),yy,depth-.12,.055,wh,.10)
                for ht in np.linspace(-wh/2,wh/2,7):panel(s['wood'],u,yy+float(ht),depth-.11,ww,.048,.10)
                panel(s['stone'],u,y+.65,depth+.2,ww+.18,.16,.30)
                panel(s['wall'],u,y+2.85,depth,ww+.2,.20,.16)
                for sign2 in [-1,1]:panel(s['wall'],u+sign2*(ww*.5+.04),yy,depth-.05,.12,wh,.30)
                if door:panel(s['light'],u,y+.75,depth-.11,.65,.055,.08)
        panel(s['wall'],0,base+h+.12,depth,span,.27,.7)
        for u in np.linspace(-span/2+.21,span/2-.21,num*3):
            panel(s['wood'],float(u),base+h+.15,depth+.18,.14,.65,.62)
    tiled_hip(s,w,d,base+h+.24,3,.34)
    # Axial entrance landing and lateral stone stair/railings on hillside.
    box(s['stone'],0,base-.06,z0+.80,w*.44,.55,1.95)
    for side in [-1,1]:
        for j in range(12):
            box(s['stone'],side*(w*.22+j*.26),base-.22-j*.15,z0+.85,.33,.25,1.55)
            if j%2==0:box(s['stone'],side*(w*.22+j*.26),base+.41-j*.15,z0+1.60,.19,.70,.19)
        s['stone'].add_tube((side*w*.22,base+.77,z0+1.60),(side*(w*.22+2.86),base+.77-1.65,z0+1.60),.09,8)
    for u in np.linspace(-w*.22,w*.22,15):
        box(s['stone'],float(u),base+.46,z0+1.65,.16,.85,.19)
    box(s['stone'],0,base+.89,z0+1.65,w*.44,.13,.16)
    transform(s.values(),angle)
    return s,base+h+3.95


def theater(poly,w,d,angle,delta,high):
    s=slots()
    s['wall'].base_color=[.91,.83,.68,1]
    s['stone'].base_color=[.80,.79,.75,1]
    s['dark']=MeshBuilder('mat_metal_anodized_silver',base_color=(.32,.34,.36,1))
    s['warm']=MeshBuilder('theater_soffit',base_color=(.44,.26,.13,1),metallic=.02,roughness=.68)
    s['red_glass']=MeshBuilder('mat_glass_clear_structural',base_color=(.72,.18,.20,.20),alpha_mode='BLEND')
    s['red_grg']=MeshBuilder('theater_red_grg',base_color=(.55,.045,.038,1),roughness=.42,metallic=.16)
    s['red_led']=MeshBuilder('theater_red_luminaire',base_color=(.78,.09,.06,1),emissive=(.66,.035,.02),emissive_png=encode_png_rgba(np.full((2,2,4),[255,12,8,255],dtype=np.uint8)))
    local=orient(sh.affinity.rotate(poly,-math.degrees(angle),origin=(0,0)),sign=1)
    foundation(s['stone'],local,delta,2.0)
    # Architectural core: 80 x 72 m main hall, 26 m tall. Its outer GRC
    # ring sweeps upwards as a sloping ribbon, with deep open entrance cuts.
    rx,rz=36.,40.
    def point(t,r=1):return np.array([rx*r*math.cos(t),rz*r*math.sin(t)])
    def ring_height(t):return 13.75+4.9*math.sin(t+.7)+1.35*math.sin(2*t-.4)
    def side(m,a,b,y0,y1,b0=None,b1=None):
        b0=y0 if b0 is None else b0;b1=y1 if b1 is None else b1
        m.add_quad((a[0],y0,a[1]),(a[0],y1,a[1]),(b[0],b1,b[1]),(b[0],b0,b[1]),(0,0),(0,1),(1,1),(1,0))
    steps=180
    for i in range(steps):
        a,b=2*math.pi*i/steps,2*math.pi*(i+1)/steps
        p,q=point(a),point(b);ha,hb=ring_height(a),ring_height(b)
        side(s['wall'],p,q,5.5,ha,5.5,hb)
        # GRC horizontal panel relief follows the true three-dimensional wall.
        for y in np.arange(6, min(ha,hb)-.1,.54):
            x,z=point((a+b)/2,1.0009); pitch=np.linalg.norm(p-q)
            box(s['wall'],x,y,z,pitch+.04,.06,.09,yaw=math.atan2((q-p)[1],(q-p)[0]))
        sp,sq=point(a,.76),point(b,.76)
        side(s['glass'],sp,sq,2.15,5.5)
        # An opaque ivory main hall surrounds the upper gallery.
        cp,cq=point(a,.86),point(b,.86)
        side(s['wall'],cp,cq,5.5,18.55)
        # Soffit covers a deep recessed glass plaza.
        s['warm'].add_quad((p[0],5.5,p[1]),(q[0],5.5,q[1]),(sq[0],5.5,sq[1]),(sp[0],5.5,sp[1]),(0,0),(1,0),(1,1),(0,1))
        s['wall'].add_quad((p[0],ha,p[1]),(sp[0],ha,sp[1]),(sq[0],hb,sq[1]),(q[0],hb,q[1]),(0,0),(1,0),(1,1),(0,1))
        if i%3==0:
            x,z=point(a,.78);s['dark'].add_cylinder(x,2.0,z,.23,.23,3.55,12)
        if i%2==0:
            s['light'].add_tube((p[0],5.34,p[1]),(q[0],5.34,q[1]),.065,5)
        for off in [0,.5]:
            t=a+(b-a)*off;x,z=point(t,.77)
            box(s['dark'],x,3.8,z,.085,3.4,.13)
    # Main dark-rimmed red, glazed ovular crown and pale roof deck.
    for i in range(steps):
        a,b=2*math.pi*i/steps,2*math.pi*(i+1)/steps
        p,q=point(a,.86),point(b,.86);y=20.0+.15*math.cos(a)
        gr,gs=point(a,.853),point(b,.853)
        side(s['red_grg'],gr,gs,18.55,24.1)
        side(s['red_glass'],p,q,18.55,24.1)
        side(s['dark'],p,q,24.1,24.75)
        rp,rq=point(a,.845),point(b,.845)
        s['dark'].add_quad((p[0],24.75,p[1]),(rp[0],24.75,rp[1]),(rq[0],24.75,rq[1]),(q[0],24.75,q[1]),(0,0),(1,0),(1,1),(0,1))
        x,z=point(a,.861);box(s['dark'],x,21.3,z,.11,5.5,.11)
        lx,lz=point(a+.007,.864)
        s['red_led'].add_tube((lx,18.8,lz),(lx,23.9,lz),.073,5)
        if i%5==0:
            x,z=point(a,.82);box(s['dark'],x,25.05,z,.30,.58,.30)
    roof_poly=Polygon([point(t,.845) for t in np.linspace(0,2*math.pi,180,endpoint=False)])
    prism(s['wall'],roof_poly,24.35,24.75)
    for i in range(9):
        x=-18.+4.5*i
        box(s['dark'],x,25.08,-6,1.2,.67,3.8)
        box(s['wall'],x,25.48,-6,1.35,.13,4.1)
    # Raised rectangular GRC wing framing the public plaza. The elongated
    # opening actually recesses into the upper gallery rather than a texture.
    x1,x2,z=-36.,24.,-33.
    quad_top=[(x1,18.6,z),(x2,15.6,z),(x2,15.6,z+7),(x1,18.6,z+7)]
    s['wall'].add_quad(*quad_top[::-1],(0,0),(1,0),(1,1),(0,1))
    s['wall'].add_quad((x2,4.9,z),(x1,4.9,z),(x1,10.8,z),(x2,10.8,z),(0,0),(1,0),(1,1),(0,1))
    s['wall'].add_quad((x2,13,z),(x1,14.25,z),(x1,18.6,z),(x2,15.6,z),(0,0),(1,0),(1,1),(0,1))
    s['wall'].add_quad((x1+7,10.8,z),(x1,10.8,z),(x1,14.25,z),(x1+7,14.1,z),(0,0),(1,0),(1,1),(0,1))
    s['wall'].add_quad((x2,10.8,z),(x2-9,10.8,z),(x2-9,13.15,z),(x2,13,z),(0,0),(1,0),(1,1),(0,1))
    s['glass'].add_quad((x2-9,10.8,z+1.3),(x1+7,10.8,z+1.3),(x1+7,14.1,z+1.3),(x2-9,13.15,z+1.3),(0,0),(1,0),(1,1),(0,1))
    s['warm'].add_quad((x2-9,13.15,z+1.3),(x1+7,14.1,z+1.3),(x1+7,14.1,z),(x2-9,13.15,z),(0,0),(1,0),(1,1),(0,1))
    for x in np.linspace(x1+7,x2-9,23):
        height=14.1-(x-x1-7)*.95/(x2-x1-16)
        box(s['dark'],float(x),(10.8+height)/2,z+1.2,.10,height-10.8,.11)
    s['light'].add_tube((x1+7,14.04,z+.1),(x2-9,13.09,z+.1),.055,6)
    # Black folded canopies mimic the stilt-houses at the plaza edge.
    for sign in [-1,1]:
        a=np.array([[-31,6*sign],[-13,9*sign],[4,7*sign],[20,11*sign],[33,8*sign]])
        # Projected zigzag silhouette and lower timber lining.
        for i in range(4):
            x1,z1=a[i];x2,z2=a[i+1];y1=9.0+(-1)**i*1.55;y2=9.0+(-1)**(i+1)*1.55
            z1+=sign*24;z2+=sign*24
            q1=(x1,y1,z1);q2=(x2,y2,z2);q3=(x2,y2,z2-sign*5.1);q4=(x1,y1,z1-sign*5.1)
            points=[q1,q2,q3,q4];
            if np.cross(np.array(q2)-q1,np.array(q3)-q1)[1]<0:points=points[::-1]
            s['dark'].add_quad(*points,(0,0),(1,0),(1,1),(0,1))
            s['warm'].add_quad(*[(x,y-.24,z) for x,y,z in points[::-1]],(0,0),(1,0),(1,1),(0,1))
            s['light'].add_tube((x1,y1-.27,z1),(x2,y2-.27,z2),.095,8)
            for u in np.linspace(0,1,25):
                x=x1+(x2-x1)*u;y=y1+(y2-y1)*u-.29;z=z1+(z2-z1)*u
                s['warm'].add_tube((x,y,z),(x,y,z-sign*5.1),.065,5)
            s['dark'].add_cylinder(x1,2,z1-sign*.6,.37,.37,y1-2,16)
    # Real broad stepped public terraces and black handrails, along outer footprint.
    for a,b in zip(local.exterior.coords[:-1],local.exterior.coords[1:]):
        a,b=np.asarray(a),np.asarray(b);direction=b-a;length=np.linalg.norm(direction)
        if length<7:continue
        center=(a+b)/2; n=np.array([direction[1],-direction[0]])/length; yaw=math.atan2(direction[1],direction[0])
        for k in range(8):
            p=center-n*(.4+k*.45); box(s['stone'],p[0],1.0+k*.28,p[1],length*.82,.32,.57,yaw=yaw)
        for u in np.linspace(.09,.91,max(2,int(length/2))):
            p=a+direction*u-n*3.9;box(s['dark'],p[0],3.85,p[1],.10,1.0,.10)
        p,q=a+direction*.09-n*3.9,a+direction*.91-n*3.9
        s['dark'].add_tube((p[0],4.31,p[1]),(q[0],4.31,q[1]),.055,8)
    transform(s.values(),angle)
    return s,26.0


def main():
    with zipfile.ZipFile(RAW/'osm/shapingba.zip') as z:
        fs=json.loads(z.read(next(n for n in z.namelist() if n.endswith('/building.geojson'))))['features']
    features={f['properties']['osm_id']:f for f in fs}; ground=RasterGrid(json.loads((RAW/'raster/ground.json').read_text()))
    specs=[('baolun-temple-main-hall','宝轮寺大雄宝殿','Baolun Temple Main Hall',1295736517,-129.3,'temple',temple),('chongqing-1949-theater','重庆1949大剧院','Chongqing 1949 Grand Theater',1197396157,-17.0,'civic',theater),('war-education-museum','重庆抗战教育博物馆','Chongqing War of Resistance Education Museum',1465788585,-170.0,'civic',museum)]
    records=[]
    for slug,name,en,ident,angle_deg,category,model in specs:
        f=features[ident]; p=shape(f['geometry']);lon,lat=p.centroid.coords[0]; base=ground.sample(lon,lat);enu=LocalENU(lon,lat,0)
        poly=Polygon([enu.to_xz(*v) for v in p.exterior.coords]);a=math.radians(angle_deg)
        local=sh.affinity.rotate(poly,-angle_deg,origin=(0,0));x0,z0,x1,z1=local.bounds;w,d=x1-x0,z1-z0
        heights=[ground.sample(*v)-base for v in p.exterior.coords];args=(poly,w,d,a,min(heights))
        mats,height=model(*args) if model is temple else model(*args,max(heights))
        stats=write_glb(REGION/'landmarks'/f'{slug}.glb',list(mats.values()),en)
        records.append(dict(id=slug,name=name,nameEn=en,category=category,file=f'landmarks/{slug}.glb',lon=round(lon,7),lat=round(lat,7),baseAltM=round(base,3),yawDeg=0,scale=1,cutoutRadiusM=0,replacesOsmIds=[ident],heightM=round(height,2),author='TheWorld Contributors (Codex)',generator='pipeline/build_chongqing_shapingba_landmarks.py',license='CC-BY-4.0',stats=stats))
        print(slug,w,d,base,stats)
    (REGION/'landmarks/registry.json').write_text(json.dumps(dict(schemaVersion='theworld.landmarks/v1',regionId='asia/china/chongqing/chongqing/shapingba',landmarks=records),ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':main()
