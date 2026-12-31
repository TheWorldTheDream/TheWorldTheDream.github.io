#!/usr/bin/env python3
"""Two Sydney CBD blocks. Individual photo-audited towers with source footprint components.
All geometry in right-handed Y-up metres; upper geometry from documented architecture.
"""
from __future__ import annotations
import json,math,zipfile
from pathlib import Path
import numpy as np
import shapely
from shapely.geometry import shape,box,Polygon
from shapely.geometry.polygon import orient
from shapely.affinity import translate,scale,rotate
from build_region import LocalENU,RasterGrid
from gltf_util import MeshBuilder,REPO_ROOT,write_glb

ROOT=REPO_ROOT/'oceania/australia/new-south-wales/sydney'
RAW_ROOT=REPO_ROOT/'raw-sources/sydney'
SLUGS=['east-bridge-chifley','australia-square-wynyard']

def load(p):return json.loads(p.read_text())
def features(slug):
    raw=RAW_ROOT/slug
    with zipfile.ZipFile(raw/'osm'/f'{slug}.zip') as z:
        fs=json.loads(z.read(next(n for n in z.namelist() if n.endswith('/building.geojson'))))['features']
    fs+=load(raw/'osm/building-parts.geojson')['features']
    return {f['properties']['uid']:f for f in fs}

def mat(id,c,**kw):return MeshBuilder(id,base_color=(*c,1),**kw)

class Tower:
    def __init__(self,item,f,g):
        self.item=item;self.f=f;self.g=g;self.enu=LocalENU(item['lon'],item['lat']);self.base=round(g.sample(item['lon'],item['lat']),3);self.angle=math.radians(item['modelAxisDeg'])
        self.podium=self.plan(item['sourceUid'])
        part=item.get('towerPartId');self.tower=self.plan(part) if part else self.podium
        self.stone=mat('mat_stone_travertine_warm',(.83,.79,.69),metallic=.025)
        self.trim=mat('mat_stone_travertine_warm',(.92,.88,.78),metallic=.025)
        self.conc=mat('mat_concrete_architectural',(.73,.74,.73),metallic=.04)
        self.roof=mat('mat_stone_granite_plaza',(.47,.49,.49),metallic=.055,roughness=.88)
        self.silver=mat('mat_metal_anodized_silver',(.78,.81,.81),metallic=.3,roughness=.47)
        self.dark=mat('mat_metal_anodized_silver',(.20,.23,.27),metallic=.3,roughness=.59)
        self.glass=mat('mat_glass_clear_structural',(.30,.49,.59),emissive=(.04,.05,.06),double_sided=True)
        self.glass2=mat('mat_glass_clear_structural',(.15,.30,.37),emissive=(.04,.05,.06),double_sided=True)
        self.amber=mat('mat_led_accent_secondary',(.89,.78,.51),emissive=(.75,.60,.22))
        self.white=mat('mat_led_accent_primary',(.84,.91,.96),emissive=(.66,.83,.9))
    def plan(self,uid):
        p=shape(self.f[uid]['geometry'])
        p=rotate(scale(translate(p,-self.enu.lon0,-self.enu.lat0),xfact=self.enu.m_per_lon,yfact=-self.enu.m_per_lat,origin=(0,0)),-math.degrees(self.angle),origin=(0,0))
        p=shapely.union_all(shapely.get_parts(p))
        if not p.is_valid:p=shapely.make_valid(p)
        return p
    def grade(self,x,z):
        lon=self.item['lon']+(math.cos(self.angle)*x-math.sin(self.angle)*z)/self.enu.m_per_lon
        lat=self.item['lat']-(math.sin(self.angle)*x+math.cos(self.angle)*z)/self.enu.m_per_lat
        return self.g.sample(lon,lat)-self.base
    def slab(self,m,p,bottom,top):
        if p.is_empty or top-bottom<.005:return
        for q in shapely.get_parts(p):
            if q.geom_type!='Polygon' or q.area<.03:continue
            q=orient(q,sign=-1)
            for border in (q.exterior,*q.interiors):
                for a,b in zip(border.coords,list(border.coords)[1:]):
                    m.add_quad((a[0],bottom,a[1]),(b[0],bottom,b[1]),(b[0],top,b[1]),(a[0],top,a[1]))
            for tr in shapely.get_parts(shapely.constrained_delaunay_triangles(q)):
                xy=list(tr.exterior.coords)[:3];signed=sum(xy[i][0]*xy[(i+1)%3][1]-xy[(i+1)%3][0]*xy[i][1] for i in range(3))
                if signed>0:xy.reverse()
                for h,inds in [(top,[0,1,2]),(bottom,[0,2,1])]:
                    v=np.array([(x,h,z) for x,z in xy]);m.add_mesh(v,np.array(inds),uv=v[:,[0,2]]/4.)
    def solid(self,m,x1,x2,y1,y2,z1,z2):
        if min(x2-x1,y2-y1,z2-z1)>.005:m.add_box((x1+x2)/2,(y1+y2)/2,(z1+z2)/2,x2-x1,y2-y1,z2-z1,cap_bottom=True)
    def foundation(self):self.slab(self.conc,self.podium,min(-2.8,min(self.grade(x,z) for x,z in shapely.get_coordinates(self.podium))-2.8),.12)
    def shell(self,p,lo,hi,n,sp=2.6,glass_ratio=.68,frame=None,body=None,width=.12,style='grid',glass=None,taperX=0,post=True,capRoof=True):
        """Physically raised piers/spandrels, glass set inward, upper slab.
        Each per-building profile sets its own dimensions, style and proportion.
        """
        if n<1 or p.is_empty:return
        frame=frame or self.silver;body=body or self.conc;glass=glass or self.glass
        step=(hi-lo)/n
        for part in shapely.get_parts(p):
            if part.geom_type!='Polygon':continue
            cx=part.centroid.x
            for ring in (orient(part,sign=-1).exterior,):
                pts=np.array(ring.coords)
                for side,(a,b) in enumerate(zip(pts,pts[1:])):
                    d=b-a;length=np.linalg.norm(d)
                    if length<.08:continue
                    u=d/length;norm=np.array([-u[1],0,u[0]])
                    count=max(1,round(length/sp));bay=length/count
                    def v(t,y,depth=0):
                        x,z=a+t*d
                        x=cx+(x-cx)*(1-taperX*(y-lo)/(hi-lo))
                        return np.array([x,y,z])+depth*norm
                    for fl in range(n):
                        y=lo+fl*step;ys=y+(1-glass_ratio)*step;yt=y+step-.10
                        for j in range(count):
                            t0=j/count;t1=(j+1)/count
                            margin=min(.29,width/max(bay,.1))
                            l=t0+margin/count;r=t1-margin/count
                            # Continuous masonry or metal spandrels and solid piers;
                            # transparent-looking dark glass is set behind the real relief.
                            body.add_quad(v(t0,y,.08),v(t1,y,.08),v(t1,ys,.08),v(t0,ys,.08))
                            for tl,tr in [(t0,l),(r,t1)]:
                                frame.add_quad(v(tl,ys,.11),v(tr,ys,.11),v(tr,y+step,.11),v(tl,y+step,.11))
                            (self.glass2 if style=='patchwork' and (side+j+fl*3)%8<2 else glass).add_quad(v(l,ys,-.09),v(r,ys,-.09),v(r,yt,-.09),v(l,yt,-.09))
                            # Deep lateral jamb volumes, sill and upper frame.
                            for t in [l,r]:
                                frame.add_quad(v(t,ys,.11),v(t,ys,-.09),v(t,yt,-.09),v(t,yt,.11))
                            body.add_quad(v(l,ys,.08),v(r,ys,.08),v(r,ys,-.09),v(l,ys,-.09))
                            if post:frame.add_tube(v(t0,y,.14),v(t0,y+step,.14),min(.13,width*.30),4)
                            if style=='classic' and fl%4==0:
                                edge=.50 if style=='balcony' else .20
                                body.add_quad(v(l,y+.15,.08),v(r,y+.15,.08),v(r,y+.15,edge),v(l,y+.15,edge))

                            if (j*3+fl*7+side*2)%17==0:self.amber.add_tube(v(l,ys+.12,.02),v(r,ys+.12,.02),.035,4)
                        if style=='balcony':
                            body.add_quad(v(0,y+.12,.06),v(1,y+.12,.06),v(1,y+.12,.68),v(0,y+.12,.68))
                            body.add_quad(v(0,y-.04,.68),v(1,y-.04,.68),v(1,y+.12,.68),v(0,y+.12,.68))
                            frame.add_tube(v(0,y+.93,.68),v(1,y+.93,.68),.045,4)
                            for i in range(0,count+1,3):
                                frame.add_tube(v(i/count,y+.12,.68),v(i/count,y+.93,.68),.035,4)
                        frame.add_tube(v(0,y,.15),v(1,y,.15),.04 if style=='glass' else .08,4)
            cap=scale(part,xfact=1-taperX,yfact=1,origin=(cx,part.centroid.y)) if taperX else part
            if capRoof:self.slab(self.roof,cap,hi-.24,hi)
    def vertical_piers(self,p,y0,y1,spacing,width,depth,material,interval=1):
        for q in shapely.get_parts(p):
            if q.geom_type!='Polygon':continue
            pts=list(orient(q,sign=-1).exterior.coords)
            for a,b in zip(pts,pts[1:]):
                a,b=np.array(a),np.array(b);d=b-a;l=np.linalg.norm(d)
                if l<.5:continue
                u=d/l;normal=np.array([-u[1],u[0]]);n=max(1,round(l/spacing))
                for j in range(0,n+1,interval):
                    c=a+d*j/n
                    # Shallow rectangular stone pilaster with side returns.
                    lft=c-u*width*.5;rt=c+u*width*.5
                    def v(pt,y,off):return (pt[0]+normal[0]*off,y,pt[1]+normal[1]*off)
                    material.add_quad(v(lft,y0,depth),v(rt,y0,depth),v(rt,y1,depth),v(lft,y1,depth))
                    material.add_quad(v(lft,y0,.05),v(lft,y0,depth),v(lft,y1,depth),v(lft,y1,.05))
                    material.add_quad(v(rt,y0,depth),v(rt,y0,.05),v(rt,y1,.05),v(rt,y1,depth))
    def roofline(self,p,y,depth=.3,lights=False):
        for q in shapely.get_parts(p):
            if q.geom_type!='Polygon':continue
            for a,b in zip(q.exterior.coords,list(q.exterior.coords)[1:]):
                self.silver.add_tube((a[0],y,a[1]),(b[0],y,b[1]),depth*.24,5)
                if lights:self.white.add_tube((a[0],y-.16,a[1]),(b[0],y-.16,b[1]),.035,4)
    def rails(self,p,y):
        for q in shapely.get_parts(p):
            if q.geom_type!='Polygon':continue
            for a,b in zip(q.exterior.coords,list(q.exterior.coords)[1:]):
                l=math.hypot(b[0]-a[0],b[1]-a[1]);count=max(1,round(l/2.4))
                for t in np.linspace(0,1,count+1):
                    x=a[0]+(b[0]-a[0])*t;z=a[1]+(b[1]-a[1])*t
                    self.dark.add_tube((x,y,z),(x,y+1,z),.035,4)
                self.dark.add_tube((a[0],y+1,a[1]),(b[0],y+1,b[1]),.035,4)
    def rectangle(self,pad=0):return self.tower.buffer(-pad,join_style='mitre')
    def crown(self,p,y0,y1,m=None):
        self.slab(m or self.roof,p,y0,y1);self.roofline(p,y1,.20)
    def publish(self):
        builders=[b for b in vars(self).values() if isinstance(b,MeshBuilder) and b.vertex_count]
        a=self.angle;M=np.array([[math.cos(a),0,-math.sin(a)],[0,1,0],[math.sin(a),0,math.cos(a)]],dtype=np.float32)
        for b in builders:
            b.positions=[p@M.T for p in b.positions];b.normals=[n@M.T for n in b.normals]
        pts=np.concatenate([p for b in builders for p in b.positions])
        self.item.update(baseAltM=self.base,heightM=round(float(pts[:,1].max()),3),
          extentRadiusM=round(float(np.max(np.hypot(pts[:,0],pts[:,2])))+5,2))
        print(self.item['id'],write_glb(ROOT/self.item['district']/self.item['file'],builders,self.item['nameEn']),flush=True)


class ChifleyNorth(Tower):
    def build(self):
        self.foundation()
        self.glass.base_color=[.30,.51,.64,1]
        self.stone.base_color=[.86,.80,.69,1]
        self.shell(self.podium,.12,20,5,4.2,.68,self.stone,self.conc,.37,'classic',post=False)
        # Former 85m connecting wing footprint is trimmed where the new South
        # tower replaces the older southern geometry above the shared podium.
        lower=self.plan('way/1024542734').difference(ChifleySouth.trace(self))
        self.shell(lower,20,85,17,3.1,.82,self.silver,self.stone,.17,'glass',post=False)
        self.shell(self.tower,85,183,25,3.1,.81,self.silver,self.stone,.17,'patchwork',post=False)
        # West projecting subsidiary wing with sandstone punched windows.
        wing=self.plan('way/1024542733')
        self.shell(wing,20,135,28,3.2,.56,self.stone,self.stone,.37,'classic',post=False)
        self.vertical_piers(wing,20,135,2.8,.43,.28,self.trim,1)
        # Original OSM physical stepped crown volumes.
        p195=self.plan('way/544269335')
        p210=self.plan('way/544269336')
        p217=self.plan('way/544269337')
        self.shell(p195,183,195,3,2.5,.55,self.stone,self.conc,.22)
        self.shell(p210,195,210,4,2.2,.44,self.stone,self.conc,.25)
        self.shell(p217,210,217,2,2.0,.35,self.trim,self.conc,.22)
        self.crown(p217,217,218,self.trim)
        x,z=p217.centroid.coords[0]
        # Cream stone stepped mechanical crown with thin metal spire.
        self.solid(self.trim,x-1.4,x+1.4,218,224,z-1.4,z+1.4)
        self.silver.add_cylinder(x,224,z,.37,.19,14.0,16)
        self.silver.add_cylinder(x,238,z,.19,.035,6.0,12)
        for t in range(4):
            a=2*math.pi*t/4
            self.silver.add_tube((x+2.1*math.cos(a),217.9,z+2.1*math.sin(a)),(x,229,z),.065,6)
        self.roofline(p195,195,.26,True)


class ChifleySouth(Tower):
    def trace(self):
        """Digitisation of approved typical mid/high-rise site plan, registered
        to OSM North tower bounds. Original plan page 37, figure 32.
        The trace is not a survey or an invented OSM tower part.
        """
        parent=self.f['way/544269333']['properties'];x0,y0=parent['centroidLon'],parent['centroidLat'];e=LocalENU(x0,y0)
        north=shape(self.f['way/232505740']['geometry'])
        north=rotate(scale(translate(north,-x0,-y0),xfact=e.m_per_lon,yfact=-e.m_per_lat,origin=(0,0)),-8,origin=(0,0))
        x1,z1,x2,z2=north.bounds
        # Pixel trace of the visible blue southern mid-rise floor outline.
        px=[(360,388),(505,388),(505,408),(563,408),(559,511),(402,511),(396,490),(383,457),(370,430),(360,417)]
        sr=Polygon([(x1+(x-323)*(x2-x1)/(494-323),z1+(z-177)*(z2-z1)/(351-177)) for x,z in px])
        sr=rotate(sr,8,origin=(0,0))
        sr=scale(sr,xfact=1/e.m_per_lon,yfact=-1/e.m_per_lat,origin=(0,0))
        sr=translate(sr,x0,y0)
        sr=rotate(scale(translate(sr,-self.item['lon'],-self.item['lat']),xfact=self.enu.m_per_lon,yfact=-self.enu.m_per_lat,origin=(0,0)),-math.degrees(self.angle),origin=(0,0))
        return sr.intersection(self.podium)
    def build(self):
        p=self.trace()
        self.item['approximatePlanTraceAreaM2']=round(p.area,2)
        self.stone.base_color=[.81,.77,.72,1]
        self.glass.base_color=[.38,.55,.62,1]
        # The common podium is modeled once by the North GLB. A buried core
        # links this independent south structure to the common supporting building.
        # North registry pivot is the actual north part centroid.
        northRef=(151.21174967,-33.86568072)
        podiumTop=20+self.g.sample(*northRef)-self.base
        core=p.buffer(-4.0,join_style='mitre')
        self.slab(self.conc,core,-2.8,podiumTop)
        self.shell(p,podiumTop,64.8,11,2.8,.84,self.silver,self.conc,.26,'glass')
        x1,z1,x2,z2=p.bounds
        # East/southeast terrace cut at Level 12 shown in the 2023 approved plan.
        notch=p.difference(box(x2-8.5,z2-7,x2+1,z2+1))
        self.shell(notch,64.8,70.1,1,2.9,.83,self.silver,self.conc,.27,'glass')
        self.rails(notch,70.1)
        self.shell(p,70.1,142.0,19,2.8,.83,self.silver,self.conc,.29,'glass')
        # Structural top was reached Nov 2026; upper terraces cascade west to east.
        # Upper glazing is a qualified design-informed reconstruction: lower
        # installed window modules verified in June construction photographs.
        for n,(a,b,h0,h1) in enumerate([(0,.81,142.,150.),(0,.62,150.,156.0),(0,.37,156.,162.0),(0,.23,162.,168.)]):
            q=p.intersection(box(x1-.1,z1-.1,x1+(x2-x1)*b,z2+.1))
            if n<3:self.shell(q,h0,h1,2,2.6,.8,self.silver,self.conc,.26,'glass')
            else:
                self.slab(self.conc,q,h0,h1)
                self.roofline(q,h1,.25)
            self.rails(q,h0)
        self.vertical_piers(p,podiumTop,142.0,2.8,.24,.25,self.silver,1)


class Aurora(Tower):
    def build(self):
        self.foundation();self.glass.base_color=[.32,.57,.70,1];self.conc.base_color=[.80,.81,.79,1]
        self.trim.base_color=[.95,.94,.89,1];self.trim.double_sided=True
        self.shell(self.podium,.12,12.0,3,3.5,.75,self.silver,self.conc,.18,'glass')
        self.shell(self.podium,12,160.0,39,2.8,.77,self.silver,self.conc,.16,'glass')
        # West-side white curved sail-shaped external roof fin follows the
        # narrow mapped 188m feature, independent from office shaft.
        wing=self.plan('way/1024708692')
        self.slab(self.conc,wing,160,160.5)
        x1,z1,x2,z2=self.podium.bounds
        # Roof geometry from 2010 actual photo: white wedge, ribbed peak.
        n=18;z_start=z1+3;z_end=z2-3
        for i in range(n):
            z0=z_start+(z_end-z_start)*i/n;z1a=z_start+(z_end-z_start)*(i+1)/n
            y0=160+28*(1-i/n);y1=160+28*(1-(i+1)/n)
            A=(x1+.65,160,z0);B=(x1+.65,160,z1a);C=(x2-.8,y1,z1a);D=(x2-.8,y0,z0)
            self.trim.add_quad(A,D,C,B)
            self.conc.add_tube(A,D,.13,5);self.silver.add_tube(D,C,.12,5)
            for q in (.2,.4,.6,.8):
                pa=np.array(A)*(1-q)+np.array(D)*q;pb=np.array(B)*(1-q)+np.array(C)*q
                self.dark.add_tube(pa,pb,.045,4)
        # Tall mast exact position from OSM 218m part.
        m=self.plan('way/1024708693');cx,cz=m.centroid.coords[0]
        self.silver.add_cylinder(cx,161.0,cz,.26,.13,57.85,12)
        self.silver.add_tube((cx,166,cz),(x2-1,180,cz),.11,5)
        self.vertical_piers(self.podium,12,160,4.8,.18,.16,self.silver,2)
        self.roofline(self.podium,160,.2,True)


class GovernorMac(Tower):
    def build(self):
        self.foundation();self.stone.base_color=[.63,.60,.56,1];self.glass.base_color=[.25,.38,.44,1]
        self.shell(self.podium,.12,12.4,3,3.2,.75,self.stone,self.conc,.22)
        self.shell(self.podium,12.4,112.5,25,2.72,.70,self.stone,self.conc,.24)
        p=self.podium.intersection(box(-19,-21,18.8,18.1))
        self.shell(p,112.5,134.4,6,2.55,.74,self.stone,self.conc,.23)
        top=p.buffer(-1.2,join_style='mitre')
        self.shell(top,134.4,141.5,2,2.5,.66,self.stone,self.conc,.20)
        self.crown(top.buffer(-.75,join_style='mitre'),141.5,145,self.dark)
        # Actual projecting curved triangular terraces form a distinct
        # stacked row below each step in the photographed glass façade.
        for y in np.arange(27.5,109.2,3.65):
            cx=9.8;z=self.podium.bounds[1]+.4
            pts=[(cx-4.2,z),(cx+4.2,z),(cx+3.1,z-2.1),(cx,z-3.6),(cx-3.1,z-2.1)]
            q=Polygon(pts);self.slab(self.stone,q,y-.21,y)
            for a,b in zip(pts[1:],pts[2:]+[pts[0]]):
                self.glass.add_quad((a[0],y,a[1]),(b[0],y,b[1]),(b[0],y+.95,b[1]),(a[0],y+.95,a[1]))
                self.silver.add_tube((a[0],y+.95,a[1]),(b[0],y+.95,b[1]),.035,4)
        self.roofline(p,134.4,.21,True)


class AustraliaSquare(Tower):
    def build(self):
        self.foundation();self.stone.base_color=[.84,.79,.69,1];self.glass.base_color=[.28,.43,.48,1]
        # Plaza remains open at grade, with the independently mapped
        # rectangular Plaza Building left to its own source footprint.
        self.slab(self.roof,self.podium,.12,.30)
        self.slab(self.conc,self.tower,.3,1.0)
        cx,cz=self.tower.centroid.coords[0]
        radius=math.sqrt(self.tower.area/math.pi)
        # Twenty radial concrete structural columns are explicit sections.
        for i in range(20):
            a=2*math.pi*i/20
            x,z=cx+(radius-.75)*math.cos(a),cz+(radius-.75)*math.sin(a)
            self.stone.add_cylinder(x,1.0,z,.82,.62,9.2,10)
            self.stone.add_cylinder(x,9.9,z,.67,1.3,.7,12)
        self.slab(self.conc,self.tower,10.5,12.0)
        # Wrapped curved curtain panels between actual structural ribs,
        # upper floor plates and twin pale/light concrete bands.
        ring=[];N=60
        for i in range(N):
            a=2*math.pi*i/N;ring.append((cx+radius*math.cos(a),cz+radius*math.sin(a)))
        p=Polygon(ring)
        self.shell(p,12,75.1,18,2.25,.73,self.stone,self.stone,.22,'glass')
        self.shell(p,75.1,81.1,1,2.25,.92,self.dark,self.dark,.14,'glass')
        self.shell(p,81.1,116.7,10,2.25,.73,self.stone,self.stone,.22,'glass')
        self.shell(p,116.7,121.5,1,2.25,.92,self.dark,self.dark,.14,'glass')
        self.shell(p,121.5,164.1,12,2.25,.73,self.stone,self.stone,.22,'glass')
        for i in range(20):
            a=2*math.pi*i/20
            radial=np.array([math.cos(a),math.sin(a)])
            side=np.array([-math.sin(a),math.cos(a)])
            c=np.array([cx,cz])+radial*(radius+.08)
            xz=[c-side*.38,c+side*.38,c+side*.38+radial*.42,c-side*.38+radial*.42]
            self.slab(self.trim,Polygon(xz),10.8,164.1)
        self.crown(p,164.1,165.2,self.trim)
        self.shell(p.buffer(-1.7),165.2,168.9,1,2.4,.72,self.silver,self.conc,.15,'glass')
        self.crown(p.buffer(-1.0),168.9,170,self.roof)
        self.roofline(p,165,.2,True)


class MetCentre(Tower):
    def build(self):
        self.foundation();self.glass.base_color=[.16,.32,.44,1];self.conc.base_color=[.82,.81,.76,1]
        self.shell(self.podium,.12,13.5,3,3.4,.72,self.stone,self.conc,.20)
        # Two strongly articulated blue horizontal office wings and the
        # contrasting pale concrete central spine seen in actual photographs.
        p=self.tower
        self.shell(p,13.5,129.5,30,3.0,.71,self.dark,self.dark,.18,'glass')
        x1,z1,x2,z2=p.bounds
        cx,cz=p.centroid.coords[0];w=5.2
        # Continuous real spine on the visible centre, with wedge-like
        # projecting cream support boxes lining each side.
        self.solid(self.conc,cx-w/2,cx+w/2,13.5,132.6,z1-.45,z1+2.3)
        for y in np.arange(14.1,129.3,3.86):
            for s in (-1,1):
                self.solid(self.conc,cx+s*w/2-.75,cx+s*w/2+.75,y,y+.83,z1-1.0,z1+.94)
        self.solid(self.conc,cx-w/2,cx+w/2,13.5,132.6,z2-2.3,z2+.45)
        self.crown(p,129.5,130.6,self.dark)
        self.crown(p.buffer(-2),130.6,134,self.roof)
        self.roofline(p,130.5,.22,True)


class Brookfield(Tower):
    def build(self):
        self.foundation();self.glass.base_color=[.22,.40,.47,1];self.glass2.base_color=[.17,.28,.37,1]
        self.shell(self.podium,.12,26.0,5,3.6,.85,self.dark,self.conc,.23,'glass')
        # New steel/glass office tower has broad, individually inset upper
        # roof terraces and a vertically expressed irregular grid.
        p=self.podium.buffer(-.5,join_style='mitre')
        self.shell(p,26.0,91.5,17,3.1,.83,self.dark,self.dark,.20,'patchwork')
        x1,z1,x2,z2=p.bounds
        inset=p.intersection(box(x1+1.5,z1+2.8,x2-1.9,z2-3.5))
        self.shell(inset,91.5,121.0,8,2.8,.83,self.dark,self.dark,.24,'patchwork')
        self.rails(p,91.5)
        cap=inset.buffer(-1)
        self.shell(cap,121,130.5,2,2.8,.80,self.dark,self.conc,.2,'glass')
        self.crown(cap,130.5,133.18,self.dark)
        self.vertical_piers(p,26,91.5,3.1,.29,.29,self.dark,2)
        self.vertical_piers(inset,91.5,121,2.8,.28,.25,self.dark,2)
        # Rooftop sign is represented by a small red sign panel rather
        # than recreating proprietary logo graphics.
        self.solid(self.dark,-5,5,130.5,132.7,z1+1.5,z1+2.1)
        self.roofline(cap,130.5,.24,True)


class OneBligh(Tower):
    def build(self):
        self.foundation();self.glass.base_color=[.26,.48,.57,1];self.glass2.base_color=[.16,.31,.37,1]
        self.slab(self.roof,self.podium,.12,.32)
        p=self.tower
        cx,cz=p.centroid.coords[0]
        x1,z1,x2,z2=p.bounds
        # Double-skin ellipsoid with genuine central full-height atrium;
        # podium remains narrow above plaza. Inner ellipse open under roof.
        inner=scale(p,xfact=.35,yfact=.56,origin=(cx+1.5,cz))
        self.slab(self.conc,p,.32,1.0)
        for a,b in zip(list(p.exterior.coords),list(p.exterior.coords)[1:]):
            c=np.array(a)*.88+np.array(b)*.12
            self.silver.add_tube((c[0],1,c[1]),(c[0],9.3,c[1]),.16,6)
        self.shell(p,1.0,9.3,2,3,.91,self.silver,self.dark,.12,'glass')
        outer=p
        rings=list(orient(outer,sign=-1).exterior.coords)
        # True transparent-looking glass in front of opaque inset floors;
        # central atrium floors are ring-shaped, not full slabs.
        lo=9.3;hi=125.2;n=28
        for i in range(n):
            h0=lo+(hi-lo)*i/n;h1=lo+(hi-lo)*(i+1)/n
            self.slab(self.conc,outer.difference(inner),h0,h0+.22)
            for a,b in zip(rings,rings[1:]):
                a,b=np.asarray(a),np.asarray(b);d=b-a;l=np.linalg.norm(d)
                if l<.1:continue
                nm=np.array([-d[1],0,d[0]])/l
                count=max(1,round(l/2.5))
                for j in range(count):
                    aa=a+d*j/count;bb=a+d*(j+1)/count
                    A=np.array([aa[0],h0,aa[1]]);B=np.array([bb[0],h0,bb[1]])
                    C=B+np.array([0,h1-h0,0]);D=A+np.array([0,h1-h0,0])
                    self.glass.add_quad(A,B,C,D)
                    self.silver.add_tube(A+nm*.12,D+nm*.12,.055,4)
                    self.silver.add_tube(A+nm*.13,B+nm*.13,.064,4)
                    if (i+3*j)%13==0:self.amber.add_tube(A+nm*.15,B+nm*.15,.032,4)
        for a,b in zip(rings,rings[1:]):
            self.dark.add_quad((a[0],69,a[1]),(b[0],69,b[1]),(b[0],71.8,b[1]),(a[0],71.8,a[1]))
        # Distinct inner atrium roof opening and rooftop terrace perimeter.
        cap=outer.difference(inner)
        self.slab(self.roof,cap,125.2,126.7)
        self.rim=MeshBuilder('mat_glass_clear_structural',base_color=(.63,.78,.82,.46),metallic=.03,roughness=.16,alpha_mode='BLEND',double_sided=True)
        for a,b in zip(rings,rings[1:]):
            self.rim.add_quad((a[0],126.7,a[1]),(b[0],126.7,b[1]),(b[0],132.9,b[1]),(a[0],132.9,a[1]))
            self.silver.add_tube((a[0],126.7,a[1]),(a[0],132.9,a[1]),.045,5)
        self.slab(self.roof,cap,126.0,126.7)
        self.roofline(outer,126.7,.13)
        self.roofline(inner,128.0,.21,True)
        self.roofline(outer,132.9,.20)
        for a,b in zip(list(inner.exterior.coords),list(inner.exterior.coords)[1:]):
            self.silver.add_tube((a[0],126.7,a[1]),(a[0],128.0,a[1]),.07,4)
        self.rails(inner,126.7)


class BlighChambers(Tower):
    def build(self):
        self.foundation();self.glass.base_color=[.17,.27,.35,1]
        self.glass2.base_color=[.13,.22,.28,1]
        # Dark rectilinear tower on highly glazed entry above projecting columns.
        self.shell(self.podium,.12,11.5,3,2.8,.88,self.dark,self.conc,.14,'glass')
        p=self.podium.buffer(-.18,join_style='mitre')
        self.shell(p,11.5,121.9,32,2.1,.79,self.dark,self.dark,.12,'patchwork')
        self.crown(p,121.9,123.0,self.dark)
        self.crown(p.buffer(-.4,join_style='mitre'),123,127,self.dark)
        # Blank party-wall side in the NSW urban form documentation.
        x1,z1,x2,z2=p.bounds
        self.solid(self.dark,x1+.05,x1+.24,11.5,121.9,z1+.15,z2-.15)
        self.roofline(p,123,.2,True)


class Norwich(Tower):
    def build(self):
        self.foundation();self.stone.base_color=[.79,.56,.36,1];self.trim.base_color=[.82,.70,.52,1];self.glass.base_color=[.17,.32,.38,1]
        brick=mat('mat_stone_travertine_warm',(.49,.31,.24),metallic=.025,roughness=.84);self.brick=brick
        self.shell(self.podium,.12,10,3,2.7,.7,self.stone,self.conc,.26)
        p=self.podium
        self.shell(p,10,113.8,29,2.55,.53,self.stone,self.stone,.36,'classic')
        # The prominent sandstone/brown stepped arms and white stripe on
        # the actual irregular plan. Solid brick wall strips stand proud.
        x1,z1,x2,z2=p.bounds
        for x in [x1+.6,x2-.5]:
            self.solid(self.brick,x-.12,x+.12,10,113.8,-6,6.1)
            for y in np.arange(12,113.8,6.9):
                self.solid(self.trim,x-.17,x+.17,y,y+.24,-6,6.1)
        self.vertical_piers(p,10,113.8,2.55,.37,.23,self.stone,1)
        self.crown(p,113.8,115,self.trim)
        self.crown(p.buffer(-1.2,join_style='mitre'),115,117,self.brick)
        self.roofline(p,115,.2,True)


CLASSES={4:ChifleyNorth,13:Aurora,45:GovernorMac,137:ChifleySouth,26:AustraliaSquare,63:MetCentre,64:Brookfield,66:OneBligh,79:BlighChambers,101:Norwich}

def main(slugs):
    for slug in slugs:
        raw=RAW_ROOT/slug
        out=ROOT/slug
        reg=out/'landmarks/registry.json'
        payload=load(reg)
        g=RasterGrid(load(raw/'raster/ground.json'));f=features(slug)
        for info in payload['landmarks']:
            b=CLASSES[info['tallBuildingRank']](info,f,g)
            b.build();b.publish()
        reg.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--slug',choices=SLUGS,action='append')
    a=p.parse_args();main(a.slug or SLUGS)
