#!/usr/bin/env python3
"""Seventeen source-mapped Financial District high-rises and their exterior systems.

Primary massing is based on OSM building outlines and tagged parts. Individually
sculpted façade and roof systems are constrained by the independently reviewed
photographs and USGS 3DEP roof-return cross sections documented in each dossier.
"""
from __future__ import annotations
import json, math, zipfile
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.geometry import shape, box, Polygon, Point
from shapely.affinity import translate,scale,rotate
from shapely.ops import unary_union
from build_region import RasterGrid
from gltf_util import MeshBuilder, REPO_ROOT, write_glb

BASE=REPO_ROOT/"raw-sources/san-francisco/montgomery-market"
REGION=REPO_ROOT/"north-america/united-states/california/san-francisco/montgomery-market"
PARTS=BASE/"osm/building-parts.geojson"
GROUND=RasterGrid(json.loads((BASE/"raster/ground.json").read_text()))

# Stone, glazing and architectural articulation transcribed from each facade
# photo, with separate dimensioned bay systems. The third color is mullions.
# Body roof height is separately constrained by LiDAR and published crown.
STYLES={
 "way/32963382": dict(slug="575-market-street", stone=(.79,.76,.64),glass=(.37,.43,.45),frame=(.55,.53,.47), style="grid", spacing=3.05, width=.62, recess=.32, crown=2.8, base=8.4, obs="Light cream repetitive square recessed windows, exceptionally regular broad slab with narrow side, elongated uninterrupted mass and stepped small entrance podium."),
 "way/32963370": dict(slug="44-montgomery",stone=(.82,.84,.83),glass=(.15,.23,.29),frame=(.75,.79,.81),style="vertical",spacing=2.75,width=.72,recess=.18,crown=3.3,base=8.9,obs="Slender broad-faced International-style tower, dense silver-white vertical mullions, dark blue narrow recessed window strips and a continuous horizontal roof rim. Large low podium follows actual source parts."),
 "way/32963344": dict(slug="one-sansome-street",stone=(.60,.76,.75),glass=(.34,.62,.65),frame=(.70,.81,.81),style="horizontal",spacing=3.1,width=.83,recess=.12,crown=4.8,base=13.7,obs="Pale green-blue window walls with repeated light horizontal floor spandrels, broad stone and curved entrance lower façade. Historic bank pavilion physically attached within the mapped larger podium."),
 "way/32946671": dict(slug="mckesson-plaza",stone=(.43,.38,.29),glass=(.21,.23,.20),frame=(.39,.37,.31),style="vertical",spacing=2.42,width=.58,recess=.37,crown=3.0,base=9.1,obs="Brown-tan office tower with strong repetitive dark vertical recesses, continuous slender masonry piers, eight-sided chamfered plan and flat setback mechanical cap."),
 "way/148716020": dict(slug="one-montgomery-tower",stone=(.67,.48,.36),glass=(.20,.29,.39),frame=(.56,.46,.41),style="grid",spacing=3.0,width=.73,recess=.24,crown=3.0,base=7.3,obs="Warm reddish-tan cladding in large squared dark blue glazing grid; flat crown, chamfered corners and wide orthogonal mass above retail and parking base."),
 "way/132125167": dict(slug="333-bush-street",stone=(.78,.65,.48),glass=(.32,.35,.35),frame=(.64,.52,.39),style="stepped",spacing=3.0,width=.60,recess=.30,crown=.5,base=10.4,obs="Warm pale beige articulated stone grid with major center and side bays, distinct repeated stepbacks forming a sculpted tower crown. OSM contains dozens of individually height-tagged projections."),
 "way/129142347": dict(slug="russ-building",stone=(.72,.64,.47),glass=(.27,.29,.25),frame=(.63,.53,.37),style="gothic",spacing=3.15,width=.57,recess=.42,crown=.6,base=8.5,obs="Neo-Gothic tan tower, Gothic upper crown, deep lancet-like window bands and stepped U-shaped lower west wings; actual OSM tier polygons record 16, 22, 24, 27 and 32 storeys and highest crown."),
 "way/941649701": dict(slug="595-market-street",stone=(.80,.81,.79),glass=(.14,.24,.31),frame=(.74,.77,.78),style="horizontal",spacing=3.15,width=.94,recess=.10,crown=2.4,base=9.5,obs="Strong white horizontal bands alternating nearly continuous dark ribbon glazing; wide square slab with glass entrance base and horizontal top cap."),
 "way/132125159": dict(slug="101-montgomery",stone=(.72,.72,.70),glass=(.28,.37,.40),frame=(.61,.62,.61),style="grid",spacing=3.20,width=.64,recess=.44,crown=2.4,base=8.4,obs="Long narrow footplate, lightly sculpted silver-beige masonry grid, dark recessed rectangular bays with deep shadow at head, strongly vertical rows above adjoining older lower part."),
 "way/79377223": dict(slug="33-new-montgomery",stone=(.66,.65,.59),glass=(.28,.38,.43),frame=(.49,.52,.51),style="grid",spacing=3.1,width=.65,recess=.27,crown=13.716,base=8.4,obs="Contemporary stone grid with tall continuous dark vertical glazed strip, side recessed balconies/vertical panels, pale arched clock-tower cap and finial. Four CTBUH photographer views include roof oblique and named street entry."),
 "way/260282390": dict(slug="shell-building",stone=(.78,.78,.72),glass=(.24,.28,.31),frame=(.63,.65,.61),style="deco",spacing=2.27,width=.48,recess=.35,crown=12,base=8.5,obs="Tall restrained Art Deco vertical fins and narrow recessed slots, shoulder setbacks and faceted tapering upper crown. Lower ten-storey portion is mapped separately in OSM."),
 "relation/3492880": dict(slug="88-kearny-street",stone=(.85,.80,.65),glass=(.16,.33,.38),frame=(.65,.63,.54),style="rounded",spacing=3.25,width=.83,recess=.16,crown=10,base=8.2,obs="Distinct cream masonry and horizontal dark green-blue ribbons on the rounded multistory street corner; two long gridded flanks, flattened parapet and set-back roof volume."),
 "way/132125163": dict(slug="180-montgomery-street",stone=(.58,.57,.53),glass=(.21,.24,.25),frame=(.48,.47,.44),style="horizontal",spacing=3.65,width=.88,recess=.40,crown=3.6,base=8.1,obs="Deep dark horizontal window recesses with broad gray-brown alternating slab bands and intermittent vertical chunky support piers. Rectangular slab, short podium and simple raised cap."),
 "way/132125166": dict(slug="100-montgomery-street",stone=(.66,.62,.55),glass=(.30,.43,.43),frame=(.73,.70,.59),style="vertical",spacing=2.35,width=.64,recess=.16,crown=4.2,base=7.4,obs="Slender champagne metal vertical fins alternate with integral stone and reflective pale gold-blue strips; thin roof rim, darker ground-floor recessed glass plate."),
 "way/149840694": dict(slug="71-stevenson-street",stone=(.79,.73,.65),glass=(.24,.28,.31),frame=(.56,.46,.43),style="stepped",spacing=3.2,width=.56,recess=.36,crown=10.0,base=8.0,obs="Postmodern cream masonry high-rise, tall pale vertical piers and dark stacked windows, asymmetric upper setbacks, deep dark shadow slots and central projecting pitched gable roof, confirmed by CTBUH street and elevated photos."),
 "way/79377189": dict(slug="kpmg-building",stone=(.67,.65,.56),glass=(.26,.49,.53),frame=(.61,.63,.60),style="stepped",spacing=2.75,width=.69,recess=.24,crown=7.0,base=8.5,obs="Distinct green-blue rectangular windows in stone grid, broad lower façade and a much narrower taller center wing with repeated vertical fins and asymmetric setbacks; chamfered high crown."),
 "way/942665601": dict(slug="225-bush-street",stone=(.65,.67,.66),glass=(.25,.29,.31),frame=(.62,.63,.61),style="classical",spacing=3.25,width=.52,recess=.37,crown=4.2,base=8.0,obs="1920s broad masonry office tower, square punched windows and ornate projecting cornice with an upper classical colonnaded attic; actual broad source footprint."),
}


# Close-range façade detail follows the already reviewed individual photographs.
# Dimensions of these narrow members are proportional estimates, not survey data.
DETAIL_NOTES={
 "way/32963382":"Narrow recessed metal sash, solid rectangular head/sill and upright jambs around the regular punched-window grid; restrained entrance-frame relief and continuous crown coping.",
 "way/941649701":"Thin charcoal mullions divide the continuous ribbon glass while separate shallow metallic head/sill tracks follow the pale projecting horizontal bands.",
 "way/132125159":"Deep square windows carry recessed metallic jambs and heads, a narrow projecting bowed stone sill and lower facade relief, following the prominent bay-window frames in the close photograph.",
 "way/79377223":"Independent vertically continuous dark glazing bays, discreet frame edges and inset joints, plus the arched clock crown with two adjoining photographed clock faces, symmetric opposite faces, slim radial hour marks and external finial.",
 "relation/3492880":"Curved corner ribbon windows retain their continuous horizontal character; the long planar wings have distinct squared punched-window frames. Slender glazing mullions, lobby posts and the rounded street-corner crown follow the photographed facade. Highest interior 3DEP class-1 return is 109.205m at local X -8.39m, Z -12.86m, supporting that crown location; published maximum 110.6m retained.",
 "way/132125163":"Deep ribbon windows subdivided by slim charcoal metal mullions and continuous inset rails; projecting wide gray masonry piers break the long horizontal bands at regular structural bay divisions.",
 "way/132125166":"Narrow champagne vertical metal glazing fins, split-pane mullions and slender horizontal intermediate rails, with physically recessed lower glazed entry bays.",
 "way/149840694":"Pale structural piers frame tall vertical bands of darker inset window and spandrel panels. The photographed central gable includes a recessed dark louvring grille and closely spaced physical roof ribs.",
 "way/79377189":"Thin vertical metal jambs, sash divisions and inset horizontal rails define the green glazing in the independent stone grid. Tall projecting pale ribs and the physical setback coping reinforce the observed upper profile.",
}

# Inset frame finish and typical face width (metres).  Broad modernist bands
# use the dark slim mullion finish observed in the street photographs.
DETAIL_SASH={
 "way/32963382":((.43,.43,.40),.064,0),
 "way/941649701":((.29,.34,.36),.055,2),
 "way/132125159":((.51,.54,.53),.085,0),
 "way/79377223":((.45,.48,.49),.065,0),
 "relation/3492880":((.57,.56,.51),.058,1),
 "way/132125163":((.25,.28,.28),.065,2),
 "way/132125166":((.75,.70,.59),.075,1),
 "way/149840694":((.46,.40,.35),.072,0),
 "way/79377189":((.56,.59,.57),.067,1),
}

def load(path):return json.loads(path.read_text())
def polygons(g):
    return [p for p in sh.get_parts(sh.make_valid(g)) if p.geom_type=="Polygon" and p.area>.1]

def union(gs):
    return unary_union([g for g in gs if not g.is_empty]).buffer(0)

def axis_angle(poly):
    c=list(poly.minimum_rotated_rectangle.exterior.coords)
    return min(((math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]))+90)%180-90 for a,b in zip(c,c[1:])),key=abs)

def mesh(id,color,emissive=None,metal=.06):
    return MeshBuilder(id,base_color=(*color,1),metallic=metal,emissive=emissive or (0,0,0))

class Tower:
    def __init__(self,feature,item):
        self.feature=feature
        self.uid=feature["properties"]["uid"]
        self.item=item
        self.style=STYLES[self.uid]
        self.height=item["heightM"]
        self.floors=int(item["floors"])
        p=feature["properties"]
        self.lon=p["centroidLon"];self.lat=p["centroidLat"]
        self.dx=111320*math.cos(math.radians(self.lat))
        self.base=round(float(np.median([GROUND.sample(x,y) for g in sh.get_parts(shape(feature["geometry"])) for x,y in g.exterior.coords])),3)
        local=scale(translate(shape(feature["geometry"]),-self.lon,-self.lat),self.dx,-110960,origin=(0,0))
        self.yaw=axis_angle(local);angle=math.radians(self.yaw)
        self.cos,self.sin=math.cos(angle),math.sin(angle)
        self.footprint=rotate(local,-self.yaw,origin=(0,0)).buffer(0).simplify(.12,preserve_topology=True)
        cfg=self.style
        self.stone=mesh("mat_stone_travertine_warm" if cfg["style"] in ("gothic","classical","grid","deco","rounded","stepped") else "mat_concrete_architectural",cfg["stone"])
        self.trim=mesh("mat_stone_travertine_warm",tuple(min(1.,c*1.15) for c in cfg["stone"]))
        self.glass=mesh("mat_glass_clear_structural",cfg["glass"],metal=.18)
        self.lit=mesh("mat_glass_clear_structural",tuple(min(1.,c+.08) for c in cfg["glass"]),(.11,.075,.035),.14)
        self.frame=mesh("mat_metal_anodized_silver",cfg["frame"],metal=.34)
        self.roof=mesh("mat_concrete_architectural",(.34,.35,.35))
        self.led=mesh("mat_led_accent_secondary",(1.,.75,.44),(.8,.43,.13))
        self.beacon=mesh("mat_led_accent_primary",(.95,.22,.15),(.75,.035,.025))
        if self.uid in DETAIL_SASH:
            self.frame.base_color=[*DETAIL_SASH[self.uid][0],1]
        self.materials=[self.stone,self.trim,self.glass,self.lit,self.frame,self.roof,self.led,self.beacon]
        self.tiers=[]
        self.used_parts=[]
    def local(self,g):
        return rotate(scale(translate(g,-self.lon,-self.lat),self.dx,-110960,origin=(0,0)),-self.yaw,origin=(0,0))
    def xyz(self,x,z,y):
        return (x*self.cos-z*self.sin,y,x*self.sin+z*self.cos)
    def quad(self,mat,a,b,c,d):
        mat.add_quad(*(self.xyz(*p) for p in [a,b,c,d]))
    def box(self,mat,x,z,y,w,l,h,yaw=0):
        mat.add_box(*self.xyz(x,z,y),w,h,l,yaw=math.radians(self.yaw)+yaw,cap_bottom=True,uv_meter_tile=4)
    def roof_surface(self,poly,y,mat=None):
        mat=mat or self.roof
        for p in polygons(poly):
            for triangle in sh.get_parts(sh.constrained_delaunay_triangles(p)):
                cs=list(triangle.exterior.coords)[:3]
                if sum(cs[i][0]*cs[(i+1)%3][1]-cs[(i+1)%3][0]*cs[i][1] for i in range(3))>0:cs.reverse()
                pts=np.array([self.xyz(x,z,y) for x,z in cs])
                mat.add_mesh(pts,np.array([0,1,2]),uv=pts[:,[0,2]]/3.5)
    def edges(self,poly):
        for p in polygons(sh.orient_polygons(poly,exterior_cw=True)):
            for loop in (p.exterior,*p.interiors):
                coords=list(loop.coords)
                for a,b in zip(coords,coords[1:]):
                    w=math.hypot(b[0]-a[0],b[1]-a[1])
                    if w<.13:continue
                    tx=(b[0]-a[0])/w;tz=(b[1]-a[1])/w
                    yield a,b,w,tx,tz

    def foundation(self):
        self.roof_surface(self.footprint,.18,self.stone)
        for a,b,w,tx,tz in self.edges(self.footprint):
            def low(p):
                x,_,z=self.xyz(p[0],p[1],0)
                return min(-2.8,GROUND.sample(self.lon+x/self.dx,self.lat-z/110960)-self.base-2.5)
            self.quad(self.stone,(a[0],a[1],low(a)),(b[0],b[1],low(b)),(b[0],b[1],.18),(a[0],a[1],.18))

    def flat_walls(self,poly,lo,hi,mat):
        if hi-lo<.01:return
        for a,b,*_ in self.edges(poly):
            self.quad(mat,(a[0],a[1],lo),(b[0],b[1],lo),(b[0],b[1],hi),(a[0],a[1],hi))
    def solid(self,poly,lo,hi,wall=None,roof=None):
        if poly.is_empty or hi<=lo+.02:return
        self.flat_walls(poly,lo,hi,wall or self.stone)
        self.roof_surface(poly,hi,roof or self.roof)
    def facade(self,poly,lo,hi,storeys,kind=None):
        if hi<=lo+.05 or poly.is_empty:return
        cfg=self.style;kind=kind or cfg["style"]
        storeys=max(1,storeys);fh=(hi-lo)/storeys
        frac=cfg["width"];depth=cfg["recess"]
        if kind=="lobby":frac=.80;depth=.37
        elif kind=="classical":frac=.49
        elif kind in ("gothic","deco"):frac=min(frac,.60)
        for a,b,w,tx,tz in self.edges(poly):
            # Only the rounded Kearny Street corner has the continuous horizontal
            # window bands; the long wings retain their photographed stone grid.
            rounded_corner=(kind=="rounded" and w<4.2 and (a[0]+b[0])/2<-6 and (a[1]+b[1])/2<-7)
            edge_kind="grid" if kind=="rounded" and not rounded_corner else kind
            vertical=edge_kind in ("vertical","deco")
            horizontal=edge_kind in ("horizontal","rounded")
            edge_frac=.63 if kind=="rounded" and not rounded_corner else (.94 if rounded_corner else frac)
            nx,nz=-tz,tx
            def pt(u,y,d=0):return (a[0]+tx*u+nx*d,a[1]+tz*u+nz*d,y)
            def front(mat,u0,u1,y0,y1,d=0):
                if u1-u0>.001 and y1-y0>.001:self.quad(mat,pt(u0,y0,d),pt(u1,y0,d),pt(u1,y1,d),pt(u0,y1,d))
            def block(mat,u,y,d,ww,hh,dd):
                x,z,yy=pt(u,y,d);self.box(mat,x,z,yy,ww,dd,hh,math.atan2(tz,tx))
            if w<1.30 and not rounded_corner:
                front(self.stone,0,w,lo,hi);continue
            n=max(1,round(w/cfg["spacing"]));bay=w/n
            for i in range(storeys):
                y0=lo+i*fh;y1=y0+fh
                gutter=fh*(.13 if vertical else (.30 if horizontal else .20))
                bot=y0+gutter;top=y1-fh*(.11 if vertical else .08)
                front(self.stone,0,w,y0,bot)
                front(self.stone,0,w,top,y1)
                if horizontal:
                    # Projecting continuous slab strip, real horizontal geometry.
                    bb=y0+gutter*.16;bt=y0+gutter*.80
                    front(self.trim,0,w,bb,bt,.15)
                    self.quad(self.trim,pt(0,bt,.15),pt(w,bt,.15),pt(w,bt,0),pt(0,bt,0))
                    self.quad(self.trim,pt(0,bb,0),pt(w,bb,0),pt(w,bb,.15),pt(0,bb,.15))
                elif kind in ("classical","gothic","deco") and i%5==0:
                    block(self.trim,w/2,y0+.10,.11,w,.20,.32)
                for k in range(n):
                    u0=k*bay;u1=(k+1)*bay;gap=bay*(1-edge_frac)/2
                    left=u0+gap;right=u1-gap
                    if k==0:front(self.stone,u0,left,bot,top)
                    front(self.stone,right,min(w,u1+gap),bot,top)
                    if self.uid=="way/79377223" and w>=26 and k==n//2 and kind!="lobby":
                        # The documented dark glazed vertical strip interrupts
                        # the typical stone grid. Build its own continuous bay.
                        front(self.glass,left,right,y0+.045,y1-.045,.028)
                        block(self.frame,left+.025,(y0+y1)/2,.046,.055,fh-.09,.054)
                        block(self.frame,right-.025,(y0+y1)/2,.046,.055,fh-.09,.054)
                        continue
                    # Glazing truly recessed behind the aperture's four reveal faces.
                    glass=self.lit if ((i*11+k*7+len(self.uid))%23)<4 else self.glass
                    front(glass,left,right,bot,top,-depth)
                    self.quad(self.stone,pt(left,bot,0),pt(left,bot,-depth),pt(left,top,-depth),pt(left,top,0))
                    self.quad(self.stone,pt(right,bot,-depth),pt(right,bot,0),pt(right,top,0),pt(right,top,-depth))
                    self.quad(self.trim,pt(left,bot,-depth),pt(left,bot,0),pt(right,bot,0),pt(right,bot,-depth))
                    self.quad(self.stone,pt(left,top,0),pt(left,top,-depth),pt(right,top,-depth),pt(right,top,0))
                    if self.uid in DETAIL_SASH and right-left>.28 and top-bot>.28:
                        # A single open-backed extruded metal sash has four
                        # connected front profiles and eight exposed returns.
                        # The glass closes its back; no invisible overlap faces.
                        _,member,divisions=DETAIL_SASH[self.uid]
                        width=right-left;opening=top-bot
                        rail=min(member,width*.13,opening*.14)
                        face=-depth+.081;rear=-depth
                        front(self.frame,left,left+rail,bot,top,face)
                        front(self.frame,right-rail,right,bot,top,face)
                        front(self.frame,left+rail,right-rail,bot,bot+rail,face)
                        front(self.frame,left+rail,right-rail,top-rail,top,face)
                        outer=((left,bot),(right,bot),(right,top),(left,top))
                        inner=((left+rail,bot+rail),(left+rail,top-rail),(right-rail,top-rail),(right-rail,bot+rail))
                        for ring in (outer,inner):
                            for (u0,y0r),(u1,y1r) in zip(ring,ring[1:]+ring[:1]):
                                self.quad(self.frame,pt(u1,y1r,face),pt(u0,y0r,face),pt(u0,y0r,rear),pt(u1,y1r,rear))
                        count=max(divisions,1) if kind=="lobby" else divisions
                        if kind=="rounded" and not rounded_corner:count=0
                        for division in range(1,count+1):
                            u=left+width*division/(count+1)
                            block(self.frame,u,(bot+top)/2,face+.014,rail,opening-2*rail,.09)
                        if kind=="lobby":
                            block(self.frame,(left+right)/2,bot+opening*.31,face+.012,width-2*rail,rail,.085)
                        if self.uid=="way/132125159":
                            # Formed bay-window sill visible immediately in front
                            # of each square aperture; thin returns sit in stone.
                            segments=((left-.045,.035),(left+width*.32,.115),(left+width*.68,.115),(right+.045,.035))
                            for (u0,d0),(u1,d1) in zip(segments,segments[1:]):
                                self.quad(self.trim,pt(u0,bot-.105,d0),pt(u1,bot-.105,d1),pt(u1,bot+.015,d1),pt(u0,bot+.015,d0))
                                self.quad(self.trim,pt(u0,bot+.015,.0),pt(u0,bot+.015,d0),pt(u1,bot+.015,d1),pt(u1,bot+.015,.0))
                                self.quad(self.trim,pt(u0,bot-.105,d0),pt(u0,bot-.105,.0),pt(u1,bot-.105,.0),pt(u1,bot-.105,d1))
                        elif self.uid=="way/132125163" and k%3==0 and k>0:
                            block(self.stone,u0,(y0+y1)/2,.085,min(.31,bay*.09),fh,.20)
                        elif self.uid=="way/132125166":
                            block(self.frame,(left+right)/2,bot+opening*.46,face+.012,width-2*rail,rail,.08)
                        elif self.uid=="way/149840694" and kind!="lobby":
                            # Separate warm opaque spandrel within each vertical
                            # shaft, as in the front elevation, below each pane.
                            front(self.frame,left,right,y0+.06,bot-.025,.018)
                        elif self.uid=="way/79377189" and kind!="lobby" and k>0:
                            block(self.trim,u0,(y0+y1)/2,.076,min(.17,bay*.06),fh,.20)
                    # Major piers carry the rhythm; a shallow sill is sufficient
                    # on heritage windows without duplicating the full wall system.
                    if kind in ("classical","gothic","deco") and i%2==0:
                        front(self.trim,left-.03,right+.03,bot-.075,bot+.015,.08)
                        self.quad(self.trim,pt(left-.03,bot+.015,.08),pt(right+.03,bot+.015,.08),pt(right+.03,bot+.015,-.01),pt(left-.03,bot+.015,-.01))
                    if kind=="lobby" and k%2==0:
                        block(self.led,(left+right)/2,bot+.11,-depth+.06,(right-left)*.44,.10,.08)
            if vertical:
                for k in range(n+1):
                    if k in (0,n):continue
                    block(self.trim,k*bay,(lo+hi)/2,.11,.18,hi-lo,.24)

    def terrain_tier(self,poly,lo,hi,storeys,kind=None,upper=None):
        self.facade(poly,lo,hi,storeys,kind)
        roof=poly.difference(upper) if upper is not None else poly
        self.roof_surface(roof,hi)
        self.tiers.append({"baseM":round(lo,3),"topM":round(hi,3),"floorCount":storeys,"areaM2":round(poly.area,2),
            "outlineLocalXZ":[[[round(x,2),round(z,2)] for x,z in p.exterior.coords] for p in polygons(poly)]})

    def write(self):
        # Keep only exact duplicate combinations of position/normal/UV. This is
        # lossless with respect to vertex attributes and cuts repeated wall seams.
        for b in self.materials:
            if not b.vertex_count:continue
            p=np.concatenate(b.positions);n=np.concatenate(b.normals);uv=np.concatenate(b.uvs);idx=np.concatenate(b.indices)
            key=np.concatenate((p,n,uv),axis=1)
            unique,first,inv=np.unique(key,axis=0,return_index=True,return_inverse=True)
            b.positions=[p[first]];b.normals=[n[first]];b.uvs=[uv[first]];b.indices=[inv[idx].astype(np.uint32)];b._vertex_count=len(first)
        out=REGION/"landmarks"/(self.style["slug"]+".glb")
        return write_glb(out,self.materials,self.item["name"])

def build_part_model(t,parts):
    """Extrude the union of actual component footprints by individual source tier."""
    rows=[];base=t.style["base"];h=t.height;floors=t.floors
    for f in parts:
        p=f["properties"]
        if p.get("building:part")=="roof":continue
        level=p.get("building:levels");height=p.get("height")
        try:
            if height:top=float(height)
            elif level:top=h*float(level)/floors
            else:continue
        except ValueError:continue
        g=t.local(shape(f["geometry"])).intersection(t.footprint).buffer(0).simplify(.12,preserve_topology=True)
        if g.is_empty or g.area<1:continue
        top=min(h,float(top))
        rows.append((top,g,p["uid"]))
        t.used_parts.append({"uid":p["uid"],"sourceHeightM":height,"sourceLevels":level,"modeledTopM":round(top,3)})
    if not rows:return False
    highest=max(a[0] for a in rows)
    # Architectural highest point is from the verified per-building reference;
    # a shallow mechanical/cornice cap accounts for minor tag differences.
    if highest<h-.02:
        top,g,uid=max(rows,key=lambda a:a[0]);rows.append((h,g.buffer(-.25),uid))
    # The outer source outline represents covered ground. Lower component
    # heights above the lobby determine the actual separate volumes.
    rows.append((base,t.footprint,"outer"))
    # Merge coincident height levels within 0.30 m, preserving exact top.
    levels=[]
    for top in sorted({max(.25,min(a[0],h)) for a in rows}):
        if levels and abs(top-levels[-1])<.06:levels[-1]=top
        else:levels.append(top)
    if h-levels[-1]>.02:levels.append(h)
    bands=[];lo=.18
    for top in levels:
        if top-lo<.02:continue
        g=union([poly for y,poly,uid in rows if y>=top-.32])
        if g.is_empty:continue
        if bands and g.symmetric_difference(bands[-1][2]).area<.5:
            bands[-1]=(bands[-1][0],top,g)
        else:bands.append((lo,top,g))
        lo=top
    for i,(lo,hi,g) in enumerate(bands):
        upper=bands[i+1][2] if i+1<len(bands) else None
        storeys=max(1,round((hi-lo)*floors/h))
        kind="lobby" if i==0 else None
        t.terrain_tier(g,lo,hi,storeys,kind,upper)
    return True

def inset(g,sx,sz,dx=0,dz=0):
    x0,z0,x1,z1=g.bounds
    return translate(scale(g,sx,sz,origin=((x0+x1)/2,(z0+z1)/2)),dx,dz)

def build_profile_model(t):
    """Photo-derived distinct massing above the exact OSM base footprint."""
    g=t.footprint;h=t.height;base=t.style["base"];c=t.style["crown"]
    uid=t.uid
    profile=[]
    if uid=="way/132125159":
        # Nine-storey adjacent named part in the actual elongated source envelope.
        x0,z0,x1,z1=g.bounds
        tower=g.intersection(box(x0-.1,z0-.1,x1+.1,18.9))
        profile=[(base,g),(h-c,tower)]
    elif uid=="way/79377223":
        # LiDAR dominant roof below the narrow upper mechanical/crown envelope.
        profile=[(base,g),(h-c,g)]
    elif uid=="relation/3492880":
        # Rounded street-corner is present in OSM outline; use genuine arc
        # subdivisions rather than arbitrary rectangular extrusion.
        rounded=g.buffer(.85,quad_segs=12).buffer(-.85,quad_segs=12).intersection(g)
        # The corner tower rises above the wings in the street photograph.
        # Actual class-1 3DEP returns locate the highest sample at local
        # (-8.39,-12.86), 109.205m above the median ground.  Keep the cap on
        # that existing rounded source segment, rather than a central box.
        corner=rounded.intersection(Point(-10.75,-13.3).buffer(6.0,quad_segs=18))
        profile=[(base,g),(h-c,rounded),(h-3.3,corner)]
    elif uid=="way/79377189":
        profile=[(base,g),(h*.31,g),(h*.68,inset(g,.93,.86,1.2,.9)),(h-c,inset(g,.79,.77,1.3,2.2))]
    elif uid=="way/132125166":
        profile=[(base,g),(h-c,g.intersection(box(g.bounds[0]-.1,-9.2,g.bounds[2]+.1,g.bounds[3]+.1)))]
    elif uid=="way/149840694":
        profile=[(base,g),(h*.70,g),(h-c,inset(g,.78,.81,-.7,-.55))]
    elif uid=="way/32963382":
        profile=[(base,g),(h-c,inset(g,.97,.99,.15,.0))]
    elif uid=="way/32946671":
        profile=[(base,g),(h-c,g)]
    elif uid=="way/148716020":
        profile=[(base,g),(h-c,g)]
    else:
        profile=[(base,g),(h-c,g)]
    roof_poly=profile[-1][1]
    crown=inset(roof_poly,.93,.93) if uid in ("way/32963382","way/148716020","way/32946671","way/132125159","way/132125166","way/149840694") else inset(roof_poly,.65,.72)
    if uid=="relation/3492880":
        crown=roof_poly.buffer(-.10)
    elif uid=="way/79377223":
        crown=box(-8.6,3.8,.4,12.4)
    elif uid=="way/149840694":
        crown=inset(roof_poly,.67,.73)
    profile.append((h,crown))
    lo=.18
    for i,(hi,poly) in enumerate(profile):
        upper=profile[i+1][1] if i+1<len(profile) else None
        if i==len(profile)-1:
            if uid=="way/79377223":clock_tower(t)
            elif uid=="way/149840694":gable_crown(t,poly,lo,hi)
            else:t.solid(poly,lo,hi,t.trim,t.roof)
            t.tiers.append({"baseM":round(lo,3),"topM":round(hi,3),"floorCount":0,"areaM2":round(poly.area,2),
                "outlineLocalXZ":[[[round(x,2),round(z,2)] for x,z in p.exterior.coords] for p in polygons(poly)]})
        else:
            n=max(1,round((hi-lo)*t.floors/h))
            t.terrain_tier(poly,lo,hi,n,"lobby" if i==0 else None,upper)
        lo=hi

def clock_tower(t):
    # The 3DEP roof returns locate the small high clock crown around x=-4,z=8.
    x,z=-4.1,8.1;h=t.height
    body=box(x-4.5,z-4.3,x+4.5,z+4.3)
    t.solid(body,h-13.716,h-7.6,t.trim,t.roof)
    # A four-gable cross-vault: the two adjacent clocks and perpendicular
    # arched stone faces are explicitly present in the existing CTBUH photos.
    r=4.3;y=h-7.6
    # Dark distinctly contrasting clock surround seen in adjoining face photo.
    clock_frame=mesh("mat_metal_anodized_silver",(.17,.14,.115),metal=.14)
    t.materials.append(clock_frame)
    vals=np.linspace(-r,r,25)
    def roof_y(u,v):return y+max(math.sqrt(max(0,r*r-u*u)),math.sqrt(max(0,r*r-v*v)))
    for u0,u1 in zip(vals,vals[1:]):
        for v0,v1 in zip(vals,vals[1:]):
            t.quad(t.trim,(x+u0,z+v0,roof_y(u0,v0)),(x+u0,z+v1,roof_y(u0,v1)),(x+u1,z+v1,roof_y(u1,v1)),(x+u1,z+v0,roof_y(u1,v0)))
    for side in (-1,1):
        for axis in ("x","z"):
            def p(u,yy,depth=0):
                if axis=="x":return (x+side*(r+depth),z+u,yy)
                return (x+u,z+side*(r+depth),yy)
            for u0,u1 in zip(vals,vals[1:]):
                top0=y+math.sqrt(max(0,r*r-u0*u0));top1=y+math.sqrt(max(0,r*r-u1*u1))
                pts=[p(u0,y),p(u1,y),p(u1,top1),p(u0,top0)]
                if (axis=="x" and side>0) or (axis=="z" and side<0):pts=pts[::-1]
                t.quad(t.trim,*pts)
            # Pale disc and dark circular frame, separate hands and radial ticks;
            # scale estimated from actual neighboring-face photograph.
            yc=y+1.18
            def disk_point(radius,a,depth):return p(radius*math.cos(a),yc+radius*math.sin(a),depth)
            for k in range(48):
                a=k*math.tau/48;b=(k+1)*math.tau/48
                outer=[disk_point(1.91,a,.075),disk_point(1.91,b,.075),disk_point(1.61,b,.075),disk_point(1.61,a,.075)]
                inside=[p(0,yc,.078),disk_point(1.61,a,.078),disk_point(1.61,b,.078)]
                if (axis=="x" and side>0) or (axis=="z" and side<0):outer=outer[::-1];inside=inside[::-1]
                t.quad(clock_frame,*outer)
                t.trim.add_mesh(np.array([t.xyz(*point) for point in inside]),np.array([0,1,2]))
            for k in range(12):
                angle=k*math.tau/12
                clock_frame.add_tube(t.xyz(*disk_point(1.38,angle,.095)),t.xyz(*disk_point(1.54,angle,.095)),.027,segments=4)
            for radius,ang in ((.93,math.radians(130)),(1.29,math.radians(60))):
                clock_frame.add_tube(t.xyz(*p(0,yc,.11)),t.xyz(*disk_point(radius,ang,.11)),.045,segments=6)
    t.frame.add_cylinder(*t.xyz(x,z,y+r),.075,.025,h-y-r,segments=8)

def gable_crown(t,poly,lo,hi):
    x0,z0,x1,z1=poly.bounds
    center=(x0+x1)/2
    eave=lo+(hi-lo)*.35
    t.solid(poly,lo,eave,t.stone,t.roof)
    # Raised gable and pitched roof photographed from an elevated position.
    for x in (x0,x1):
        t.quad(t.roof,(center,z0,hi),(center,z1,hi),(x,z1,eave),(x,z0,eave))
    for z in (z0,z1):
        pts=np.array([t.xyz(x0,z,eave),t.xyz(x1,z,eave),t.xyz(center,z,hi)])
        t.trim.add_mesh(pts,np.array([0,1,2] if z>0 else [0,2,1]))
    # Closely spaced standing roof fins on both slopes are visible in the
    # elevated CTBUH roof photograph. Their ridge remains below surveyed peak.
    for u in np.linspace(z0+.35,z1-.35,max(9,round((z1-z0)/.85))):
        for x in (x0,x1):t.frame.add_tube(t.xyz(center,float(u),hi-.065),t.xyz(x,float(u),eave+.015),.07,segments=4)
    # The gable end has a substantial dark vent with narrow upright slats.
    vent_w=min((x1-x0)*.28,5.8);vent_bottom=eave-.62;vent_top=eave+(hi-eave)*.30
    for side,z in ((-1,z0-.035),(1,z1+.035)):
        face=[(center-vent_w/2,z,vent_bottom),(center+vent_w/2,z,vent_bottom),(center+vent_w/2,z,vent_top),(center-vent_w/2,z,vent_top)]
        t.quad(t.glass,*(face if side>0 else face[::-1]))
        for x in np.linspace(center-vent_w/2+.1,center+vent_w/2-.1,max(4,round(vent_w/.19))):
            t.box(t.frame,float(x),z+side*.055,(vent_bottom+vent_top)/2,.065,.11,vent_top-vent_bottom)

def shell_model(t,parts):
    fp=t.footprint;h=t.height
    part=next(p for p in parts if p["properties"]["uid"]=="way/1258748458")
    tower=t.local(shape(part["geometry"])).intersection(fp).buffer(0)
    t.used_parts=[{"uid":p["properties"]["uid"],"sourceLevels":p["properties"].get("building:levels"),"sourceHeightM":p["properties"].get("height")} for p in parts]
    bands=[(.18,9.1,fp,2),(9.1,38.7,fp,8),(38.7,80.0,tower,11),(80.0,102.3,inset(tower,.91,.92),6),(102.3,110.0,inset(tower,.76,.79),2)]
    top=inset(tower,.57,.58)
    for i,(lo,hi,g,n) in enumerate(bands):
        nextpoly=bands[i+1][2] if i+1<len(bands) else top
        t.terrain_tier(g,lo,hi,n,"lobby" if i==0 else None,nextpoly)
    t.solid(top,110.0,h,t.trim,t.roof)
    for a,b,w,tx,tz in t.edges(top):
        for u in np.arange(.5,w-.2,1.4):
            t.box(t.trim,a[0]+u*tx,a[1]+u*tz,h-1.4,.24,.38,2.7,math.atan2(tz,tx))

def crown_detail(t):
    """Distinct visible architecture at the upper roof, below verified height."""
    cfg=t.style;uid=t.uid;g=t.footprint;h=t.height
    if uid=="way/260282390":
        # Shell Building's serrated Art Deco crown: inward polygons and ribs.
        pass # Added using actual source component profiles below.
    elif uid=="way/942665601":
        poly=t.footprint
        for a,b,w,tx,tz in t.edges(poly):
            nx,nz=-tz,tx;n=max(1,round(w/2.45))
            for k in range(n):
                u=(k+.5)*w/n;x=a[0]+u*tx+.18*nx;z=a[1]+u*tz+.18*nz
                t.box(t.trim,x,z,h-3.8,.32,.46,6.5,math.atan2(tz,tx))
    elif uid=="way/129142347":
        # Tagged crown part has the Gothic tower's topmost exact footprint;
        # slender sculpted projections are distributed along the actual rim.
        pass
    elif uid in DETAIL_NOTES and uid not in ("way/79377223","way/149840694"):
        # Thin coping wraps the actual highest source polygon; all profile
        # dimensions remain inside the maximum source-backed roof height.
        top=t.tiers[-1]
        for ring in top["outlineLocalXZ"]:
            poly=Polygon(ring)
            if not poly.is_valid:poly=poly.buffer(0)
            for a,b,w,tx,tz in t.edges(poly):
                if w<.15:continue
                t.box(t.trim,(a[0]+b[0])/2,(a[1]+b[1])/2,h-.13,w,.19,.24,math.atan2(tz,tx))

def main():
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument("--uid",action="append")
    args=parser.parse_args()
    REGION.joinpath("landmarks").mkdir(parents=True,exist_ok=True)
    source=load(BASE/"osm/tall.json")
    photodata=load(BASE/"photos/sources.json")
    with zipfile.ZipFile(BASE/"osm/montgomery-market.zip") as z:
        features=load_geo=json.loads(z.read("montgomery-market/building.geojson"))["features"]
    table={f["properties"]["uid"]:f for f in features}
    parts=load(PARTS)["features"]
    byparent={}
    for p in parts:byparent.setdefault(p["properties"]["parentUid"],[]).append(p)
    outputs={}
    outpath=BASE/"model-details.json"
    if args.uid and outpath.exists():outputs=load(outpath)
    for r in source["buildings"]:
        uid=r["uid"]
        if args.uid and uid not in args.uid:continue
        r={**r,"floors":photodata[uid]["floors"]}
        t=Tower(table[uid],r);t.foundation()
        # 101 has only a lower adjacent source part, not a tower outline.
        # All other taller mapped components are modeled explicitly.
        use_parts=uid in {"way/32963370","way/32963344","way/132125167","way/129142347","way/941649701","way/132125163","way/942665601"}
        if uid=="way/260282390":
            shell_model(t,byparent.get(uid,[]))
        elif not use_parts or not build_part_model(t,byparent.get(uid,[])):
            build_profile_model(t)
        crown_detail(t)
        stats=t.write()
        outputs[uid]={"name":r["name"],"slug":t.style["slug"],"yaw":t.yaw,"baseAltM":t.base,"photoObservation":t.style["obs"],
            "sourceComponentTiers":t.used_parts,"modelTiers":t.tiers,"generated":stats}
        if uid in DETAIL_NOTES:outputs[uid]["detailRefinement"]=DETAIL_NOTES[uid]
        print(r["name"],stats,flush=True)
    outpath.write_text(json.dumps(outputs,indent=2)+"\n")

if __name__=="__main__":main()
