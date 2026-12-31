#!/usr/bin/env python3
"""Distinct Circular Quay buildings in local Y-up metres.

The Opera House shell patches share the documented 246 ft sphere radius.
Plan, height, and photo evidence are in the architectural ledgers.
All original geometry and shared PBR materials; no photographic textures.
"""
from __future__ import annotations
import json
import math
import zipfile
from pathlib import Path
import numpy as np
import shapely
from shapely.geometry import shape
from shapely.geometry.polygon import orient
from shapely.affinity import translate,scale,rotate
from gltf_util import MeshBuilder,REPO_ROOT,write_glb
from build_region import RasterGrid,LocalENU

OUT=REPO_ROOT/'oceania/australia/new-south-wales/sydney/circular-quay-east'
RAW=REPO_ROOT/'raw-sources/sydney/circular-quay-east'
REGISTRY=OUT/'landmarks/registry.json'


def load_features():
    with zipfile.ZipFile(RAW/'osm/circular-quay-east.zip') as z:
        f=json.loads(z.read(next(n for n in z.namelist() if n.endswith('/building.geojson'))))['features']
    return {int(a['properties']['osm_id']):a for a in f if 'osm_id' in a['properties']}


def material(name,color,**kwargs):
    return MeshBuilder(name,base_color=(*color,1),**kwargs)


class Site:
    def __init__(self,entry,raster,features):
        self.info=entry;self.ground=raster;self.features=features
        self.axis=math.radians(entry['modelAxisDeg']);self.enu=LocalENU(entry['lon'],entry['lat'])
        self.base=round(raster.sample(entry['lon'],entry['lat']),3)
        self.stone=material('mat_stone_travertine_warm',(.87,.83,.73),metallic=.035)
        self.trim=material('mat_stone_travertine_warm',(.95,.90,.79),metallic=.035)
        self.gray=material('mat_stone_granite_plaza',(.75,.71,.65),metallic=.035)
        self.conc=material('mat_concrete_architectural',(.77,.74,.68),metallic=.025)
        self.roof=material('mat_metal_anodized_silver',(.28,.31,.34),metallic=.24,roughness=.72)
        self.silver=material('mat_metal_anodized_silver',(.79,.83,.83),metallic=.32,roughness=.6)
        self.dark=material('mat_metal_anodized_silver',(.18,.22,.23),metallic=.27,roughness=.66)
        self.glass=material('mat_glass_clear_structural',(.33,.54,.61),emissive=(.08,.12,.15),double_sided=True)
        self.warm=material('mat_led_accent_secondary',(1,.89,.60),emissive=(1,.7,.24))
        self.white=material('mat_led_accent_primary',(.9,.92,.86),emissive=(.85,.91,.82))
        self.tiles=material('mat_shell_ptfe_perforated',(.99,.97,.90),metallic=.02,roughness=.72)
        self.seam=material('mat_concrete_architectural',(.84,.83,.77),metallic=.02,roughness=.85)
        self.redroof=material('mat_metal_champagne_bronze',(.50,.22,.15),metallic=.25,roughness=.75)

    def plan(self,id):
        p=shape(self.features[id]['geometry'])
        return rotate(scale(translate(p,-self.enu.lon0,-self.enu.lat0),xfact=self.enu.m_per_lon,
                            yfact=-self.enu.m_per_lat,origin=(0,0)),-math.degrees(self.axis),origin=(0,0))

    def grade(self,x,z):
        lon=self.enu.lon0+(math.cos(self.axis)*x-math.sin(self.axis)*z)/self.enu.m_per_lon
        lat=self.enu.lat0-(math.sin(self.axis)*x+math.cos(self.axis)*z)/self.enu.m_per_lat
        return self.ground.sample(lon,lat)-self.base

    def box(self,m,x1,x2,y1,y2,z1,z2,yaw=0):
        if x2-x1>1e-4 and y2-y1>1e-4 and z2-z1>1e-4:
            m.add_box((x1+x2)/2,(y1+y2)/2,(z1+z2)/2,x2-x1,y2-y1,z2-z1,yaw=yaw,cap_bottom=True)

    def slab(self,m,poly,bottom,top):
        for p in shapely.get_parts(poly):
            p=orient(p,sign=-1.0)
            for border in (p.exterior,*p.interiors):
                coords=list(border.coords)
                for a,b in zip(coords,coords[1:]):
                    m.add_quad((a[0],bottom,a[1]),(b[0],bottom,b[1]),(b[0],top,b[1]),(a[0],top,a[1]))
            for tr in shapely.get_parts(shapely.constrained_delaunay_triangles(p)):
                xy=list(tr.exterior.coords)[:3]
                signed=sum(xy[i][0]*xy[(i+1)%3][1]-xy[(i+1)%3][0]*xy[i][1] for i in range(3))
                if signed>0:xy.reverse()
                for y,inds in [(top,[0,1,2]),(bottom,[0,2,1])]:
                    pts=np.array([(x,y,z) for x,z in xy])
                    m.add_mesh(pts,np.array(inds),uv=pts[:,[0,2]]/4)

    def foundation(self,poly,top=.05):
        grade=min(self.grade(x,z) for x,z in shapely.get_coordinates(poly))
        self.slab(self.gray,poly,min(-2.8,grade-2.8),top)

    def facade(self,side,a,b,fixed):
        return Facade(self,side,a,b,fixed)

    def rail(self,x1,z1,x2,z2,y,count=None):
        n=count or max(1,round(math.hypot(x2-x1,z2-z1)/2))
        for t in np.linspace(0,1,n+1):
            x=x1+(x2-x1)*t;z=z1+(z2-z1)*t
            self.dark.add_tube((x,y,z),(x,y+1.1,z),.043,6)
        for h in (.55,1.1):
            self.dark.add_tube((x1,y+h,z1),(x2,y+h,z2),.043,6)

    def hip(self,x1,x2,z1,z2,y,h,material=None):
        mat=material or self.roof
        off=min((x2-x1)/2,(z2-z1)/2)
        cx,cz=(x1+x2)/2,(z1+z2)/2
        if x2-x1>=z2-z1:
            pts=[(x1,y,z1),(x2,y,z1),(x2,y,z2),(x1,y,z2)]
            top=[(x1+off,y+h,cz),(x2-off,y+h,cz),(x2-off,y+h,cz),(x1+off,y+h,cz)]
        else:
            pts=[(x1,y,z1),(x2,y,z1),(x2,y,z2),(x1,y,z2)]
            top=[(cx,y+h,z1+off),(cx,y+h,z1+off),(cx,y+h,z2-off),(cx,y+h,z2-off)]
        for i in range(4):
            a,b=pts[i],pts[(i+1)%4]; c,d=top[(i+1)%4],top[i]
            if c==d:mat.add_mesh(np.array([b,a,d]),np.array([0,1,2]))
            else:mat.add_quad(b,a,d,c)

    def publish(self):
        mat=np.array([[math.cos(self.axis),0,-math.sin(self.axis)],[0,1,0],
                      [math.sin(self.axis),0,math.cos(self.axis)]],dtype=np.float32)
        builders=[a for a in vars(self).values() if isinstance(a,MeshBuilder) and a.vertex_count]
        for b in builders:
            b.positions=[p@mat.T for p in b.positions]
            b.normals=[n@mat.T for n in b.normals]
        self.info['baseAltM']=self.base
        self.info['heightM']=round(max(float(p[:,1].max()) for b in builders for p in b.positions),3)
        pts=np.concatenate([p for b in builders for p in b.positions])
        self.info['extentRadiusM']=round(float(np.max(np.hypot(pts[:,0],pts[:,2])))+5,2)
        print(self.info['id'],self.base,self.info['heightM'],write_glb(OUT/self.info['file'],builders,self.info['nameEn']),flush=True)


class Facade:
    """Physically recessed masonry windows and continuous same-profile trim."""
    def __init__(self,s,side,a,b,fixed):
        self.s=s;self.side=side;self.a=a;self.b=b;self.fixed=fixed
        self.along=side in ('north','south')
        self.sign=-1 if side in ('north','west') else 1

    def p(self,u,y,depth=0):
        f=self.fixed+self.sign*depth
        return (u,y,f) if self.along else (f,y,u)

    def inset(self,m,a,b,y0,y1,d0,d1):
        x1,x2=sorted([self.fixed+d0*self.sign,self.fixed+d1*self.sign])
        if self.along:self.s.box(m,a,b,y0,y1,x1,x2)
        else:self.s.box(m,x1,x2,y0,y1,a,b)

    def band(self,y,h=.18,depth=.19):
        self.inset(self.s.trim,self.a,self.b,y,y+h,-.15,depth)

    def window(self,a,b,y0,y1,arch=None):
        s=self.s;w=b-a;center=(a+b)/2
        self.inset(s.glass,a+.03,b-.03,y0,y1,-.48,-.39)
        for x in [a,b]:
            self.inset(s.trim,x-.085,x+.085,y0,y1,-.25,.09)
        for x in np.linspace(a,b,5)[1:-1]:
            self.inset(s.dark,x-.021,x+.021,y0,y1,-.37,-.29)
        for y in [y0,y0+(y1-y0)*.52,y1]:
            self.inset(s.dark,a,b,y-.035,y+.035,-.37,-.27)
        self.inset(s.trim,a-.11,b+.11,y0-.14,y0+.015,-.28,.17)
        self.inset(s.trim,a-.10,b+.10,y1,y1+.13,-.18,.15)
        if arch:
            rad=w/2
            # An arch ring above the rectangular window; a pointed Gothic
            # arch has a taller curve, with the glass recessed inside.
            pts=[]
            for t in np.linspace(0,math.pi,9):
                x=center+rad*math.cos(t);y=y1+rad*arch*math.sin(t)
                pts.append((x,y))
            for (x,y),(u,v) in zip(pts,pts[1:]):
                s.dark.add_tube(self.p(x,y,-.35),self.p(u,v,-.35),.032,4)
                s.trim.add_tube(self.p(x,y,.09),self.p(u,v,.09),.075,4)
                s.glass.add_mesh(np.array([self.p(center,y1,-.43),self.p(x,y,-.43),self.p(u,v,-.43)]),np.array([0,1,2] if self.sign>0 else [0,2,1]))

    def row(self,y0,y1,count,win_fraction=.46,arch=None):
        span=(self.b-self.a)/count;height=y1-y0
        lo=y0+.23*height; hi=y1-.16*height
        if arch:hi-=min(span*win_fraction*.5*arch,height*.28)
        self.inset(self.s.stone,self.a,self.b,y0,lo,-.65,0)
        self.inset(self.s.stone,self.a,self.b,hi if not arch else hi+min(span*win_fraction*.5*arch,height*.28),y1,-.65,0)
        for i in range(count):
            mid=self.a+(i+.5)*span;r=span*win_fraction/2
            a,b=mid-r,mid+r
            self.inset(self.s.stone,self.a+i*span,a,lo,y1,-.65,0)
            self.inset(self.s.stone,b,self.a+(i+1)*span,lo,y1,-.65,0)
            self.window(a,b,lo,hi,arch)
        self.band(y0,.14,.10)
        # Lightly raised ashlar joints in the masonry strips.
        for y in np.arange(y0+.18,y1-.14,.42):
            for i in range(count+1):
                x=self.a+i*span; d=span*.18
                self.inset(self.s.trim,max(self.a,x-d),min(self.b,x+d),y,y+.024,.005,.03)

    def column(self,u,y0,y1,d=.18,r=.33,fluted=True):
        s=self.s;x,_,z=self.p(u,0,d)
        self.inset(s.gray,u-r*1.65,u+r*1.65,y0,y0+.22,d-r*1.65,d+r*1.65)
        s.trim.add_cylinder(x,y0+.20,z,r*1.28,r,.25,18)
        s.stone.add_cylinder(x,y0+.45,z,r,r*.85,y1-y0-.92,24)
        if fluted:
            for t in np.arange(0,2*math.pi,2*math.pi/10):
                s.trim.add_tube((x+r*math.cos(t),y0+.46,z+r*math.sin(t)),
                    (x+r*.85*math.cos(t),y1-.48,z+r*.85*math.sin(t)),.022,5)
        s.trim.add_cylinder(x,y1-.46,z,r*.86,r*1.28,.27,20)
        self.inset(s.trim,u-r*1.45,u+r*1.45,y1-.20,y1,d-r*1.45,d+r*1.45)

    def crenellation(self,y,h=.76):
        self.band(y-.22,.28,.20)
        n=max(1,round((self.b-self.a)/1.5))
        for a,b in zip(np.linspace(self.a,self.b,n+1)[:-1],np.linspace(self.a,self.b,n+1)[1:]):
            self.inset(self.s.stone,a,a+(b-a)*.57,y,y+h,-.38,.16)
            self.inset(self.s.trim,a-.03,a+(b-a)*.57+.03,y+h-.08,y+h+.06,-.41,.20)


class Opera(Site):
    RADIUS=246*.3048

    @staticmethod
    def arc(a,b,c,r,t):
        x=(a-c)/r;y=(b-c)/r
        angle=math.acos(float(np.clip(x@y,-1,1)))
        if angle<1e-8:return a.copy()
        return c+r*(x*math.sin((1-t)*angle)+y*math.sin(t*angle))/math.sin(angle)

    def sail(self,cx,zanchor,ybase,height,length,width,front_offset=4,direction=-1):
        """Paired spherical strips. Both side shells have radius 74.98 m.

        The central edge is the sphere's intersection with the symmetry plane;
        closing each front opening with recessed glass leaves thick concrete
        arches and exposed radial ribs. Small shells reverse toward the stairs.
        """
        R=self.RADIUS
        B=np.array([0.,0.,0.]);P=np.array([0.,height,-length]);E=np.array([width,2.3,-length-front_offset])
        A=np.array([P,E]);circ=A.T@np.linalg.solve(A@A.T,np.array([P@P,E@E])/2)
        n=np.cross(P,E);n/=np.linalg.norm(n)
        C=circ+n*math.sqrt(R*R-circ@circ)
        if C[0]>0:C=circ-n*math.sqrt(R*R-circ@circ)
        Cplane=C.copy();Cplane[0]=0
        radplane=math.sqrt(R*R-C[0]*C[0])
        # Centerline and outer edge both lie on the shell sphere.
        def section(t,u):
            a=self.arc(B,P,Cplane,radplane,t)
            b=self.arc(B,E,C,R,t)
            return self.arc(a,b,C,R,u)
        def map_pt(p,side=1):
            return np.array([cx+side*p[0],ybase+p[1],zanchor-direction*p[2]])
        def norm(p,side):
            n=(p-C)/R
            return np.array([side*n[0],n[1],-direction*n[2]])
        rows=27;cols=16;thickness=.52
        for side in (-1,1):
            verts=[];norms=[];uv=[]
            # Every row has a unique first apex vertex, avoiding degenerate triangles.
            for i in range(1,rows+1):
                t=i/rows
                for j in range(cols+1):
                    u=j/cols;p=section(t,u)
                    verts.append(map_pt(p,side));norms.append(norm(p,side));uv.append([u*width/1.15,t*length/1.15])
            verts.insert(0,map_pt(B,side));norms.insert(0,norm(B,side));uv.insert(0,[0,0])
            idx=[]
            for j in range(cols):idx.extend([0,1+j,2+j])
            for i in range(rows-1):
                for j in range(cols):
                    a=1+i*(cols+1)+j;b=a+1;c=a+cols+1;d=c+1
                    idx.extend([a,c,d,a,d,b])
            V=np.array(verts);N=np.array(norms);I=np.array(idx).reshape(-1,3)
            # Winding independently checked for mirrored and reversed shells.
            a,b,c=V[I[0]]
            if np.dot(np.cross(b-a,c-a),N[I[0][0]])<0:I=I[:,::-1]
            self.tiles.add_mesh(V,I.reshape(-1),nor=N,uv=np.array(uv))
            self.conc.add_mesh(V-N*thickness,I[:,::-1].reshape(-1),nor=-N,uv=np.array(uv))
            # Thick exposed edges at the glazed opening and lower rim.
            for path in ([section(1,u) for u in np.linspace(0,1,cols+1)],
                         [section(t,1) for t in np.linspace(0,1,rows+1)]):
                for a,b in zip(path,path[1:]):
                    va=map_pt(a,side);vb=map_pt(b,side)
                    ia=va-norm(a,side)*thickness;ib=vb-norm(b,side)*thickness
                    self.trim.add_quad(va,vb,ib,ia)
            # Tile chevron panel seams, approximating panel scale rather
            # than the individual 120 mm glazed tiles.
            for u in np.linspace(.12,.9,6):
                pts=[map_pt(section(t,u),side)+norm(section(t,u),side)*.017 for t in np.linspace(.14,.99,15)]
                self.seam.add_polyline_tube(pts,.025,4)
                # Real inward radial concrete ribs under the spherical skin.
                ribs=[map_pt(section(t,u),side)-norm(section(t,u),side)*.65 for t in np.linspace(.08,.99,20)]
                self.conc.add_polyline_tube(ribs,.18,6)
            # Glazed northern wall follows the actual curved roof edge.
            # Set frames inward by 0.72m relative to the curved edge.
            edge=[map_pt(section(1,u),side) for u in np.linspace(0,1,19)]
            interior=[]
            for p in edge:
                q=p.copy();q[2]-=direction*.8;interior.append(q)
            # Closing face with vertical mullions and two horizontal rails.
            def foot(p):return np.array([p[0],ybase+.20,zanchor+direction*(length+front_offset-.4)])
            for a,b in zip(interior,interior[1:]):
                aa=foot(a);bb=foot(b)
                self.glass.add_quad(aa,bb,b,a)
                self.dark.add_tube(aa,a,.075,7)
                for f in (.37,.72):
                    self.dark.add_tube(aa+(a-aa)*f,bb+(b-bb)*f,.063,6)
            self.trim.add_polyline_tube([map_pt(section(1,u),side) for u in np.linspace(0,1,32)],.21,8)
            for u in np.linspace(.10,.95,8):
                point=map_pt(section(1,u),side)
                self.warm.add_tube((point[0],ybase+.22,point[2]-.20*direction),(point[0],ybase+.31,point[2]-.20*direction),.11,8)
        # Thick foundational shoe and a true inward ridge edge.
        self.conc.add_cylinder(cx,ybase-.36,zanchor,1.7,.75,.84,24)
        for x in [cx-width,cx+width]:
            self.conc.add_cylinder(x,ybase,zanchor+direction*(length+front_offset),.55,.42,2.3,12)

    def build(self):
        poly=self.plan(9596872)
        self.gray.base_color=[.59,.48,.42,1]
        self.conc.base_color=[.80,.73,.66,1]
        self.glass.base_color=[.20,.34,.33,1]
        self.foundation(poly,.25)
        # Actual irregular granite podium and granite-faced levels.
        self.slab(self.gray,poly,.23,3.6)
        low=poly.buffer(-1.65,join_style='mitre')
        self.slab(self.conc,low,3.6,5.6)
        next_plan=poly.intersection(shapely.box(-60,-87,57,54))
        self.slab(self.gray,next_plan,5.6,10.6)
        upper=next_plan.buffer(-2.0,join_style='mitre')
        self.slab(self.conc,upper,10.6,11.7)
        # Broad southern monumental stairs. Follow the exact mapped front
        # apron, leaving the small restaurant roof ahead of the two halls.
        for k in range(37):
            top=(k+1)*11.7/37
            z2=83.8-k*.83;z1=z2-.83
            self.box(self.gray,-46.2,39.5,0,top,z1,z2)
            self.box(self.trim,-46.18,39.48,top-.065,top+.025,z2-.14,z2)
        for x in (-43,-16,12,36):
            for a in range(0,35,5):
                z=83.8-a*.83;y=(a+1)*11.7/37
                self.dark.add_tube((x,y,z),(x,y+1.05,z),.045,6)
            self.dark.add_tube((x,.32+1.05,83.8),(x,11.56+1.05,53.9),.055,8)
        # Lower podium's genuine recessed dark horizontal glass openings.
        for side,fixed,a,b in [('west',-46,-22,50),('east',49,-22,48),('north',-79,-40,-13)]:
            facade=self.facade(side,a,b,fixed)
            for y0,y1 in [(3.9,5.4),(7.4,10.1)]:
                facade.row(y0,y1,max(3,round((b-a)/4.5)),.68)
        # Concert Hall west, Joan Sutherland Theatre east. The two staggered
        # groups each have progressively larger roofs, with reverse sails
        # toward the forecourt and smaller independent restaurant shell.
        for cx,off,scale_fac in [(-24.0,0,1.0),(23.0,11,.82)]:
            for za,h,l,w in [(-33,25,32,18),(-11,36,39,23),(13,55.0,43,27)]:
                self.sail(cx,za+off,11.7,h*scale_fac,l*scale_fac,w*scale_fac,4,direction=-1)
            self.sail(cx,22+off,11.7,24*scale_fac,25*scale_fac,22*scale_fac,2,direction=1)
        self.sail(31.5,44.0,9.8,11.8,15.0,12.0,2,direction=-1)
        self.sail(31.5,44.0,9.8,10.5,14.5,11.0,2,direction=1)
        # Accessible broadwalk perimeter lamps and separate guardrails.
        for x,zlist in [(-47,range(-18,50,7)),(49,range(-18,44,7))]:
            for z in zlist:
                self.dark.add_cylinder(x,2.9,z,.07,.06,2.6,12)
                self.warm.add_cylinder(x,5.34,z,.20,.20,.14,12)
        self.rail(-47,-19,-47,49,3.6)
        self.rail(49,-19,49,49,3.6)
        self.publish()


class Customs(Site):
    def build(self):
        poly=self.plan(351374509);self.foundation(poly)
        # Five-storey masonry shell and six-storey internal renovated atrium.
        # The front wings project on either side of the recessed central facade.
        for x1,x2,z1,z2 in [(-22.4,-13.6,-20.7,19.15),(-13.6,13.6,-18.3,19.45),(13.6,21.9,-21.25,19.75)]:
            self.box(self.conc,x1+.65,x2-.65,.15,23.0,z1+.65,z2-.65)
        for a,b,z in [(-22.4,-13.6,-20.7),(-13.6,13.6,-18.3),(13.6,21.9,-21.25)]:
            f=self.facade('north',a,b,z)
            n=2 if b-a<10 else 7
            for y0,y1,arch in [(.45,5.3,.75),(5.3,10.3,None),(10.3,14.9,None),(14.9,19.1,None),(19.1,23.0,None)]:
                f.row(y0,y1,n,.37 if arch is None else .5,arch)
                f.band(y1-.22,.35,.28)
            f.band(22.5,.65,.48)
            f.band(23.2,.24,.55)
            if n==7:
                for x in np.linspace(a+.75,b-.75,8):
                    f.column(x,5.48,10.04,.27,.28,fluted=False)
        for side,a,b,fixed,n in [('west',-20.0,19.0,-22.4,8),('east',-20.8,19.6,21.9,8),('south',-22.2,21.8,19.5,10)]:
            f=self.facade(side,a,b,fixed)
            for y0,y1 in [(.45,5.3),(5.3,10.3),(10.3,14.9),(14.9,19.1),(19.1,23)]:
                f.row(y0,y1,n,.39)
                f.band(y1-.18,.27,.22)
        # Sandstone entrance portico on the north, actual shallow pediment.
        f=self.facade('north',-9.6,9.6,-18.3)
        for u in np.linspace(-8.6,8.6,6):
            f.column(u,.29,4.78,2.3,.36)
        f.inset(self.trim,-10.0,10,4.78,5.1,0,3.1)
        f.inset(self.trim,-9.8,9.8,5.1,5.38,0,2.9)
        self.stone.add_mesh(np.array([f.p(-9.7,5.38,2.9),f.p(0,7.0,2.9),f.p(9.7,5.38,2.9)]),np.array([0,1,2]))
        self.trim.add_tube(f.p(-9.7,5.38,3.0),f.p(0,7.0,3.0),.125,8)
        self.trim.add_tube(f.p(0,7.0,3.0),f.p(9.7,5.38,3.0),.125,8)
        for k in range(6):
            self.box(self.gray,-11,11,k*.13,(k+1)*.13,-22.0+k*.48,-22.0+(k+1)*.48)
        for u in (-8.8,0,8.8):
            f.inset(self.warm,u-.105,u+.105,4.45,4.58,2.95,3.08)
        # Raised corner pavilions, crest relief and rooftop dining terrace.
        for x in (-18.1,17.8):
            self.box(self.stone,x-4.5,x+4.5,23.0,24.75,-21.1,-13.5)
            q=self.facade('north',x-4.5,x+4.5,-21.12)
            q.band(24.2,.42,.55)
            q.crenellation(24.42,.37)
        self.box(self.gray,-22.45,21.95,23.0,23.48,-20.8,19.8)
        # Real glazed roof over the five-level atrium and Cafe Sydney
        # glass volume, set back from the historic cornice.
        self.box(self.glass,-14.1,14.1,23.48,26.42,-11,13.5)
        for x in np.linspace(-14,14,15):
            self.box(self.silver,x-.045,x+.045,23.5,26.44,-11.06,-10.95)
        self.box(self.dark,-14.8,14.8,26.4,26.73,-16,12.8)
        self.box(self.glass,-10.8,10.8,26.72,27.0,-.8,11.4)
        for x in np.linspace(-11,11,15):
            self.box(self.silver,x-.042,x+.042,26.98,27.06,-1.0,11.6)
        self.rail(-13.9,-16.7,13.9,-16.7,23.49)
        # Central raised coat-of-arms stone panel is simplified relief,
        # not a copied heraldic design. A circular surround and cornice.
        self.stone.add_cylinder(0,15.15,-18.28,.52,.45,1.32,18)
        self.publish()


class Gothic(Site):
    def turret(self,x,z,r,h,top='flat'):
        self.stone.add_cylinder(x,0,z,r,r,h,segments=8,cap_bottom=True)
        self.trim.add_cylinder(x,h-.44,z,r*1.12,r*1.12,.35,segments=8)
        for t in np.arange(0,2*math.pi,2*math.pi/8):
            self.stone.add_box(x+(r-.12)*math.cos(t),h+.30,z+(r-.12)*math.sin(t),.52,.60,.52,yaw=t,cap_bottom=True)
        if top=='spire':
            self.redroof.add_cylinder(x,h+.62,z,r*.71,.05,r*1.45,segments=8)
        for y in (2.0,5.9,9.3):
            if y+1.4<h:
                for t in (0,math.pi/2,math.pi,3*math.pi/2):
                    a=(x+(r-.04)*math.cos(t),y,z+(r-.04)*math.sin(t))
                    self.dark.add_box(a[0],y+.48,a[2],.06,.96,.26,yaw=t,cap_bottom=True)
        # Fine horizontal masonry courses around the exterior turret.
        for y in np.arange(.3,h-.4,.66):
            self.trim.add_lathe(x,z,[(r+.008,y),(r+.008,y+.025)],segments=8,flip_winding=False)

    def facade_rows(self,x1,x2,z1,z2,h,counts=(7,7,5,5),levels=2):
        for side,a,b,fix,n in [('north',x1,x2,z1,counts[0]),('south',x1,x2,z2,counts[1]),
                              ('west',z1,z2,x1,counts[2]),('east',z1,z2,x2,counts[3])]:
            f=self.facade(side,a,b,fix)
            for l in range(levels):
                y0=.42+(h-.72)*l/levels;y1=.42+(h-.72)*(l+1)/levels
                f.row(y0,y1,n,.38,arch=.9)
                f.band(y1-.14,.17,.12)
            f.crenellation(h,.65)

    def chimney(self,x,z,y,w=.9,h=2.7):
        self.box(self.stone,x-w/2,x+w/2,y,y+h,z-.5,z+.5)
        self.box(self.trim,x-w*.60,x+w*.60,y+h-.16,y+h+.12,z-.60,z+.60)
        for a in (-.22,.22):
            self.dark.add_cylinder(x+a,y+h+.09,z,.14,.13,.34,12)


class Government(Gothic):
    def build(self):
        plan=self.plan(156581638)
        self.foundation(plan)
        # Distinct wings of the L-shaped Tudor Gothic house trace major
        # segments of the mapped footprint. Vary heights as in public views.
        wings=[(-10.3,19.1,-9.2,34.4,10.4),(-9.1,1.45,-44.5,-9.1,10.0),
               (-23.0,-9.0,-37.8,-22.8,10.0),(-30.8,-9.0,-29.1,-22.8,8.5)]
        for x1,x2,z1,z2,h in wings:
            self.box(self.conc,x1+.61,x2-.61,.15,h,z1+.61,z2-.61)
            self.facade_rows(x1,x2,z1,z2,h,(max(2,round((x2-x1)/3.4)),)*2+(max(2,round((z2-z1)/3.4)),)*2)
            self.hip(x1+.62,x2-.62,z1+.62,z2-.62,h-.13,2.0)
        # Taller corner square towers and slender crenellated turrets.
        for x,z,r,h in [(19.0,34.0,1.5,12.3),(18.8,-9.0,1.4,12.4),(-9.5,-44.0,1.65,13.7),
                         (1.1,-44.0,1.25,12.9),(-21.4,-37.4,1.4,13.2),(-30.2,-28.6,1.4,11.0),
                         (-10.0,-20.2,1.2,13.0),(-7.5,30.4,1.3,12.0),(12.8,37.1,1.6,12.4)]:
            self.turret(x,z,r,h)
        # Eastern two-storey garden loggia with large pointed arcade.
        f=self.facade('east',-8.1,32.8,19.1)
        for u in np.linspace(-7.8,32.4,9):
            f.column(u,.45,4.95,.55,.30,False)
        for a,b in zip(np.linspace(-8.1,32.8,9)[:-1],np.linspace(-8.1,32.8,9)[1:]):
            uc=(a+b)/2;w=(b-a)*.78;rad=w/2
            for t1,t2 in zip(np.linspace(0,math.pi,12)[:-1],np.linspace(0,math.pi,12)[1:]):
                self.trim.add_tube(f.p(uc+rad*math.cos(t1),3.10+1.35*math.sin(t1),.25),
                     f.p(uc+rad*math.cos(t2),3.10+1.35*math.sin(t2),.25),.105,5)
            f.inset(self.warm,uc-.13,uc+.13,4.65,4.77,.24,.40)
        self.box(self.trim,19.0,21.1,4.92,5.17,-8.0,32.7)
        # Public west-side entry porch with Gothic arch and stone battlement.
        self.box(self.stone,-15.0,-10.4,5.0,7.9,-7.0,1.0)
        for z in (-7.0,-.1):
            self.box(self.stone,-15,-10.4,0,5.1,z,z+1.0)
        f=self.facade('west',-7.0,1.0,-15.0)
        f.crenellation(7.8,.75);f.window(-5.9,-.1,.55,3.0,arch=1.03)
        for x in (-12.8,-7.0,3.6,14.1):
            for z in (-20.9,13.2,25.2):
                if plan.contains(shapely.Point(x,z)):self.chimney(x,z,11.0,.86,2.65)
        self.publish()


class Conservatorium(Gothic):
    def build(self):
        plan=self.plan(16750738)
        self.foundation(plan)
        # Castle-like Macquarie stables perimeter wraps a higher music hall.
        x1,x2,z1,z2=-26.0,26.0,-19.5,19.4
        self.box(self.conc,x1+.64,x2-.64,.12,10.5,z1+.64,z2-.64)
        self.facade_rows(x1,x2,z1,z2,10.5,(15,15,10,10))
        for x in (-24.7,-19.6,-10.8,10.7,19.3,24.7):
            for z in (-19.5,19.3):
                self.turret(x,z,1.26,11.5)
        for x in (-26,26):
            for z in (-5.9,5.9):
                self.turret(x,z,2.05,13.3)
        # Outer historic wall is lower than the high roof covering the
        # central modern Conservatorium / Verbrugghen Hall.
        self.box(self.conc,-17,17,10.3,13.9,-13.4,13.4)
        for side,a,b,fixed in [('north',-16.9,16.9,-13.4),('south',-16.9,16.9,13.4),
                              ('east',-13.3,13.3,17),('west',-13.3,13.3,-17)]:
            f=self.facade(side,a,b,fixed);f.row(10.4,13.9,8,.55)
        self.hip(-18.4,18.4,-14.8,14.8,13.9,5.2)
        # Three rooftop ventilation/cupola shapes visible in the 2012 photo.
        for x,h,r in [(-6.1,3.2,.65),(0,6.8,1.05),(6.1,3.4,.70)]:
            self.redroof.add_cylinder(x,18.9,0,r,r*.83,h*.63,segments=8)
            self.redroof.add_cylinder(x,18.9+h*.63,0,r*1.25,.05,h*.37,segments=8)
        # Large Gothic pointed entry opening on the western elevation.
        f=self.facade('west',-5.7,5.7,-26.0)
        f.inset(self.stone,-5.6,5.6,0,10.4,-.75,.05)
        f.window(-2.0,2.0,.44,4.4,arch=1.65)
        for z in (-2.3,2.3):
            f.inset(self.trim,z-.12,z+.12,.50,4.5,-.2,.22)
        for z in (-3.7,3.7):
            f.inset(self.warm,z-.12,z+.12,1.75,1.91,.17,.32)
        f.crenellation(10.4,.67)
        for k in range(4):
            self.box(self.gray,-28.2+k*.48,-28.2+(k+1)*.48,k*.16,(k+1)*.16,-4,4)
        self.publish()


class Tower(Site):
    def panel(self,a,b,c,d,outward,color):
        self.glass.add_quad(tuple(a),tuple(b),tuple(c),tuple(d),
                            (0,1),(1,1),(1,0),(0,0))
        # Discrete mullions and protruding thin white sunshade ledges.
        self.silver.add_tube(a+outward*.16,b+outward*.16,.065,4)
        self.dark.add_tube(a+outward*.065,d+outward*.065,.045,4)
        if color:
            self.white.add_tube(a+outward*.17,b+outward*.17,.046,5)

    def ring_floor(self,poly,y0,y1):
        self.slab(self.conc,poly,y0,y1)

    def build(self):
        tower=self.plan(312373859);pod=self.plan(387782063)
        self.foundation(shapely.union_all([tower,pod]))
        # Irregular base and northern market-hall podium in the OSM plan.
        for pp in shapely.get_parts(pod):
            self.slab(self.conc,pp,.12,3.8)
            self.slab(self.gray,pp,3.85,4.3)
            for a,b in zip(list(orient(pp,sign=-1).exterior.coords),list(orient(pp,sign=-1).exterior.coords)[1:]):
                delta=np.array([b[0]-a[0],b[1]-a[1]]);length=np.linalg.norm(delta)
                if length<.5:continue
                normal=np.array([-delta[1],0,delta[0]])/length
                if length>1:
                    for u,v in zip(np.linspace(0,1,max(2,round(length/2.6)+1))[:-1],np.linspace(0,1,max(2,round(length/2.6)+1))[1:]):
                        xz0=np.array(a)+u*delta;xz1=np.array(a)+v*delta
                        self.panel(np.array([xz0[0],4.32,xz0[1]]),np.array([xz1[0],4.32,xz1[1]]),
                                   np.array([xz1[0],9.55,xz1[1]]),np.array([xz0[0],9.55,xz0[1]]),normal,True)
            self.slab(self.conc,pp,9.55,10.0)
        # 49 floors in five genuinely distinct rotating glass volumes,
        # arranged progressively towards the east as documented by 3XN.
        base=np.array([[-24.,31.],[20.,28.],[21.,-43.],[-24.,-18.]])
        # Keep the ring in outward CCW Y-up orientation.
        if np.sum(base[:,0]*np.roll(base[:,1],-1)-np.roll(base[:,0],-1)*base[:,1])>0:base=base[::-1]
        def section(block,t):
            ang0,ang1,sx0,sx1,scale0,scale1=block
            angle=math.radians(ang0+(ang1-ang0)*t)
            angscale=scale0+(scale1-scale0)*t
            a=np.array([[math.cos(angle),-math.sin(angle)],[math.sin(angle),math.cos(angle)]])
            rr=(base-np.array([0,-3]))*angscale@a.T+np.array([sx0+(sx1-sx0)*t,-3])
            return rr
        blocks=[(0,-4,0,2,1.00,1.04),(3,1,-.5,2.8,.96,1.02),
                (8,4,0,4.5,.96,1.05),(12,9,2.0,6.8,.93,1.03),(17,12,3.0,8.0,.90,1.01)]
        # Approximate stack floor group boundaries; total height matches
        # the 206 m documented architectural roof height.
        heights=[(10.,48.6,10),(48.6,87.7,10),(87.7,126.7,10),(126.7,165.7,10),(165.7,204.7,9)]
        for k,(block,(lo,hi,nfloors)) in enumerate(zip(blocks,heights)):
            for i in range(nfloors):
                t0=i/nfloors;t1=(i+1)/nfloors
                ar=section(block,t0);br=section(block,t1)
                y0=lo+(hi-lo)*t0;y1=lo+(hi-lo)*t1
                for side in range(4):
                    a,b=ar[side],ar[(side+1)%4];c,d=br[(side+1)%4],br[side]
                    length=np.linalg.norm(b-a);normal=np.array([-(b-a)[1],0,(b-a)[0]])/length
                    m=max(3,round(length/3.05))
                    for j in range(m):
                        u=j/m;v=(j+1)/m
                        q0=a+(b-a)*u;q1=a+(b-a)*v;q2=d+(c-d)*v;q3=d+(c-d)*u
                        A=np.array([q0[0],y0,q0[1]]);B=np.array([q1[0],y0,q1[1]])
                        C=np.array([q2[0],y1,q2[1]]);D=np.array([q3[0],y1,q3[1]])
                        self.panel(A,B,C,D,normal,False)
                        # The real solar-shade strips shift horizontally
                        # from row to row, producing stacked rectangles.
                        edgeA=A+(D-A)*.71;edgeB=B+(C-B)*.71
                        if (j+i+k)%4!=0:
                            self.silver.add_tube(edgeA+normal*.28,edgeB+normal*.28,.078,4)
                        if (j+2*i)%11==0:
                            self.warm.add_tube(A+normal*.21,B+normal*.21,.038,4)
                    # Accent outer vertical corner profiles.
                    self.silver.add_tube((a[0],y0,a[1]),(d[0],y1,d[1]),.14,6)
                self.ring_floor(shapely.Polygon(ar),y0-.09,y0+.06)
            top=section(block,1)
            self.slab(self.gray,shapely.Polygon(top),hi-.20,hi)
            if k<4:
                # Retreat above each volume forms a real terrace and guard.
                for a,b in zip(top,np.roll(top,-1,axis=0)):
                    self.rail(a[0],a[1],b[0],b[1],hi)
        top=section(blocks[-1],1)
        self.slab(self.dark,shapely.Polygon(top),204.7,205.15)
        for a,b in zip(top,np.roll(top,-1,axis=0)):
            self.silver.add_tube((a[0],205.91,a[1]),(b[0],205.91,b[1]),.09,6)
            self.dark.add_quad((a[0],205.15,a[1]),(b[0],205.15,b[1]),(b[0],205.91,b[1]),(a[0],205.91,a[1]))
        self.publish()


class RectilinearOffice(Site):
    """A floor envelope follows its own mapped plan, with real relief at divisions."""
    def envelope(self,poly,lo,hi,n,height_ratio,spacing,frame,spandrel,frame_size):
        rows=list(orient(poly,sign=-1).exterior.coords)
        dy=(hi-lo)/n
        for edge,(a,b) in enumerate(zip(rows,rows[1:])):
            a,b=np.array(a),np.array(b);d=b-a;length=np.linalg.norm(d)
            count=max(1,round(length/spacing));normal=np.array([-d[1],0,d[0]])/length
            for fl in range(n):
                y=lo+dy*fl; sill=y+dy*(1-height_ratio);top=y+dy-.04
                for cell in range(count):
                    x0,z0=a+d*cell/count;x1,z1=a+d*(cell+1)/count
                    A=np.array([x0,y,z0]);B=np.array([x1,y,z1])
                    C=A+np.array([0,dy,0]);E=B+np.array([0,dy,0])
                    S=A+np.array([0,sill-y,0]);T=B+np.array([0,sill-y,0])
                    self.glass.add_quad(S,T,E,C)
                    # Solid lower panel, with continuous horizontal stone/metal sill.
                    spandrel.add_quad(A+normal*.08,B+normal*.08,T+normal*.08,S+normal*.08)
                    frame.add_tube(A+normal*.27,C+normal*.27,frame_size,4)
                    if fl%4==0 or cell%5==0:
                        self.warm.add_tube(S+normal*.18,T+normal*.18,.031,4)
                frame.add_tube((a[0],y,a[1]),(b[0],y,b[1]),.07,4)
        self.slab(self.gray,poly,hi-.28,hi)


class GovernorTower(RectilinearOffice):
    def build(self):
        footprint=self.plan(232511784);self.foundation(footprint)
        self.gray.base_color=[.48,.49,.49,1]
        self.glass.base_color=[.25,.41,.49,1]
        self.dark.base_color=[.40,.43,.45,1]
        self.slab(self.gray,footprint,.05,1.3)
        self.envelope(footprint,1.3,12,3,.82,3.1,self.gray,self.dark,.24)
        # Granite-clad main rectangular shaft and shallow projecting side shoulder.
        shaft=shapely.Polygon([(-20.5,-23), (19.7,-23),(19.7,22.0),(14.2,22.0),(14.2,25.2),(-20.5,25.2)])
        self.envelope(shaft,12,111.6,27,.74,2.3,self.silver,self.dark,.10)
        self.envelope(shaft,111.6,118.5,2,.28,2.3,self.silver,self.gray,.12)
        self.envelope(shaft,118.5,187.9,19,.74,2.3,self.silver,self.dark,.10)
        self.envelope(shaft,187.9,194.6,2,.28,2.3,self.silver,self.gray,.12)
        self.envelope(shaft,194.6,212.3,5,.72,2.3,self.silver,self.dark,.10)
        # Tall granite corner piers and cap of blade-like vertical stainless fins.
        for x in [-20.5,19.7]:
            for z in [-23,22.0]:
                self.box(self.gray,x-.65,x+.65,8,214.1,z-.60,z+.60)
        self.slab(self.dark,shaft,212.3,213.2)
        self.envelope(shaft.buffer(-1.7),213.2,220.4,2,.84,2.3,self.silver,self.dark,.10)
        self.box(self.dark,-12,13,220.4,221,-15,11)
        rows=list(orient(shaft,sign=-1).exterior.coords)
        for a,b in zip(rows,rows[1:]):
            a,b=np.array(a),np.array(b);d=b-a;length=np.linalg.norm(d);n=max(1,round(length/2.2))
            norm=np.array([-d[1],0,d[0]])/length
            for j,t in enumerate(np.linspace(0,1,n+1)):
                x,z=a+t*d
                # Flat blade plane with a little real thickness.
                self.silver.add_tube((x,213.9,z),(x,227,z),.20,4)
                self.silver.add_quad((x,214,z),(x+norm[0]*1.3,214,z+norm[2]*1.3),
                    (x+norm[0]*1.3,227.0,z+norm[2]*1.3),(x,227.0,z))
        for y in (213.4,218.2):
            for a,b in zip(rows,rows[1:]):
                self.white.add_tube((a[0],y,a[1]),(b[0],y,b[1]),.07,4)
        self.publish()


class AmpTower(RectilinearOffice):
    def build(self):
        poly=self.plan(335687068);self.foundation(poly)
        self.glass.base_color=[.35,.43,.43,1]
        self.trim.base_color=[.89,.72,.41,1]
        self.silver.base_color=[.75,.62,.42,1]
        self.dark.base_color=[.49,.39,.26,1]
        # Exact double-curved slab outline; the central connector and exposed
        # curved wing ends create true H-shaped massing throughout the shaft.
        self.slab(self.gray,poly,.08,1.15)
        self.envelope(poly,1.15,11.0,2,.87,2.0,self.trim,self.dark,.13)
        self.envelope(poly,11.,109.0,24,.78,2.0,self.trim,self.dark,.11)
        self.envelope(poly,109.,114.4,1,.45,2.0,self.trim,self.dark,.10)
        roof=poly.buffer(-1.35)
        self.slab(self.dark,roof,114.4,115.5)
        self.box(self.gray,-10.3,10.3,115.5,117,-3.5,3.5)
        for a,b in zip(list(poly.exterior.coords),list(poly.exterior.coords)[1:]):
            self.white.add_tube((a[0],114.35,a[1]),(b[0],114.35,b[1]),.042,4)
        self.publish()


class HotelTower(RectilinearOffice):
    def build(self):
        podium=self.plan(387782064);tower=self.plan(547758503)
        self.foundation(podium)
        self.conc.base_color=[.80,.77,.70,1]
        self.glass.base_color=[.34,.45,.50,1]
        # Heritage former NSW Treasury base: sandstone projecting cornices,
        # deeply cut individual bays, entrances and sloped eastern roof.
        self.slab(self.stone,podium,.10,1.2)
        self.envelope(podium,1.2,10.8,2,.67,3.4,self.stone,self.stone,.23)
        self.slab(self.trim,podium,10.8,11.38)
        # Macquarie Street eastern heritage colonnade over an arched entry.
        self.box(self.stone,31.4,35.2,.05,3.5,-7,7)
        face=self.facade('east',-7,7,35.2)
        face.window(-3.0,3.0,.18,3.1,arch=True)
        self.box(self.trim,31.4,35.5,3.45,4.0,-7.5,7.5)
        for z in [-6,-2,2,6]:
            self.trim.add_tube((34.6,4.0,z),(34.6,10.3,z),.38,12)
            self.box(self.trim,33.95,35.25,3.98,4.22,z-.63,z+.63)
            self.box(self.trim,33.9,35.3,10.0,10.35,z-.64,z+.64)
        self.box(self.trim,31.4,35.8,10.35,11.4,-8,8)
        self.trim.add_mesh(np.array([(35.8,11.4,-8),(35.8,11.4,8),(35.8,14.2,0)]),
                           np.array([0,1,2]))
        self.hip(31.4,35.8,-8,8,11.4,2.8,self.trim)
        x1,z1,x2,z2=podium.bounds
        for p in [(10,31,z1+3,z2-4),(-28,11,z2-9,z2-2)]:
            self.hip(*p,11.4,3.0,self.roof)
        # The original component outline was deduplicated from the source list,
        # but is retained as evidence of the real smaller tower envelope.
        self.slab(self.conc,tower,11.38,13)
        self.envelope(tower,13,91.2,26,.52,2.9,self.conc,self.conc,.26)
        self.envelope(tower,91.2,96.0,1,.48,3.1,self.conc,self.conc,.3)
        pavilion=tower.buffer(-1.3)
        self.envelope(pavilion,96.0,99.45,1,.87,2.3,self.dark,self.silver,.07)
        self.slab(self.dark,pavilion,99.45,100.)
        self.publish()


def main():
    entries=json.loads(REGISTRY.read_text());f=load_features()
    g=RasterGrid(json.load(open(RAW/'raster/ground.json')))
    extra=json.load(open(RAW/'osm/excluded.geojson'))['features']
    f.update({a['properties']['osm_id']:a for a in extra if a['properties'].get('osm_id')==547758503})
    classes={'sydney-opera-house':Opera,'customs-house':Customs,'government-house':Government,
             'sydney-conservatorium':Conservatorium,'quay-quarter-tower':Tower,
             'governor-phillip-tower':GovernorTower,'amp-building':AmpTower,'intercontinental-hotel':HotelTower}
    for info in entries['landmarks']:
        classes[info['id']](info,g,f).build()
    REGISTRY.write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
