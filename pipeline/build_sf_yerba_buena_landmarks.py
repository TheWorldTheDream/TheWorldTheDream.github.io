#!/usr/bin/env python3
"""Photo-audited Yerba Buena towers. Exact GIS podiums and mapped tower parts;
individual upper massing, façade protrusions and rooftop geometry from evidence.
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

OUT=REPO_ROOT/'north-america/united-states/california/san-francisco/yerba-buena'
RAW=REPO_ROOT/'raw-sources/san-francisco/yerba-buena'
REG=OUT/'landmarks/registry.json'

def load(p):return json.loads(p.read_text())
def features():
    with zipfile.ZipFile(RAW/'osm/yerba-buena.zip') as z:
        fs=json.loads(z.read(next(n for n in z.namelist() if n.endswith('/building.geojson'))))['features']
    fs+=load(RAW/'osm/building-parts.geojson')['features']
    return {f['properties']['uid']:f for f in fs}

def mat(id,c,**kw):return MeshBuilder(id,base_color=(*c,1),**kw)

class Tower:
    def __init__(self,item,f,g):
        self.item=item;self.f=f;self.g=g;self.enu=LocalENU(item['lon'],item['lat']);self.base=round(g.sample(item['lon'],item['lat']),3);self.angle=math.radians(45)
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
        p=rotate(scale(translate(p,-self.enu.lon0,-self.enu.lat0),xfact=self.enu.m_per_lon,yfact=-self.enu.m_per_lat,origin=(0,0)),-45,origin=(0,0))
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
    def shell(self,p,lo,hi,n,sp=2.6,glass_ratio=.68,frame=None,body=None,width=.12,style='grid',glass=None,taperX=0):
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
                            frame.add_tube(v(t0,y,.14),v(t0,y+step,.14),min(.13,width*.30),4)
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
            self.slab(self.roof,cap,hi-.24,hi)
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
        print(self.item['id'],write_glb(OUT/self.item['file'],builders,self.item['nameEn']),flush=True)

class Mission706(Tower):
    def build(self):
        self.foundation();self.stone.base_color=[.79,.80,.78,1];self.glass.base_color=[.24,.45,.58,1]
        self.shell(self.podium,.12,13.5,3,3.2,.79,self.dark,self.conc,.22,'glass')
        # Low podium with actual diamond-shaped angled structural screen.
        for p in shapely.get_parts(self.podium):
            for a,b in zip(p.exterior.coords,list(p.exterior.coords)[1:]):
                a,b=np.array(a),np.array(b);d=b-a;l=np.linalg.norm(d);n=max(1,round(l/3));o=np.array([-d[1],d[0]])/l*.14
                for j in range(n):
                    A=a+d*j/n+o;B=a+d*(j+1)/n+o;C=(A+B)/2
                    for y in (2.9,7.9):
                        self.silver.add_tube((A[0],y,A[1]),(C[0],y+3.7,C[1]),.11,4)
                        self.silver.add_tube((C[0],y+3.7,C[1]),(B[0],y,B[1]),.11,4)
        # Offset blue glazed vertical slot and staggered pale fins visible on two sides.
        p=self.podium.buffer(-.85,join_style='mitre')
        self.shell(p,13.5,151.9,39,2.4,.89,self.trim,self.glass2,.2,'patchwork')
        self.vertical_piers(p,13.5,151.9,2.4,.57,.39,self.trim,2)
        self.vertical_piers(p,13.5,92.5,4.8,.36,.40,self.trim,3)
        for edge,a in enumerate([(-18.4,-7.8),(17.2,17.2),(17.2,-17.7)]):
            self.solid(self.glass2,a[0]-.55,a[0]+.15,14,151.9,a[1]-.6,a[1]+.6)
        self.crown(p,151.9,153.8,self.dark)
        self.crown(p.buffer(-2.4),153.8,155.5,self.roof)

class StRegis(Tower):
    def build(self):
        self.foundation();self.glass.base_color=[.24,.48,.50,1];self.conc.base_color=[.75,.75,.73,1]
        self.shell(self.podium,.12,15.4,3,3.3,.66,self.trim,self.stone,.28)
        self.shell(self.tower,15.4,143.3,38,2.75,.71,self.silver,self.conc,.20,'patchwork')
        x1,z1,x2,z2=self.tower.bounds
        # Aquamarine projecting glazed strips and corner-set balconies.
        for x in (x1+.9,x2-1.0):
            self.solid(self.glass2,x-.38,x+.38,15.4,143.3,z1-.32,z1+.2)
            self.solid(self.glass2,x-.38,x+.38,15.4,143.3,z2-.2,z2+.32)
        self.crown(self.tower,143.3,144.2,self.dark)
        self.shell(self.tower.buffer(-1.6),144.2,147.5,1,2.5,.80,self.silver,self.conc,.11,'glass')

class Marriott(Tower):
    def canopy(self,x1,x2,z1,z2,y,rise,axis='x'):
        # Curved glass barrel, with real ribs and longitudinal joints.
        count=20;row=12
        def p(t,u):
            span=(x2-x1 if axis=='x' else z2-z1)
            offset=span*(.5-.5*math.cos(t*math.pi));h=rise*math.sin(t*math.pi)
            return (x1+offset,y+h,z1+(z2-z1)*u) if axis=='x' else (x1+(x2-x1)*u,y+h,z1+offset)
        for i in range(count):
            for j in range(row):
                a,b,c,d=p(i/count,j/row),p((i+1)/count,j/row),p((i+1)/count,(j+1)/row),p(i/count,(j+1)/row)
                self.glass.add_quad(a,b,c,d)
                if j%2==0:self.silver.add_tube(a,b,.055,4)
                if i%2==0:self.dark.add_tube(a,d,.065,4)
        for u in (0,1):
            for i in range(count):
                a,b=p(i/count,u),p((i+1)/count,u);base1=(a[0],y,a[2]);base2=(b[0],y,b[2])
                self.glass.add_quad(base1,base2,b,a)
    def build(self):
        self.foundation();self.glass.base_color=[.33,.49,.55,1];self.stone.base_color=[.73,.65,.56,1]
        self.shell(self.podium,.12,23.,5,4.0,.50,self.stone,self.conc,.28,'classic')
        # Real setback wedding-cake tower footprint from independently mapped part.
        self.shell(self.tower,23.,52.,9,3.4,.55,self.stone,self.conc,.34,'classic')
        main=self.tower.intersection(box(-21,-35,47,23))
        self.shell(main,52.,86.,10,3.0,.53,self.stone,self.conc,.27,'classic')
        upper=main.intersection(box(-14,-31,30,18))
        self.shell(upper,86.,117.9,10,2.9,.53,self.stone,self.conc,.30,'classic')
        self.vertical_piers(upper,86,117.9,2.9,.70,.38,self.stone,2)
        self.vertical_piers(main,52,86,3,.65,.32,self.stone,2)
        # Signature rounded projecting glass 'jukebox' crown and shoulder arches.
        self.canopy(-12,28,-30,17,117.9,15.0,'x')
        for x1,x2,z1,z2,y,h in [(-21,-9,-22,-5,86,9),(30,46,-15,8,86,9),(-12,5,18,24,86,7)]:
            self.canopy(x1,x2,z1,z2,y,h,'x')
        self.crown(upper.buffer(-3),117.4,117.9,self.dark)
        for x in (-11,27):
            self.solid(self.stone,x-1,x+1,87,121,-30.5,-29.5)

class PacBell(Tower):
    def build(self):
        self.foundation();self.stone.base_color=[.87,.85,.79,1];self.trim.base_color=[.94,.91,.81,1]
        self.shell(self.podium,.12,14.0,3,3.5,.67,self.trim,self.stone,.38,'classic')
        self.shell(self.tower,14,97.5,18,2.7,.72,self.trim,self.stone,.50,'classic')
        self.vertical_piers(self.tower,14.1,97.5,2.7,.55,.43,self.trim,1)
        # Historic neo-Gothic / Art Deco crown rises with actual setbacks and vertical ribs.
        core=self.tower.intersection(box(-21,-16.6,27.7,9))
        self.shell(core,97.5,111.0,3,2.3,.69,self.trim,self.stone,.51,'classic')
        self.vertical_piers(core,97.5,111,2.3,.58,.38,self.trim,1)
        p=core.buffer(-2.4,join_style='mitre')
        self.shell(p,111,120.4,2,2.1,.65,self.trim,self.stone,.48,'classic')
        self.vertical_piers(p,111,120.4,2.1,.42,.29,self.trim,1)
        self.crown(p,120.4,121.2,self.stone)
        cx,cz=p.centroid.coords[0]
        for y,w,d in [(121.2,6.7,5.4),(124.8,5.0,4.3),(128.0,2.9,2.7)]:
            self.solid(self.trim,cx-w/2,cx+w/2,y,y+2.2,cz-d/2,cz+d/2)
            for q in (-1,1):
                self.trim.add_tube((cx+q*w/2,y+1.3,cz),(cx+q*w/2,y+3.0,cz),.28,6)
        self.silver.add_tube((cx,130.1,cz),(cx,132.7,cz),.08,6)
        # Projecting upper crown finials on the corners and roof parapet.
        for part in shapely.get_parts(p):
            for x,z in list(part.exterior.coords)[::2]:
                self.trim.add_cylinder(x,120.6,z,.30,.035,2.5,6)
                self.white.add_tube((x,120.35,z),(x,120.55,z),.08,4)

class Natoma(Tower):
    def build(self):
        self.foundation();self.glass.base_color=[.20,.37,.49,1];self.dark.base_color=[.24,.25,.31,1]
        self.shell(self.podium,.12,26,5,3.0,.82,self.dark,self.dark,.25,'glass')
        # Actual sloping north/south combined dark volumes and terraces, preserve parcel at base.
        p=self.podium.intersection(box(-23.5,-34,25.5,31))
        self.shell(p,26,46,4,2.6,.84,self.dark,self.dark,.22,'patchwork');self.rails(p,46)
        a=p.intersection(box(-23.5,-33,25,10))
        b=p.intersection(box(-23.5,10,24.5,31))
        self.shell(b,46,77,6,2.4,.85,self.dark,self.dark,.19,'patchwork');self.rails(b,77)
        self.shell(a,46,80,7,2.4,.87,self.dark,self.dark,.19,'patchwork',taperX=.065)
        a2=scale(a,xfact=.935,yfact=1,origin='centroid')
        self.shell(a2,80,109,5,2.4,.87,self.dark,self.dark,.19,'patchwork',taperX=.04)
        t=scale(a2,xfact=.96,yfact=1,origin='centroid').buffer(-.75,join_style='mitre')
        self.shell(t,109,130.5,4,2.3,.86,self.dark,self.dark,.19,'patchwork')
        self.crown(t,130.5,132.6,self.dark)
        for q in (a,b):
            self.roofline(q,46.0,.2,True)
        self.roofline(t,130.5,.2,True)

class Paramount(Tower):
    def build(self):
        self.foundation();self.stone.base_color=[.77,.77,.74,1];self.glass.base_color=[.27,.38,.46,1]
        self.shell(self.podium,.12,14.6,4,3.0,.62,self.conc,self.stone,.23)
        # Main mapped slender central residential slab.
        self.shell(self.tower,14.6,121.5,34,3.15,.70,self.conc,self.conc,.25,'balcony')
        # Real two side shoulders with lower roofs facing Yerba Buena.
        x1,z1,x2,z2=self.tower.bounds
        for xlo,xhi in [(x1-8,x1+.5),(x2-.5,x2+7.5)]:
            wing=self.podium.intersection(box(xlo,z1+5,xhi,z2-5))
            self.shell(wing,14.6,99.6,27,3.45,.62,self.conc,self.conc,.25,'balcony')
            self.roofline(wing,99.6,.26)
        self.crown(self.tower.buffer(.8,join_style='mitre'),121.5,122.3,self.trim)
        upper=self.tower.buffer(-1.0,join_style='mitre')
        self.shell(upper,122.3,126.7,1,2.3,.77,self.silver,self.conc,.15)
        self.crown(upper.buffer(.6,join_style='mitre'),126.7,127.4,self.trim)

class FourSeasons(Tower):
    def build(self):
        self.foundation();self.glass.base_color=[.24,.43,.49,1];self.conc.base_color=[.74,.77,.76,1]
        self.shell(self.podium,.12,25.5,6,3.5,.75,self.conc,self.stone,.25)
        # Exact L-like and angled tower footprint, a shallow projecting glazed vertical shaft.
        self.shell(self.tower,25.5,116.3,31,2.55,.74,self.silver,self.conc,.16,'patchwork')
        x1,z1,x2,z2=self.tower.bounds
        self.solid(self.glass2,-18.4,-15.8,25.5,116.3,z2-.1,z2+.38)
        self.solid(self.trim,-18.6,-18.35,25.5,116.3,z2-.1,z2+.5)
        self.crown(self.tower,116.3,117.1,self.trim)
        self.shell(self.tower.buffer(-1.6,join_style='mitre'),117.1,120.7,1,2.55,.66,self.silver,self.conc,.15)
        self.crown(self.tower.buffer(-1.6,join_style='mitre'),120.7,121.3,self.roof)

class Hyatt(Tower):
    def build(self):
        self.foundation();self.stone.base_color=[.75,.63,.57,1];self.trim.base_color=[.81,.72,.66,1];self.glass.base_color=[.29,.36,.39,1]
        self.shell(self.podium,.12,16.0,4,2.8,.49,self.stone,self.stone,.33,'classic')
        # Long pink-beige diagonal slab with punched window stacks; mapped polygon.
        self.shell(self.tower,16.0,109.5,29,2.6,.50,self.stone,self.stone,.43,'classic')
        p=self.tower.buffer(-1.3,join_style='mitre')
        self.crown(p,109.5,111.3,self.stone)
        center=p.centroid
        self.solid(self.trim,center.x-4,center.x+4,111.3,114,center.y-4,center.y+4)
        self.roofline(p,111.3,.15,True)

class InterContinental(Tower):
    def build(self):
        self.foundation();self.glass.base_color=[.19,.43,.53,1];self.glass2.base_color=[.16,.38,.46,1]
        self.shell(self.podium,.12,21.3,4,3.7,.83,self.silver,self.dark,.22,'glass')
        # Blue-green glass tower with narrow white full-height vertical fins and rounded west corner.
        self.shell(self.tower,21.3,100.5,27,2.48,.86,self.silver,self.dark,.19,'glass')
        for p in shapely.get_parts(self.tower):
            for a,b in zip(p.exterior.coords,list(p.exterior.coords)[1:]):
                a,b=np.array(a),np.array(b);d=b-a;l=np.linalg.norm(d)
                if l<1:continue
                outward=np.array([-d[1],d[0]])/l*.35
                for j in np.linspace(0,1,max(2,round(l/5.1)+1)):
                    c=a+d*j+outward
                    self.silver.add_tube((c[0],21.3,c[1]),(c[0],102.8,c[1]),.18,5)
        self.crown(self.tower,100.5,101,self.silver)
        self.crown(self.tower.buffer(-1.0,join_style='mitre'),101,103.6,self.roof)
        self.roofline(self.tower,101,.2,True)

CLASSES={23:Mission706,30:StRegis,38:Marriott,39:PacBell,42:Natoma,49:Paramount,63:FourSeasons,71:Hyatt,92:InterContinental}

def main():
    g=RasterGrid(load(RAW/'raster/ground.json'));f=features();r=load(REG)
    for i in r['landmarks']:
        model=CLASSES[i['tallBuildingRank']](i,f,g);model.build();model.publish()
    REG.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
