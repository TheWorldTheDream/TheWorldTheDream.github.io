#!/usr/bin/env python3
"""Construct Sydney Town Hall's five independent, completed >=100m towers.

The OSM parent and separately mapped tower-part polygons form the exact massing
anchors. The individual elevation systems, crown shapes and materials follow
the architectural references recorded in the corresponding building dossiers.
"""
from __future__ import annotations
import json,math,zipfile
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.geometry import shape,box
from shapely.affinity import scale,translate,rotate
from shapely.geometry.polygon import orient
from gltf_util import REPO_ROOT, MeshBuilder,write_glb
from build_region import RasterGrid
import build_sf_civic_plaza_landmarks as kit

ROOT=REPO_ROOT
RAW=ROOT/"raw-sources/sydney/town-hall"
REGION=ROOT/"oceania/australia/new-south-wales/sydney/town-hall"
INVENTORY=RAW/"osm/tall.json"
METRO=ROOT/"raw-sources/sydney/metro/excluded.geojson"
GROUND=RasterGrid(json.loads((RAW/"raster/ground.json").read_text()))
kit.REGION=REGION

STYLES={
  "way/270316691":{"slug":"citigroup-centre","kind":"citigroup","stone":(.76,.77,.75),"glass":(.16,.28,.37),"frame":(.61,.68,.70),"spacing":3.35,"width":.78,"recess":.22},
  "way/173542966":{"slug":"st-martins-tower","kind":"st-martins","stone":(.76,.73,.65),"glass":(.11,.22,.30),"frame":(.19,.25,.28),"spacing":3.6,"width":.86,"recess":.48},
  "way/270316692":{"slug":"hilton-sydney","kind":"hilton","stone":(.70,.69,.65),"glass":(.19,.27,.32),"frame":(.56,.57,.55),"spacing":2.9,"width":.66,"recess":.22},
  "way/173542968":{"slug":"national-mutual-centre","kind":"national","stone":(.79,.81,.80),"glass":(.20,.40,.52),"frame":(.66,.71,.75),"spacing":3.2,"width":.88,"recess":.10},
  "way/104948255":{"slug":"town-hall-house","kind":"brutalist","stone":(.73,.65,.51),"glass":(.25,.31,.31),"frame":(.57,.52,.44),"spacing":3.05,"width":.55,"recess":.49},
}

def mesh(id,color,emissive=None,metal=.05):
    return MeshBuilder(id,base_color=(*color,1),metallic=metal,emissive=emissive or (0,0,0))

def polys(g):
    return [p for p in sh.get_parts(sh.make_valid(g)) if p.geom_type=="Polygon" and p.area>.05]

def yaw_of(g):
    coords=list(g.minimum_rotated_rectangle.exterior.coords)
    return min(((math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]))+90)%180-90 for a,b in zip(coords[:-1],coords[1:])),key=abs)

def local(g,lon,lat,yaw):
    dx=111320*math.cos(math.radians(lat))
    return rotate(scale(translate(g,-lon,-lat),dx,-110960,origin=(0,0)),-yaw,origin=(0,0))

class Tower(kit.Model):
    def __init__(self,f,row,parts):
        props=f["properties"];lon=props["centroidLon"];lat=props["centroidLat"]
        self.uid=props["uid"];self.cfg=STYLES[self.uid];self.row=row
        angle=yaw_of(local(shape(f["geometry"]),lon,lat,0))
        kit.YAW=math.radians(angle);kit.COS,kit.SIN=math.cos(kit.YAW),math.sin(kit.YAW)
        super().__init__(f,row["name"])
        self.angle=angle;self.lon=lon;self.lat=lat
        self.outer=self.footprint.buffer(0).simplify(.15,preserve_topology=True)
        part=parts.get(row.get("part"))
        self.tower=self.outer if part is None else local(shape(part["geometry"]),lon,lat,angle).intersection(self.outer.buffer(.5)).buffer(0).simplify(.15,preserve_topology=True)
        if self.tower.is_empty:raise ValueError("Tower part does not overlap its parent: "+self.uid)
        self.part=part
        self.stone=mesh("mat_concrete_architectural",self.cfg["stone"])
        self.trim=mesh("mat_stone_travertine_warm",tuple(min(1,c*1.10) for c in self.cfg["stone"]))
        self.glass=mesh("mat_glass_clear_structural",self.cfg["glass"],metal=.20)
        self.lit=mesh("mat_glass_clear_structural",tuple(min(1,c+.06) for c in self.cfg["glass"]),(.10,.07,.04),.14)
        self.frame=mesh("mat_metal_anodized_silver",self.cfg["frame"],metal=.38)
        self.dark=mesh("mat_metal_anodized_silver",(.19,.24,.27),metal=.24)
        self.roof=mesh("mat_concrete_architectural",(.36,.39,.40))
        self.led=mesh("mat_led_accent_secondary",(1,.84,.57),(1,.55,.24))
        self.gold=mesh("mat_metal_champagne_bronze",(.66,.48,.25),metal=.40)
        self.slots=[self.stone,self.trim,self.glass,self.lit,self.frame,self.dark,self.roof,self.led,self.gold]
        perim=[GROUND.sample(x,y) for p in sh.get_parts(shape(f["geometry"])) for x,y in p.exterior.coords]
        self.baseAlt=round(float(np.median(perim)),3)
        self.perimeter=[round(min(perim),3),round(max(perim),3)]
        self.tiers=[]
    def cap(self,g,y,mat=None):
        mat=mat or self.roof
        for p in polys(g):
            for t in sh.get_parts(sh.constrained_delaunay_triangles(p)):
                cs=list(t.exterior.coords)[:3]
                if sum(cs[i][0]*cs[(i+1)%3][1]-cs[(i+1)%3][0]*cs[i][1] for i in range(3))>0:cs.reverse()
                pts=np.array([self.point(x,y,z) for x,z in cs])
                mat.add_mesh(pts,np.array([0,1,2]),uv=pts[:,[0,2]]/4)
    def edges(self,g):
        for p in polys(g):
            for ring in [orient(p,sign=-1).exterior,*orient(p,sign=-1).interiors]:
                cs=list(ring.coords)
                for a,b in zip(cs[:-1],cs[1:]):
                    w=math.dist(a,b)
                    if w<.18:continue
                    f=kit.Facade.__new__(kit.Facade)
                    f.m=self;f.x=(a[0]+b[0])/2;f.z=(a[1]+b[1])/2;f.w=w
                    f.tx=(b[0]-a[0])/w;f.tz=(b[1]-a[1])/w;f.nx=-f.tz;f.nz=f.tx
                    f.angle=math.atan2(f.tz,f.tx)
                    yield f
    def foundation(self):
        self.cap(self.outer,.15,self.stone)
        dx=111320*math.cos(math.radians(self.lat))
        def bottom(p):
            X,_,Z=self.point(*p)
            return min(-2.8,GROUND.sample(self.lon+X/dx,self.lat-Z/110960)-self.baseAlt-2.5)
        for f in self.edges(self.outer):
            a=f.p(-f.w/2,0);b=f.p(f.w/2,0)
            self.quad(self.stone,(a[0],bottom(a),a[2]),(b[0],bottom(b),b[2]),(b[0],.15,b[2]),(a[0],.15,a[2]))
    def solid(self,g,lo,hi,mat=None):
        mat=mat or self.stone
        if hi-lo<.01:return
        for f in self.edges(g):
            f.quad(mat,(-f.w/2,lo,0),(f.w/2,lo,0),(f.w/2,hi,0),(-f.w/2,hi,0))
        self.cap(g,hi)
        self.record(g,lo,hi,0)
    def record(self,g,lo,hi,N):
        self.tiers.append({"bottomM":round(lo,3),"topM":round(hi,3),"storeysModeled":N,"areaM2":round(g.area,2),
            "localOutlineXZ":[[[round(x,2),round(z,2)] for x,z in p.exterior.coords] for p in polys(g)]})
    def wall(self,g,lo,hi,N,kind=None,upper=None):
        kind=kind or self.cfg["kind"];N=max(1,N);h=(hi-lo)/N
        cfg=self.cfg
        for f in self.edges(g):
            def front(mat,u0,u1,y0,y1,d=0):
                if u1-u0>1e-3 and y1-y0>1e-3:f.quad(mat,(u0,y0,d),(u1,y0,d),(u1,y1,d),(u0,y1,d))
            if f.w<1.65:
                front(self.stone,-f.w/2,f.w/2,lo,hi);continue
            spacing=cfg["spacing"] if kind!="podium" else 4.8
            count=max(1,round(f.w/spacing));bay=f.w/count
            fraction=cfg["width"] if kind!="podium" else .82
            depth=cfg["recess"] if kind!="podium" else .35
            start=-f.w/2
            if kind=="st-martins":
                fraction=.91;depth=.55
            elif kind=="brutalist":
                fraction=.62;depth=.67
            elif kind=="hilton":
                fraction=.65;depth=.15
            for i in range(N):
                y0=lo+i*h;y1=y0+h
                bottom=y0+h*(.30 if kind in ("st-martins","brutalist") else .18)
                top=y1-h*(.12 if kind!="hilton" else .09)
                frame=self.stone if kind not in ("citigroup","national") else self.frame
                front(frame,start,-start,y0,bottom)
                front(frame,start,-start,top,y1)
                if kind=="st-martins":
                    # White projecting floor blades, behind the dark vertical beams.
                    a=y0+h*.09;b=y0+h*.32;d=.36
                    front(self.trim,start,-start,a,b,d)
                    f.quad(self.trim,(start,b,d),(-start,b,d),(-start,b,0),(start,b,0))
                    f.quad(self.trim,(start,a,0),(-start,a,0),(-start,a,d),(start,a,d))
                for j in range(count):
                    left=start+(j+.5)*bay-fraction*bay/2;right=start+(j+.5)*bay+fraction*bay/2
                    if j==0:front(self.stone,start,left,bottom,top)
                    front(self.stone,right,min(-start,right+(1-fraction)*bay),bottom,top)
                    reveal_x=.13 if kind=="brutalist" else 0
                    inner_left=left+reveal_x;inner_right=right-reveal_x
                    inner_y0=bottom+.12 if kind=="brutalist" else bottom
                    inner_y1=top-.12 if kind=="brutalist" else top
                    glazing=self.lit if (i*13+j*7+len(self.uid))%23<4 else self.glass
                    front(glazing,inner_left,inner_right,inner_y0,inner_y1,-depth)
                    f.quad(self.stone,(left,bottom,0),(inner_left,inner_y0,-depth),(inner_left,inner_y1,-depth),(left,top,0))
                    f.quad(self.stone,(inner_right,inner_y0,-depth),(right,bottom,0),(right,top,0),(inner_right,inner_y1,-depth))
                    f.quad(self.trim,(inner_left,inner_y0,-depth),(left,bottom,0),(right,bottom,0),(inner_right,inner_y0,-depth))
                    f.quad(self.stone,(left,top,0),(inner_left,inner_y1,-depth),(inner_right,inner_y1,-depth),(right,top,0))
                    if kind in ("citigroup","national","hilton","podium"):
                        # Secondary metal mullions inside the actual window opening.
                        u=(inner_left+inner_right)/2
                        front(self.frame,u-.035,u+.035,inner_y0,inner_y1,-depth+.075)
                        f.quad(self.frame,(u-.035,inner_y0,-depth),(u-.035,inner_y0,-depth+.075),(u-.035,inner_y1,-depth+.075),(u-.035,inner_y1,-depth))
                    if kind=="st-martins":
                        # Photo shows narrow secondary glazing jambs recessed well behind
                        # the large white floor blades and dark primary girders.
                        for fraction_u in (1/3,2/3):
                            u=inner_left+(inner_right-inner_left)*fraction_u
                            f.box(self.frame,u,(inner_y0+inner_y1)/2,-depth+.035,.055,inner_y1-inner_y0,.085)
                    if kind=="brutalist":
                        a=left-.16;b=right+.16
                        # Sloping cast-concrete sill, with thick projecting
                        # nosing and deep shadow, characteristic of the original.
                        f.quad(self.trim,(a,bottom-.10,.24),(b,bottom-.10,.24),(b,bottom+.14,-.06),(a,bottom+.14,-.06))
                        front(self.trim,a,b,bottom-.22,bottom-.10,.24)
                        f.quad(self.trim,(a,bottom-.22,0),(b,bottom-.22,0),(b,bottom-.22,.24),(a,bottom-.22,.24))
                        if self.uid=="way/104948255":
                            # Town Hall House's prefabricated hood projects into each
                            # opening, giving the photo-observed deep triangular shadow.
                            # The sloped soffit, solid nosing and both triangular ends
                            # are independent cast-concrete geometry, not window texture.
                            h0=top-.13;h1=top+.17
                            f.quad(self.trim,(left,h1,.02),(right,h1,.02),(right,h0,.31),(left,h0,.31))
                            f.quad(self.stone,(left,h0,.31),(right,h0,.31),(right,h0-.15,.31),(left,h0-.15,.31))
                            f.quad(self.trim,(left,h0-.15,.31),(right,h0-.15,.31),(inner_right,top-.22,-.17),(inner_left,top-.22,-.17))
                            f.triangle(self.stone,(left,h1,.02),(left,h0,.31),(left,h0-.15,.31))
                            f.triangle(self.stone,(right,h1,.02),(right,h0-.15,.31),(right,h0,.31))
                    if kind=="podium" and j%3==0:
                        f.box(self.led,(left+right)/2,bottom+.12,-depth+.06,(right-left)*.48,.07,.09)
            if kind in ("st-martins","hilton","national","citigroup"):
                sep=2 if kind in ("citigroup","national") else (3 if kind=="st-martins" else 1)
                for k in range(1,count,sep):
                    w=.32 if kind=="hilton" else (.42 if kind=="citigroup" else .55)
                    mat=self.dark if kind=="st-martins" else self.trim
                    f.box(mat,start+k*bay,(lo+hi)/2,.13,w,hi-lo,.46 if kind=="st-martins" else .28)
            if kind in ("podium","brutalist"):
                f.cornice(hi-.06)
        roof=g.difference(upper) if upper is not None else g
        self.cap(roof,hi);self.record(g,lo,hi,N)
    def write(self):
        # Collapse only identical mesh vertex attributes; reduce repeated
        # coplanar masonry and glass panel data without changing appearance.
        for b in self.slots:
            if not b.vertex_count:continue
            p=np.concatenate(b.positions);n=np.concatenate(b.normals);uv=np.concatenate(b.uvs);idx=np.concatenate(b.indices)
            _,first,inv=np.unique(np.concatenate((p,n,uv),axis=1),axis=0,return_index=True,return_inverse=True)
            b.positions=[p[first]];b.normals=[n[first]];b.uvs=[uv[first]];b.indices=[inv[idx].astype(np.uint32)];b._vertex_count=len(first)
        return write_glb(REGION/"landmarks"/(self.cfg["slug"]+".glb"),self.slots,self.row["name"])

def inset(g,sx,sz,dx=0,dz=0):
    return translate(scale(g,sx,sz,origin="center"),dx,dz)

def citigroup(m):
    g=m.outer;t=m.tower
    podium_top=19.0
    m.wall(g,.15,podium_top,4,"podium",upper=t)
    upper=inset(t,.87,.89)
    m.wall(t,podium_top,186.0,39,"citigroup",upper=upper)
    m.wall(upper,186.0,199.4,3,"citigroup")
    x0,z0,x1,z1=upper.bounds;cx=(x0+x1)/2;cz=(z0+z1)/2
    # The tallest roof is a stepped composition of projecting pale awnings,
    # as photographed and explicitly described by the original builder.
    cap=inset(upper,.95,.92)
    m.solid(cap,199.4,203.8,m.trim)
    for f in m.edges(cap):
        f.box(m.trim,0,204.65,.20,f.w+.9,1.30,1.2)
        f.box(m.frame,0,205.65,.28,f.w+.45,.50,.95)
    # Offset tapered metal spire, 206 m roof and recorded 243 m peak.
    spire_x=cx+.9;spire_z=cz-.6
    m.cylinder(m.frame,spire_x,205.9,spire_z,1.05,.63,3.2,32)
    m.cylinder(m.trim,spire_x,209.1,spire_z,.40,.08,33.9,24)
    # Warm façade/podium accent and subtle tower lights; no photo texture.
    m.record(cap,203.8,243,0)

def st_martins(m):
    g=m.outer;t=m.tower
    m.wall(g,.15,12.7,3,"podium",upper=t)
    m.wall(t,12.7,126.4,36,"st-martins")
    m.solid(t,126.4,133,m.dark)
    x0,z0,x1,z1=t.bounds
    # Photograph shows a distinct crown with pale broad mechanical panels
    # articulated by dark vertical columns and a pale horizontal rim.
    for f in m.edges(t):
        for u in np.linspace(-f.w/2+1.5,f.w/2-1.5,max(2,round(f.w/6))):
            f.box(m.trim,float(u),129.75,.16,f.w/max(2,round(f.w/6))-.35,5.25,.30)
        f.box(m.trim,0,132.75,.12,f.w+.12,.38,.50)
    m.box(m.roof,(x0+x1)/2,132.7,(z0+z1)/2,8.8,.45,8.6)

def hilton(m):
    g=m.outer;t=m.tower
    m.wall(g,.15,19.3,5,"podium",upper=t)
    # Separate broad, low podium and office wings documented in the retrofit
    # with the much narrower original hotel tower above.
    wing=g.difference(t.buffer(.6)).buffer(0)
    if not wing.is_empty:
        x0,z0,x1,z1=g.bounds
        eastern=wing.intersection(box(x0,z0,x1,z1)).intersection(box(x1-30,z0+1,x1,z1-1)).buffer(0)
        if eastern.area>35:
            m.wall(eastern,19.3,31.0,3,"podium")
    m.wall(t,19.3,126.5,39,"hilton")
    crown=inset(t,.95,.94)
    m.solid(crown,126.5,131,m.stone)
    for f in m.edges(crown):
        f.cornice(130.4)
        n=max(1,round(f.w/3.1))
        for u in np.linspace(-f.w/2+.5,f.w/2-.5,n):
            f.box(m.dark,float(u),128.35,.06,.55,2.8,.15)

def national(m):
    t=m.tower
    m.wall(t,.15,10.8,2,"podium")
    # Actual three broad exposed structural-frame bays per façade enclosing
    # continuous dark-blue glazed walls. The podium has bronze/glass-brick
    # cladding from the documented 2019 refurbishment.
    for f in m.edges(t):
        f.box(m.gold,0,8.9,.12,f.w-.18,1.8,.25)
        length=f.w
        lo=10.8;top=118.2;N=28;storey=(top-lo)/N
        columns=4;cw=1.28
        offsets=np.linspace(-length/2+cw/2,length/2-cw/2,columns)
        for u in offsets:
            f.box(m.trim,float(u),(lo+123)/2,.17,cw,123-lo,.55)
        for u,v in zip(offsets[:-1],offsets[1:]):
            left=u+cw/2;right=v-cw/2
            # Secondary pane groups recessed behind the primary stone frame.
            n=max(3,round((right-left)/2.3))
            grid=np.linspace(left,right,n+1)
            for i in range(N):
                y0=lo+i*storey;y1=y0+storey
                for j,(a,b) in enumerate(zip(grid[:-1],grid[1:])):
                    glass=m.lit if (i*5+j*17)%27<4 else m.glass
                    f.quad(glass,(float(a),y0,-.35),(float(b),y0,-.35),(float(b),y1,-.35),(float(a),y1,-.35))
                    f.quad(m.frame,(float(a),y0,-.30),(float(b),y0,-.30),(float(b),y0+.15,-.30),(float(a),y0+.15,-.30))
                    f.box(m.frame,float(a),(y0+y1)/2,-.29,.07,y1-y0,.09)
            f.box(m.dark,(left+right)/2,lo+.39,-.15,right-left,.75,.42)
        f.box(m.trim,0,(118.2+123)/2,.08,f.w+0.1,4.8,.85)
        f.box(m.trim,0,122.8,.12,f.w+.25,.38,.90)
    m.cap(t,123,m.roof);m.record(t,10.8,123,28)
    x0,z0,x1,z1=t.bounds;cx=(x0+x1)/2;cz=(z0+z1)/2
    for i in (-1,1):m.box(m.roof,cx+i*2.3,122.4,cz,4.2,.8,4.5)

def town_house(m):
    t=m.tower
    x0,z0,x1,z1=t.bounds
    # Expressed opaque south-east service core extends well above the main
    # building roof; its tall finely grooved concrete wall is directly visible
    # in the 2026 Sydney Tower photograph and municipal heritage inventory.
    core=t.intersection(box(x1-10.5,z1-18.0,x1+1,z1+1)).buffer(0)
    if core.area<10:core=inset(t,.32,.42,x1*.33,z1*.12)
    body=t.difference(core).buffer(0)
    if body.area<.5*t.area:body=t
    waist=inset(body,.91,.88)
    m.wall(body,.15,24.7,6,"brutalist",upper=waist)
    m.wall(waist,24.7,35.2,2,"podium",upper=body)
    for f in m.edges(body):
        if f.w<5.4:continue
        for u in np.linspace(-f.w/2+1.0,f.w/2-1.0,max(2,round(f.w/5.7))):
            f.box(m.trim,float(u),29.9,.02,.69,10.4,.82)
    m.wall(body,35.2,86.2,15,"brutalist")
    m.solid(core,.15,100,m.stone)
    for f in m.edges(core):
        for u in np.arange(-f.w/2+.36,f.w/2-.20,.55):
            f.box(m.trim,float(u),50.0,.03,.075,99.2,.12)
    # Grouped white rooftop air-handling units alongside the expressed core.
    # Plant roof around 86m; core reaches canonical 100m maximum.
    c=body.centroid;bx,bz=c.x,c.y
    m.box(m.trim,bx+3.5,88.4,bz-4.0,8.0,4.3,10.8)
    for j in range(4):
        for k in range(2):
            x=bx-5.0+j*2.45;z=bz-2.8+k*2.65
            m.box(m.frame,x,87.5,z,2.2,2.4,2.1)
            for v in range(4):m.box(m.dark,x,88.75,z-.72+v*.46,1.9,.08,.075)
        m.box(m.dark,bx-5.0+j*2.45,89.1,bz-4.7,.18,5.5,.18)
    for f in m.edges(body):
        f.box(m.trim,0,86.35,.06,f.w,.42,.40)

def main():
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument("--ranks",nargs="+",type=int);args=parser.parse_args()
    rows=[{**r,"part":r["parts"][0] if r["parts"] else None} for r in json.loads(INVENTORY.read_text())["buildings"]]
    if {r["uid"] for r in rows}!=set(STYLES):
        raise ValueError("Town Hall inventory changed. Review new identifiers before compiling.")
    with zipfile.ZipFile(RAW/"osm/town-hall.zip") as z:
        features=json.loads(z.read("town-hall/building.geojson"))["features"]
    rows_byid={f["properties"]["uid"]:f for f in features}
    raw_parts=RAW/"osm/building-parts.geojson"
    if raw_parts.exists():source=json.loads(raw_parts.read_text())["features"]
    else:source=json.loads(METRO.read_text())["features"]
    parts={f["properties"]["uid"]:f for f in source}
    functions={"citigroup":citigroup,"st-martins":st_martins,"hilton":hilton,"national":national,"brutalist":town_house}
    details_path=RAW/"tower-model-details.json"
    results=json.loads(details_path.read_text()) if args.ranks else {}
    for row in rows:
        if args.ranks and row["rank"] not in args.ranks:continue
        t=Tower(rows_byid[row["uid"]],row,parts);t.foundation()
        functions[t.cfg["kind"]](t)
        stats=t.write()
        x0,z0,x1,z1=t.outer.bounds;p0,q0,p1,q1=t.tower.bounds
        results[row["uid"]]={"slug":t.cfg["slug"],"baseAltM":t.baseAlt,"perimeterGroundM":t.perimeter,"yaw":t.angle,
                "parentFootprintM":[round(x1-x0,3),round(z1-z0,3)],"towerFootprintM":[round(p1-p0,3),round(q1-q0,3)],
                "partUID":row.get("part"),"modelTiers":t.tiers,"stats":stats}
        print(row["name"],stats,flush=True)
    details_path.write_text(json.dumps(results,indent=2)+"\n")
if __name__=="__main__":main()
