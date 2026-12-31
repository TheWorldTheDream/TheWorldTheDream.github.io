#!/usr/bin/env python3
"""Millers Point / Grosvenor, Sydney. Run at the repository root with --all."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import zipfile

import numpy as np
import shapely as sh

from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, write_glb
from build_san_francisco_transamerica import (
    Model, band, beam, edges, facade, garden, inset, ledge, load, lobby, normal, oriented,
    pier, roof, save, service, solid, trim, unit, wall, xyz,
)
from build_sydney_darling_harbour import LIC, CREDIT

SLUG="millers-point-grosvenor"
OUT=Path("oceania/australia/new-south-wales/sydney")/SLUG
RAW=Path("raw-sources/sydney")/SLUG
SOURCE=RAW/"osm"/(SLUG+".zip")
REF=OUT/"building/references"
NAMES={
    17:("suncorp-place","森科广场"),
    20:("grosvenor-place","格罗夫纳广场"),
    35:("cove-apartments","海湾公寓"),
    48:("quay-west-apartments","西码头公寓"),
    77:("aon-center","怡安中心"),
    78:("shangri-la-sydney","悉尼香格里拉酒店"),
    80:("255-george-street","乔治街255号"),
    81:("kpmg-centre","毕马威中心"),
    85:("amora-jamison-hotel","杰米森阿莫拉酒店"),
    92:("observatory-tower","天文台大厦"),
    129:("highgate-apartments","海格特公寓"),
    132:("emirates-house","阿联酋大厦"),
}
ORIENTATION={17:16,20:109,35:281,48:135,77:251,78:173,80:69,81:345,85:337,92:267,129:279,132:208}


class Tower(Model):
    def __init__(self,row,data,grid,*,slug=None,output=OUT):
        super().__init__(data[row["uid"]],grid)
        self.detail=row
        self.name=slug or NAMES[row["rank"]][0]
        self.output=output
        self.parts=[self.local(data[k]["geometry"]) for k in row["parts"]]
        self.height=row["heightM"]
        self.rose=MeshBuilder("mat_stone_travertine_warm",base_color=(.93,.67,.52,1),normal_scale=.13)
        self.cream=MeshBuilder("mat_concrete_architectural",base_color=(1.,.89,.66,1),normal_scale=.13)
        self.gold=MeshBuilder("mat_metal_champagne_bronze",base_color=(1.,.85,.62,1))
        self.frost=MeshBuilder("mat_glass_clear_structural",base_color=(.22,.57,.69,1),emissive=(.05,.1,.14))
        self.white=MeshBuilder("mat_metal_anodized_silver",base_color=(1.,1.,.99,1))

    def export(self):
        path=self.output/"landmarks"/(self.name+".glb")
        path.parent.mkdir(parents=True,exist_ok=True)
        mats=[b for b in vars(self).values() if isinstance(b,MeshBuilder) and b.vertex_count]
        for m in mats:
            d=m.build_arrays()
            i=d["idx"].reshape(-1,3)
            p=d["pos"][i]
            n=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
            if not np.all(np.isfinite(p)) or np.linalg.norm(n,axis=1).min()<1.e-7:
                raise ValueError(f"{path} degenerate {m.name}")
            if np.einsum("ij,ij->i",n,d["nor"][i[:,0]]).min()<-.001:
                raise ValueError(f"{path} normal {m.name}")
        print(self.name,write_glb(path,mats,self.detail["name"]),flush=True)


def source(raw=RAW):
    slug=raw.name
    with zipfile.ZipFile(raw/"osm"/(slug+".zip")) as z:
        feats=json.loads(z.read(slug+"/building.geojson"))["features"]
        roads=json.loads(z.read(slug+"/road.geojson"))["features"]
    features=feats+load(raw/"osm/building-parts.geojson")["features"]
    return {f["properties"]["uid"]:f for f in features},roads


def prepare(rows,data,roads,grid):
    info=load(RAW/"osm/inventory.json")
    assert info["counts"]["building"]==96 and hashlib.sha256(SOURCE.read_bytes()).hexdigest()==info["sha256"]
    rs=load(RAW.parent/"planning/raster-summary-extensions.json")
    save(REF/"footprint-inventory.json",dict(info,raster=rs["regions"][SLUG],rasterMethod=rs["method"]))
    save(REF/"tower-inventory.json",load(RAW/"osm/tall.json"))
    save(REF/"building-parts.geojson",load(RAW/"osm/building-parts.geojson"))
    credit=[dict(name="© OpenStreetMap contributors via BBBike Sydney",license="ODbL-1.0",
                 url="https://www.openstreetmap.org/copyright",notes="Snapshot and exact extract hashes in building/references/footprint-inventory.json."),
            *rs["sourceCredits"][:2],dict(name=CREDIT,license="CC-BY-4.0",url="https://creativecommons.org/licenses/by/4.0/",
                    notes="Original parametric geometry. Reference photographs remain with their authors and are not distributed.")]
    w,s,e,n=grid.bounds
    def route(name,a,b,alt,pitch):
        angle=math.degrees(math.atan2((b[0]-a[0])*math.cos(math.radians(a[1])),b[1]-a[1]))%360
        def y(p):
            return alt if alt else round(grid.sample(*p)+.4,3)
        return dict(name=name,lon=a[0],lat=a[1],altM=y(a),endLon=b[0],endLat=b[1],endAltM=y(b),
                    headingDeg=round(angle,2),pitchDeg=pitch)
    spawn=dict(overview=dict(name="从西北眺望米勒斯角与格罗夫纳街",lon=151.20141,lat=-33.85909,
                            altM=266,headingDeg=137,pitchDeg=-16,distanceM=583),
               walk=route("哈灵顿街", (151.206957,-33.862135),(151.206439,-33.86323),None,18),
               drive=route("杰米森街", (151.20699,-33.864322),(151.20555,-33.864284),None,8),
               drone=route("沿西部高架向港湾飞行",(151.2046433,-33.863025),(151.2055831343,-33.8607),112,-8))
    cfg=dict(schemaVersion="theworld.region/v1",id=str(OUT),adcode="17200",
        name="悉尼 · 米勒斯角与格罗夫纳街",nameEn="Sydney · Millers Point and Grosvenor Street",
        description="从肯特街的阶梯式公寓，穿过山脊公路，眺望乔治街边成组的弧面高楼。",
        coordinateSystem=rs["coordinateSystem"],origin=dict(lon=(w+e)/2,lat=(s+n)/2,altM=0),bounds=grid.bounds,
        license=LIC,attribution=credit,waterLevelM=.03,minimumBuildingAreaM2=.1,
        spawnPoints=spawn,cbdBoxes=[grid.bounds],scenicBoxes=[],lighting=dict(glassGain=.18,facadeGain=.64,roadGain=.25))
    save(OUT/"manifest.json",cfg)
    registry=[]
    overrides,photos,views={},{},{}
    for t in rows:
        rank=t["rank"]
        slug,zh=NAMES[rank]
        rec=load(OUT/"building"/(slug+".json"))["architecturalAudit"]
        assert t["heightM"]==rec["architecturalHeightM"] and t["uid"]==rec["sourceFootprint"]
        p=data[t["uid"]]["properties"]
        x,y=p["centroidLon"],p["centroidLat"]
        enu=LocalENU(x,y)
        extent=max(math.hypot(*enu.to_xz(*a)) for key in (t["uid"],*t["parts"])
                   for a in data[key]["geometry"]["coordinates"][0])
        entry=dict(id=slug,name=zh,nameEn=t["name"],category="tower",tallBuildingRank=rank,file="landmarks/"+slug+".glb",
            lon=x,lat=y,baseAltM=round(grid.sample(x,y),3),yawDeg=0,scale=1.,cutoutRadiusM=0,
            replacesOsmIds=[int(t["uid"][4:])],heightM=t["heightM"],extentRadiusM=math.ceil(extent+7),
            focusYawDeg=ORIENTATION[rank],focusDistanceM=round(t["heightM"]*2.68),focusPitchDeg=16,
            description=f"{zh}，建筑高度 {t['heightM']:g} 米。",descriptionEn=rec["structuralSystem"],
            author=CREDIT,generator="pipeline/build_sydney_millers_point_grosvenor.py",license="CC-BY-4.0")
        if t["parts"]:
            entry["towerPartId"]=t["parts"][0]
        registry.append(entry)
        views[slug]=[]
        for j,photo in enumerate(rec["photoReferences"]):
            key=slug+"-"+str(j+1)
            photos[key]=photo
            views[slug].append(key)
        overrides[t["uid"][4:]]=dict(reference=views[slug][0],heightM=t["heightM"],heightSource=t["heightUrl"],
            archetype="modern_curtain_tower" if rank in [17,20,77,80,81] else "residential_balcony_tower",
            facadeMaterial="mat_glass_curtain_charcoal" if rank in [17,20,77,80,81] else "mat_facade_office_stone",
            roofMaterial="mat_concrete_architectural",roofShape="flat")
    save(OUT/"landmarks/registry.json",dict(schemaVersion="theworld.landmarks/v1",regionId=str(OUT),landmarks=registry,
                                           attribution=[credit[0],credit[-1]]))
    save(REF/"reviewed.json",dict(photos=photos,landmarkViews=views,overrides=overrides,
        financialGlass="mat_glass_curtain_charcoal",usage="Visual evidence only. No photographic textures. No inferred drone heights."))


def compile_region(raw=RAW,output=OUT):
    ref=output/"building/references"
    archive=raw/"osm"/(raw.name+".zip")
    def run(tool,*args):
        subprocess.run([sys.executable,"pipeline/"+tool+".py","--region-dir",str(output),*map(str,args)],check=True)
    run("scout_building_references","--osm-zip",archive)
    result=load(ref/"scouted-references.json")
    for record in result["landmarks"]:
        allphotos=record["wikimediaCommonsPhotos"]
        record["wikimediaCommonsPhotos"]=[f for f in allphotos if "commons.wikimedia.org" in f["descriptionUrl"]]
        record["professionalPhotoReferences"]=[f for f in allphotos if "commons.wikimedia.org" not in f["descriptionUrl"]]
    save(ref/"scouted-references.json",result)
    styles=load(ref/"style-overrides.json")
    for cid,val in load(raw/"osm/height-overrides.json")["overrides"].items():
        styles["overrides"].setdefault(cid,{}).update(val)
    for t in load(raw/"osm/inventory.json")["candidates"]:
        key=t["uid"].split("/")[-1]
        p=t["tags"]
        if key in styles["overrides"] and "reference" in styles["overrides"][key]:
            continue
        levels=int(str(p.get("building:levels","0")).split(";")[0])
        if levels<=5 and not p.get("height"):
            v=styles["overrides"].setdefault(key,{})
            v.update(archetype="academic_campus",facadeMaterial="mat_facade_brick_academic" if int(key)%2 else "mat_facade_office_stone",
                roofMaterial="mat_concrete_architectural",roofShape="flat",
                rationale="Masonry proxy for low stone, brick or service buildings in the historic street blocks.")
            if not levels and t["approximateAreaM2"]<120:
                v.update(heightM=4.,heightSource="Single-storey estimate for a small, unlabelled footprint.")
    styles["summary"]=dict(totalOverrides=len(styles["overrides"]),
        byArchetype=dict(Counter(v["archetype"] for v in styles["overrides"].values() if "archetype" in v)))
    save(ref/"style-overrides.json",styles)
    run("build_region","--osm-zip",archive,"--dem-json",raw/"raster/dem.json",
        "--ground-json",raw/"raster/ground.json","--landcover-json",raw/"raster/landcover.json")


def blade(m,a,b,y,height,material):
    """Tilt a hollow aluminium solar blade away from the slab edge."""
    n=normal(a,b)
    amount=.51+.33*abs(n[0])+.08*n[1]
    for f in (-.05,.06):
        p,q=xyz(a+n*(.15+f),y+height),xyz(b+n*(.15+f),y+height)
        r,s=xyz(b+n*(amount+f),y-.13),xyz(a+n*(amount+f),y-.13)
        oriented(material,[p,q,r,s],xyz(n*(1 if f>0 else -1),0))
    band(m.silver,a+n*amount,b+n*amount,y-.13,.073,.168)
    band(material,a+n*.17,b+n*.17,y+height,.12,.31)


def terrace(m,a,b,y,d=1.61,metal=None,emit=False):
    n=normal(a,b)
    metal=metal or m.stone
    band(metal,a+n*d*.46,b+n*d*.46,y,.29,d+.48)
    wall(m.glass,a,b,y+.12,y+1.06,d-.07)
    band(m.silver,a+n*d,b+n*d,y+1.06,.076,.12)
    for x in [a,b]:
        m.dark.add_cylinder(x[0]+d*n[0],y,x[1]+d*n[1],.039,.046,1.07,5)
    if emit:
        band(m.warm,a+n*(d+.09),b+n*(d+.09),y-.12,.042,.079)


def suncorp(m):
    g=m.parts[0]
    lobby(m,m.poly,8.3,m.pale)
    ledge(m,m.poly,8.32)
    facade(m,g,8.25,182,44,1.58,.098,.27,m.dark,.4,"grid")
    # The broad pale corner piers are the diagonals in the octagonal plan.
    # End elevation trusses have a single X instead of the long Warren run.
    for a,b in edges(g):
        n,t=normal(a,b),unit(b-a)
        length=np.linalg.norm(b-a)
        if min(abs(t[0]),abs(t[1]))>.45:
            band(m.stone,a+n*.42,b+n*.42,95.05,174.25,1.12)
            for y in np.linspace(13,181.5,34):
                band(m.pale,a+n*.985,b+n*.985,y,.084,.14)
            continue
        for j in range(0,6 if length>18 else 3):
            p=a+t*length*(j+.5)/(6 if length>18 else 3)
            pier(m.silver,p+n*.34,94.86,173.6,.22,.42,t)
        for yy in [61.4,118.95,175.87]:
            y0,y1=yy-3.82,yy+3.82
            for y in [y0,y1]:
                band(m.stone,a+n*.53,b+n*.53,y,.92,.99)
            band(m.led,a+n*1.04,b+n*1.04,y0+.45,.068,.097)
            if length>18:
                for k in range(8):
                    q0=a+(b-a)*k/8+n*.57
                    q1=a+(b-a)*(k+1)/8+n*.57
                    beam(m.stone,xyz(q0,y0 if k%2==0 else y1),xyz(q1,y1 if k%2==0 else y0),.91)
            else:
                for u,v in ((y0,y1),(y1,y0)):
                    beam(m.stone,xyz(a+n*.56,u),xyz(b+n*.56,v),1.16)
    crown=inset(g,.874)
    solid(m.dark,m.stone,inset(g,.68),181.94,188.23)
    for a,b in edges(crown):
        t,n=unit(b-a),normal(a,b)
        for sign in [-1,1]:
            beam(m.white,xyz(a,185.5-sign*2.66),xyz(b,185.5+sign*2.66),.29)
        for y in [182.56,188.3]:
            band(m.white,a,b,y,.47,.76)
        for u in np.arange(0,np.linalg.norm(b-a),3.32):
            pier(m.silver,a+t*u,185.3,6.68,.15,.26,t)
        if np.linalg.norm(b-a)>17:
            band(m.white,a+n*.43,b+n*.43,185.49,4.24,.16)
            for k in range(10):
                p=a+(b-a)*(.22+k*.051)+n*.557
                pier(m.dark,p,185.28,1.03+(k%3)*.4,1.03,.162,t)
            band(m.led,a+(b-a)*.17+n*.53,b-(b-a)*.19+n*.53,183.8,.088,.35)
    for i in range(12):
        y=193 if i==11 else 189.3+(i%3)*.97
        x,z=10*math.sin(i*.852),6.9*math.cos(i*.852)
        m.silver.add_cylinder(x,187.85,z,.097,.058,y-187.85,8)
    service(m,crown,188.2,1.81)


def grosvenor(m):
    g=m.poly.simplify(.16)
    lobby(m,g,8.04,m.pale)
    high=167.24
    step=(high-8.04)/41
    # Two convex facades with vertical returns around the notched core.
    for i,(a,b) in enumerate(edges(g)):
        u=unit(b-a)
        n=normal(a,b)
        length=np.linalg.norm(b-a)
        arc=i<8 or 10<=i<20
        if not arc:
            wall(m.stone,a,b,8.,179.95,.13)
            for p in np.arange(0,length,1.72):
                pier(m.pale,a+p*u+n*.14,94,172,.078,.12,u)
            for j in range(44):
                band(m.pale,a+n*.14,b+n*.14,8+j*3.89,.061,.12)
            continue
        strips=max(1,round(length/4.17))
        for z in range(strips):
            q=a+u*length*z/strips
            r=a+u*length*(z+1)/strips
            pier(m.stone,q+n*.29,87.6,159.15,.23,.96,u)
            for k in range(41):
                y=8.04+k*step
                opening=(i in (2,3,14) and k in (11,12)) or (i in (4,5,16) and k in (32,33))
                if opening:
                    wall(m.blue,q,r,y,y+step,-1.8)
                    for d in (q,r):
                        band(m.stone,d-n*1.88,d+n*.14,y+step/2,step,.12)
                    if k in (11,32):
                        wall(m.glass,q,r,y,y+1.1,.33)
                        band(m.silver,q+n*.41,r+n*.41,y+1.12,.071,.12)
                        band(m.warm,q+n*.41,r+n*.41,y+.17,.12,.09)
                else:
                    glass=m.lightglass if (i*3+z*19+k*13)%11<2 else m.blue
                    wall(glass,q,r,y,y+step)
                    pier(m.dark,(q+r)/2+n*.046,y+step/2,step,.062,.09,u)
                    blade(m,q,r,y,.72,m.white)
                    if k==29 and i>=10:
                        for off in np.arange(.22,length/strips,.48):
                            pier(m.pale,q+off*u+n*.23,y+2.22,3.11,.27,.31,u)
        if i in (3,4,13,14):
            wall(m.blue,a,b,high,179.8,-1.03)
            band(m.stone,a,b,178.81,2.26,.86)
            band(m.led,a+n*.31,b+n*.31,177.64,.087,.17)
            for v in np.arange(.33,length,1.52):
                pier(m.silver,a+v*u-n*.52,173.27,11.74,.15,.17,u)
        else:
            wall(m.stone,a,b,high,179.98,.12)
            for v in np.arange(.15,length,1.19):
                pier(m.pale,a+v*u+n*.13,173.4,12.98,.06,.16,u)
            for y in np.arange(high,180,1.09):
                band(m.silver,a+n*.129,b+n*.129,y,.059,.105)
    roof(m.stone,g,high+.01)
    trim(m.pale,g,179.82,.36,.66)
    solid(m.silver,m.stone,inset(g,.723),high,176.1)
    service(m,g,176.11,2.54,1.29)


def cove(m):
    lobby(m,m.poly,10.44,m.cream)
    g=m.parts[0].simplify(.16)
    solid(m.pale,m.stone,g,10.34,10.71)
    facade(m,g,10.7,150.3,42,3.95,.58,1.27,m.cream,.57,"serrated")
    # Seidler's paired waves are curved in plan, with bright metallic
    # balcony downturns and glass rails above. Stagger solid flank panels.
    for i,(a,b) in enumerate(edges(g)):
        n,t=normal(a,b),unit(b-a)
        for k in range(42):
            y=10.7+139.6*k/42
            if i in (1,2,3,7,8,14,15,19):
                d=1.04+.41*math.cos(i*1.32)+.113*(k%2)
                terrace(m,a,b,y+.14,d,m.white,k%11==0)
                band(m.white,a+n*d,b+n*d,y-.051,.39,.41)
            elif i in (4,5,11,16,18):
                wall(m.cream,a,a+(b-a)*(.37 if k%2 else .14),y,y+3.36,.33)
            else:
                band(m.pale,a+n*.19,b+n*.19,y+1.23,.094,.27)
        if i in (2,5,10,15,22):
            wall(m.dark,a,b,150.26,157.9,-.35)
            for f in [0,.84]:
                band(m.cream,a+(b-a)*f,a+(b-a)*(f+.16),154.09,7.7,.43)
            band(m.cream,a,b,157.22,1.51,.58)
            band(m.cream,a,b,151.74,2.85,.58)
            band(m.led,a,b,153.19,.091,.61)
        else:
            band(m.cream,a,b,154.08,7.73,.43)
    roof(m.stone,g,156.7)
    trim(m.cream,g,157.84,.32,.55)


def quay(m):
    g=m.poly
    lobby(m,g,8.26,m.cream)
    facade(m,g,8.21,135.42,41,2.7,.29,.56,m.cream,.49,"fluted")
    for i,(a,b) in enumerate(edges(g)):
        n=normal(a,b)
        length=np.linalg.norm(b-a)
        if i in (1,5,9,14,20,26,31):
            for j in range(40):
                terrace(m,a,b,8.28+3.103*j,1.05,m.pale,j%13==4)
        elif length>3.43:
            pier(m.cream,(a+b)/2+n*.23,71.87,127.35,.66,.47,unit(b-a))
            band(m.warm,a+n*.39,b+n*.39,135.16,.072,.14)
    # Sloped roof shoulders and inset loft.
    c=np.array(g.centroid.coords[0])
    for a,b in edges(g):
        u,v=c+(a-c)*.59,c+(b-c)*.59
        oriented(m.cream,[xyz(a,135.3),xyz(b,135.3),xyz(v,141.7),xyz(u,141.7)],(0,1,0))
    top=inset(g,.59)
    roof(m.stone,top,141.77)
    trim(m.led,top,141.78,.14,.42)
    trim(m.cream,top,141.95,.1,.36)


def aon(m):
    g=m.poly.simplify(.3)
    lobby(m,g,8.8,m.pale)
    facade(m,g,8.71,122.7,32,1.52,.093,.24,m.frost,.29,"grid")
    solid(m.frost,m.dark,g,122.63,125.07)
    for a,b in edges(g):
        length=np.linalg.norm(b-a)
        if length<11:
            continue
        u,n=unit(b-a),normal(a,b)
        p=a+(b-a)*.17
        q=a+(b-a)*.76
        band(m.gold,p+n*.47,q+n*.47,120.7,5.43,.66)
        pier(m.gold,q+n*.37,65.3,117.9,.92,.86,u)
        for j in range(6):
            band(m.timber,p+n*.79,q+n*.79,118.37+j*.81,.047,.1)
        # The narrow red accents mark the position of the upper signs.
        for j in range(3):
            k=(p+q)/2+2.52*(j-1)*u+n*.86
            band(m.red,k-u*.85,k+u*.85,120.86,1.08,.19)
            pier(m.red,k-u*.73,121.54,1.7,.31,.22,u)
    lid=inset(g,.826)
    solid(m.glass,m.stone,lid,125.,127.87)
    trim(m.led,lid,127.89,.17,.29)


def shangri_la(m):
    g=m.poly.simplify(.14)
    lobby(m,g,8.21,m.pale)
    facade(m,g,8.14,119.52,34,3.07,.84,1.28,m.pale,.56,"grid")
    for k,(a,b) in enumerate(edges(g)):
        n,t=normal(a,b),unit(b-a)
        length=np.linalg.norm(b-a)
        if k in (6,7,8):
            wall(m.glass,a,b,103.5,117.6,.52)
            for z in np.arange(.045,length,.97):
                pier(m.silver,a+n*.61+t*z,110.61,14.21,.103,.22,t)
            for y in (106.7,109.8,113.3):
                band(m.silver,a+n*.6,b+n*.6,y,.15,.16)
        if k in (5,6,7,8,9,10,16,17):
            band(m.gold,a,b,120.15,1.71,.81)
            for z in np.arange(.4,length,1.07):
                pier(m.warm,a+n*.497+t*z,120.13,1.1,.26,.16,t)
        else:
            band(m.pale,a,b,120.18,1.76,.78)
    # A shallow barrel cap rises behind the curved upper parapet.
    xaxis=unit(np.array([.925,.38]))
    zaxis=np.array([-xaxis[1],xaxis[0]])
    def cap(a,b):
        return xyz(a*xaxis+b*zaxis,120.75+6.25*math.sqrt(max(0,1-(a/14.)**2)))
    for j in range(32):
        a,b=-14+j*.875,-14+(j+1)*.875
        oriented(m.silver,[cap(a,-12),cap(b,-12),cap(b,10),cap(a,10)],(0,1,0))
        m.dark.add_tube(cap(a,-12),cap(a,10),.042,5)
        for z in (-12,10):
            oriented(m.pale,[xyz(z*zaxis,120.74),cap(a,z),cap(b,z)],xyz(zaxis*z,0))
    trim(m.led,g,120.96,.11,.41)


def george(m):
    g=m.poly.simplify(.27)
    lobby(m,g,7.45,m.dark)
    facade(m,g,7.39,126.75,31,1.62,.088,.28,m.dark,.31,"grid")
    for a,b in edges(g):
        n,t=normal(a,b),unit(b-a)
        if np.linalg.norm(b-a)<10:
            continue
        for x in (.29,.71):
            q=a+x*(b-a)+n*.41
            pier(m.stone,q,63.9,113.52,.75,.84,t)
            pier(m.led,q+n*.438,119.9,.24,.69,.034,t)
        band(m.silver,a+(b-a)*.29+n*.38,a+(b-a)*.71+n*.38,120.62,.56,.61)
        if n[1]<-.71 or n[0]>.78:
            c=(a+b)/2+n*.49
            band(m.dark,c-3.7*t,c+3.7*t,123.93,5.21,.4)
            # Small seven-point upper identification light.
            for z in range(14):
                def tip(j):
                    theta=j*math.pi/7
                    r=1.94 if j%2==0 else 1.
                    return xyz(c+t*r*math.sin(theta)+n*.23,123.94+r*math.cos(theta))
                oriented(m.red,[xyz(c+n*.23,123.94),tip(z),tip(z+1)],xyz(n,0))
    trim(m.dark,g,126.81,.38,.65)
    trim(m.led,g,126.82,.059,.68)


def kpmg(m):
    g=m.poly.simplify(.13)
    lobby(m,g,7.85,m.pale)
    facade(m,g,7.71,16.63,2,4.31,1.25,1.62,m.pale,.84,"grid")
    facade(m,g,16.57,118.43,25,1.71,.077,.23,m.glass,.32,"grid")
    for a,b in edges(g):
        n,t=normal(a,b),unit(b-a)
        length=np.linalg.norm(b-a)
        if length<8:
            continue
        s=a+(b-a)*.154+n*.24
        e=b-(b-a)*.154+n*.24
        for k in range(25):
            y=16.57+k*(118.43-16.57)/25
            if k==12:
                for j in range(12):
                    band(m.dark,s,e,y+j*.296,.18,.63)
                continue
            if length>30:
                p=(e+s)*.5
                for q,r in [(s,p-1.72*t),(p+1.72*t,e)]:
                    band(m.white,q,r,y+.73,1.37,.43)
            else:
                band(m.white,s,e,y+.73,1.37,.43)
        band(m.led,a+n*.17,b+n*.17,118.2,.12,.42)
    g1=inset(g,.88)
    facade(m,g1,118.42,124.7,1,1.45,.11,.33,m.frost,.34,"grid")
    for a,b in edges(g1):
        n=normal(a,b)
        if np.linalg.norm(b-a)>13:
            s=(a+b)/2
            t=unit(b-a)
            for y in np.arange(119.1,124.1,.38):
                band(m.dark,s-t*5.07+n*.41,s+t*5.07+n*.41,y,.34,.32)
            for u in (-1,1):
                pier(m.silver,s+t*u*5.28+n*.41,121.76,6.67,.38,1.,t)
    g2=inset(g,.61)
    solid(m.glass,m.stone,g2,124.63,126.96)
    trim(m.frost,g2,126.89,.22,.28)


def amora(m):
    g=m.parts[0]
    lobby(m,m.poly,7.2,m.rose)
    facade(m,m.poly,7.08,15.22,2,2.71,.67,1.,m.pale,.54,"fins")
    facade(m,g,15.17,113.2,33,2.88,.87,1.01,m.rose,.69,"hotel")
    for a,b in edges(g):
        t,n=unit(b-a),normal(a,b)
        if np.linalg.norm(b-a)<12:
            continue
        q=(a+b)/2
        for j in [-1,1]:
            p=q+t*3.69*j
            pier(m.rose,p+n*.51,64.31,98.06,.69,.97,t)
        for y in np.arange(19.,112.,2.97):
            band(m.rose,q-3.9*t+n*.57,q+3.9*t+n*.57,y,.37,.38)
    pent=inset(g,.78)
    solid(m.rose,m.stone,pent,113.1,121.78)
    for a,b in edges(pent):
        if np.linalg.norm(b-a)<4.5:
            continue
        t,n=unit(b-a),normal(a,b)
        width=min(8.,np.linalg.norm(b-a)*.62)
        p=(a+b)/2
        for j in range(22):
            band(m.dark,p-t*width/2+n*.12,p+t*width/2+n*.12,114+j*.287,.23,.39)
        for y in [121.84,122.97]:
            band(m.silver,a+n*1.37,b+n*1.37,y,.06,.061)
        for q in np.arange(.26,np.linalg.norm(b-a),2.27):
            beam(m.silver,xyz(a+t*q,121.03),xyz(a+t*q+n*1.37,122.96),.095)
    trim(m.led,pent,121.39,.082,.43)


def observatory(m):
    g=m.poly.simplify(.49)
    lobby(m,g,7.3,m.pale)
    facade(m,g,7.26,95.55,25,3.1,.68,.97,m.stone,.53,"serrated")
    for a,b in edges(g):
        u,n=unit(b-a),normal(a,b)
        length=np.linalg.norm(b-a)
        if length<4.2:
            continue
        for k in range(25):
            y=7.26+k*3.532
            if n[0]<-.3 or n[1]<-.61 or (n[1]>.75 and length>7):
                terrace(m,a,b,y+.055,1.67,m.stone,k%12==8)
            else:
                band(m.pale,a+n*.19,b+n*.19,y+.41,.37,.35)
    # East-west setback, level terraces and the perforated gold lantern.
    high=g.intersection(sh.box(-10,-25,28,24))
    facade(m,high,95.5,102.6,2,3.2,.55,1.09,m.stone,.63,"fluted")
    top=sh.Polygon([(-4,-15),(11,-7),(3,7),(-10,.2)]).intersection(high)
    facade(m,top,102.53,109.2,2,2.74,.53,1.12,m.stone,.54,"fins")
    for a,b in edges(high):
        if np.linalg.norm(b-a)>7:
            terrace(m,a,b,99.,1.87,m.stone,True)
    for a,b in edges(g):
        if a[0]<-10:
            for t in [.17,.5,.83]:
                q=a+t*(b-a)
                m.foliage.add_sphere(*xyz(q,96.39),.72,.92,.68,5,7)
    q=np.array([-1.5,-5.])
    u=unit(np.array([1,.5]))
    v=np.array([-u[1],u[0]])
    grille=sh.Polygon([q+7.12*u*x+5.48*v*y for x,y in [(-1,-1),(-1,1),(1,1),(1,-1)]])
    solid(m.dark,m.stone,inset(grille,.893),108.5,117.47)
    for a,b in edges(grille):
        n=normal(a,b)
        for k in np.arange(109.,117.91,.49):
            band(m.gold,a,b,k,.185,.38)
        for f in np.arange(0,1,.04):
            pier(m.gold,a+(b-a)*f,113.37,9.14,.18,.27,unit(b-a))
        for k in (110.,116.54):
            band(m.warm,a-n*.23,b-n*.23,k,.29,.11)
    solid(m.gold,m.gold,inset(grille,1.22),117.79,118.37)
    trim(m.led,inset(grille,1.22),117.8,.08,.086)
    m.dark.add_cylinder(*xyz(q,118.25),.164,.08,2.75,10)


def highgate(m):
    g=m.poly
    lobby(m,g,7.58,m.rose)
    facade(m,g,7.54,76.08,21,2.99,.81,.98,m.rose,.72,"grid")
    for a,b in edges(g):
        length=np.linalg.norm(b-a)
        n,t=normal(a,b),unit(b-a)
        if length<18:
            continue
        for k in range(21):
            y=7.57+k*3.26
            for sign in (-1,1):
                c=(a+b)/2+t*sign*length*.395
                terrace(m,c-t*2.61,c+t*2.61,y,1.61,m.cream,k%9==2)
                if length>35:
                    p=(a+b)/2+t*sign*length*.182
                    pier(m.cream,p+n*.39,y+1.67,3.31,.37,.53,t)
                    q=(a+b)/2+t*sign*length*.24
                    wall(m.frost,q-1.9*t,q+1.9*t,y+.73,y+2.92,.403)
    # Six mapped components represent successive footprints. Union each
    # horizontal plate before extrusion to avoid hidden interior towers.
    top,body,ne,se,south,north=m.parts
    wide=sh.union_all([body,ne,se,south,north]).buffer(.07).simplify(.14)
    med=sh.union_all([body,ne,se]).buffer(.07).simplify(.14)
    for geom,y0,y1,floors in [(wide,76.,82.44,2),(med,82.42,86.19,1),(body,86.13,92.63,2)]:
        facade(m,geom,y0,y1,floors,2.85,.72,.86,m.rose,.67,"grid")
        trim(m.cream,geom,y1-.08,.32,.72)
    solid(m.rose,m.rose,top,92.58,99.83)
    for a,b in edges(top):
        if np.linalg.norm(b-a)<10:
            continue
        n,u=normal(a,b),unit(b-a)
        q=(a+b)/2+n*.058
        for j in range(24):
            x=-5.+j*10/24
            y=96.33+2.51*math.sqrt(max(0,1-(x/5)**2))
            band(m.frost,q+u*x,q+u*(x+.41),(y+92.64)/2,y-92.64,.18)
            if j%3==0:
                pier(m.silver,q+u*x+n*.124,(y+92.64)/2,y-92.64,.076,.09,u)
        band(m.warm,q-u*5+n*.26,q+u*5+n*.26,92.86,.102,.109)
    trim(m.cream,top,99.82,.36,.4)
    trim(m.led,top,99.61,.082,.29)


def emirates(m):
    g=m.poly.simplify(.35)
    lobby(m,g,7.43,m.stone)
    facade(m,g,7.4,48.14,11,2.61,.57,1.4,m.stone,.62,"grid")
    solid(m.blue,m.stone,g,48.1,53.82)
    for a,b in edges(g):
        u,n=unit(b-a),normal(a,b)
        length=np.linalg.norm(b-a)
        for t in np.arange(0,length,1.29):
            pier(m.stone,a+t*u+n*.15,51.01,5.91,.72,.79,u)
        band(m.pale,a+n*.21,b+n*.21,53.59,.64,.57)
    facade(m,g,53.76,96.35,11,2.61,.61,1.41,m.stone,.67,"grid")
    cap=inset(g,.929)
    solid(m.dark,m.pale,cap,96.29,99.88)
    for a,b in edges(cap):
        for t in np.arange(0,np.linalg.norm(b-a),2.72):
            pier(m.stone,a+unit(b-a)*t,97.9,3.94,.77,.82,unit(b-a))
    trim(m.stone,cap,99.51,.98,.84)
    trim(m.led,cap,99.,.074,.87)
    for a,b in edges(g):
        if np.linalg.norm(b-a)<7:
            continue
        n=normal(a,b)
        for k in (0,1,2):
            band(m.stone,a+n*.12,b+n*.12,7.43+.15*k,.17,1.37-.42*k)
        for k in [10.,21.,32.,43.,57.,68.,79.,90.]:
            band(m.pale,a+n*.25,b+n*.25,k,.13,.34)


MODELS={17:suncorp,20:grosvenor,35:cove,48:quay,77:aon,78:shangri_la,80:george,
        81:kpmg,85:amora,92:observatory,129:highgate,132:emirates}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--all",action="store_true",help="Rebuild source and registry metadata, terrain and buildings")
    ap.add_argument("--only",nargs="+",type=int,help="Limit landmark regeneration to these inventory ranks")
    args=ap.parse_args()
    data,roads=source()
    rows=load(RAW/"osm/tall.json")["buildings"]
    grid=RasterGrid(load(RAW/"raster/ground.json"))
    if {q['rank'] for q in rows}!=set(MODELS):
        raise ValueError("Check tall building inventory")
    if args.all:
        prepare(rows,data,roads,grid)
    for row in rows:
        rank=row["rank"]
        if args.only and rank not in args.only:
            continue
        model=Tower(row,data,grid)
        MODELS[rank](model)
        model.export()
    if args.all:
        compile_region()


if __name__=="__main__":
    main()
