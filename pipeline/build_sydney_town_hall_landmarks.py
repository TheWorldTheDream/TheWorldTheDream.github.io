#!/usr/bin/env python3
"""Photo-audited Sydney Town Hall heritage exteriors in local ENU metres."""
from __future__ import annotations
import json, math, zipfile
from pathlib import Path
import numpy as np
import shapely
from shapely.geometry.polygon import orient
from shapely.geometry import shape
from build_region import RasterGrid
import build_sf_civic_plaza_landmarks as kit
from gltf_util import MeshBuilder, REPO_ROOT

REGION=REPO_ROOT/"oceania/australia/new-south-wales/sydney/town-hall"
OSM=REPO_ROOT/"raw-sources/sydney/town-hall/osm/town-hall.zip"
kit.REGION=REGION
GROUND=RasterGrid(json.loads((OSM.parent.parent/"raster/ground.json").read_text()))
Facade,faces,hip_roof=kit.Facade,kit.faces,kit.hip_roof

def mesh(material,color,metallic=.03,emissive=None):
    kwargs={"base_color":(*color,1),"metallic":metallic}
    if emissive:kwargs["emissive"]=emissive
    return MeshBuilder(material,**kwargs)

def model(f,name,yaw,palette):
    kit.YAW=math.radians(yaw)
    kit.COS,kit.SIN=math.cos(kit.YAW),math.sin(kit.YAW)
    m=kit.Model(f,name)
    m.stone=mesh("mat_stone_travertine_warm",palette[0])
    m.trim=mesh("mat_stone_travertine_warm",palette[1])
    m.base=mesh("mat_stone_granite_plaza",(.58,.53,.44))
    m.roof=mesh("mat_metal_anodized_silver",(.25,.28,.29),.32)
    m.copper=mesh("mat_metal_anodized_silver",(.31,.58,.48),.34)
    m.glass=mesh("mat_glass_clear_structural",(.35,.42,.45),.13)
    m.frame=mesh("mat_metal_anodized_silver",(.22,.20,.16),.31)
    m.led=mesh("mat_led_accent_secondary",(1,.79,.45),emissive=(1,.58,.24))
    m.white=mesh("mat_led_accent_primary",(1,.94,.78),emissive=(.78,.70,.54))
    m.slots=[m.stone,m.trim,m.base,m.shadow,m.roof,m.copper,m.glass,m.frame,m.gold,m.led,m.white]
    foundation(m)
    return m

def edges(m):
    for poly in shapely.get_parts(m.footprint.simplify(.35,preserve_topology=True)):
        pts=list(orient(poly,sign=-1).exterior.coords)
        for a,b in zip(pts[:-1],pts[1:]):
            w=math.dist(a,b)
            if w<.25:continue
            f=Facade.__new__(Facade)
            f.m=m;f.x=(a[0]+b[0])/2;f.z=(a[1]+b[1])/2;f.w=w
            f.tx=(b[0]-a[0])/w;f.tz=(b[1]-a[1])/w;f.nx=-f.tz;f.nz=f.tx
            f.angle=math.atan2(f.tz,f.tx)
            yield f

def cap(m,y,mat):
    for p in shapely.get_parts(m.footprint):
        for t in shapely.get_parts(shapely.constrained_delaunay_triangles(p)):
            vertices=list(t.exterior.coords)[:3]
            area=sum(vertices[i][0]*vertices[(i+1)%3][1]-vertices[(i+1)%3][0]*vertices[i][1] for i in range(3))
            if area>0:vertices.reverse()
            pts=np.array([m.point(x,y,z) for x,z in vertices])
            mat.add_mesh(pts,np.array([0,1,2]),uv=pts[:,[0,2]]/4)

def foundation(m):
    """Foundation sides descend beneath the actual bare-earth samples."""
    p=m.feature["properties"];lon,lat=p["centroidLon"],p["centroidLat"]
    dx=111320*math.cos(math.radians(lat))
    base=float(np.median([GROUND.sample(x,y) for x,y in shape(m.feature["geometry"]).exterior.coords]))
    def bottom(x,z):
        wx,_,wz=m.point(x,0,z)
        return min(-2.8,GROUND.sample(lon+wx/dx,lat-wz/110960)-base-2.5)
    cap(m,.25,m.base)
    for polygon in shapely.get_parts(m.footprint):
        polygon=orient(polygon,sign=-1)
        for ring in (polygon.exterior,*polygon.interiors):
            points=list(ring.coords)
            for a,b in zip(points[:-1],points[1:]):
                m.quad(m.base,(a[0],bottom(*a),a[1]),(b[0],bottom(*b),b[1]),(b[0],.25,b[1]),(a[0],.25,a[1]))

def facade_rows(f,levels,bay_width=4.4,pilasters=True):
    m=f.m
    n=max(1,round(f.w/bay_width))
    if f.w<1.9:
        f.box(m.stone,0,(levels[0][0]+levels[-1][1])/2,-.3,f.w,levels[-1][1]-levels[0][0],.65)
        return
    for lo,hi,arch in levels:
        f.windows(lo,hi,n,arched=arch,lit=True,pier=.58 if f.w>3 else .48)
        f.band(lo,.20)
    f.cornice(levels[-1][1]+.02)
    if pilasters and f.w>5:
        for u in np.linspace(-f.w/2+.45,f.w/2-.45,n+1):
            f.box(m.trim,float(u),(levels[1][0]+levels[-1][1])/2,.11,.36,levels[-1][1]-levels[1][0],.37)
            f.box(m.trim,float(u),levels[-1][1]-.43,.20,.60,.45,.46)
    # Stone plinth courses and small individual light fixtures.
    for y in (1.05,1.9,2.75):
        f.box(m.trim,0,y,.03,f.w,.065,.12)
    for u in np.linspace(-f.w/2+.65,f.w/2-.65,n+1):
        f.box(m.led,float(u),1.0,.18,.18,.18,.12)

def balustrade(f,y):
    m=f.m
    f.box(m.trim,0,y+.15,.1,f.w,.27,.7)
    f.box(m.trim,0,y+1.02,.1,f.w,.22,.62)
    for u in np.linspace(-f.w/2+.3,f.w/2-.3,max(2,round(f.w/.72))):
        f.box(m.trim,float(u),y+.59,.1,.20,.76,.33)

def clock(f,y,r):
    m=f.m
    # Four vertical, recessed clock faces with sculpted bronze rims.
    for k in range(72):
        a=k*math.tau/72;b=(k+1)*math.tau/72
        p=(r*math.cos(a),y+r*math.sin(a),.23)
        q=(r*math.cos(b),y+r*math.sin(b),.23)
        f.triangle(m.white,(0,y,.23),p,q)
        f.quad(m.trim,p,((r+.22)*math.cos(a),y+(r+.22)*math.sin(a),.31),((r+.22)*math.cos(b),y+(r+.22)*math.sin(b),.31),q)
    for k in range(12):
        a=k*math.tau/12
        m.tube(m.frame,f.p(r*.76*math.cos(a),y+r*.76*math.sin(a),.30),f.p(r*.91*math.cos(a),y+r*.91*math.sin(a),.30),.045,5)
    for a,rr in ((math.radians(62),r*.68),(math.radians(150),r*.47)):
        m.tube(m.frame,f.p(0,y,.35),f.p(rr*math.cos(a),y+rr*math.sin(a),.35),.07,6)

def town_hall(f):
    m=model(f,"Sydney Town Hall",6.594158,((.75,.56,.35),(.91,.73,.47)))
    cap(m,19.7,m.roof)
    for edge in edges(m):
        facade_rows(edge,[(.25,7.1,True),(7.1,14.4,False),(14.4,19.7,True)],4.25)
        if edge.w>5:balustrade(edge,19.65)
    # Centennial Hall's elongated stepped roof and front pavilion roofs.
    hip_roof(m,-9,0,68,33,19.9,27.1,4.2)
    hip_roof(m,33,0,16.3,36,20,25.8,3.2)
    for z in (-17,17):
        for x in (-20,1,34):
            hip_roof(m,x,z,9.3,10.6,20.2,26.9,2.3)
            m.cylinder(m.gold,x,26.9,z,.09,.012,1.25,12)
    # North roof solar arrays, documented by the city restoration report.
    for j in range(4):
        for i in range(13):
            m.box(m.glass,-35+i*3.25,27.20+j*.035,-9.5+j*2.0,2.8,.10,1.65)
    # East portico and double paired Corinthian colonnade.
    port=Facade(m,42.1,.25,23,"east")
    port.stair(17,1.3,9,.165)
    port.box(m.stone,0,6.95,2.30,20.0,.65,4.8)
    for u in (-9.1,-6.1,-2.9,2.9,6.1,9.1):
        port.column(u,1.5,6.8,3.2,.66)
        port.column(u,7.3,15.2,2.25,.60)
    port.cornice(15.25);port.pediment(21,15.9,2.5,2.4)
    balustrade(port,18.9)
    # Square tower centered above the entrance, bell level and four clocks.
    tx=34.0;tz=.1
    for side in faces(m,tx,tz,14.0,13.0).values():
        facade_rows(side,[(19.6,25.8,True),(25.8,32.7,True)],4.4)
        balustrade(side,32.7)
    m.box(m.stone,tx,34.9,tz,11.6,4.5,11.6)
    for side in faces(m,tx,tz,11.6,11.6).values():
        side.windows(37.2,43.5,3,arched=True,lit=True,pier=.60)
        side.cornice(43.6)
        for u in (-4.7,4.7):side.column(u,36.6,43.5,.18,.44)
    m.box(m.stone,tx,45.9,tz,8.3,4.9,8.3)
    for side in faces(m,tx,tz,8.3,8.3).values():
        clock(side,45.7,1.48);side.cornice(48.3)
    m.ring(m.roof,tx,tz,[(4.15,48.55),(3.55,49.15),(2.2,50.0),(1.92,50.55)],48)
    for i in range(8):
        a=i*math.tau/8;m.cylinder(m.trim,tx+1.65*math.cos(a),50.35,tz+1.65*math.sin(a),.22,.17,2.55,16)
    m.ring(m.roof,tx,tz,[(2.0,52.8),(1.73,53.28),(.74,54.05),(.15,54.65)],48)
    m.cylinder(m.gold,tx,54.6,tz,.12,.025,.4,12)
    m.save("sydney-town-hall")

def dome(m,x,z,y,r,h,main=False):
    # Broad copper dome with ribs, raised masonry drum and lantern cupola.
    drum_h=h*.38;top=y+drum_h
    m.cylinder(m.stone,x,y,z,r*.95,r*.95,drum_h,64 if main else 18)
    m.cylinder(m.trim,x,top-.22,z,r*1.01,r*1.01,.24,64 if main else 18)
    n=24 if main else 8
    for k in range(n):
        a=math.tau*k/n
        px=x+r*.958*math.cos(a);pz=z+r*.958*math.sin(a)
        m.box(m.glass,px,y+drum_h*.52,pz,r*.23,drum_h*.56,.13,yaw=a+math.pi/2)
        m.box(m.led,px,y+drum_h*.33,pz,r*.11,.07,.16,yaw=a+math.pi/2)
        xx=x+r*.98*math.cos(a+.5*math.tau/n);zz=z+r*.98*math.sin(a+.5*math.tau/n)
        m.cylinder(m.trim,xx,y+.3,zz,r*.055,r*.046,drum_h-.45,12)
    dome_h=h*.44
    profile=[(r*math.cos(t),top+dome_h*math.sin(t)) for t in np.linspace(0,math.pi/2,14 if main else 8)]
    m.ring(m.copper,x,z,profile,96 if main else 24)
    for k in range(n if main else 4):
        a=k*math.tau/(n if main else 4)
        for (r0,y0),(r1,y1) in zip(profile[:-1],profile[1:]):
            m.tube(m.copper,(x+(r0+.015)*math.cos(a),y0,z+(r0+.015)*math.sin(a)),(x+(r1+.015)*math.cos(a),y1,z+(r1+.015)*math.sin(a)),.07 if main else .035,5)
    cy=top+dome_h
    rr=r*.17
    m.cylinder(m.trim,x,cy-.04,z,rr*1.38,rr*1.38,h*.055,24)
    for k in range(8):
        a=k*math.tau/8;m.cylinder(m.trim,x+rr*math.cos(a),cy,z+rr*math.sin(a),rr*.12,rr*.12,h*.105,10)
    m.cylinder(m.glass,x,cy,z,rr*.84,rr*.84,h*.105,24)
    m.ring(m.copper,x,z,[(rr*1.35,cy+h*.10),(rr,cy+h*.14),(.045,y+h-.12)],32)
    m.cylinder(m.gold,x,y+h-.12,z,.055,.016,.12,12)

def qvb(f):
    m=model(f,"Queen Victoria Building",-2.389968,((.58,.39,.26),(.76,.54,.37)))
    x,z=m.cx,m.cz
    cap(m,25.8,m.roof)
    for side in edges(m):
        if side.w<12:continue
        n=max(1,round(side.w/5.1))
        for lo,hi,arch in ((.25,7.1,True),(7.1,15.3,False),(15.3,25.8,True)):
            side.windows(lo,hi,n,arched=arch,lit=True,pier=.61)
            side.band(lo,.24)
        side.cornice(25.8)
        balustrade(side,25.65)
        for u in np.linspace(-side.w/2+1.4,side.w/2-1.4,n+1):
            side.box(m.trim,float(u),11.0,.22,.42,7.2,.48)
            side.box(m.trim,float(u),20.1,.19,.36,8.5,.42)
            side.box(m.trim,float(u),14.8,.27,.74,.4,.57)
    # Twin long roof-glazing corridors flanking the dominant copper dome.
    for sign in (-1,1):
        zz=z+sign*49
        for side in (-1,1):
            m.quad(m.glass,(x,29.6,zz-31),(x+side*4.9,26.3,zz-31),(x+side*4.9,26.3,zz+31),(x,29.6,zz+31))
        for v in np.arange(zz-31,zz+31.1,2.2):
            for side in (-1,1):
                m.tube(m.frame,(x,29.65,float(v)),(x+side*4.95,26.39,float(v)),.065,5)
        for u in (-4.95,-2.5,0,2.5,4.95):
            yp=29.65-abs(u)*.67
            m.tube(m.frame,(x+u,yp,zz-31),(x+u,yp,zz+31),.070,5)
    # 20 subsidiary domes: ten on each longitudinal parapet.
    for side in (-1,1):
        for zz in [-86,-68,-48,-30,-16,16,30,48,68,86]:
            rr=3.05 if abs(zz)>80 else (2.45 if abs(zz)<20 else 2.65)
            dome(m,x+side*(m.w/2-rr-1.05),z+zz,25.75,rr,7.0 if rr>3 else 5.8)
    # Main 19 m external diameter, NSW inventory 196 ft to cupola.
    dome(m,x,z,25.8,9.5,34.0,True)
    m.save("queen-victoria-building")

def lancet(f,u,lo,shoulder,top,width,d=.19,tracery=True):
    """Tapered Gothic opening with deep stone reveal and physically divided glazing."""
    m=f.m;r=width/2
    f.box(m.glass,u,(lo+shoulder)/2,d-.34,width,shoulder-lo,.09)
    for s in (-1,1):
        f.box(m.trim,u+s*(r+.10),(lo+shoulder)/2,d,.18,shoulder-lo,.36)
        f.box(m.frame,u+s*width*.25,(lo+shoulder)/2,d-.22,.058,shoulder-lo,.08)
        for k in range(16):
            t=k/16;t2=(k+1)/16
            a=(u+s*r*math.cos(t*math.pi/2),shoulder+(top-shoulder)*math.sin(t*math.pi/2),d-.29)
            b=(u+s*r*math.cos(t2*math.pi/2),shoulder+(top-shoulder)*math.sin(t2*math.pi/2),d-.29)
            f.triangle(m.glass,(u,shoulder,d-.29),a,b)
            p=(a[0],a[1],d);q=(b[0],b[1],d)
            rr=(a[0]+s*.18,a[1]+.17,d);ss=(b[0]+s*.18,b[1]+.17,d)
            f.quad(m.trim,p,rr,ss,q)
            f.quad(m.stone,a,p,q,b)
            # Stone above rounded lancet shoulder, leaving true recessed arch.
            f.quad(m.stone,rr,(rr[0],top+.22,d-.10),(ss[0],top+.22,d-.10),ss)
    f.box(m.trim,u,lo-.13,d,width+.35,.21,.44)
    f.box(m.frame,u,(lo+top)/2,d-.22,.083,top-lo,.1)
    f.box(m.frame,u,lo+(shoulder-lo)*.65,d-.22,width,.08,.08)
    if tracery:
        for s in (-1,1):
            m.tube(m.frame,f.p(u+s*r*.7,shoulder-.05,d-.2),f.p(u,top-.46,d-.2),.055,5)
    f.box(m.led,u,lo+.15,d-.18,width*.70,.10,.07)

def gothic_wall(f,lo,hi,n):
    m=f.m;bay=f.w/n;w=bay*.52
    y0=lo+1.15;shoulder=hi-2.4;top=hi-.45
    f.box(m.stone,0,(lo+y0)/2,-.32,f.w,y0-lo,.68)
    f.box(m.stone,0,(top+hi)/2,-.32,f.w,hi-top,.68)
    for i in range(n+1):
        u=-f.w/2+i*bay;pw=bay-w
        if i in (0,n):u+=pw/4 if i==0 else -pw/4;pw/=2
        f.box(m.stone,u,(y0+top)/2,-.32,pw,top-y0,.68)
        f.box(m.trim,u,(lo+hi-.35)/2,.24,.38,hi-lo-.35,.68)
        f.box(m.trim,u,hi-.65,.35,.56,.46,.74)
    for i in range(n):lancet(f,-f.w/2+(i+.5)*bay,y0,shoulder,top,w)
    f.cornice(hi+.03)

def gable_roof(m,x,z,w,l,eave,ridge,along_x=True):
    if along_x:
        for a in (-1,1):
            m.quad(m.roof,(x-w/2,ridge,z),(x+w/2,ridge,z),(x+w/2,eave,z+a*l/2),(x-w/2,eave,z+a*l/2))
        for s in (-1,1):
            f=Facade(m,x+s*w/2,z,l,"east" if s==1 else "west")
            f.pediment(l,eave,ridge-eave,.02)
        for u in np.arange(x-w/2+.8,x+w/2,1.1):
            for a in (-1,1):m.tube(m.frame,(float(u),ridge+.045,z),(float(u),eave+.045,z+a*l/2),.022,4)
    else:
        for a in (-1,1):
            m.quad(m.roof,(x,ridge,z-l/2),(x,ridge,z+l/2),(x+a*w/2,eave,z+l/2),(x+a*w/2,eave,z-l/2))
        for s in (-1,1):Facade(m,x,z+s*l/2,w,"south" if s==1 else "north").pediment(w,eave,ridge-eave,.02)

def pinnacle(m,x,z,y,h=2.5):
    m.box(m.trim,x,y+.28,z,.66,.56,.66)
    m.box(m.stone,x,y+h*.45,z,.44,h*.65,.44)
    m.cylinder(m.trim,x,y+h*.76,z,.31,.022,h*.24,4)

def cathedral(f):
    m=model(f,"St Andrew's Cathedral",5.765253,((.72,.62,.43),(.86,.76,.55)))
    cap(m,10.7,m.roof)
    for e in edges(m):
        if e.w<2.3:
            e.box(m.stone,0,5.45,-.3,e.w,10.4,.7);continue
        gothic_wall(e,.25,10.7,max(1,round(e.w/5.0)))
    # Long nave and separate crossing transepts; dark pitched slate-like surfaces.
    gable_roof(m,3.7,-7.1,49.0,20.6,10.7,18.2)
    gable_roof(m,8.8,-5.9,12.0,35.0,10.7,17.0,False)
    # Chapter-house annex on southwest of the source polygon.
    gable_roof(m,-9.3,16.7,23.3,17.6,10.7,15.3)
    # Tall east end stained-glass opening and Gothic tracery in front gable.
    east=Facade(m,28.55,-6.5,20.5,"east")
    lancet(east,0,1.7,10.2,15.6,8.1,.26,True)
    for u in (-8.1,8.1):
        east.box(m.trim,u,6.6,.30,.8,13.2,1.2)
        xx,_,zz=east.p(u,0,.37);pinnacle(m,xx,zz,13.2,3.0)
    m.box(m.trim,28.4,18.6,-6.9,.15,1.26,.16)
    m.box(m.trim,28.4,18.8,-6.9,.15,.17,.87)
    # Paired, square west towers with tall belfry tracery and 4 pinnacles each.
    for tz in (-13.1,3.4):
        tx=-17.1;w=7.6;l=7.5
        for side in faces(m,tx,tz,w,l).values():
            gothic_wall(side,10.7,19.3,2)
            gothic_wall(side,19.3,25.6,2)
            side.box(m.trim,0,26.0,.10,side.w,1.0,.60)
            for u in np.linspace(-side.w/2+.35,side.w/2-.35,7):
                side.box(m.trim,float(u),26.65,.11,.36,.65,.56)
        m.box(m.roof,tx,26.2,tz,w-.4,.18,l-.4)
        for sx in (-1,1):
            for sz in (-1,1):pinnacle(m,tx+sx*3.35,tz+sz*3.26,26.6,3.6)
    west=Facade(m,-21.0,-4.8,9.0,"west")
    lancet(west,0,1.2,9.7,14.4,6.8,.25)
    # Crossing tower and low pinnacled parapet.
    for side in faces(m,9,-7,8.45,8.8).values():
        gothic_wall(side,18.1,21.9,2)
        for u in (-3.6,3.6):
            xx,_,zz=side.p(u,0,.17);pinnacle(m,xx,zz,21.7,1.9)
    m.box(m.roof,9,22.1,-7,8.4,.2,8.7)
    m.save("st-andrews-cathedral")

def hong_kong(f):
    m=model(f,"Hong Kong House — former Gresham Hotel",-.360125,((.66,.42,.28),(.85,.66,.43)))
    cap(m,20.2,m.roof)
    for e in edges(m):
        facade_rows(e,[(.25,5.8,True),(5.8,10.6,False),(10.6,15.4,False),(15.4,20.2,True)],4.2)
        if e.w>4:
            balustrade(e,20.2)
            for u in np.arange(-e.w/2+.5,e.w/2-.45,4.1):
                e.column(float(u),6.1,10.3,.16,.23)
                e.column(float(u),11.0,15.1,.16,.23)
    # Actual rounded southeast oriel stack, with successive projecting ledges.
    cx=10.55;cz=7.0;r=2.6
    m.cylinder(m.stone,cx,.3,cz,r,r,20.0,56)
    for y in (5.8,10.6,15.4,20.2):
        m.cylinder(m.trim,cx,y-.19,cz,r+.25,r+.31,.28,56)
    for a in np.linspace(-.12,math.pi*.5+.10,7):
        for lo,hi in ((1.0,4.8),(6.3,9.8),(11.1,14.6),(16.0,19.4)):
            px=cx+(r+.16)*math.cos(a);pz=cz+(r+.16)*math.sin(a)
            m.box(m.glass,px,(lo+hi)/2,pz,.67,hi-lo,.10,yaw=a+math.pi/2)
            m.box(m.frame,px,(lo+hi)/2,pz,.075,hi-lo,.17,yaw=a+math.pi/2)
            m.box(m.trim,px,lo-.11,pz,.77,.14,.28,yaw=a+math.pi/2)
            m.box(m.trim,px,hi+.10,pz,.77,.15,.24,yaw=a+math.pi/2)
        for y in (6.1,11.0,15.7):
            px=cx+(r+.22)*math.cos(a);pz=cz+(r+.22)*math.sin(a)
            m.box(m.trim,px,y,pz,.72,.18,.42,yaw=a+math.pi/2)
    m.ring(m.stone,cx,cz,[(r+.14,20.4),(r+.07,21.7),(r*.86,22.85),(r*.70,23.2)],64)
    m.cylinder(m.trim,cx,23.12,cz,r*.72,r*.72,.21,48)
    # Raised curved parapet and pediment on Druitt Street frontage.
    south=Facade(m,-.7,8.30,24,"south")
    for u in (-4.6,5.7):
        south.box(m.trim,u,21.4,.08,5.4,2.1,.64)
        south.box(m.stone,u,22.6,.22,3.7,.62,.68)
        south.box(m.trim,u,23.0,.25,4.2,.20,.75)
        for a in (-1,1):south.box(m.trim,u+a*1.8,21.45,.26,.32,1.75,.64)
    # Solid flat roof behind decorative parapet; rooftop plant not assumed.
    m.save("hong-kong-house")

def main():
    REGION.joinpath("landmarks").mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(OSM) as z:
        rows=json.loads(z.read(next(n for n in z.namelist() if n.endswith("/building.geojson"))))["features"]
    byid={str(f["properties"]["osm_id"]):f for f in rows}
    for fn,id in ((town_hall,"104948253"),(qvb,"40717424"),(cathedral,"104948254"),(hong_kong,"409035171")):
        fn(byid[id]);print(fn.__name__,flush=True)
if __name__=="__main__":main()
