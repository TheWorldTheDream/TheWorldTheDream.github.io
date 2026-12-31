#!/usr/bin/env python3
"""Darling Harbour. From the repo root after preparing the Sydney ZIP and raster,
run this script with --all for the full local build. The default only rebuilds
the six landmarks from their source outlines and the registered ground heights.
"""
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
from shapely.geometry import shape

from build_region import LocalENU, RasterGrid
from gltf_util import MeshBuilder, write_glb

OUT = Path("oceania/australia/new-south-wales/sydney/darling-harbour")
RAW = Path("raw-sources/sydney/darling-harbour")
SOURCE = RAW / "osm/darling-harbour.zip"
REF = OUT / "building/references"
CREDIT = "TheWorld contributors (Codex)"
LIC = "TheWorld-Reciprocal-1.0 (PolyForm-Noncommercial-1.0.0 + CC-BY-NC-SA-4.0 / >=50%-City Commercial Grant; ODbL-1.0 §4.3 Produced Work)"
IDS = {16598528: "maritime-museum", 501890909: "icc-sydney",
       485656099: "sofitel-darling-harbour", 614461305: "the-ribbon",
       542833793: "one-wharf-lane", 1188776135: "harbourside-residences"}
RANKS = {485656099: 68, 542833793: 124, 1188776135: 138}


def load(path):
    return json.loads(path.read_text())


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+"\n")


def inventory():
    with zipfile.ZipFile(SOURCE) as f:
        features = json.loads(f.read("darling-harbour/building.geojson"))["features"]
    aux = load(RAW / "osm/excluded.geojson")["features"]
    return {f["properties"]["osm_id"]: f for f in features+aux}


def setup(data, ground):
    snap = load(RAW/"osm/inventory.json")
    assert snap["counts"]["building"] == 76 and snap["minimumDistinctLandmarks"] <= len(IDS)
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == snap["sha256"]
    rs = load(RAW.parent / "planning/raster-summary.json")
    attr = [dict(name="© OpenStreetMap contributors via BBBike Sydney", license="ODbL-1.0",
                 url="https://www.openstreetmap.org/copyright",
                 notes=f"Snapshot {snap['sources'][0]['timestamp']}. Original archive and hashes in building/references/footprint-inventory.json."),
            *rs["sourceCredits"][:2], dict(name=CREDIT, license="CC-BY-4.0",
                 url="https://creativecommons.org/licenses/by/4.0/",
                 notes="Original parametric geometry. Reference photographs and drawings are not distributed.")]
    # Store a minimal audit of exactly the sources included here. Overture yielded
    # no new buildings in this block. The broader metro does include additions.
    save(REF / "footprint-inventory.json", dict(snap, raster=rs["regions"]["darling-harbour"],
                                                rasterMethod=rs["method"]))
    w,s,e,n = ground.bounds
    def route(name, a, b, alt=None, pitch=5):
        angle = math.degrees(math.atan2((b[0]-a[0])*math.cos(math.radians(a[1])), b[1]-a[1])) % 360
        def h(pt):
            return alt if alt is not None else round(ground.sample(*pt)+.5, 3)
        return dict(name=name,lon=a[0],lat=a[1],altM=h(a),endLon=b[0],endLat=b[1],endAltM=h(b),
                    headingDeg=round(angle,2),pitchDeg=pitch)
    points = dict(overview=dict(name="科克尔湾上空 · 达令港南岸",lon=151.20345,lat=-33.86866,
                                altM=241,headingDeg=217,pitchDeg=-17,distanceM=605),
                  walk=route("会议中心海滨步道",(151.19928,-33.8729),(151.19975,-33.87277),pitch=7),
                  drive=route("达令大道 · 向北",(151.198298,-33.873824),(151.198268,-33.87230),pitch=5),
                  drone=route("沿岸飞越博物馆与会展中心",(151.1999,-33.8688),(151.2008,-33.8727),83,-11),
                  cruise=route("顺渡轮航线驶向达令港",(151.20038,-33.86820),(151.200682,-33.87024),.03,4),
                  rafting=route("派蒙湾水上游览",(151.200682,-33.87024),(151.20038,-33.86820),.03,4))
    cfg = dict(schemaVersion="theworld.region/v1", id=str(OUT), adcode="17200",
               name="悉尼 · 达令港", nameEn="Sydney · Darling Harbour",
               description="沿科克尔湾眺望海事博物馆的白色弧顶、国际会议中心的折面玻璃与两座滨水酒店。",
               origin=dict(lon=(w+e)/2,lat=(s+n)/2,altM=0),bounds=ground.bounds,
               coordinateSystem=rs["coordinateSystem"],license=LIC,attribution=attr,
               spawnPoints=points,waterLevelM=.03,maxShipOffsetM=5,minimumBuildingAreaM2=.1,
               cbdBoxes=[[151.2019,s,e,n]],scenicBoxes=[],lighting=dict(glassGain=.15,facadeGain=.69,roadGain=.27))
    # Keep surveyed plan alignments. Infer deck elevations only for mapped
    # elevated motorway spans, averaging at connected way ends for continuity.
    with zipfile.ZipFile(SOURCE) as f:
        roads=json.loads(f.read("darling-harbour/road.geojson"))["features"]
    segments,nodes={},{}
    for road in roads:
        t=road["properties"]
        if not t.get("bridge") or "motorway" not in t.get("highway",""):
            continue
        line=road["geometry"]["coordinates"]
        uid=str(t["osm_id"])
        ends=tuple(line[0]),tuple(line[-1])
        segments[uid]=ends
        for lon,lat in ends:
            h=max(ground.sample(lon,lat)+.6, 4+5*int(t["layer"]))
            nodes.setdefault((lon,lat),[]).append(h)
    def anchor(xy):
        return [*xy,round(float(np.mean(nodes[xy])),3)]
    cfg["roadDecks"]={k:dict(start=anchor(a),end=anchor(b),source=
        "Estimated, not surveyed. OSM stacked deck order above approx. 4 m AHD waterfront grade, 5 m per layer, blended at shared endpoints.")
        for k,(a,b) in segments.items()}
    save(OUT / "manifest.json", cfg)
    meta = {
        16598528: ("澳大利亚国家海事博物馆","Australian National Maritime Museum","civic",38,65,236,14,
                    "白色波纹金属屋顶逐级向港湾降低。","Stepped white metal roof sails descend towards the harbour."),
        501890909: ("悉尼国际会议中心","ICC Sydney","civic",45,129,548,22,
                    "由临水会议大厅、叠层展览馆和南端剧院构成。","Faceted waterfront conference halls, stacked exhibition spaces and a southern theatre."),
        485656099: ("悉尼达令港索菲特酒店","Sofitel Sydney Darling Harbour","tower",132,36,269,12,
                    "玻璃塔身上端以向下延伸的深色三角形收束。","A deep V of dark glass defines the harbour-facing crown."),
        614461305: ("悉尼 W 酒店 · 丝带大厦","W Sydney · The Ribbon","tower",90,-25,254,11,
                    "两道高架之间，连续曲面包覆悬挑的酒店与影院。","A continuously curving facade encloses a hotel and cinema between two viaducts."),
        542833793: ("一号码头巷 · 凯悦酒店新翼","One Wharf Lane · 161 Sussex Street","tower",103,-48,253,14,
                    "旧酒店南端的深蓝新翼，弧形转角沿派蒙大桥展开。","A rounded glass return at the south end of the Hyatt, facing Pyrmont Bridge."),
        1188776135: ("港湾公馆 · 已封顶在建","Harbourside Residences · topped out","tower",166.7,109,466,16,
                    "2026 年 11 月已封顶，金色楼层边带和玻璃主体已逐步显现。","Structure topped out in November 2026. Glazing and fitout in progress.")}
    landmarks=[]
    for oid,slug in IDS.items():
        zh,en,cat,height,yaw,distance,pitch,desc,english=meta[oid]
        t=data[oid]["properties"]
        x,y=t["centroidLon"],t["centroidLat"]
        enu=LocalENU(x,y)
        radius=max(math.hypot(*enu.to_xz(*xy)) for xy in data[oid]["geometry"]["coordinates"][0])
        landmarks.append(dict(id=slug,name=zh,nameEn=en,category=cat,file=f"landmarks/{slug}.glb",
            lon=x,lat=y,baseAltM=round(ground.sample(x,y),3),yawDeg=0,scale=1,cutoutRadiusM=0,
            replacesOsmIds=[oid],heightM=height,extentRadiusM=math.ceil(radius)+12,focusYawDeg=yaw,
            focusPitchDeg=pitch,focusDistanceM=distance,description=desc,descriptionEn=english,
            author=CREDIT,generator="pipeline/build_sydney_darling_harbour.py",license="CC-BY-4.0"))
        if oid in RANKS:
            landmarks[-1]["tallBuildingRank"]=RANKS[oid]
        if oid==485656099:
            landmarks[-1]["towerPartId"]="way/563748991"
        elif oid==1188776135:
            landmarks[-1].update(constructionStatus="topped-out",statusSourceDate="2026-11-18")
    save(OUT/"landmarks/registry.json",dict(schemaVersion="theworld.landmarks/v1",regionId=str(OUT),
         landmarks=landmarks,attribution=[attr[0],attr[-1]]))
    if not (REF/"reviewed.json").exists():
        raise FileNotFoundError("Restore manually reviewed building/references/reviewed.json.")


def run(script, *args):
    subprocess.run([sys.executable, "pipeline/"+script+".py", "--region-dir", str(OUT), *map(str,args)], check=True)


def compile_region():
    run("scout_building_references","--osm-zip",SOURCE)
    styles=load(REF/"style-overrides.json")
    for uid,t in load(RAW/"osm/height-overrides.json")["overrides"].items():
        styles["overrides"].setdefault(uid,{}).update(t)
    styles["overrides"].setdefault("85690878",{}).update(
        heightM=93.,heightSource="https://www.skyscrapercenter.com/building/darling-park-tower-iii/17423")
    # A handful of harbour outbuildings have no height or style metadata.
    # Keep the geometry but avoid a generic pitched-tile roof on kiosks.
    for q in load(RAW/"osm/inventory.json")["candidates"]:
        key=q["uid"].split("/")[-1]
        tag=q["tags"]
        ov=styles["overrides"].get(key,{})
        if key in {"558597093","821658697","314091138","474805153"}:
            guess={"558597093":34.0,"821658697":48.0,"314091138":8.0,"474805153":24.0}[key]
            ov.update(heightM=guess,heightSource="Estimated from photographic storey counts and adjoining building scales. No surveyed heights.")
            styles["overrides"][key]=ov
        elif q["approximateAreaM2"]<175 and not tag.get("height") and not tag.get("building:levels"):
            ov.update(facadeMaterial="mat_facade_office_stone",roofMaterial="mat_concrete_architectural",
                      roofShape="flat",archetype="academic_campus",rationale="Generic flat service structure in the harbour precinct.")
            if key=="1101023921":
                ov.update(heightM=13.,heightSource="Approximate tower height compared with three adjacent museum roof bays in ANMM Side View.")
            else:
                ov.update(heightM=4.,heightSource="Estimated single-level structure from footprint area under 175 m².")
            styles["overrides"][key]=ov
    styles["summary"]=dict(totalOverrides=len(styles["overrides"]),
        byArchetype=dict(Counter(v["archetype"] for v in styles["overrides"].values() if "archetype" in v)))
    save(REF/"style-overrides.json",styles)
    run("build_region","--osm-zip",SOURCE,"--dem-json",RAW/"raster/dem.json",
        "--ground-json",RAW/"raster/ground.json","--landcover-json",RAW/"raster/landcover.json")


def unit(v):
    return v/np.linalg.norm(v)


def point(q,y):
    return np.array([q[0],y,q[1]])


def rotate(angle):
    c,s=math.cos(math.radians(angle)),math.sin(math.radians(angle))
    return np.array([[c,-s],[s,c]])


def edges(g):
    p=np.array(sh.orient_polygons(g).exterior.coords)
    for a,b in zip(p,p[1:]):
        if np.linalg.norm(b-a)>.005:
            yield a,b


def seg(m,a,b,h,thick,depth,lift=0):
    """Extruded horizontal rail, lift along outward edge normal."""
    t=unit(b-a)
    c=(a+b)/2+lift*np.array([t[1],-t[0]])
    m.add_box(c[0],h,c[1],np.linalg.norm(b-a),thick,depth,math.atan2(t[1],t[0]),cap_bottom=True)


def patch(m,verts,direction):
    """Triangulated convex panel with an explicit outside direction."""
    a=np.array(verts,dtype=float)
    n=np.cross(a[1]-a[0],a[2]-a[0])
    if np.linalg.norm(n)<.0001:
        return
    if np.dot(n,direction)<0:
        a=a[::-1]
    if len(a)==4:
        m.add_quad(*a)
    else:
        n=unit(np.cross(a[1]-a[0],a[2]-a[0]))
        m.add_mesh(a,[0,1,2],nor=np.tile(n,(3,1)),uv=np.array([[0,0],[1,0],[1,1]]))


def fill(m,g,y,down=False):
    for face in sh.constrained_delaunay_triangles(g).geoms:
        patch(m,[point(a,y) for a in list(face.exterior.coords)[:3]],(0,-1 if down else 1,0))


def solid(m,top,g,y0,y1):
    for a,b in edges(g):
        u,v=np.linalg.norm(b-a)/6,(y1-y0)/6
        m.add_quad(point(a,y0),point(a,y1),point(b,y1),point(b,y0),(0,v),(0,0),(u,0),(u,v))
    fill(top,g,y1)
    fill(m,g,y0,True)


def frame(m,p,q,r,segm=6):
    m.add_tube(p,q,r,segm)


class House:
    def __init__(self,entry,raw,ground):
        self.info=entry
        self.origin=LocalENU(entry["lon"],entry["lat"])
        self.base=entry["baseAltM"]
        self.raw,self.ground=raw,ground
        self.g=self.poly(entry["replacesOsmIds"][0])
        self.stone=MeshBuilder("mat_concrete_architectural",base_color=(.92,.9,.88,1))
        self.paving=MeshBuilder("mat_stone_granite_plaza")
        self.glass=MeshBuilder("mat_glass_clear_structural",base_color=(.42,.74,.92,1),emissive=(.05,.14,.18))
        self.blue=MeshBuilder("mat_glass_clear_structural",base_color=(.16,.39,.62,1),emissive=(.05,.11,.18))
        self.dark=MeshBuilder("mat_metal_anodized_silver",base_color=(.11,.15,.19,1))
        self.al=MeshBuilder("mat_metal_anodized_silver",base_color=(.85,.89,.93,1))
        self.white=MeshBuilder("mat_concrete_architectural",base_color=(1,.995,.965,1),normal_scale=.12)
        self.warm=MeshBuilder("mat_led_accent_secondary",base_color=(.68,.47,.26,1),emissive=(1,.5,.18))
        self.light=MeshBuilder("mat_led_accent_primary",base_color=(.89,.92,.96,1),emissive=(.74,.91,1))
        self.rooms=MeshBuilder("mat_glass_clear_structural",base_color=(.45,.56,.66,1),emissive=(.98,.61,.25))
        self.green=MeshBuilder("mat_foliage_canopy_lush")
        self.bronze=MeshBuilder("mat_metal_champagne_bronze",base_color=(.62,.52,.4,1))

    def poly(self,idx):
        geom=self.raw[idx]["geometry"]
        return sh.Polygon([self.origin.to_xz(*p) for p in geom["coordinates"][0]])

    def grade(self,p):
        return self.ground.sample(self.origin.lon0+p[0]/self.origin.m_per_lon,
                                  self.origin.lat0-p[1]/self.origin.m_per_lat)-self.base

    def base_slab(self,top=.42):
        low=min(-2.8,min(self.grade(a) for a,_ in edges(self.g))-.9)
        solid(self.stone,self.paving,self.g,low,top)

    def wall(self,g,y0,y1,stories,bay=2.55,metal=None,bright=False,full=True):
        """A recess behind each vertical fin and every story's projecting slab edge."""
        metal=metal or self.dark
        solid(self.glass,self.stone,g,y0,y1)
        for j,(a,b) in enumerate(edges(g)):
            distance=np.linalg.norm(b-a)
            if distance<1.25:
                continue
            u=unit(b-a)
            v=np.array([u[1],-u[0]])
            count=max(1,round(distance/bay))
            h=(y1-y0)/stories
            for k in range(stories):
                y=y0+k*h
                seg(metal,a,b,y+.22,.44,.39,.17)
                if full:
                    seg(self.al,a,b,y+.52,.07,.32,.16)
                    seg(self.blue,a,b,y+.76,.35,.115,.07)
                if bright:
                    for i in range(count):
                        if (i*13+j*43+k*37+i*k*3)%23>=5:
                            continue
                        l=a+u*(distance/count*(i+.06))+v*.022
                        r=a+u*(distance/count*(i+.94))+v*.022
                        self.rooms.add_quad(point(l,y+1),point(l,y+h-.13),point(r,y+h-.13),point(r,y+1))
            for k in range(count):
                p=a+(b-a)*k/count+v*.13
                width=.205 if k%4==0 else .095
                metal.add_box(p[0],(y0+y1)/2,p[1],width,y1-y0,.51,math.atan2(u[1],u[0]))
            seg(self.al,a,b,y1-.12,.24,.49,.14)
            if bright:
                seg(self.warm,a,b,y0+.375,.07,.12,.38)

    def plant(self,x,z,y,w,d):
        """Roof plant enclosure, raised seam grilles, fan guards and shafts."""
        self.dark.add_box(x,y+.8,z,w,1.6,d)
        for u in np.linspace(-w*.34,w*.34,3):
            self.al.add_cylinder(x+u,y+1.58,z,d*.18,d*.21,.29,16)
            self.dark.add_cylinder(x+u,y+1.86,z,d*.17,d*.17,.08,16)
            for i in range(6):
                a=math.pi*i/6
                self.al.add_box(x+u,y+1.97,z,d*.345,.05,.065,a)
        for a in [-1,1]:
            for h in np.arange(.14,1.58,.16):
                self.al.add_box(x,y+h,z+a*d/2,w,.055,.19)

    def landing(self,a,b,y=0,depth=3.1):
        v=unit(b-a)
        n=np.array([v[1],-v[0]])
        for k in range(5):
            seg(self.paving,a,b,y-.16*k,.17,depth+.44*k,depth*.5+.22*k)
        seg(self.dark,a,b,y+4.28,.39,depth+.7,depth*.52)
        seg(self.al,a,b,y+4.44,.15,depth+.86,depth*.52)
        seg(self.warm,a,b,y+4.1,.08,.11,depth+.31)
        for t in np.linspace(0,1,6):
            p=a+(b-a)*t+depth*n
            self.al.add_cylinder(p[0],y-.2,p[1],.13,.115,4.4,10)
            self.warm.add_cylinder(p[0],y+3.8,p[1],.19,.19,.21,10)
        for t in (.08,.27,.73,.92):
            p=a+(b-a)*t+n*(depth+1.45)
            self.dark.add_cylinder(p[0],y-1,p[1],.08,.064,4.75,8)
            self.light.add_cylinder(p[0],y+3.7,p[1],.24,.32,.26,12)
        for p in [a-1.75*v+n*1.9,b+1.75*v+n*1.9]:
            g=min(y-.15,self.grade(p))
            self.stone.add_box(p[0],(g+y)/2,p[1],2.85,y-g+1.5,2.85)
            self.bronze.add_cylinder(p[0],y+.3,p[1],.14,.1,3.27,9)
            self.green.add_sphere(p[0],y+4.45,p[1],1.57,1.89,1.55,sectors=12,rings=8)

    def emit(self):
        mats=[m for m in vars(self).values() if isinstance(m,MeshBuilder) and m.vertex_count]
        path=OUT/self.info["file"]
        for mat in mats:
            data=mat.build_arrays()
            v=data["pos"][data["idx"].reshape(-1,3)]
            n=np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0])
            if np.min(np.linalg.norm(n,axis=1))<1e-7:
                raise ValueError(f"degenerate face in {path}: {mat.name}")
        stats=write_glb(path,mats,self.info["nameEn"])
        print(path.name,stats)


def label(h,text,anchor,across,height):
    """Narrow tubular letter strokes with stand-off supports."""
    lines={
        'S':[[1,1],[.17,1],[0,.86],[0,.61],[1,.44],[1,.14],[.82,0],[0,0]],
        'O':[[.25,1],[0,.77],[0,.23],[.25,0],[.75,0],[1,.23],[1,.77],[.75,1],[.25,1]],
        'F':[[0,0],[0,1],[1,1],None,[0,.51],[.8,.51]],
        'I':[[.5,0],[.5,1]],'T':[[0,1],[1,1],None,[.5,1],[.5,0]],
        'E':[[1,0],[0,0],[0,1],[1,1],None,[0,.5],[.75,.5]],
        'L':[[0,1],[0,0],[1,0]], 'W':[[0,1],[.23,0],[.5,.75],[.77,0],[1,1]]}
    width=height*(1.22 if text=='W' else .69)
    right=point(-across,0)
    for i,c in enumerate(text):
        old=None
        for p in lines[c]:
            if p is None:
                old=None
                continue
            now=anchor+right*width*(1.57*(i-(len(text)-1)/2)+p[0]-.5)+[0,p[1]*height,0]
            if old is not None:
                frame(h.light,old,now,height*.049)
            old=now


def sofitel(h):
    h.base_slab()
    h.wall(h.g,.41,26.6,5,2.05,h.dark,True)
    tower=h.poly(563748991)
    h.wall(tower,26.58,122.1,28,1.54,h.dark,True)
    for a,b in edges(tower):
        u=unit(b-a)
        v=np.array([u[1],-u[0]])
        # Twin reveals between glass and the lighter horizontal spandrels.
        for k in range(28):
            y=26.58+(k+.02)*(122.1-26.58)/28
            for delta in (.9,1.07):
                seg(h.al,a,b,y+delta,.082,.29,.19)
        # Full-height fins interrupt the horizontal bands at room divisions.
        n=round(np.linalg.norm(b-a)/1.55)
        for k in range(n):
            p=a+(b-a)*k/n+.48*v
            for j in range(2):
                q=p+u*(j-.5)*.112
                h.dark.add_box(q[0],78.6,q[1],.052,103.9,.15,math.atan2(u[1],u[0]))
            for j in range(7):
                q=p+u*.21
                h.al.add_box(q[0],33.1+13.6*j,q[1],.49,.10,.24,math.atan2(u[1],u[0]))
        seg(h.dark,a,b,126.74,9.36,.46,-.12)
        for k in range(n*2):
            p=a+(b-a)*k/(2*n)
            seg(h.al,p,p+u*.095,126.73,9.36,.38,.15)
        seg(h.al,a,b,131.47,.25,.65,.06)
        if v[0]>.8 or v[0]<-.8:
            # V starts at a point on the lower glazing and folds outward to
            # an open, deep cornice above the louvred plant room.
            centre=(a+b)/2
            apex=point(centre+v*.65,94.3)
            lip0,lip1=point(a+v*2.3,131.78),point(b+v*2.3,131.78)
            patch(h.blue,[apex,lip0,lip1],point(v,0))
            patch(h.dark,[point(a,131.58),lip0,lip1,point(b,131.58)],[0,1,0])
            for k in range(1,12):
                t=k/11
                ab=apex+(lip0-apex)*t
                cd=apex+(lip1-apex)*t
                frame(h.dark,ab,cd,.095 if k<11 else .195)
            for k in range(-12,13):
                t=abs(k)/12
                p=point(centre+(b-a)*k/24+v*2.37,131.78)
                frame(h.dark,apex+(lip1-apex if k>0 else lip0-apex)*t,p,.078)
            for tip in (lip0,lip1):
                frame(h.dark,apex,tip,.20)
                frame(h.light,apex+point(v*.21,0),tip+point(v*.21,0),.042)
            label(h,"SOFITEL",point(centre+v*2.54,128.25),u,2.83)
    solid(h.dark,h.stone,tower.buffer(-.56),121.96,127.95)
    h.plant(6,5,127.94,16,7)
    h.plant(9,13,127.94,9,4.8)
    h.landing(np.array([-16.45,16]),np.array([-16.1,-1]),.52,3.1)


def ribbon(h):
    # Local u increases northeast; negative v looks across Cockle Bay.
    R=rotate(-29.288)
    def xyz(u,y,v):
        return point(R@[u,v],y)
    h.base_slab()
    h.wall(h.g,.39,9.52,2,2.7,h.dark,True)
    # Lofts fitted to near-orthographic front and three-quarter photographs:
    # left and right endpoints at each sampled height define the sloping ends.
    heights=[8.9,12,15,18,21,24,27,30,33,36,39,42,45,48,51,54,57,60,63,66,69,72,75,78,81,83,85,87,88,89,89.4]
    ys=[8.9,15,20,26,33,40,48,56,64,70,75,78,81,83,85,87,88,89,89.4]
    ends=[-60,-65,-66,-65,-62,-57,-49,-40,-29,-19,-9,-2,6,12,19,27,33,40,48]
    far=[49,51,53,55,58,61,64,67,69,70,70,69.6,68.8,68,66.8,64.3,61.9,58,54]
    def extent(y):
        return np.interp(y,ys,ends),np.interp(y,ys,far)
    def depth(x,y,s):
        mid=(x*.058+1.55)
        return mid+s*(15.35+.00069*(x-7)**2+1.32*math.sin(y*.035))
    def pos(x,y,s,offset=0):
        return xyz(x,y,depth(x,y,s)+s*offset)
    for s in (-1,1):
        outside=xyz(0,0,s)
        for j,(lo,hi) in enumerate(zip(heights,heights[1:])):
            a,b=extent(lo)
            c,d=extent(hi)
            # Split each band at a regular bay grid. Window centres follow the
            # underlying hotel grid while the boundary bays taper to the shell.
            xs=np.arange(math.ceil((max(a,c)+.35)/2.15)*2.15,min(b,d)-.35,2.15)
            low=[a,*xs,b]
            high=[c,*xs,d]
            for k,(x0,x1,u0,u1) in enumerate(zip(low,low[1:],high,high[1:])):
                m=h.glass
                if hi<32 and x0<-9:
                    m=h.blue
                elif 32<=lo<83 and (k*11+j*13+j*k)%17<3:
                    m=h.rooms
                patch(m,[pos(x0,lo,s),pos(x1,lo,s),pos(u1,hi,s),pos(u0,hi,s)],outside)
                frame(h.dark,pos(x0,lo,s,.092),pos(u0,hi,s,.092),.077,4)
                frame(h.dark,pos(x0,lo,s,.09),pos(x1,lo,s,.09),.108,4)
                if lo>31 and hi<83 and k%3==1:
                    frame(h.al,pos(x0,lo,s,.21),pos(u0,hi,s,.21),.092,4)
        # Rounded metallic returns, with an inset dark central ventilation band.
        outline=[(extent(y)[0],y) for y in heights]+[(extent(y)[1],y) for y in reversed(heights)]
        for (x,y),(u,v) in zip(outline,outline[1:]):
            for off,r,m in [(0,.47,h.al),(.42,.13,h.light)]:
                frame(m,pos(x,y,s,off),pos(u,v,s,off),r,8)
        for k in range(0,5):
            x0,x1=extent(17+k*3)
            if k!=2:
                frame(h.al,pos(x0,17+k*3,s,.24),pos(x1,17+k*3,s,.24),.09)
        label(h,'W',pos(52,78.6,s,.68),unit(R@[1,0])*(-s),6.35)
    for i,((x,y),(u,v)) in enumerate(zip(outline,outline[1:])):
        normal=xyz(y-v,u-x,0)
        for t0,t1,m in [(-1,-.89,h.al),(-.89,-.18,h.dark),(-.18,.18,h.al),(.18,.89,h.dark),(.89,1,h.al)]:
            patch(m,[pos(x,y,t0),pos(u,v,t0),pos(u,v,t1),pos(x,y,t1)],normal)
        for t in (-.896,-.16,.16,.896):
            frame(h.al,pos(x,y,t),pos(u,v,t),.18)
        for j in range(5):
            t=j/5
            a,b=x+t*(u-x),y+t*(v-y)
            n=unit(normal)*.097
            for c,d in ((-.85,-.23),(.23,.85)):
                frame(h.al,pos(a,b,c)+n,pos(a,b,d)+n,.069,4)
    h.landing(R@[23,-12.6],R@[41,-15.45],.56,3.7)


def roof_strip(h,g,x0,x1,base,peak,coat,side,axis=(1.,0.)):
    """Cut a roof between two parallel contours and close its vertical returns."""
    u=np.array(axis)
    v=np.array([-u[1],u[0]])
    box=sh.Polygon([u*l+v*k for l,k in [(x0,-500),(x1,-500),(x1,500),(x0,500)]])
    def at(p):
        return point(p,peak(np.dot(p,u)))
    for panel in sh.get_parts(g.intersection(box)):
        if panel.area<.002:
            continue
        for tri in sh.constrained_delaunay_triangles(panel).geoms:
            patch(coat,[at(q) for q in list(tri.exterior.coords)[:3]],(0,1,0))
        for a,b in edges(panel):
            t=unit(b-a)
            if abs(np.dot(t,u))<.00001:
                continue
            patch(side,[point(a,base),at(a),at(b),point(b,base)],(t[1],0,-t[0]))
            frame(h.al,at(a),at(b),.12,6)


def maritime(h):
    """Three rising vaults with glazed slots, on the polygon of the main hall."""
    h.base_slab(.15)
    h.wall(h.g,.14,5.7,1,2.15,h.dark,True,False)
    for a,b in edges(h.g):
        if np.linalg.norm(b-a)<1:
            continue
        u=unit(b-a)
        v=np.array([u[1],-u[0]])
        seg(h.white,a,b,5.58,.48,1.65,.38)
        seg(h.dark,a,b,1.03,.85,.48,.08)
        seg(h.warm,a,b,5.26,.06,.29,.41)
        for q in np.arange(.63,np.linalg.norm(b-a),3.8):
            p=a+q*u+v*.46
            h.stone.add_cylinder(p[0],-3.42,p[1],.255,.22,8.9,10)
            if b[0]+a[0]>18:
                # The quay balustrade, mooring rail and low bollards.
                p+=v*1.06
                h.dark.add_cylinder(p[0],-3.37,p[1],.24,.27,4.56,9)
                h.light.add_cylinder(p[0],1.1,p[1],.15,.15,.17,9)
        for y in [.38,1.18]:
            seg(h.al,a,b,y,.093,.07,1.51)
    # Central white corrugated sail section, lowest at the harbour edge.
    main=h.g.intersection(sh.box(-41,-48,17,46)).simplify(.07)
    spans=[(-40.3,-21.5,38,19.55),(-21.5,-3,27.8,13.1),(-3,17,18.9,7.25)]
    for j,(l,r,top,end) in enumerate(spans):
        def high(x):
            s=min(1,max(0,(x-l)/(r-l)))
            return end+(top-end)*(1-.09*s-.91*s*s)
        xx=np.linspace(l,r,25)
        for x0,x1 in zip(xx,xx[1:]):
            roof_strip(h,main,x0,x1,5.7,high,h.white,h.white)
        for x in np.linspace(l,r,49):
            for line in sh.get_parts(main.intersection(sh.LineString([(x,-50),(x,47)]))):
                if line.length>.08:
                    s,t=line.bounds[1:4:2]
                    frame(h.al,(x,high(x)+.05,s),(x,high(x)+.05,t),.045,5)
        for x,y0,y1,mat in [(l,5.7,top,h.blue),(r,5.7,end,h.white)]:
            for line in sh.get_parts(main.intersection(sh.LineString([(x,-50),(x,47)]))):
                if line.length<.25:
                    continue
                s,t=line.bounds[1:4:2]
                h0=spans[j-1][3] if j and x==l else y0
                if x==l and j:
                    y0=h0
                if x==r and j<2:
                    # Faces below this elevation are internal. Glazing
                    # between adjacent sail heights is generated above.
                    continue
                h.dark.add_box(x,(y0+y1)/2,(s+t)/2,.25,y1-y0,t-s)
                for k in np.arange(s,t-1.1,1.75):
                    width=min(1.73,t-k)
                    material=h.rooms if int(k)%9==0 else mat
                    material.add_box(x-.19,(y0+y1)/2,k+width/2,.17,y1-y0-.24,width-.08)
                    h.al.add_box(x-.23,(y0+y1)/2,k,.34,y1-y0,.11)
                for yy in np.arange(y0+.26,y1,2.95):
                    h.al.add_box(x-.19,yy,(s+t)/2,.29,.1,t-s)
                h.light.add_box(x-.25,y1-.15,(s+t)/2,.12,.11,t-s)
    # West wall is clipped by a service courtyard and has a chamfered end.
    # Its returns follow the surveyed outline, with grooves and openings.
    for a,b in edges(main):
        length=np.linalg.norm(b-a)
        if abs(a[0]-b[0])>.05 or min(a[0],b[0])>-16:
            continue
        u=unit(b-a)
        normal=np.array([u[1],-u[0]])
        ht=next((end+(top-end)*(1-.09*t-.91*t*t)
                  for l,r,top,end in spans if l<=a[0]<=r for t in [(a[0]-l)/(r-l)]),8)
        seg(h.white,a,b,(ht+5.7)/2,ht-5.7,.43)
        for z in np.arange(0,length,1.55):
            p=a+z*u+normal*.29
            h.al.add_box(p[0],(ht+5.7)/2,p[1],.2,ht-5.7,.17)
    # Low waterfront galleries and perimeter workshops.
    for part in sh.get_parts(h.g.difference(main)):
        if part.area<5:
            continue
        g=part.simplify(.48)
        ht=10.7 if g.centroid.y<0 else 9.65
        h.wall(g,5.68,ht,1,1.68,h.al,True,False)
        for a,b in edges(g):
            seg(h.white,a,b,ht,.74,.61)
            seg(h.al,a,b,ht+.41,.11,.79)
        q=g.buffer(-3.)
        for side in sh.get_parts(q):
            if side.area>40:
                solid(h.al,h.white,side,ht,ht+.61)
        if part.area>580:
            q=g.representative_point()
            h.plant(q.x,q.y,ht+.64,6,3.15)
    h.landing(np.array([17.,-4.2]),np.array([17.,14.6]),.26,3.1)


def convention_front(h,a,b,base,top):
    """Glass blades at multiple angles. Each field has a local mullion grid."""
    u=unit(b-a)
    n=np.array([u[1],-u[0]])
    def world(t,y,k):
        return point(a+(b-a)*t+n*k,base+y*(top-base))
    def facet(mat,p,q,r):
        patch(mat,[p,q,r],point(n,0))
        for a0,b0 in [(p,q),(q,r),(r,p)]:
            frame(h.dark,a0,b0,.116)
        # Intersect each planar triangle with horizontal and upright
        # mullion planes to preserve continuous, orthogonal bay spacing.
        for axis,pitch in [(np.array([0,1.,0]),2.28),(point(u,0),2.12)]:
            values=np.dot([p,q,r],axis)
            for w in np.arange(math.ceil((min(values)+.01)/pitch)*pitch,max(values)-.01,pitch):
                pair=[]
                for i,(s,t) in enumerate([(p,q),(q,r),(r,p)]):
                    x,y=values[i],values[(i+1)%3]
                    if min(x,y)<=w<max(x,y):
                        pair.append(s+(t-s)*(w-x)/(y-x))
                if len(pair)==2 and np.linalg.norm(pair[0]-pair[1])>.03:
                    frame(h.dark,*pair,.043,5)
    for j,(s,t) in enumerate([(0,.47),(.47,1)]):
        low0,low1=world(s,.02,2.8),world(t,.02,2.8)
        mid0,mid1=world(s,.73,5.55),world(t,.73,5.55)
        peak=world(s+(t-s)*.39,.09,6.72)
        top0,top1=world(s,1,.67),world(t,1,.67)
        for mat,p,q,r in [(h.blue,low0,mid0,peak),(h.glass,mid0,mid1,peak),
                          (h.blue,low1,peak,mid1),(h.blue,low1,low0,peak),
                          (h.blue,mid0,top0,mid1),(h.glass,mid1,top0,top1)]:
            facet(mat,p,q,r)
        for st in (s,t):
            if st==.47:
                continue
            for x,y in [(.02,.73),(.73,1)]:
                p,q=world(st,x,0),world(st,y,0)
                r=world(st,y,5.55 if y==.73 else .67)
                t2=world(st,x,2.8 if x==.02 else 5.55)
                patch(h.blue,[p,q,r,t2],point(u*(1 if st else -1),0))
    seg(h.al,a,b,base-.14,.49,7.7,3.6)
    seg(h.warm,a,b,base-.43,.078,.15,7.08)
    seg(h.white,a,b,base-3.47,.75,8.67,3.63)
    for y in [base-3.04,base-2.14]:
        seg(h.al,a,b,y,.11,.12,7.91)
    for t in np.linspace(0,1,11):
        p=a+(b-a)*t+n*6.9
        h.white.add_cylinder(p[0],-5.52,p[1],.26,.2,base+2.02,10)
        h.warm.add_cylinder(p[0],base-4.13,p[1],.31,.31,.21,10)


def icc(h):
    """One combined ICC outline. The mapped parts share a single owner."""
    north,link,halls,upper=[h.poly(q).simplify(.16) for q in (488447518,488447519,23646745,1116329939)]
    # AHD levels given in SSD-5752. Carry the common 5.619 m pivot
    # throughout, including the lower grade at the convention entrace.
    top=48.3-h.base
    front,back=35.7-h.base,33.8-h.base
    y=3.-h.base
    solid(h.stone,h.paving,north,-5.98,y+.28)
    h.wall(north,y+.24,top-5.21,5,2.54,h.dark,True)
    outline=np.array(north.exterior.coords)
    start=outline[outline[:,1].argmin()]
    stop=outline[outline[:,0].argmax()]
    convention_front(h,start,stop,y+10.81,top-5.21)
    h.landing(start+(stop-start)*.24,start+(stop-start)*.55,y+.42,4.98)
    for a,b in edges(north):
        if np.linalg.norm(b-a)>.8:
            seg(h.light,a,b,top-5.1,.092,.14,.37)
    # Folded white perimeter skirt and fan of roof facets.
    lid=north.buffer(7.02,join_style=2,mitre_limit=1.12).simplify(1)
    pivot=point(north.centroid.coords[0],top-.61)
    for i,(a,b) in enumerate(edges(lid)):
        n=unit((b-a)[::-1]*np.array([1,-1]))
        def z(q):
            return top-min(6.94,max(0,-(q[0]+20)*.051+(q[1]+210)*.019))
        p,q=point(a,z(a)),point(b,z(b))
        r,s=point(a,z(a)-.73),point(b,z(b)-.73)
        c=point((a+b)/2-n*6.8,top-5.47)
        patch(h.white,[p,q,pivot],(0,1,0))
        patch(h.white,[p,q,s,r],point(n,0))
        patch(h.white,[r,s,c],(0,-1,0))
        patch(h.white,[r,c,point(a-n*7,top-5.47)],(0,-1,0))
        patch(h.white,[s,c,point(b-n*7,top-5.47)],(0,-1,0))
        frame(h.al,p,q,.12)
        frame(h.warm,r,s,.061)
    # Link spans the Western Distributor. Preserve the stacked road decks.
    clear=20.4-h.base
    h.wall(link,clear,32.8-h.base,2,2.13,h.dark,True,False)
    for a,b in edges(link):
        seg(h.white,a,b,clear+.21,.91,.83,.31)
        seg(h.white,a,b,32.8-h.base,.8,.97,.34)
        seg(h.light,a,b,clear-.18,.074,.19,.63)
    for x,z in [(-91,-142),(-65,-139),(-84,-61),(-57,-68),(-30,-74),(-3,-81)]:
        h.stone.add_cylinder(x,-5.05,z,1.3,.98,clear+5.28,10)
    h.plant(-65,-100,32.81-h.base,11,4)
    # Stacked halls with ridge folds perpendicular to the 27 m grid.
    lower_floor=6.-h.base
    upper_floor=21.5-h.base
    solid(h.stone,h.paving,halls,-6.,lower_floor)
    h.wall(halls,lower_floor-.06,upper_floor,2,2.53,h.dark,True,False)
    h.wall(upper,upper_floor-.01,34.55-h.base,2,2.53,h.al,True,False)
    for a,b in edges(halls):
        length=np.linalg.norm(b-a)
        if length<2:
            continue
        seg(h.white,a,b,upper_floor-.29,.67,.87,.28)
        seg(h.al,a,b,upper_floor+.72,.13,.11,.24)
        for t in np.linspace(.06,.94,max(2,round(length/13.5))):
            p=a+(b-a)*t
            h.white.add_cylinder(p[0],lower_floor-.3,p[1],.49,.32,upper_floor-lower_floor+.34,9)
    ax=unit(np.array([.196,1.]))
    for j in range(22):
        a=-70+j*8.
        ridge=37.3+(5.81 if j%2 else 0)
        def fold(x):
            return ridge-h.base+(x-a)/8*(5.81 if j%2==0 else -5.81)
        roof_strip(h,upper,a,a+8,34.54-h.base,fold,h.white,h.al,ax)
        start=ax*a
        t=np.array([ax[1],-ax[0]])
        for segment in sh.get_parts(upper.intersection(sh.LineString([start-220*t,start+220*t]))):
            if segment.length>.41:
                frame(h.al,point(segment.coords[0],ridge-h.base),point(segment.coords[-1],ridge-h.base),.15)
    for patch_g in sh.get_parts(halls.difference(upper).buffer(-3)):
        if patch_g.area>200:
            fill(h.green,patch_g,upper_floor+.08)
    # Theatre south of the halls. Its dark foyer slopes up to the ridge.
    theatre=max(sh.get_parts(h.g.difference(sh.union_all([halls,north,link]))),key=lambda g:g.area).simplify(.55)
    solid(h.stone,h.paving,theatre,-5.9,lower_floor)
    h.wall(theatre,lower_floor-.08,back,4,2.36,h.dark,True,False)
    pivot=point(theatre.centroid.coords[0],44-h.base)
    for a,b in edges(theatre):
        n=unit((b-a)[::-1]*np.array([1,-1]))
        def edge_height(p):
            return back+min(1,max(0,(p[0]-21)/75))*(front-back)
        p,q=point(a,edge_height(a)),point(b,edge_height(b))
        patch(h.dark,[p,q,pivot],(0,1,0))
        frame(h.al,p,q,.14)
        frame(h.light,p,q,.071)
        patch(h.blue,[p,q,point(b,back-.15),point(a,back-.15)],point(n,0))
        for t in np.arange(0,np.linalg.norm(b-a),3.1):
            l=a+unit(b-a)*t
            frame(h.al,point(l,edge_height(l)),point(l+n*1.68,lower_floor+4.51),.14)
        if np.linalg.norm(b-a)>50:
            seg(h.dark,a,b,lower_floor+4.51,.5,3.41,1.37)
            seg(h.warm,a,b,lower_floor+4.16,.132,.41,2.74)


def wharf(h):
    """One Wharf Lane. The bright horizontal hotel blades end at the
    recessed service band, with slimmer brise-soleil on the office floors."""
    h.base_slab(.37)
    h.wall(h.g,.34,6.52,1,2.13,h.al,True)
    # Preserve the complete attached stair in the lower lobby. The narrow
    # rear link stops below the curtain wall of the principal tower.
    g=max(sh.get_parts(h.g.buffer(-.57,join_style=2)),key=lambda q:q.area).buffer(.49,join_style=2)
    g=g.intersection(sh.box(-50,-20.3,32,60)).simplify(.11)
    h.wall(g,6.51,56.6,14,1.756,h.dark,True,False)
    band=g.buffer(-.82,join_style=2)
    h.wall(band,56.58,61.3,1,1.45,h.dark,False,False)
    h.wall(g,61.28,100.02,10,1.51,h.al,True,False)
    # Solid glass partitions are inset between a pair of projecting
    # horizontal fins. The occupied inside remains visible through the gap.
    for a,b in edges(g):
        length=np.linalg.norm(b-a)
        if length<.18:
            continue
        seg(h.dark,a,b,56.4,.85,.83,.29)
        seg(h.al,a,b,61.31,.34,.73,.29)
        seg(h.light,a,b,61.05,.088,.33,.41)
        seg(h.al,a,b,99.94,.38,.91,.31)
        for i in range(24):
            y=6.51+i*3.578 if i<14 else 61.28+(i-14)*3.874
            seg(h.al,a,b,y+.22,.165,.76,.36)
            seg(h.al if i<14 else h.dark,a,b,y+.54,.122,.64,.37)
            if i<14:
                seg(h.blue,a,b,y+1.03,.59,.245,.12)
            if i in (0,6,13,23):
                seg(h.warm,a,b,y+.095,.043,.13,.63)
        for t in np.arange(.24,length,1.47):
            v=unit(b-a)
            n=np.array([v[1],-v[0]])
            p=a+t*v
            for x,y in [(6.56,56.55),(61.33,101.89)]:
                q=p+n*.33
                h.dark.add_box(q[0],(x+y)/2,q[1],.076,y-x,.245,math.atan2(v[1],v[0]))
        for t in np.arange(0,length,.86):
            p=a+unit(b-a)*t
            h.al.add_box(p[0],101.35,p[1],.076,2.7,.14)
        seg(h.al,a,b,102.64,.155,.17)
        seg(h.blue,a,b,101.36,2.53,.13,-.076)
    # Rounded corner is mapped as seven individual short chords.
    for a,b in edges(g):
        if np.linalg.norm(a-b)>16 and b[0]<-9 and a[0]<-9:
            h.landing(a+(b-a)*.12,a+(b-a)*.58,1.71,2.07)
    top=g.buffer(-3.66)
    solid(h.dark,h.al,top,99.92,102.85)
    h.plant(1,2,100.5,10,4.8)
    for x in np.arange(-4.,8.2,.78):
        h.al.add_box(x,102.91,-.21,.1,.15,14.43)


def harbour_tower(h):
    """Structural snapshot. 18 Nov 2026 top-out, with occupied amenities
    and fitout omitted. Earlier construction photos constrain the facade."""
    h.base_slab(.46)
    body=h.g.simplify(.82)
    north=body.intersection(sh.box(-65,-170,65,-54))
    rest=body.intersection(sh.box(-65,-54,65,152))
    for i,(g,cap,layers) in enumerate([(north,12.,2),(rest,23.8,5)]):
        # The low pedestrian bridge end and the stepped commercial podium
        # have different grades. OSM's 5 levels describe only this podium.
        for j in range(layers):
            y=.39+(cap-.39)*j/layers
            ht=(cap-.39)/layers
            plate=g if not j else g.buffer(-.55*j,join_style=2,mitre_limit=1.4).simplify(.37)
            face=plate.buffer(-1.04,join_style=2,mitre_limit=1.4).simplify(.35)
            for p in sh.get_parts(face):
                if p.area<8:
                    continue
                h.wall(p,y-.05,y+ht-.62,1,2.78,h.dark,False,False)
            for p in sh.get_parts(plate):
                if p.area<8:
                    continue
                solid(h.al,h.stone,p,y+ht-.73,y+ht)
                for a,b in edges(p):
                    if np.linalg.norm(a-b)<1.2:
                        continue
                    seg(h.bronze,a,b,y+ht-.13,.28,.27,.12)
                    seg(h.dark,a,b,y+ht-.61,.12,.3,.18)
                    if j==0:
                        seg(h.warm,a,b,y+ht-.83,.068,.16,.06)
                    v=unit(b-a)
                    n=np.array([v[1],-v[0]])
                    for t in np.arange(2.87,np.linalg.norm(b-a),7.33):
                        l=a+t*v-n*.53
                        h.stone.add_cylinder(l[0],y,l[1],.23,.22,ht-.51,8)
    # North-west residual upper shoulder at the covered arcade and class A
    # office terraces. Step the profile down toward Pyrmont Bridge.
    short=rest.intersection(sh.box(-40,-54,40,-4)).buffer(-2).simplify(.37)
    for side in sh.get_parts(short):
        if side.area<60:
            continue
        for a,b in edges(side):
            seg(h.dark,a,b,24.61,.083,.1)
            seg(h.al,a,b,24.22,.069,.12)
    # Building plates are an estimated fit to the approved envelope,
    # podium location, 1000 sqm GFA limit and oblique construction views.
    # Long axis spans inland to the east. Recesses are glazed terraces.
    mx,mz=-4.,9.
    basis=rotate(3.2)
    def plan(x,z):
        return basis@[x,z]+[mx,mz]
    boundary=sh.Polygon([plan(x,z) for x,z in [
        (-21,-11.9),(15,-11.9),(15,-12.75),(21.4,-12.75),
        (21.4,11.9),(7.2,11.9),(7.2,11.2),(-9.4,11.2),(-9.4,12.6),(-21,12.6)]])
    step=(166.7-23.8)/43
    core=sh.Polygon([plan(x,z) for x,z in [(-7,-5.5),(7,-5.5),(7,5.5),(-7,5.5)]])
    solid(h.stone,h.stone,core,23.75,166.5)
    for j in range(43):
        z=23.8+j*step
        shell=h.al if j>=38 else h.bronze
        solid(shell,h.stone,boundary,z+step-.28,z+step)
        for k,(a,b) in enumerate(edges(boundary)):
            length=np.linalg.norm(b-a)
            if length<2:
                continue
            v=unit(b-a)
            n=np.array([v[1],-v[0]])
            seg(h.al,a,b,z+step-.05,.097,.21,.085)
            count=int(round(length/2.85))
            for q in range(count):
                l=a+(b-a)*q/count
                r=a+(b-a)*(q+1)/count
                # Ordinary glazing stops below working decks. Handrails
                # run across unglazed bays and the open top five floors.
                open_bay=(k in (0,3,4,6,9) and q%5==1)
                unfinished=j>=38 or (j>=32 and k==6)
                depth=.18 if not open_bay else 1.49
                if unfinished or open_bay:
                    for hh in [.49,1.12]:
                        seg(h.al,l,r,z+hh,.054,.067)
                    if not unfinished:
                        seg(h.glass,l,r,z+.59,.98,.057)
                    else:
                        seg(h.dark,l,r,z+.22,.33,.081)
                if not unfinished:
                    m=h.blue if (q+j+k)%6 in (0,1) else h.glass
                    a0,b0=l-depth*n,r-depth*n
                    m.add_quad(point(a0,z),point(a0,z+step-.27),point(b0,z+step-.27),point(b0,z))
                    if open_bay:
                        for p in [l,r]:
                            patch(h.dark,[point(p,z),point(p,z+step-.24),
                                  point(p-depth*n,z+step-.24),point(p-depth*n,z)],point(v*(1 if p is l else -1),0))
                    else:
                        a1,b1=l-(depth-.042)*n,r-(depth-.042)*n
                        h.dark.add_quad(point(a1,z),point(a1,z+.32),point(b1,z+.32),point(b1,z))
                axis=math.atan2(v[1],v[0])
                p=l-.05*n
                width=.16 if not unfinished else .11
                shell.add_box(p[0],z+step/2,p[1],width,step,.24,axis)
                if q%3==0:
                    p=l-n*1.36
                    h.stone.add_box(p[0],z+step/2,p[1],.4,step,.52,axis)
            if j in (0,16,36):
                seg(h.light,a,b,z+.06,.05,.092,.08)
    for u in (-18,18):
        for v in (-10,10):
            x,z=plan(u,v)
            h.dark.add_cylinder(x,165.11,z,.076,.076,1.21,8)
            h.warm.add_cylinder(x,166.32,z,.107,.085,.31,8)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all",action="store_true",help="Prepare metadata, six models and terrain, roads, water, buildings")
    parser.add_argument("--only",nargs="+",help="Regenerate selected slugs")
    args=parser.parse_args()
    d=inventory()
    ground=RasterGrid(load(RAW/"raster/ground.json"))
    if args.all:
        setup(d,ground)
    funcs=[maritime,icc,sofitel,ribbon,wharf,harbour_tower]
    entries=load(OUT/"landmarks/registry.json")["landmarks"]
    for e,fn,slug in zip(entries,funcs,IDS.values(),strict=True):
        assert e["id"]==slug
        if args.only and slug not in args.only:
            continue
        h=House(e,d,ground)
        fn(h)
        h.emit()
    if args.all:
        compile_region()


if __name__=="__main__":
    main()
