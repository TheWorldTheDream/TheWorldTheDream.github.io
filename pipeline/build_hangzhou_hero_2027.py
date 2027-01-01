#!/usr/bin/env python3
"""Photo-reviewed, OSM-aligned Olympic landmarks and Century City complex.
All local architecture is in ENU Y-up metres, with the survey axis baked in.
The registry is emitted as a region-scoped merge patch for parallel integration.
"""
from __future__ import annotations
import argparse, json, math, zipfile
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.geometry import shape, LineString, Polygon, Point, box
from shapely.affinity import scale, translate, rotate
from shapely.ops import unary_union
from build_region import RasterGrid
from gltf_util import MeshBuilder, REPO_ROOT, write_glb
from build_hangzhou_landmarks import make_soccer_pitch_png, make_running_track_png

ROOT=REPO_ROOT/'asia/china/zhejiang/hangzhou'
RAW=REPO_ROOT/'raw-sources/hangzhou'
WORK=RAW/'xiaoshan/hero-2027'
IDS=('hangzhou-gate','olympic-big-lotus','olympic-small-lotus','olympic-butterfly-arena','hangzhou-intl-expo')
BIG_LOTUS_IDS=('8718531','626826698','626826700','626826703','626826704','626826708','626826715','626826717','626826718','626826727','626826729','626826730','626826734','626826736','626826739','626832622','626832624','626832626','626832627','626832631','626832632','626832634','626832640','626832644','626832648','626832651','626832656','626832661','626832664','626832665','626832666','626832667','626832669','626832671','626832674','626832675','626832677','626832679','626832680','626832682')

def load(p):return json.loads(p.read_text())
def save(p,d):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def material(id,color,**kwargs):return MeshBuilder(id,base_color=(*color,1),**kwargs)
def polylist(p):return [q for q in sh.get_parts(sh.make_valid(p)) if q.geom_type=='Polygon' and q.area>.01]

def osm(region):
    with zipfile.ZipFile(RAW/region/'osm.zip') as a:
        rows=json.loads(a.read(f'{region}/building.geojson'))['features']
    return {str(r['properties']['osm_id']):r for r in rows}

class Plan:
    def __init__(self,region,ids,anchor,axis=None):
        self.region=region;self.features=osm(region);source=shape(self.features[str(anchor)]['geometry']);c=source.centroid
        if len(ids)==5 and anchor=='1015040646':
            p=shape(self.features['1015040645']['geometry']).centroid;q=shape(self.features['1015040647']['geometry']).centroid
            lon,lat=(p.x+q.x)/2,(p.y+q.y)/2
        else:lon,lat=c.x,c.y
        self.lon,self.lat=lon,lat;self.mlon=111320*math.cos(math.radians(lat));self.mlat=110960
        self.base=round(RasterGrid(load(RAW/region/'dem.json')).sample(lon,lat),3)
        survey={str(i):self.project(shape(self.features[str(i)]['geometry'])) for i in ids}
        if axis is None:
            rect=survey[str(anchor)].minimum_rotated_rectangle;c=list(rect.exterior.coords)
            direction=max(zip(c,c[1:]),key=lambda a:math.dist(*a));a,b=direction
            axis=math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]));axis=(axis+90)%180-90
        self.angle=axis;self.polys={k:rotate(g,-axis,origin=(0,0)) for k,g in survey.items()}
        self.source_ids=list(ids);self.anchor=str(anchor)
    def project(self,g):return scale(translate(g,-self.lon,-self.lat),xfact=self.mlon,yfact=-self.mlat,origin=(0,0))
    def finish(self,meshes,path,name):
        c,s=math.cos(math.radians(self.angle)),math.sin(math.radians(self.angle))
        mat=np.array([[c,0,-s],[0,1,0],[s,0,c]],dtype=np.float32)
        # The T1 tennis finals hall contractor's public 2016 announcement
        # specifies 37.96m for the highest movable roof point. Preserve the
        # buried foundation and fit its visible profile to that source height.
        vertical_scale=1.0
        if name=='olympic-small-lotus':
            peak=max(float(v[:,1].max()) for m in meshes if m.vertex_count for v in m.positions)
            vertical_scale=37.96/peak
        for m in meshes:
            if not m.vertex_count:continue
            if vertical_scale!=1.0:
                for v in m.positions:v[:,1]=np.where(v[:,1]>=0,v[:,1]*vertical_scale,v[:,1])
                for v in m.normals:
                    v[:,1]/=vertical_scale;v/=np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-9)
            m.positions=[np.asarray(v)@mat.T for v in m.positions]
            m.normals=[np.asarray(n)@mat.T for n in m.normals]
            # Share identical combinations of position, normal and UV. Keep
            # per-seat vertex color as an independent field when applicable.
            if not m.use_vertex_color:
                p,n,uv=np.concatenate(m.positions),np.concatenate(m.normals),np.concatenate(m.uvs)
                idx=np.concatenate(m.indices);key=np.concatenate((p,n,uv),axis=1)
                _,first,inv=np.unique(key,axis=0,return_index=True,return_inverse=True)
                m.positions=[p[first]];m.normals=[n[first]];m.uvs=[uv[first]];m.indices=[inv[idx].astype(np.uint32)];m._vertex_count=len(first)
        return write_glb(path,[m for m in meshes if m.vertex_count],scene_name=name)

class Geometry:
    def __init__(self):
        self.plaza=material('mat_stone_granite_plaza',(.72,.73,.69),roughness=.88,metallic=.06)
        self.conc=material('mat_concrete_architectural',(.70,.71,.69),metallic=.05)
        self.stone=material('mat_stone_travertine_warm',(.88,.86,.79),metallic=.04)
        self.shell=material('mat_shell_ptfe_perforated',(.91,.93,.93),roughness=.65,metallic=.1,double_sided=True)
        self.silver=material('mat_metal_anodized_silver',(.80,.83,.84),metallic=.36,roughness=.47)
        self.gold=material('mat_metal_champagne_bronze',(.76,.67,.53),metallic=.32)
        self.dark=material('mat_steel_structural_dark',(.27,.32,.34),metallic=.27)
        self.glass=material('mat_glass_clear_structural',(.30,.49,.59),metallic=.12,roughness=.28,double_sided=True)
        self.glassdark=material('mat_glass_clear_structural',(.18,.32,.39),metallic=.13,roughness=.30,double_sided=True)
        self.lights=material('mat_led_accent_primary',(.85,.94,1.0),emissive=(.70,.80,.93))
        self.warm=material('mat_led_accent_secondary',(.98,.79,.52),emissive=(.78,.44,.2))
        self.meshes=[self.plaza,self.conc,self.stone,self.shell,self.silver,self.gold,self.dark,self.glass,self.glassdark,self.lights,self.warm]
    @staticmethod
    def xyz(p,y):return (float(p[0]),float(y),float(p[1]))
    def cap(self,mat,poly,y):
        for q in polylist(poly):
            for tr in sh.get_parts(sh.constrained_delaunay_triangles(q)):
                c=list(tr.exterior.coords)[:3]
                if sum(c[i][0]*c[(i+1)%3][1]-c[(i+1)%3][0]*c[i][1] for i in range(3))>0:c.reverse()
                v=np.array([self.xyz(p,y) for p in c]);mat.add_mesh(v,np.array([0,1,2]),uv=v[:,[0,2]]/5)
    def edges(self,p):
        for q in polylist(sh.orient_polygons(p,exterior_cw=True)):
            for ring in (q.exterior,*q.interiors):
                for a,b in zip(ring.coords,list(ring.coords)[1:]):
                    a,b=np.array(a),np.array(b);d=b-a;n=np.linalg.norm(d)
                    if n>.08:yield a,b,d/n,n
    def wall(self,mat,p,lo,hi):
        for a,b,_,_ in self.edges(p):mat.add_quad(self.xyz(a,lo),self.xyz(b,lo),self.xyz(b,hi),self.xyz(a,hi))
    def slab(self,mat,p,lo,hi):self.wall(mat,p,lo,hi);self.cap(mat,p,hi)
    def rim(self,mat,p,y,radius=.16):
        for q in polylist(p):
            for ring in (q.exterior,*q.interiors):mat.add_polyline_tube([self.xyz(a,y) for a in ring.coords],radius=radius,segments=5)
    def facade(self,p,lo,hi,levels,bay=3.3,spandrel=.20,stone=None,glass=None):
        stone=stone or self.stone;glass=glass or self.glass;fh=(hi-lo)/max(1,levels)
        for a,b,u,length in self.edges(p):
            if length<.6:continue
            normal=np.array([-u[1],u[0]]);n=max(1,round(length/bay));w=length/n
            def pt(t,y,depth=0):return self.xyz(a+u*t+normal*depth,y)
            for level in range(levels):
                y=lo+level*fh;bottom=y+fh*spandrel;top=y+fh-.16
                stone.add_quad(pt(0,y),pt(length,y),pt(length,bottom),pt(0,bottom))
                for j in range(n):
                    u0=j*w;u1=(j+1)*w;gap=min(.09,w*.08)
                    pane=glass if (j+level*7)%13 else self.glassdark
                    pane.add_quad(pt(u0+gap,bottom,-.10),pt(u1-gap,bottom,-.10),pt(u1-gap,top,-.10),pt(u0+gap,top,-.10))
                    self.silver.add_tube(pt(u0,bottom),pt(u0,top),radius=.08,segments=4)
                    self.silver.add_tube(pt(u0,top),pt(u1,top),radius=.045,segments=4)
            self.silver.add_tube(pt(length,lo),pt(length,hi),radius=.09,segments=4)
        self.rim(self.silver,p,hi-.09,.11)
    def ringwall(self,p,lo,hi,mat=None):self.wall(mat or self.glass,p,lo,hi)

def ellipse(rx,rz,n=100):return Polygon([(rx*math.cos(a),rz*math.sin(a)) for a in np.linspace(0,math.tau,n,endpoint=False)])

def stadium(plan,big):
    geo=Geometry();fp=plan.polys[plan.anchor]
    # The source exterior includes the measured ring of the canopy; the field
    # is kept open in the source relation. Long axis is the surveyed north axis.
    bx,bz,bX,bZ=fp.bounds;rx=(bX-bx)/2;rz=(bZ-bz)/2;cx=(bx+bX)/2;cz=(bz+bZ)/2
    geo.slab(geo.conc,fp,-3.0,2.2)
    deck=translate(ellipse(rx*.91,rz*.91),cx,cz)
    hole=translate(ellipse(rx*.50,rz*.48),cx,cz)
    geo.slab(geo.plaza,deck.difference(hole),2.0,6.2 if big else 5.1)
    deck_y=6.2 if big else 5.1
    wall=translate(ellipse(rx*.80,rz*.80),cx,cz)
    geo.facade(wall,deck_y,26.0 if big else 22.0,4,bay=3.2,spandrel=.16,stone=geo.conc,glass=geo.glassdark)
    seats=MeshBuilder('olympic_seating_rows',base_color=(1,1,1,1),use_vertex_color=True,metallic=.04,roughness=.85)
    track=MeshBuilder('olympic_running_track',base_color=(1,1,1,1),base_color_png=make_running_track_png(),roughness=.78)
    turf=MeshBuilder('fifa_soccer_pitch',base_color=(1,1,1,1),base_color_png=make_soccer_pitch_png(),roughness=.84)
    tennis=material('mat_concrete_architectural',(.18,.39,.60),roughness=.8)
    white=material('mat_concrete_architectural',(.94,.96,.95),roughness=.7)
    if big:
        for k,(x0,x1,h0,h1,N) in enumerate(((.38,.58,5,18,19),(.60,.70,19,28,12),(.72,.83,29,40,17))):
            colors=[(.74,.20,.23),(.56,.28,.50),(.58,.59,.63),(.35,.62,.80),(.16,.35,.64)]
            for i in range(N):
                a=x0+(x1-x0)*i/N;b=x0+(x1-x0)*(i+1)/N;y=h0+(h1-h0)*i/N
                seats.add_lathe(cx,cz,[(a,y),(b,y),(b,y+.42)],segments=96,ellip_x=rx,ellip_z=rz,color=colors[(i+k*2)%5])
        # Regulation 400 m track and 105 x 68 m football pitch under open roof.
        track.add_quad((cx-48,4.7,cz-90),(cx-48,4.7,cz+90),(cx+48,4.7,cz+90),(cx+48,4.7,cz-90),(0,1),(1,1),(1,0),(0,0))
        turf.add_quad((cx-34,4.76,cz-52.5),(cx-34,4.76,cz+52.5),(cx+34,4.76,cz+52.5),(cx+34,4.76,cz-52.5),(0,1),(1,1),(1,0),(0,0))
        geo.meshes += [seats,track,turf]
    else:
        for k,(x0,x1,h0,h1,N) in enumerate(((.25,.60,5.25,15,16),(.62,.83,16,25,14))):
            for i in range(N):
                a=x0+(x1-x0)*i/N;b=x0+(x1-x0)*(i+1)/N;y=h0+(h1-h0)*i/N
                seats.add_lathe(cx,cz,[(a,y),(b,y),(b,y+.36)],segments=76,ellip_x=rx,ellip_z=rz,color=((.31,.52,.78) if k==0 else (.75,.18,.22)))
        tennis.add_box(cx,5.0,cz,34,0.4,45);lines=[(-5.485,-11.885,5.485,-11.885),(-5.485,11.885,5.485,11.885),(-5.485,-11.885,-5.485,11.885),(5.485,-11.885,5.485,11.885),(-4.115,-11.885,-4.115,11.885),(4.115,-11.885,4.115,11.885),(-4.115,-6.4,4.115,-6.4),(-4.115,6.4,4.115,6.4),(0,-6.4,0,6.4)]
        for x0,z0,x1,z1 in lines:white.add_tube((cx+x0,5.24,cz+z0),(cx+x1,5.24,cz+z1),.036,segments=4)
        geo.dark.add_box(cx,5.72,cz,12.8,.98,.07);geo.meshes += [seats,tennis,white]
    def petal(count,phase,low,high,rb,rm,rt,span_scale,twist,ru,cv):
        for i in range(count):
            a0=i*math.tau/count+phase;g=np.zeros((ru,cv,3))
            for j,u in enumerate(np.linspace(0,1,ru)):
                y=low+(high-low)*math.sin(u*math.pi*.5)
                r=(1-u)**2*rb+2*(1-u)*u*rm+u*u*rt
                span_profile=(.53+.46*math.sin(math.pi*.55*u)) if not big else (.42+.64*math.sin(math.pi*u))
                span=math.pi/count*span_scale*span_profile
                for k,v in enumerate(np.linspace(-1,1,cv)):
                    angle=a0+twist*u+span*v
                    rr=r+.034*(1-v*v)*math.sin(math.pi*u)
                    g[j,k]=(cx+rx*rr*math.cos(angle),y+1.6*(1-v*v)*math.sin(math.pi*u),cz+rz*rr*math.sin(angle))
            geo.shell.add_grid_surface(g,u_scale=4.0,v_scale=3.0)
            # Thin metal edge seams reflect light; larger structural ribs sit
            # just inside the membrane, as verified by the steel system.
            for k in (0,cv-1):geo.silver.add_polyline_tube([tuple(x) for x in g[:,k]],radius=.085 if big else .055,segments=4)
            for k in (0,cv//2,cv-1):
                pts=[(cx+(x-cx)*.993,y-.38,cz+(z-cz)*.993) for x,y,z in g[::2,k]]
                geo.dark.add_polyline_tube(pts,radius=.23 if big else .14,segments=5)
            for j in range(3,ru-2,4):
                pts=[(cx+(x-cx)*.992,y-.43,cz+(z-cz)*.992) for x,y,z in g[j,::2]]
                geo.dark.add_polyline_tube(pts,radius=.13 if big else .09,segments=4)
            if i%2==0:
                pts=[(x,y-.12,z) for x,y,z in g[::2,0]];geo.lights.add_polyline_tube(pts,radius=.047 if big else .035,segments=4)
    if big:
        # Published steel roof 333m N-S x 285m E-W; the OSM facade envelope
        # sets the exact orientation, while the white shell has 55 alternating petals.
        petal(28,0,deck_y,59.4,.78,1.17,.62,1.05,.025,19,11)
        petal(27,math.pi/27,deck_y+5.5,50.6,.75,1.06,.56,.93,.027,17,9)
        geo.rim(geo.silver,translate(ellipse(rx*.59,rz*.59),cx,cz),50.7,.50)
    else:
        petal(24,0,deck_y,34.9,.69,1.15,.63,.98,.16,19,11)
        # The 26 July 2026 contemporary elevated view shows the eight moving
        # upper panels closed in their rotating spiral configuration.
        for i in range(8):
            a0=i*math.tau/8;g=np.zeros((22,13,3))
            for j,u in enumerate(np.linspace(0,1,22)):
                r=.64*(.014+.986*u);y=35.3+5.8*(1-u)**.68
                for k,v in enumerate(np.linspace(-1,1,13)):
                    a=a0+.81*(1-u)+v*(math.pi/8*.998)
                    g[j,k]=(cx+rx*r*math.cos(a),y+2.30*(1-v*v)*math.sin(math.pi*u),cz+rz*r*math.sin(a))
            geo.shell.add_grid_surface(g,u_scale=3.0,v_scale=3.0)
            for k in (0,6,12):geo.silver.add_polyline_tube([tuple(x) for x in g[:,k]],radius=.071,segments=4)
            for k in (0,6):geo.lights.add_polyline_tube([tuple(x) for x in g[::2,k]],radius=.048,segments=4)
            for j in range(3,20,4):geo.dark.add_polyline_tube([(x,y-.34,z) for x,y,z in g[j,::2]],radius=.105,segments=4)
        geo.rim(geo.silver,translate(ellipse(rx*.635,rz*.635),cx,cz),35.2,.32)
    return geo.meshes


def cross_z(poly,x):
    cut=poly.intersection(LineString([(x,-1500),(x,1500)]))
    if cut.is_empty:return None
    return cut.bounds[1],cut.bounds[3]

def butterfly(plan):
    g=Geometry();p=plan.polys[plan.anchor];g.slab(g.conc,p,-3,8.0)
    drum=p.buffer(-12,join_style='round');g.facade(drum,8,20,3,bay=3.6,spandrel=.23,glass=g.glassdark)
    roof=p.buffer(-1.1,join_style='round').simplify(.3);x0,z0,x1,z1=roof.bounds
    # Actual footprint is asymmetric, with a concave riverward central notch
    # and long convex southern edge. Cross sections follow the OSM polygon.
    nu,nv=95,37;xs=np.linspace(x0+.20,x1-.20,nu);vs=np.linspace(-1,1,nv)
    def pt(u,v):
        x=x0+.20+(x1-x0-.40)*u;zlo,zhi=cross_z(roof,x) or (z0,z1);z=(zlo+zhi)/2+v*(zhi-zlo)/2
        l=math.exp(-((u-.23)/.22)**2);r=math.exp(-((u-.78)/.25)**2)
        top=26+18.2*max(l,r);h=16+(top-16)*(max(0,1-v*v)**.57)+1.2*math.sin(math.pi*u)*(1-v*v)
        return (x,min(45.,h),z)
    grid=np.array([[pt(float(u),float(v)) for u in np.linspace(0,1,nu)] for v in vs]);g.shell.add_grid_surface(grid,u_scale=20,v_scale=12,flip_winding=False)
    under=grid.copy();under[:,:,1]-=.8;g.silver.add_grid_surface(under,u_scale=20,v_scale=12,flip_winding=True)
    # Real overlapping silver diamond seams model the documented envelope,
    # keeping the structural steel and roof cladding visually distinct.
    for a in np.linspace(-.4,1.4,47):
        for sign in (-1,1):
            line=[]
            for v in np.linspace(-.99,.99,27):
                u=a+sign*.19*v
                if 0<=u<=1:
                    x,y,z=pt(float(u),float(v));line.append((x,y+.045,z))
            if len(line)>1:g.silver.add_polyline_tube(line,radius=.062,segments=4)
    for v in (-1,1):g.silver.add_polyline_tube([pt(float(u),v) for u in np.linspace(0,1,96)],radius=.34,segments=5)
    for i in (0,-1):g.silver.add_polyline_tube([tuple(x) for x in grid[:,i]],radius=.30,segments=5)
    # Narrow central nonopaque connector canopy, recessed glazing, and the
    # warm/blue perimeter accents visible in the contemporary dusk scene.
    for signs in (-1,1):
        pts=[]
        for u in np.linspace(.02,.98,66):
            x,y,z=pt(float(u),signs*.985);pts.append((x,y-.16,z))
        g.warm.add_polyline_tube(pts,radius=.075,segments=5)
    for u in (.47,.51,.55):
        line=[pt(u,float(v)) for v in np.linspace(-.55,.55,25)];g.glass.add_polyline_tube([(x,y+.15,z) for x,y,z in line],radius=.45,segments=5)
    # A 2022 venue engineering report records 210 daylight conduits. The
    # roof caps are actual small raised structures; exact spacing is estimated
    # within the two hall bodies, away from the central connection.
    for left,right in ((.08,.40),(.60,.92)):
        for u in np.linspace(left,right,15):
            for v in np.linspace(-.60,.60,7):
                x,y,z=pt(float(u),float(v));g.silver.add_cylinder(x,y-.03,z,.42,.42,.18,segments=8,cap_top=True)
                g.glass.add_cylinder(x,y+.12,z,.35,.32,.11,segments=8,cap_top=True)
    return g.meshes


def sampled_ring(poly,n):
    p=max(polylist(sh.orient_polygons(poly,exterior_cw=True)),key=lambda q:q.area);l=p.exterior
    return np.array([l.interpolate(k*l.length/n).coords[0] for k in range(n)])

def gate(plan):
    g=Geometry();n=52;levels=64;ids=('1015040645','1015040647');center_vec=[]
    g.glass.base_color=[.22,.41,.57,1];g.glassdark.base_color=[.14,.30,.43,1]
    for side,id in enumerate(ids):
        p=plan.polys[id];c=np.array(p.centroid.coords[0]);center_vec.append(c);ring=sampled_ring(p,n);d=ring-c;out=c/max(.001,np.linalg.norm(c));g.slab(g.conc,p,-3,1.0)
        def loc(k,t,shift=0):
            r=d[k];outer=(np.dot(r,out)/max(.001,np.max(np.abs(d@out)))+1)/2
            scale=1-.19*t**1.3-.025*math.sin(math.pi*t)
            xz=c+r*scale+out*(8*t**1.75);top=306+4*outer
            return np.array([xz[0],1+t*(top-1),xz[1]])+np.array([out[0]*shift,0,out[1]*shift])
        for i in range(levels):
            lo=i/levels;hi=(i+1)/levels
            for j in range(n):
                nxt=(j+1)%n;a,b,c1,d1=loc(j,lo),loc(nxt,lo),loc(nxt,hi),loc(j,hi)
                pane=g.glassdark if (i*3+j*7)%19==0 else g.glass
                pane.add_quad(tuple(a),tuple(b),tuple(c1),tuple(d1))
                s0=d1-.042*(d1-a);s1=c1-.042*(c1-b)
                g.silver.add_quad(tuple(s0),tuple(s1),tuple(c1),tuple(d1))
                if i%4==0:g.silver.add_tube(tuple(a),tuple(b),.042,segments=4)
        for j in range(n):
            line=[tuple(loc(j,t)) for t in np.linspace(0,1,25)]
            g.silver.add_polyline_tube(line,radius=.16,segments=5)
            if j%3==0:g.lights.add_polyline_tube(line,radius=.055,segments=4)
        upper=np.array([loc(j,1) for j in range(n)]);ct=upper.mean(axis=0);ct[1]-=.64
        for j in range(n):g.conc.add_mesh(np.array([ct,upper[j],upper[(j+1)%n]]),np.array([0,1,2]))
        g.silver.add_polyline_tube([tuple(p) for p in np.vstack([upper,upper[:1]])],radius=.22,segments=5)
    # Source-defined concave connector between the two towers. Retain the
    # open arch lower edge, the translucent catenary curtain and actual width
    # of the base rather than the previous arbitrary 60m rectangular bridge.
    p=plan.polys['1015040646'];x0,z0,x1,z1=p.bounds
    # The long axis in this model is local X. Connect cross sections along it.
    xs=np.linspace(x0+.1,x1-.1,43)
    def bridge(u,v):
        x=x0+.1+(x1-x0-.2)*u;zlo,zhi=cross_z(p,x) or (z0,z1);z=(zlo+zhi)/2+v*(zhi-zlo)/2
        arch=7+17*math.sqrt(max(0,1-(2*u-1)**2));top=arch+19+9*abs(2*u-1)**1.7
        return x,z,arch,top
    veil=MeshBuilder('mat_glass_clear_structural',base_color=(.54,.73,.80,.28),metallic=.04,roughness=.20,alpha_mode='BLEND',double_sided=True)
    g.meshes.append(veil)
    for v in (-1,1):
        veil_grid=np.zeros((16,43,3))
        for k,t in enumerate(np.linspace(0,1,16)):
            for i,u in enumerate(np.linspace(0,1,43)):
                x,z,y,top=bridge(u,v);ceiling=48+53*abs(2*u-1)**1.9
                veil_grid[k,i]=(x,top+(ceiling-top)*t,z*(1+.10*t))
        veil.add_grid_surface(veil_grid,u_scale=3.0,v_scale=4.0)
        lower=[bridge(u,v) for u in np.linspace(0,1,43)]
        for (x,z,y,top),(X,Z,Y,TOP) in zip(lower,lower[1:]):
            g.glass.add_quad((x,y,z),(X,Y,Z),(X,TOP,Z),(x,top,z))
        g.silver.add_polyline_tube([(x,y,z) for x,z,y,_ in lower],radius=.40,segments=6)
        g.warm.add_polyline_tube([(x,y-.15,z) for x,z,y,_ in lower],radius=.12,segments=5)
        # The catenary veil rises smoothly at the inner tower faces. Its fine
        # diagonal cable net is distinct from the glazed support bridge.
        for i in range(39):
            start=i/38
            for sign in (-1,1):
                line=[]
                for t in np.linspace(0,1,19):
                    u=start+sign*.23*t
                    if 0<=u<=1:
                        x,z,y,top=bridge(u,v);ceiling=48+53*abs(2*u-1)**1.9
                        line.append((x+.0,top+(ceiling-top)*t,z*(1+.10*t)))
                if len(line)>2:g.silver.add_polyline_tube(line,radius=.072,segments=4)
        for u in np.linspace(0,1,42):
            x,z,y,top=bridge(u,v);g.silver.add_tube((x,y,z),(x,top,z),radius=.10,segments=4)
    for u,U in zip(np.linspace(0,1,43),np.linspace(0,1,43)[1:]):
        a=bridge(u,-1);b=bridge(U,-1);c=bridge(U,1);d=bridge(u,1)
        g.silver.add_quad((a[0],a[3],a[1]),(b[0],b[3],b[1]),(c[0],c[3],c[1]),(d[0],d[3],d[1]))
    # Actual AURA retail footprint components. May 2026 site photography
    # confirms completed pale diamond cladding next to partially built facade.
    for id,height,finished in (('1015040643',22.5,True),('1015040644',19.8,False)):
        p=plan.polys[id];g.slab(g.conc,p,-3,3)
        if finished:
            g.facade(p,3,height-2,3,bay=4.5,spandrel=.24)
            for a,b,u,L in g.edges(p):
                if L<4:continue
                n0=max(2,round(L/3.5));normal=np.array([-u[1],u[0]])
                for k in range(n0):
                    c=a+u*((k+.5)*L/n0)+normal*.18
                    for y in (5,11,17):
                        d=u*(L/n0*.49)
                        points=[g.xyz(c-d,y),g.xyz(c,y+2.9),g.xyz(c+d,y),g.xyz(c,y-2.9)]
                        g.shell.add_quad(*points)
        else:
            for a,b,u,L in g.edges(p):
                sections=max(1,round(L/5))
                for k in range(sections):
                    c=a+u*(k*L/sections);g.conc.add_box(c[0],height/2,c[1],.7,height,.7)
                for y in (4.3,9.8,15.1,19.0):g.conc.add_tube(g.xyz(a,y),g.xyz(b,y),.25,segments=4)
            for j in (6.5,12.5,18.):g.cap(g.conc,p,j)
        g.cap(g.conc,p,height-1.2);g.rim(g.silver,p,height-.1,.21)
    return g.meshes


def expo(plan):
    g=Geometry();outer=plan.polys['582242842'];g.slab(g.conc,outer,-3,14.5)
    # Five functional zones are supported by published structural documentation.
    # 43.8m main roof deck, separately traced lower exhibition and attached
    # hotel/office building footprints, exterior gardens and perimeter galleries.
    central=plan.polys['582090764'];west=plan.polys['582090766'];east=plan.polys['582090760'];south=plan.polys['582090789']
    g.facade(central,14.5,41.8,5,bay=5.2,spandrel=.26,stone=g.stone,glass=g.glassdark);g.cap(g.conc,central,43.8)
    g.facade(west,14.5,39.3,5,bay=5.0,spandrel=.23,glass=g.glassdark);g.cap(g.conc,west,40.4)
    for p,h in ((east,36.0),(south,27.0),(plan.polys['582090776'],22.0)):
        g.facade(p,14.5,h,3,bay=4.5,spandrel=.25);g.cap(g.conc,p,h+.4)
    # The three surveyed northern narrow wings correspond to the terraced
    # upper-property blocks. The recent reporter photographs show whitish
    # horizontal bands and continuous curved, metal-clad rising roof ends.
    for id,peak,side in (('582090761',78.,1),('582090762',72.,-1),('582090763',76.,1)):
        p=plan.polys[id];x0,z0,x1,z1=p.bounds
        def top(x):
            u=float(np.clip((x-x0)/(x1-x0),0,1));u=u if side>0 else 1-u
            return peak-19.0*(1-u)**.47
        for a,b,u,L in g.edges(p):
            n=max(1,round(L/3.7));v=np.array([-u[1],u[0]])
            for j in range(n):
                A=a+u*(j*L/n);B=a+u*((j+1)*L/n);H0,H1=top(A[0]),top(B[0]);low=14.5
                floor=4.05
                for Y in np.arange(low,min(H0,H1)-1.7,floor):
                    Y1=min(Y+floor-.54,H0-.32,H1-.32)
                    if Y1<=Y+.6:continue
                    g.glassdark.add_quad(g.xyz(A,Y+.57),g.xyz(B,Y+.57),g.xyz(B,Y1),g.xyz(A,Y1))
                    g.stone.add_quad(g.xyz(A,Y),g.xyz(B,Y),g.xyz(B,Y+.72),g.xyz(A,Y+.72))
                    g.silver.add_tube(g.xyz(A,Y+.57),g.xyz(A,Y1),.09,segments=4)
                # Close the otherwise open wedge below the curved metal roof.
                last=min(H0,H1)-1.7
                g.gold.add_quad(g.xyz(A,last),g.xyz(B,last),g.xyz(B,H1),g.xyz(A,H0))
                g.gold.add_tube(g.xyz(A,H0),g.xyz(B,H1),.34,segments=5)
            g.silver.add_tube(g.xyz(a,14.5),g.xyz(a,top(a[0])),.23,segments=5)
        # Actual sweeping metal roof, curved in the longitudinal direction,
        # subdivided only where needed to follow its changing curvature.
        wave=np.zeros((9,32,3))
        for i,v in enumerate(np.linspace(0,1,9)):
            for j,x in enumerate(np.linspace(x0+.12,x1-.12,32)):
                zl,zh=cross_z(p,float(x)) or (z0,z1)
                wave[i,j]=(x,top(x)+.7*math.sin(math.pi*v),zl+(zh-zl)*v)
        g.gold.add_grid_surface(wave,u_scale=5,v_scale=4,flip_winding=False)
        for a in (0,-1):g.silver.add_polyline_tube([tuple(x) for x in wave[a]],radius=.17,segments=5)
    # City living-room spherical roof segment (historical BIAD structure)
    # above the 43.8m main deck, broad and low rather than the former complete sphere.
    c=np.array(central.centroid.coords[0]);cx,cz=c[0],c[1];r=24.;ny,nt=16,64
    gr=np.zeros((ny,nt+1,3))
    for j,t in enumerate(np.linspace(.015,1,ny)):
        rr=r*t;h=43.8+17*(1-t*t)**.61
        for k,a in enumerate(np.linspace(0,math.tau,nt+1)):gr[j,k]=(cx+rr*math.cos(a),h,cz+rr*math.sin(a))
    g.glass.add_grid_surface(gr,u_scale=8,v_scale=4)
    for k in range(0,nt,4):g.gold.add_polyline_tube([tuple(x) for x in gr[:,k]],radius=.115,segments=5)
    for j in range(2,ny,3):g.gold.add_polyline_tube([tuple(x) for x in gr[j]],radius=.11,segments=5)
    # Actual five OSM part skylights on the western atrium gallery, tagged
    # min-height 15 and top height 18. Fit each independent outer contour.
    for q in polylist(plan.polys['13341418']):
        center=q.centroid.coords[0];ring=sampled_ring(q,32)
        for a,b in zip(ring,np.roll(ring,-1,axis=0)):
            g.glass.add_mesh(np.array([g.xyz(a,15),g.xyz(b,15),g.xyz(center,18)]),np.array([0,1,2]))
            g.silver.add_tube(g.xyz(a,15),g.xyz(center,18),.072,segments=4)
    # The documented 100m long, 32m-span entry canopy sits on the southern
    # face, with open ceremonial bays, thin columns and external roof fins.
    x0,z0,x1,z1=central.bounds;entry_x=(x0+x1)/2;entry_z=z1+3
    canopy=box(entry_x-50,entry_z-15,entry_x+50,entry_z+14)
    g.slab(g.stone,canopy,5.0,6.0)
    for x in np.linspace(entry_x-47,entry_x+47,12):
        for z in (entry_z-12,entry_z+10):g.stone.add_cylinder(float(x),6,z,.67,.55,15.5,segments=9)
    sw=np.zeros((15,34,3))
    for i,z in enumerate(np.linspace(entry_z-16,entry_z+16,15)):
        for j,x in enumerate(np.linspace(entry_x-51,entry_x+51,34)):
            h=20.2+1.6*math.cos((z-entry_z)/16*math.pi/2)+.7*math.cos((x-entry_x)/51*math.pi)
            sw[i,j]=(x,h,z)
    g.shell.add_grid_surface(sw,u_scale=11,v_scale=5)
    for j in range(0,34,3):g.silver.add_polyline_tube([(x,y-.34,z) for x,y,z in sw[:,j]],radius=.13,segments=4)
    # Warm line lighting marks the observed architectural edges without
    # inventing permanent LED loops on the upper glazed towers.
    for p,h in ((central,42.7),(west,39.0),(south,26.7)):g.rim(g.warm,p,h,.075)
    return g.meshes


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--id',choices=IDS,action='append');args=ap.parse_args()
    plans={
      'hangzhou-gate':Plan('xiaoshan',['1015040645','1015040647','1015040646','1015040643','1015040644'],'1015040646',-52.5),
      'olympic-big-lotus':Plan('binjiang',BIG_LOTUS_IDS,'8718531',-1.59),
      'olympic-small-lotus':Plan('binjiang',['9874418'],'9874418',-13.38),
      'olympic-butterfly-arena':Plan('xiaoshan',['385665186'],'385665186',31.58),
      'hangzhou-intl-expo':Plan('xiaoshan',['582242842','582090764','582090760','582090761','582090762','582090763','582090766','582090776','582090789','581734185','13341418'],'582242842',35.57),
    }
    funcs={'hangzhou-gate':gate,'olympic-big-lotus':lambda p:stadium(p,True),'olympic-small-lotus':lambda p:stadium(p,False),'olympic-butterfly-arena':butterfly,'hangzhou-intl-expo':expo}
    old={r['id']:r for region in ('xiaoshan','binjiang') for r in load(ROOT/region/'landmarks/registry.json')['landmarks']}
    entries={};pout=WORK/'registry-additions.json'
    if pout.exists():entries=load(pout)
    for id in args.id or IDS:
        p=plans[id];meshes=funcs[id](p);path=ROOT/p.region/'landmarks'/f'{id}.glb';path.parent.mkdir(parents=True,exist_ok=True);stat=p.finish(meshes,path,id)
        row=dict(old.get(id,entries.get(id,{})));row.update(id=id,file=f'landmarks/{id}.glb',lon=round(p.lon,8),lat=round(p.lat,8),baseAltM=p.base,yawDeg=0,scale=1,cutoutRadiusM=0,replacesOsmIds=p.source_ids,generator='pipeline/build_hangzhou_hero_2027.py',stats=stat)
        radii=[np.hypot(v[:,0],v[:,2]).max() for m in meshes if m.vertex_count for v in m.positions];peak=max(float(v[:,1].max()) for m in meshes if m.vertex_count for v in m.positions)
        row['extentRadiusM']=round(float(max(radii)),2);row['heightM']=round(peak,3);row['sourceDistrict']=p.region
        entries[id]=row;print(id,p.region,p.lon,p.lat,p.base,stat,'height',row['heightM'],flush=True)
    save(pout,entries)
if __name__=='__main__':main()
