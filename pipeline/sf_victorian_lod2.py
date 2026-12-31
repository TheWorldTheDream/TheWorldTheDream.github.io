"""Deterministic, photo-backed San Francisco residential LoD2 geometry.

Used only for footprints explicitly assigned ``profile: sf-victorian`` by a
region's verified style-override record. It preserves the full footprint and
documented height. Roof form, paint, trim, bay projection and facing direction
are supplied by the local survey rather than inferred from a random hash.
"""
from __future__ import annotations

import math
import numpy as np
from shapely import constrained_delaunay_triangles, delaunay_triangles
from shapely.geometry import MultiPoint, Point, Polygon
from shapely.geometry.polygon import orient

from gltf_util import MeshBuilder


def make_builders():
    return {
        "wall": MeshBuilder("sf_painted_clapboard", base_color=(.62,.62,.62,1),
                            metallic=.03, roughness=.77, use_vertex_color=True),
        "trim": MeshBuilder("sf_painted_timber_trim", base_color=(.75,.75,.75,1),
                            metallic=.03, roughness=.75, use_vertex_color=True),
        "glass": MeshBuilder("mat_glass_clear_structural", material_id="mat_glass_clear_structural",
                             base_color=(.62,.72,.78,1)),
        "roof": MeshBuilder("sf_roof_shingle_and_membrane", base_color=(.62,.62,.62,1),
                            metallic=.12, roughness=.81, use_vertex_color=True),
    }


def rgb(value, fallback):
    if isinstance(value,(tuple,list)) and len(value)>=3:
        return tuple(max(0.,min(1.,float(v))) for v in value[:3])
    return fallback


class Facade:
    def __init__(self,a,b):
        self.a=np.asarray(a,dtype=float)
        delta=np.asarray(b,dtype=float)-self.a
        self.length=float(np.linalg.norm(delta))
        self.tangent=delta/self.length
        self.normal=np.array([self.tangent[1],-self.tangent[0]])
        self.yaw=math.atan2(self.tangent[1],self.tangent[0])

    def point(self,u,y,d=0):
        x,z=self.a+u*self.tangent+d*self.normal
        return float(x),float(y),float(z)

    def panel(self,mesh,u0,u1,y0,y1,d=0,color=None):
        if u1-u0<.001 or y1-y0<.001:return
        mesh.add_quad(self.point(u0,y0,d),self.point(u0,y1,d),
                      self.point(u1,y1,d),self.point(u1,y0,d),
                      (0,0),(0,(y1-y0)/4),((u1-u0)/4,(y1-y0)/4),((u1-u0)/4,0),color=color)

    def bar(self,mesh,u,y,w,h,d,offset=0,color=None):
        if min(w,h,d)<.001:return
        x,y,z=self.point(u,y,offset)
        mesh.add_box(x,y,z,w,h,d,yaw=self.yaw,color=color,uv_meter_tile=4)


def edges(poly):
    a=list(poly.exterior.coords)
    return [Facade(p,q) for p,q in zip(a,a[1:]) if np.linalg.norm(np.asarray(q)-p)>.02]


def cap(mesh,poly,y,color):
    for t in constrained_delaunay_triangles(poly).geoms:
        if t.area<1e-6:continue
        xz=np.asarray(t.exterior.coords[:3],dtype=np.float32)
        heights=np.array([y(float(x),float(z)) if callable(y) else y for x,z in xz],np.float32)
        v=np.column_stack((xz[:,0],heights,xz[:,1]))
        if np.cross(v[1]-v[0],v[2]-v[0])[1]<0:v=v[[0,2,1]]
        mesh.add_mesh(v,np.array([0,1,2]),uv=v[:,[0,2]]/4,col=np.asarray(color))


def window(e,builders,a,b,bottom,top,wall_color,trim_color,d=-.24,compact=False):
    wall,trim,glass=builders["wall"],builders["trim"],builders["glass"]
    e.panel(glass,a,b,bottom,top,d)
    for u,reverse in ((a,False),(b,True)):
        p=[e.point(u,bottom),e.point(u,bottom,d),e.point(u,top,d),e.point(u,top)]
        wall.add_quad(*(p[::-1] if reverse else p),color=wall_color)
    wall.add_quad(e.point(a,bottom),e.point(b,bottom),e.point(b,bottom,d),e.point(a,bottom,d),color=wall_color)
    wall.add_quad(e.point(a,top,d),e.point(b,top,d),e.point(b,top),e.point(a,top),color=wall_color)
    if compact:
        # LoD2 keeps the opening, solid reveal and projecting sill. The thin
        # frame and muntin are placed on a separate inset plane.
        for u in (a+.035,b-.035):
            e.panel(trim,max(a,u-.052),min(b,u+.052),bottom,top,d+.055,trim_color)
        for h in (bottom+.035,top-.04,(top+bottom)/2):
            e.panel(trim,a,b,max(bottom,h-.045),min(top,h+.045),d+.055,trim_color)
    else:
        for u in (a+.035,b-.035):e.bar(trim,u,(bottom+top)/2,.105,top-bottom,.11,d+.065,trim_color)
        for h in (bottom+.035,top-.04,(top+bottom)/2):e.bar(trim,(a+b)/2,h,b-a,.09,.11,d+.065,trim_color)
    e.bar(trim,(a+b)/2,bottom-.075,b-a+.16,.13,.20,-.015,trim_color)


def bay_front(e,builders,u0,u1,base,top,depth,wall_color,trim_color,glazed=True):
    """One shallow three-sided bay, including real mullions and side glazing."""
    wall,trim,glass=builders["wall"],builders["trim"],builders["glass"]
    width=u1-u0;breaks=[(u0,0),(u0+width*.19,depth),(u1-width*.19,depth),(u1,0)]
    sill=base+.54;head=top-.48
    for (a,da),(b,db) in zip(breaks,breaks[1:]):
        p=e.point(a,0,da);q=e.point(b,0,db);side=Facade((p[0],p[2]),(q[0],q[2]))
        L=side.length
        side.panel(wall,0,L,base,sill,color=wall_color)
        side.panel(wall,0,L,head,top,color=wall_color)
        if glazed and L>.35:
            border=min(.13,L*.15)
            side.panel(wall,0,border,sill,head,color=wall_color)
            side.panel(wall,L-border,L,sill,head,color=wall_color)
            window(side,builders,border,L-border,sill,head,wall_color,trim_color,-.15)
        else:side.panel(wall,0,L,sill,head,color=wall_color)
        side.bar(trim,L/2,base+.12,L+.05,.15,.16,.015,trim_color)
        side.bar(trim,L/2,top-.07,L+.06,.14,.16,.015,trim_color)
    p=[e.point(u,base,d) for u,d in breaks]
    q=[e.point(u,top,d) for u,d in breaks]
    # Upper horizontal sill / cover follows the actual faceted projection.
    for i in (1,2):
        v=np.array([q[0],q[i+1],q[i]])
        if abs(np.cross(v[1]-v[0],v[2]-v[0])[1])>1e-6:
            trim.add_mesh(v,np.array([0,1,2]),uv=v[:,[0,2]]/4,col=np.asarray(trim_color))


def roof_mesh(poly,builders,eave,top,kind,roof_color,trim_color):
    r=builders["roof"];trim=builders["trim"]
    for e in edges(poly):
        e.bar(trim,e.length/2,eave-.035,e.length,.15,.14,.045,trim_color)
    if kind in ('gable','hipped','pitched') and top-eave>.1:
        boundary=poly.exterior;bounds=poly.bounds;samples=[]
        for e in edges(poly):
            for a in np.linspace(0,e.length,max(2,math.ceil(e.length/2)+1)):
                samples.append(tuple(e.a+a*e.tangent))
        if kind=='gable':
            rrect=np.asarray(poly.minimum_rotated_rectangle.exterior.coords[:4]);v=np.diff(np.vstack((rrect,rrect[0])),axis=0);long=v[np.argmax(np.linalg.norm(v,axis=1))];long=long/np.linalg.norm(long);short=np.array([long[1],-long[0]]);center=np.array([poly.centroid.x,poly.centroid.y]);width=max(abs(np.dot(np.array(q)-center,short)) for q in poly.exterior.coords)
            def h(x,z):return eave+(top-eave)*max(0.,1.-abs(np.dot(np.array([x,z])-center,short))/max(width,.25))
        else:
            # The hip uses the inner distance field, following the real polygon.
            center=np.array([poly.representative_point().x,poly.representative_point().y]);run=max(.5,min(4.8,Point(*center).distance(boundary)))
            def h(x,z):return eave+(top-eave)*min(1,Point(x,z).distance(boundary)/run)
        for x in np.arange(bounds[0]+.4,bounds[2],1.65):
            for z in np.arange(bounds[1]+.4,bounds[3],1.65):
                if poly.contains(Point(float(x),float(z))):samples.append((float(x),float(z)))
        for t in delaunay_triangles(MultiPoint(samples)).geoms:
            q=t.intersection(poly);parts=q.geoms if q.geom_type=='MultiPolygon' else [q]
            for obj in parts:
                if obj.geom_type=='Polygon' and obj.area>1e-6:cap(r,obj,h,roof_color)
        if kind=='gable':
            # Fill the triangular gable end(s) where the roof rises from eave.
            for e in edges(poly):
                xs=np.linspace(0,e.length,max(2,math.ceil(e.length/1.2)+1))
                for a,b in zip(xs[:-1],xs[1:]):
                    q0=e.point(a,eave);q1=e.point(b,eave);ya=h(q0[0],q0[2]);yb=h(q1[0],q1[2])
                    if max(ya,yb)>eave+.02:
                        builders['wall'].add_quad(q0,e.point(a,max(eave+.01,ya)),e.point(b,max(eave+.01,yb)),q1,color=trim_color)
    else:
        cap(r,poly,top-.24,roof_color)
        for e in edges(poly):
            e.bar(trim,e.length/2,top-.13,e.length,.26,.20,.015,trim_color)


def add_building(builders,pts_xz,ground,foundation,top,style):
    """Add one building after the compiler's complete geometry/cutout checks."""
    poly=orient(Polygon(pts_xz),sign=1.0)
    if poly.is_empty or not poly.is_valid or poly.area<.1:return False
    fs=edges(poly)
    if not fs:return False
    w,t,r=builders['wall'],builders['trim'],builders['roof']
    wall_color=rgb(style.get('facadeColor'),(.78,.76,.70))
    trim_color=rgb(style.get('trimColor'),(.87,.85,.80))
    roof_color=rgb(style.get('roofColor'),(.22,.24,.24))
    h=top-ground
    if h<=1.5:
        for e in fs:e.panel(w,0,e.length,foundation,top,color=wall_color)
        cap(r,poly,top,roof_color);return True
    roof_kind=style.get('roofShape','flat');rise=float(style.get('roofRiseM',0))
    rise=max(0.,min(h*.38,rise)) if roof_kind in ('gable','hipped','pitched') else 0.
    eave=top-rise
    floors=max(1,min(7,int(style.get('storeys',max(1,round((eave-ground)/3.2))))))
    first=ground+float(style.get('raisedEntryM',.12));first=min(first,eave-.8)
    floor_y=np.linspace(first,eave,floors+1)
    heading=math.radians(float(style.get('frontHeadingDeg',0)))
    front_vector=np.array([math.sin(heading),-math.cos(heading)])
    # Only attach the verified facade feature to the matching street-facing edge.
    candidates=[e for e in fs if e.length>=2.8]
    front=max(candidates,key=lambda e:float(np.dot(e.normal,front_vector))+.004*min(e.length,16)) if candidates else None
    bay_count=max(0,min(3,int(style.get('bayCount',0))))
    compact=style.get("detail")=="mid"
    for e in fs:
        e.panel(w,0,e.length,foundation,first,color=tuple(v*.86 for v in wall_color))
        if e.length<1.7:
            e.panel(w,0,e.length,first,eave,color=wall_color);continue
        spacing=float(style.get('windowSpacingM',3.0))
        if compact and e is not front:spacing*=1.22
        n=max(1,round(e.length/spacing));width=e.length/n
        for i,(base,upper) in enumerate(zip(floor_y[:-1],floor_y[1:])):
            floor_height=upper-base
            if floor_height<1.5:
                e.panel(w,0,e.length,base,upper,color=wall_color);continue
            for j in range(n):
                a=j*width;b=(j+1)*width;gap=min(.38,width*.22);x0=a+gap;x1=b-gap
                bottom=base+.48;head=upper-.48
                # Real projecting bay only where identified in the facade photo.
                is_bay=e is front and i>=int(style.get('bayStartStorey',0)) and bay_count>0 and j < bay_count
                if is_bay and width>=2.1:
                    e.panel(w,a,a+gap,base,upper,color=wall_color);e.panel(w,b-gap,b,base,upper,color=wall_color)
                    bay_front(e,builders,a+gap,b-gap,base,upper,float(style.get('bayDepthM',.52)),wall_color,trim_color)
                elif x1-x0>.3 and head-bottom>.35:
                    e.panel(w,a,b,base,bottom,color=wall_color);e.panel(w,a,b,head,upper,color=wall_color)
                    e.panel(w,a,x0,bottom,head,color=wall_color);e.panel(w,x1,b,bottom,head,color=wall_color)
                    if e is front and i==0 and j==n-1 and style.get('frontDoor',True):
                        door_bottom=base+.08
                        window(e,builders,x0,x1,bottom,head,wall_color,trim_color,-.27,compact=compact)
                        e.bar(t,(x0+x1)/2,(door_bottom+bottom)/2,x1-x0,.3,.18,-.10,trim_color)
                    else:window(e,builders,x0,x1,bottom,head,wall_color,trim_color,-.24,compact=compact)
                else:e.panel(w,a,b,base,upper,color=wall_color)
            # Continuous storey stringcourse / wood weatherboard detail, kept
            # lightweight with the recessed windows themselves made in 3D.
            e.bar(t,e.length/2,upper-.06,e.length,.12,.16,.05,trim_color)
            if e is front:
                e.bar(w,e.length/2,base+.22,e.length,.07,.07,.025,wall_color)
                e.bar(w,e.length/2,base+.36,e.length,.065,.07,.025,wall_color)
    roof_mesh(poly,builders,eave,top,roof_kind,roof_color,trim_color)
    return True
