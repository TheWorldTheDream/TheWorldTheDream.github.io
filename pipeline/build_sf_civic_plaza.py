#!/usr/bin/env python3
"""Civic Plaza, San Francisco: exact source footprint registration and audits."""
from __future__ import annotations

import hashlib
import json
import math
import struct
import urllib.parse
import zipfile
from pathlib import Path

import numpy as np
from shapely.geometry import shape

from build_region import RasterGrid
from sync_building_provenance import inspect_glb_provenance

ROOT=Path(__file__).resolve().parents[1]
REGION=Path("north-america/united-states/california/san-francisco/civic-plaza")
OUT=ROOT/REGION
RAW=ROOT/"raw-sources/san-francisco/civic-plaza"
OSM=RAW/"osm/civic-plaza.zip"
AUTHOR="TheWorld contributors (Codex)"
HABS="https://tile.loc.gov/storage-services/master/pnp/habshaer/ca/ca0600/ca0633/data/ca0633data.pdf"
CITY="https://www.sf.gov/sites/default/files/2021-12/12746-DocentPresentation.pdf"
MEMORIAL="https://sfplanninggis.org/docs/landmarks_and_districts/LM84.pdf"
MEMORIAL_HISTORY="https://sfwarmemorial.org/about/history/"
MEMORIAL_ROOF="https://sfpublicworks.org/sites/default/files/Commissions/July%2024%2C%202025/Item%205_PWC%20War%20Memorial%20Opera%20-%20Presentation%20Attachment%20-%207-24-25%20v717.pdf"
ASIAN="https://about.asianart.org/our-history/"
ASIAN_PLANNING="https://sfplanning.s3.amazonaws.com/commissions/hpcpackets/2016-007523COA%20-%20Asian%20Art%20Museum.pdf"
SFPL="https://sfpl.org/locations/main-library/about/architecture-main-library"
SFPL_ARCH="https://www.pcf-p.com/projects/san-francisco-main-public-library/"
BGA="https://sfpublicworks.org/node/34905"
BGA_ROOF="https://bidopportunities.apps.sfdpw.org/CaseLoad/GetFile/5995"
WARREN="https://www.loc.gov/pictures/item/ca2183/"
WARREN_DATA="https://tile.loc.gov/storage-services/master/pnp/habshaer/ca/ca2100/ca2183/data/ca2183data.pdf"
DIMENSIONS="https://data.sfgov.org/api/views/ynuv-fyni.json"

def load(path):return json.loads(path.read_text())
def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n")

def photo(title,author,license,observation,view="Street-level view; precise height not documented.",camera=None):
    q=title.replace(" ","_")
    h=hashlib.md5(q.encode()).hexdigest()
    enc=urllib.parse.quote(q,safe="'()")
    record={"title":f"File:{title}","descriptionUrl":"https://commons.wikimedia.org/wiki/File:"+enc,
            "artistHtml":author,"license":license,"discoveryMode":"visualReview",
            "thumbUrl":f"https://upload.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{enc}/960px-{enc}",
            "observation":observation,"viewHeightEvidence":view,"usage":"Reference-only visual inspection; no images included in GLBs."}
    if camera:record.update(camera)
    return record

PHOTOS={
 "city-aerial":photo("San Francisco City Hall, aerial shot.jpg","Kitchen","CC BY 2.0",
     "Aerial from west: dark gilded dome, raised drum, projecting porticoes, pale granite facades, green perimeter roof and actual light courts. The adjacent Opera House/Veterans roof and Asian Art Museum also visible.",
     "Aerial/elevated photograph, 2006-02-05; no camera altitude recorded."),
 "civic-dusk":photo("Aerial view of the Beaux Arts Civic Center of SF.jpg","Dllu","CC BY-SA 4.0",
     "2016 dusk view from 100 Van Ness: warm illuminated City Hall rotunda/dome, horizontal gold lighting at War Memorial arches, dark roof and lantern; Earl Warren light stone facade behind plaza.",
     "High building vantage; camera coordinate published, floor and altitude not documented.",
     {"cameraLonLat":[-122.419261,37.776880],"date":"2016-12-17"}),
 "opera":photo("War Memorial Opera House.jpg","Yair-haklai","CC BY-SA 4.0",
     "East facade: paired fluted giant columns, deep oversized upper round-arched galleries, rusticated ashlar, lower arched doors, dark ornate wall lanterns, continuous shallow entrance steps."),
 "veterans":photo("War Memorial Veterans Building.jpg","Yair-haklai","CC BY-SA 4.0",
     "Independent east facade with paired column sets, large round-headed galleries, layered entrance stairs, dark slate-like mansard, no fly tower."),
 "asian-aerial":photo("Aerial view of Asian Art Museum,, Memorial Day 2020 (cropped).jpg","Christopher Michel","CC BY 2.0",
     "Elevated close view confirms pale stone, long series of tall arched window bays with diagonal grille tracing, dark sloped roof perimeter, recessed light courts, glazed roof components and pale roof plant.",
     "2020-05-25 EXIF GPS altitude 103 m above MSL; USGS 1m ground at camera 16.448 m NAVD88, nominal 86.55 m AGL, or 87.52 m after local MSL→NAVD88 offset +0.969 m. EXIF datum/calibration uncertain; approximate below 100 m, not an exact measured flight height.",
     {"cameraLonLat":[-122.415837,37.778988],"gpsAltitudeM":103,"gpsAltitudeDatum":"MSL (EXIF)","groundNAVD88M":16.448,"estimatedAGLM":87.52,"cameraModel":"Hasselblad L1D-20c / DJI Mavic 2 Pro"}),
 "asian-front":photo("2017 Asian Art Museum.jpg","Beyond My Ken","CC BY-SA 4.0",
     "Long Beaux-Arts Granada-grey elevation: upper giant arched lattice windows, stone pilasters, square attic vents and carved cornice."),
 "library-west":photo("San Francisco Public Library - Main Branch, exterior, from Larkin Street.jpg","SparkFun Electronics","CC BY 2.0",
     "Sierra White granite modern civic elevation with four oversized lattice-headed central glazing strips and two side bays; tall projecting columns, triple doors, square parapet and shallow steps."),
 "library-east":photo("San Francisco Public Library - Main Branch, exterior, from Market Street.jpg","SparkFun Electronics","CC BY 2.0",
     "Market Street corner shows more contemporary rectilinear stone and glass arrangement, off-axis blocks and solid roofline."),
 "bga-front":photo("Bill Graham Civic Auditorium (San Francisco).JPG","Mike Hofmann (Sanfranman59)","CC BY-SA 4.0",
     "North Civic Center facade: three huge arched grid-glazed bays, pale rusticated stone, flanking relief piers, ornate parapet and continuous entrance canopy.",
     "Street-level camera location from Commons 37.7788, -122.4181."),
 "warren":photo("Earl Warren Building (San Francisco).JPG","Mike Hofmann (Sanfranman59)","CC BY-SA 4.0",
     "Low classical south facade facing plaza, long sequence of upper arched windows, rectangular attic row and three central arch doors. Taller modern Hiram Johnson tower is a separate adjacent building."),
}

LANDMARKS=[
 dict(slug="san-francisco-city-hall",uid="relation/7261820",name="旧金山市政厅",english="San Francisco City Hall",
      category="city_hall",architect="Arthur Brown Jr. and John Bakewell Jr.",year=1915,floors="4 stories in the office wings",
      structure="Base-isolated historic steel frame with Raymond granite veneer, classical double porticoes, central steel dome and copper lantern.",
      dimensions="HABS: exterior office wing 390 ft × 273 ft 3 in (118.872 × 83.2866 m); dome springing diameter 86 ft = 26.2128 m at height 191 ft = 58.2168 m. OSM outside projection extent approximately 127.1 × 97.8 m.",
      height_note="Official city docent document verifies total 307 ft 6 in = 93.726 m. HABS earlier reports 301 ft 5.5 in from Polk curb; datums differ. 93.726 m selected for model.",
      features=["Four-sided classical recessed facade with giant columns and corner risalits","Six great columns on both east and west porticoes","Granite cornice and triangular pediments","Four light court openings and green-blue metal roof edges","Drum with paired columns, dark copper dome ribs, golden lantern and spire"],
      night="Warm window and drum lighting, dark copper/gold dome, colored facade uplights under the four viewer modes.",
      sources=[CITY,HABS,"https://www.loc.gov/pictures/item/ca0633/","https://www.witpress.com/Secure/elibrary/papers/STR97/STR97033FU.pdf","https://sfciviccenter.org/ufaqs/what-color-is-city-hall-today/"],
      photos=["city-aerial","civic-dusk"],focus=(275,83,25),low_height=30.0,
      assumptions="Model profile and shaft ornament approximated from surveyed HABS and photographs, no individual historic sculptures copied."),
 dict(slug="war-memorial-opera-house",uid="way/32865161",name="战争纪念歌剧院",english="War Memorial Opera House",
      category="opera_house",architect="Arthur Brown Jr.",year=1932,floors="Public multi-level auditorium, separate stage loft",
      structure="Beaux-Arts masonry-clad performance building, paired granite columns, giant arched gallery, rear rectangular high stage equipment block and theatrical loading door.",
      dimensions="OSM oriented footprint 103.7 × 73.6 m includes separate west stage loft; matching east block comparable with Veterans Building.",
      height_note="OSM reports 44 m, DataSF 2010 median height 29.10 m for the whole mass. Model 44 m stage roof and 28 m mansard; exact individual ridge heights approximated.",
      features=["Separate physical building on Van Ness","Three-story twin east facade with paired columns, deep arches and dark lamps","Broad steps and actual dark metal roof","Taller west stage loft and rear scenery entrance"],
      night="Warm light in recessed galleries, ground-level individual black wall lanterns and subdued facade highlights.",
      sources=[MEMORIAL,MEMORIAL_HISTORY,"https://www.sfopera.com/about/war-memorial-opera-house/",MEMORIAL_ROOF,DIMENSIONS],
      photos=["opera","city-aerial","civic-dusk"],focus=(230,82,29),low_height=29.1,
      assumptions="Stage loft volumes and precise ornament proportions reconstructed from photo, plan context and OSM; no internal theater modeled."),
 dict(slug="war-memorial-veterans-building",uid="way/32865757",name="战争纪念退伍军人楼（赫布斯特剧院）",english="War Memorial Veterans Building / Herbst Theatre",
      category="theatre",architect="Arthur Brown Jr.",year=1932,floors="Historic four stories",
      structure="Beaux-Arts civic performance and office building, shared east-facade articulation with Opera House, metal mansard and rooftop skylights.",
      dimensions="OSM oriented footprint 82.8 × 67.6 m. Independent physical building adjoining formal War Memorial Court.",
      height_note="OSM height 28 m and DataSF 2010 median 28.15 m; roof and limited plant represented at approximately 29.4 m.",
      features=["Independent twin facade, plan and foundations","Historic fluted columns and upper arcade","Dark sloping metal roof (public works 2017 roof replacement)","Light court and warm entrance lamps"],
      night="Warm window and lamp illumination matching public evening photographs.",
      sources=[MEMORIAL,MEMORIAL_HISTORY,MEMORIAL_ROOF,"https://www.sgh.com/project/san-francisco-war-memorial-veterans-building/",DIMENSIONS],
      photos=["veterans","city-aerial","civic-dusk"],focus=(210,80,28),low_height=28.15,
      assumptions="Photo-determined window divisions, ridge and plant geometry are approximate."),
 dict(slug="asian-art-museum",uid="way/24588037",name="旧金山亚洲艺术博物馆（旧中央图书馆）",english="Asian Art Museum of San Francisco",
      category="museum",architect="George Kelham (original), Gae Aulenti (adaptive reuse)",year=1917,floors="3 stories on OSM, with high historic windows and court",
      structure="Historic Beaux-Arts stone building converted to museum in 2003. Distinct giant arched grilles, stepped dark metal roof and inner roof plant/courts.",
      dimensions="OSM oriented footprint 106.6 × 54.9 m; DataSF median 23.22 m.",
      height_note="The 2010 municipal height is 23.22 m median; raised sloping roof, parapet and recessed plant approximately 25.9 m in model. OSM generic 46 m tag inconsistent with photo/municipal height.",
      features=["Pale stone wall and cornice","Repeated arched lattice-grilled windows on long facades","Asymmetric L-shaped original footprint","Large sunken western-central light court with recessed stone walls and lower partial glazed canopy","Distinct right rear equipment enclosure and long front plant trough with grouped HVAC","Ground-level individual openings and projecting entrance stair"],
      night="Restrained neutral warm interior and entrance lighting; four viewer presets use independent accent geometry.",
      sources=[ASIAN,ASIAN_PLANNING,DIMENSIONS,"https://sfpl.org/about-us/history-san-francisco-public-library"],
      photos=["asian-aerial","asian-front","city-aerial"],focus=(205,265,34),low_height=23.22,
      assumptions="Project photograph includes roof and equipment; design glazing pattern is approximation. Court floor and partial canopy dimensions inferred from the Christopher Michel 2020 aerial and full OSM outline; source EXIF AGL estimate documented separately."),
 dict(slug="san-francisco-main-library",uid="way/24446086",name="旧金山中央图书馆",english="San Francisco Public Library — Main Library",
      category="library",architect="James Ingo Freed (Pei Cobb Freed & Partners), Cathy Simon (SMWM)",year=1996,
      floors="Six above-ground stories and basement; five-story atrium, public project source",
      structure="Base-isolated steel frame with Sierra White granite facade and sky-lit central atrium, contemporary civic building.",
      dimensions="OSM oriented footprint 106.4 × 57.1 m, architect atrium diameter 60 ft / 18.288 m, DataSF median height 24.02 m.",
      height_note="Main facade/roof derived from 24.02 m municipal median and photos, atrium crown approximately 26.2 m. OSM generic 46m height not supported by municipal median or observed geometry.",
      features=["Four large Larkin Street window bays and tall stone columns","Real geometric glass diamond-lattice transoms and wide doors","Modern side facades, granite cladding","Circular atrium skylight interpreted from architect description of 60 ft atrium"],
      night="Warm entry and library windows. No claims of custom festival lighting.",
      sources=[SFPL,SFPL_ARCH,"https://legacy.seaonc.org/structure/sf-main-library/",DIMENSIONS],
      photos=["library-west","library-east"],focus=(185,265,25),low_height=24.02,
      assumptions="Library atrium roof cap interpreted from public atrium dimensions and model/elevation photos; exact roof grid not measured."),
 dict(slug="bill-graham-civic-auditorium",uid="way/25759141",name="比尔·格雷厄姆市政礼堂",english="Bill Graham Civic Auditorium",
      category="auditorium",architect="John Galen Howard, Frederick H. Meyer and John W. Reid Jr.",year=1915,floors="Multiple public floors around a large central arena",
      structure="Beaux-Arts civic arena renovated for large events; broad pale facade and octagonal elevated main roof with four mechanical penthouses.",
      dimensions="OSM oriented footprint approximately 127.9 × 78.9 m; historic municipal median roof height 22.99 m.",
      height_note="OSM height 37 m, DataSF median 22.99 m; highest four rooftop penthouses approx 37.1 m.",
      features=["Three big arched gridded windows facing north plaza","Broad canopy and layered pale masonry facades","Raised octagonal central auditorium roof plus four mechanical penthouses, described in official reroofing specification"],
      night="Individual glazing and entrance canopy light strips, using warm shared emissive channels.",
      sources=[BGA,BGA_ROOF,"https://www.anotherplanetevents.com/the-bill-graham-civic-auditorium",DIMENSIONS],
      photos=["bga-front"],focus=(230,176,30),low_height=22.99,
      assumptions="Detailed roof plant positions and ornamental facade relief approximated from photos and roof description, no full internal arena modeled."),
 dict(slug="earl-warren-building",uid="way/260137839",name="厄尔·沃伦大厦（加州最高法院）",english="Earl Warren Building / California Supreme Court",
      category="courthouse",architect="Bliss and Faville (historic California State Building)",year=1926,floors="Five historic floors",
      structure="Classical masonry-clad state courthouse wing on McAllister Street; separate contemporary state-office annex to its north.",
      dimensions="OSM oriented footprint 115.5 × 31.6 m for historic south building, DataSF median 25.11 m.",
      height_note="DataSF 25.11 m median; OSM 27 m. Model roof plant top approx 26.7 m.",
      features=["Long McAllister elevation with pale rusticated stone","Upper arched windows with rectangular attic row","Central three arched doors and continuous stone moulding"],
      night="Warm interior accents and stone entrance lighting.",
      sources=[WARREN,WARREN_DATA,DIMENSIONS],
      photos=["warren","city-aerial","civic-dusk"],focus=(190,2,22),low_height=25.11,
      assumptions="Model confined to separately mapped historic south building; current northern Hiram W. Johnson tower remains its own background footprint. Details of rear wings approximated from GIS."),
]

def hi(path):
    raw=path.read_bytes();n=struct.unpack_from("<I",raw,12)[0];d=json.loads(raw[20:20+n])
    return round(max(d["accessors"][pr["attributes"]["POSITION"]]["max"][1] for m in d["meshes"] for pr in m["primitives"]),3)

def anchor(g,name,x,y,alt,heading,pitch,end=None,distance=None):
    v={"name":name,"lon":x,"lat":y,"altM":round(g.sample(x,y)+.27,3) if alt is None else alt,
       "headingDeg":heading,"pitchDeg":pitch}
    if end:
        a,b,c=end
        v.update(endLon=a,endLat=b,endAltM=round(g.sample(a,b)+.27,3) if c is None else c)
    if distance:v["distanceM"]=distance
    return v

def main():
    ground_json=load(RAW/"raster/ground.json")
    g=RasterGrid(ground_json)
    lc=load(RAW/"raster/landcover.json")
    dem=load(RAW/"raster/dem.json")
    inventory=load(RAW/"osm/attribution.json")
    attribution=inventory["sources"]+[dem["attribution"],lc["attribution"],{
        "name":AUTHOR,"license":"CC-BY-4.0","url":"https://creativecommons.org/licenses/by/4.0/",
        "notes":"Original 3D masonry relief based on public photographic observation and architectural data."}]
    b=g.bounds
    def air(x,y,h):return round(g.sample(x,y)+h,3)
    cfg={
      "schemaVersion":"theworld.region/v1","id":str(REGION),"adcode":"06075",
      "name":"旧金山市 · 市政广场（Civic Center Plaza）",
      "nameEn":"San Francisco, California — Civic Center Plaza",
      "description":"旧金山市政厅、市政广场以及相邻的战争纪念艺术建筑、博物馆、图书馆和法院构成的连贯实景区块。来源美国USGS 1m裸地及完整开放GIS建筑清单。",
      "origin":{"lon":round((b[0]+b[2])/2,7),"lat":round((b[1]+b[3])/2,7),"altM":0},
      "coordinateSystem":{"frame":"ENU-Y-UP","units":"meters","crs":"EPSG:4326","verticalDatum":"NAVD88 orthometric"},
      "bounds":b,"waterLevelM":.969,"minimumBuildingAreaM2":.1,
      "lighting":{"glassGain":.19,"facadeGain":.70,"roadGain":.40},
      "spawnPoints":{
       "overview":anchor(g,"市政广场东南侧俯瞰历史建筑群",-122.41450,37.77752,303,313,-39,distance=445),
       "drone":anchor(g,"市政广场低空巡飞 · 面向市政厅",-122.41727,37.77885,air(-122.41727,37.77885,79),270,-13,
                       (-122.41757,37.78006,air(-122.41757,37.78006,82))),
       "drive":anchor(g,"Van Ness Avenue — 战争纪念建筑与市政厅",-122.4198415,37.7784226,None,350,-2,
                       (-122.4200375,37.7793854,None)),
       "walk":anchor(g,"Goodlett Place — 市政厅人行道",-122.4183582,37.7786181,None,350,-2,
                       (-122.4184866,37.779252,None))},
      "attribution":attribution}
    save(OUT/"manifest.json",cfg)
    save(RAW/"region-config.json",cfg)
    with zipfile.ZipFile(OSM) as archive:
        p=next(n for n in archive.namelist() if n.endswith("/building.geojson"))
        features=json.loads(archive.read(p))["features"]
    rows={f["properties"]["uid"]:f for f in features}
    entries=[];overrides={}
    for item in LANDMARKS:
        slug=item["slug"];feature=rows[item["uid"]];p=feature["properties"]
        lon,lat=p["centroidLon"],p["centroidLat"]
        geom=shape(feature["geometry"])
        heights=[g.sample(x,y,99999) for x,y in geom.exterior.coords]
        perimeter=[v for v in heights if v!=99999]
        center=g.sample(lon,lat)
        base=round(float(np.median(perimeter)) if perimeter else center,3)
        actual=hi(OUT/"landmarks"/(slug+".glb"))
        file=f"landmarks/{slug}.glb"
        stat=inspect_glb_provenance(OUT/file)
        idnum=int(item["uid"].split("/")[-1])
        distance,yaw,pitch=item["focus"]
        photo_records=[PHOTOS[k] for k in item["photos"]]
        entries.append({"id":slug,"name":item["name"],"nameEn":item["english"],"category":item["category"],
            "file":file,"lon":lon,"lat":lat,"baseAltM":base,"yawDeg":0,"scale":1,"heightM":actual,
            "cutoutRadiusM":0,"replacesOsmIds":[idnum],"focusDistanceM":distance,"focusYawDeg":yaw,"focusPitchDeg":pitch,
            "description":item["structure"],"descriptionEn":item["structure"],"author":AUTHOR,"license":"CC-BY-4.0",
            "generator":"pipeline/build_sf_civic_plaza_landmarks.py","stats":stat})
        dossier={"architecturalAudit":{
            "officialName":item["name"],"officialNameEn":item["english"],"architect":item["architect"],"yearCompleted":item["year"],
            "architecturalHeightM":actual,"heightNote":item["height_note"],"floors":item["floors"],"structuralSystem":item["structure"],
            "realDimensions":item["dimensions"],"keyFeaturesVerified":item["features"],"materialIds":sorted(set(stat["materialSlots"])),
            "referenceSources":item["sources"]+[ref["descriptionUrl"] for ref in photo_records],
            "photoReferences":photo_records,
            "nightLighting":{"signature":item["night"],"supportedModes":["daily","asian_games","golden_gala","cyber_pulse"]},
            "coordinateAudit":{"osmUid":item["uid"],"pivotWGS84":[lon,lat],"baseAltM":base,"groundDatum":"NAVD88",
                               "centroidGroundM":round(center,3),"perimeterGroundM":{"min":round(min(perimeter),3),"max":round(max(perimeter),3)},
                               "method":"Median available USGS 1m bare-earth samples at actual mapped footprint perimeter; baked -9° street-grid orientation. Foundation extends 2.8 m below base."},
            "modelAssumptions":[item["assumptions"],"Facade openings and ornaments are independently modeled; photos are references only.", "Centroid-in-box selection preserves full source outlines at geographical boundary."]}}
        save(OUT/"building"/(slug+".json"),dossier)
        overrides[str(idnum)]={"reference":item["photos"][0],"archetype":"civic_arena_hub",
             "facadeMaterial":"mat_facade_office_stone","roofMaterial":"mat_concrete_architectural",
             "roofShape":"stepped_parapet","heightM":item["low_height"],
             "heightSource":"OSM body height / DataSF ynuv-fyni historic median roof heights; heritage audit links recorded in building dossier. Low tier body only."}
    # Unmodeled nearby civic buildings retain verified named semantics and
    # appropriate stone massing. Height tags and DataSF medians remain intact.
    for f in features:
        p=f["properties"];fid=str(p.get("osm_id") or p.get("id") or p.get("uid")).split("/")[-1]
        if fid in overrides:continue
        bt=p.get("building")
        if bt in ("government","civic","public","university","college"):
            overrides[fid]={"reference":"city-aerial","archetype":"academic_campus" if bt in ("university","college") else "civic_arena_hub",
                "facadeMaterial":"mat_facade_office_stone","roofMaterial":"mat_concrete_architectural",
                "roofShape":"cornice_parapet","context":"Actual civic land-use tag and shared neighborhood stone palette, individual facade approximate."}
    save(OUT/"landmarks/registry.json",{"schemaVersion":"theworld.landmarks/v1","regionId":str(REGION),"landmarks":entries,"attribution":attribution})
    save(OUT/"building/references/reviewed.json",{
         "usage":"Independent observation of architectural forms from public source documents and viewed photographs; no photos in GLBs. Elevated views documented with height evidence.",
         "photos":PHOTOS,"landmarkViews":{item["slug"]:item["photos"] for item in LANDMARKS},
         "overrides":overrides,"context":"Modern glass offices, classical stone buildings and lodging properties mixed. No artificial archetype quota."})
    save(OUT/"building/references/source-lineage.json",{
        "vector":inventory,"raster":load(RAW/"raster/sources.json"),
        "attribution":attribution,"sourceArchiveHash":hashlib.sha256(OSM.read_bytes()).hexdigest(),
        "coverage":"54 actual unique candidates (45 OSM and 9 DataSF). Centroid selected, full polygons retained. No open-water features within this inland block.",
        "trueFootprintHeights":"USGS bare-earth terrain has no building heights. Prefer actual OSM tags and DataSF historic medians; hero heights individually documented.",
        "cameraEvidence":"Asian Art Museum EXIF estimate of ~87.5m AGL; nominal datum uncertainty noted. 2006 and 2016 elevated City Hall photos do not supply altitude."})

def merge_styles():
    from collections import Counter
    ref=OUT/"building/references/style-overrides.json"
    payload=load(ref)
    overrides=payload["overrides"]
    with zipfile.ZipFile(OSM) as archive:
        path=next(n for n in archive.namelist() if n.endswith("/building.geojson"))
        features=json.loads(archive.read(path))["features"]
    for f in features:
        p=f["properties"]
        fid=p["uid"].split("/")[-1]
        if fid not in overrides:
            overrides[fid]={
              "archetype":"modern_curtain_tower","facadeMaterial":"mat_facade_office_stone",
              "roofMaterial":"mat_concrete_architectural","roofShape":"flat",
              "rationale":"Untagged building exterior approximated with neutral stone consistent with the local historic civic streetscape."}
        if overrides[fid].get("archetype")=="civic_arena_hub":
            overrides[fid]["roofShape"]="flat"
    source_heights=load(RAW/"osm/height-overrides.json")["overrides"]
    for fid,h in source_heights.items():
        overrides[fid].update(h)
        overrides[fid].update(archetype="civic_arena_hub",
            facadeMaterial="mat_facade_office_stone",roofShape="flat",roofMaterial="mat_concrete_architectural",
            rationale="Historical municipal footprint/ground structure with source median height; retained as a real low mass.")
    payload["summary"]["totalOverrides"]=len(overrides)
    payload["summary"]["byArchetype"]=dict(Counter(o["archetype"] for o in overrides.values()))
    save(ref,payload)

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--styles",action="store_true",help="Merge municipal height and local stone style evidence after scouting")
    if parser.parse_args().styles:
        merge_styles()
    else:
        main()
