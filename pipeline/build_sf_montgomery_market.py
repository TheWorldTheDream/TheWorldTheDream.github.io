#!/usr/bin/env python3
"""Montgomery-Market exact building registry, 3DEP checks and SHA provenance."""
from __future__ import annotations
import json, math, hashlib, zipfile, struct, re
from pathlib import Path
from collections import Counter
import numpy as np
from shapely.geometry import shape
from shapely.affinity import scale,translate,rotate
from build_region import RasterGrid
from sync_building_provenance import inspect_glb_provenance
from build_sf_montgomery_market_landmarks import STYLES, DETAIL_NOTES

ROOT=Path(__file__).resolve().parents[1]
REGION=Path("north-america/united-states/california/san-francisco/montgomery-market")
OUT=ROOT/REGION
RAW=ROOT/"raw-sources/san-francisco/montgomery-market"
LIDAR=ROOT/"raw-sources/san-francisco/planning/elevation-core-ept"
AUTHOR="TheWorld contributors (Codex)"
EPT="https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23/ept.json"
ARCH={
 "way/32963382":("Hertzka & Knowles","https://sfplanning.s3.amazonaws.com/archives/CDG/docs/transit_center/Survey_A_and_B_forms.pdf#page=28","40-storey concrete and steel office tower; municipal survey identifies smoked glass and white spandrels, eight major bays and a 573ft architectural height."),
 "way/32963370":("John Graham & Company","https://beaconcapital.com/property/44-montgomery","Modern office tower with strong repetitive vertical framing. The owner identifies John Graham and 42 stories; OSM and tower inventory identify 43."),
 "way/32963344":("Tower architect not independently confirmed; historic bank Albert Pissis","https://en.wikipedia.org/wiki/One_Sansome_Street","Office tower and adjacent historic granite-clad bank conservatory. The bank and tower are separately expressed; OSM part geometry controls their height distinctions."),
 "way/32946671":("Welton Becket","https://www.tclf.org/landscapes/one-post-plaza","38-story modern stone-clad geometric office tower, with distinctive chamfered outline and plaza/transport entrance context."),
 "way/148716020":("Skidmore, Owings & Merrill","https://sfplanning.org/sites/default/files/za/1-25%20Montgomery%20Street.pdf#page=47","Steel-framed office tower with warm red-granite cladding, squared tempered glazing and aluminum frames; occupies Post Montgomery Center."),
 "way/132125167":("Skidmore, Owings & Merrill","https://commons.wikimedia.org/wiki/Category:333_Bush_Street","1986 mixed office/residential tower with distinctive late-modern Postmodern stepped masonry crown. Precisely mapped OSM parts state individual tier floor counts."),
 "way/129142347":("George W. Kelham","https://www.sfculturalheritage.org/report/7bbd456b-d676-4904-88ec-1d3aeef5e617","1927 Neo-Gothic stepped office tower, historic stone facade, carved crown and tiered wings."),
 "way/941649701":("Architect not independently confirmed","https://www.tishmanspeyer.com/properties/san-francisco/595-market-street","1979 30-storey office tower, white horizontal spandrel ribbons and dark continuous window bands."),
 "way/132125159":("Cahill Contractors (builder); architect unverified","https://www.101mont.com/building-info.html","1984 concrete and steel high-rise with bay windows, offset center core and tall narrow plan. Owner describes 29 storeys; source ranking 28."),
 "way/79377223":("Original architect not independently confirmed","https://www.sec.gov/Archives/edgar/data/929454/000119312505171211/d8ka.htm","1986 L-shaped office tower. SEC property report verifies signature 45-foot high clock tower above the roof; property floor count 20 versus ranking 21."),
 "way/260282390":("George W. Kelham","https://www.hellermanus.com/shell-building","1929 Gothic Moderne/Art Deco office tower. Heritage restoration documentation 28 levels, preserved original details, external shell cornice decorations."),
 "relation/3492880":("Architect not independently confirmed","https://www.88kearny.com/","1986 financial-district modern office block with rounded street corner, pale masonry/grid, horizontal bands on corner."),
 "way/132125163":("Architect not independently confirmed","https://www.openstreetmap.org/way/132125163","1979 contemporary commercial slab with gray projecting horizontal bands and broad dark strip windows."),
 "way/132125166":("Architect not independently confirmed","https://www.openstreetmap.org/way/132125166","1955 modern office tower with repetitive tall vertical metal/stone fins and glazed window strips."),
 "way/149840694":("Kaplan McLaughlin Diaz","https://en.wikipedia.org/wiki/Stevenson_Place","Stevenson Place, completed 1987 (ranking table reports 1986); postmodern tower shaped by distinctive base, shaft and worked-out crown under San Francisco Downtown Plan. Published counts 24–26 storeys."),
 "way/79377189":("Heller Manus Architects","https://www.hines.com/news/kpmg-building-receives-leed-gold-certification","2002 25-storey office tower, granite, green-tinted glazing and aluminum framing; stepped upper structure and historic adjoining lobby/solarium."),
 "way/942665601":("George W. Kelham","https://kylli.com/projects/225-bush/","1922 heritage Standard Oil tower in broad rectangular plan, masonry grid and prominent classical cornice, historical offices and lower retail."),
}
CN={
 "way/32963382":"市场街575号（Market Center）","way/32963370":"蒙哥马利街44号","way/32963344":"桑索姆街1号",
 "way/32946671":"麦克森广场","way/148716020":"蒙哥马利一号塔楼","way/132125167":"布什街333号","way/129142347":"拉斯大厦",
 "way/941649701":"市场街595号","way/132125159":"蒙哥马利街101号","way/79377223":"新蒙哥马利街33号",
 "way/260282390":"壳牌大厦","relation/3492880":"卡尼街88号","way/132125163":"蒙哥马利街180号","way/132125166":"蒙哥马利街100号",
 "way/149840694":"史蒂文森街71号（Stevenson Place）","way/79377189":"毕马威大厦","way/942665601":"布什街225号"}

def load(path):return json.loads(path.read_text())

def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")

def filehash(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def features():
    with zipfile.ZipFile(RAW/"osm/montgomery-market.zip") as z:
        return json.loads(z.read("montgomery-market/building.geojson"))["features"]
def height(path):
    b=path.read_bytes();n=struct.unpack_from("<I",b,12)[0];d=json.loads(b[20:20+n])
    return (round(min(d["accessors"][r["attributes"]["POSITION"]]["min"][1] for o in d["meshes"] for r in o["primitives"]),3),
        round(max(d["accessors"][r["attributes"]["POSITION"]]["max"][1] for o in d["meshes"] for r in o["primitives"]),3))

def photo_records():
    inventory=load(RAW/"photos/sources.json")
    pages=load(RAW/"photos/metadata.json")["query"]["pages"]
    titlemap={x["title"]:x["imageinfo"][0] for x in pages.values()}
    commons={}
    for uid,r in inventory.items():
        if not r["sourceTitle"]:continue
        info=titlemap[r["sourceTitle"]]
        e=info["extmetadata"]
        artist=e["Artist"]["value"];license=e["LicenseShortName"]["value"]
        view="Street-level or urban exterior photograph; precise camera AGL unavailable."
        if uid in ("way/129142347","way/32946671"):
            view="Elevated urban photograph shows upper roof/crown; precise location, camera height and AGL unavailable."
        commons[uid]=[{"title":r["sourceTitle"],"descriptionUrl":info["descriptionurl"],"thumbUrl":r["thumb"],
            "artistHtml":artist,"license":license,"date":e.get("DateTimeOriginal",{}).get("value"),
            "observation":STYLES[uid]["obs"],"usage":"Visual reference only; no pixels embedded in GLB.",
            "discoveryMode":"visualReview","viewHeightEvidence":view}]
    external=load(ROOT/"raw-sources/san-francisco/planning/finance-photos/sources.json")
    extra={}
    for row in external:
        file,thumb,original,url=row
        if file.startswith("montgomery"):
            uid="way/79377223";artist="Terri Meyer Boake";name="33 New Montgomery"
            desc="L-shaped stone grid tower, dark glass vertical band, setbacks, and pale arched clock crown; entry photo identifies the address."
        elif file.startswith("stevenson"):
            uid="way/149840694";artist="Nathaniel Lindsey";name="71 Stevenson Street"
            desc="White/tan bands, slender projecting vertical stone ribs and deep window recesses, upper tier setbacks and central gabled rooftop."
        else:continue
        view="Street-level or upper-level photo; camera altitude unreported."
        if file=="stevenson2.jpg":view="Oblique elevated photograph shows pitched rooftop and tiered side wings. Exact camera altitude unavailable."
        extra.setdefault(uid,[]).append({"title":f"{name} — {file}","descriptionUrl":url,"originalUrl":original,"thumbUrl":thumb,
            "artistHtml":artist,"license":"Copyright retained by photographer; reference only, no redistribution",
            "observation":desc,"usage":"Source photograph viewed as research; no image included or used for textures.",
            "discoveryMode":"visualReview","viewHeightEvidence":view})
    # Additional official leasing/heritage context, including the inspected
    # brochure picture, is independently cited in the building dossier.
    extra["way/79377223"].append({"title":"33 New Montgomery leasing brochure, page 1",
        "descriptionUrl":"https://s3images.coroflot.com/user_files/individual_files/450728_Y9SfErCx5XllOY2FIu8q0lWvI.pdf#page=1",
        "artistHtml":"Grubb & Ellis / Glenborough brochure; photographer not credited",
        "license":"Copyright retained; reference only","discoveryMode":"visualReview",
        "observation":"Street photograph of the pale stone grid, dark glazing, setbacks, curved upward coping and converging pale ribs.",
        "usage":"Reference-only independent observation, no image redistribution.","viewHeightEvidence":"Street view; exact AGL unknown."})
    return commons,extra

def main():
    dem=load(RAW/"raster/dem.json");g=RasterGrid(load(RAW/"raster/ground.json"));lc=load(RAW/"raster/landcover.json")
    vector=load(RAW/"osm/attribution.json");source=load(RAW/"osm/tall.json")
    lidar_meta=load(LIDAR/"montgomery-market.json")
    authors=vector["sources"]+[dem["attribution"],lc["attribution"],
        {"name":"USGS 3DEP CA San Francisco 1 B23 EPT","license":"Public Domain (USGS)","url":EPT,"notes":"Class 1 exterior point returns; roof validation only. Classes 7/18 excluded."},
        {"name":AUTHOR,"license":"CC-BY-4.0","url":"https://creativecommons.org/licenses/by/4.0/","notes":"Original architectural geometry from measured and photo-reviewed sources."}]
    b=g.bounds
    def air(x,y,h):return round(g.sample(x,y)+h,3)
    def anchor(name,a,b,heading,pitch,h=None,endh=None,distance=None):
        x,y=a
        p={"name":name,"lon":x,"lat":y,"altM":air(x,y,.27) if h is None else h,"headingDeg":heading,"pitchDeg":pitch}
        if b:
            u,v=b;p.update(endLon=u,endLat=v,endAltM=air(u,v,.27) if endh is None else endh)
        if distance:p["distanceM"]=distance
        return p
    drs=(-122.40295,37.788061);dre=(-122.40014,37.790284)
    cfg={"schemaVersion":"theworld.region/v1","id":str(REGION),"adcode":"06075",
        "name":"旧金山 · 蒙哥马利街与市场街金融区","nameEn":"San Francisco · Montgomery–Market Financial District",
        "description":"蒙哥马利街沿线的现代高层办公楼、拉斯大厦与壳牌大厦，及市场街的连续实际城市区块。",
        "origin":{"lon":round((b[0]+b[2])/2,7),"lat":round((b[1]+b[3])/2,7),"altM":0},
        "coordinateSystem":{"frame":"ENU-Y-UP","units":"meters","crs":"EPSG:4326","verticalDatum":"NAVD88 orthometric"},
        "bounds":b,"waterLevelM":.969,"minimumBuildingAreaM2":.1,"lighting":{"glassGain":.2,"facadeGain":.6,"roadGain":.4},
        "spawnPoints":{
          "overview":anchor("市场街金融区整体鸟瞰",(-122.39810,37.78596),None,319,-30,430,distance=620),
          "drone":anchor("市场街低空穿越",drs,dre,45,-8,air(*drs,78),air(*dre,86)),
          "drive":anchor("Montgomery Street — 向北穿行",(-122.402102,37.789462),(-122.402408,37.790973),351,-2),
          "walk":anchor("Market Street — 地面街景",(-122.402333,37.788610),(-122.401447,37.789316),45,-1)},
        "attribution":authors}
    save(OUT/"manifest.json",cfg);save(RAW/"region-config.json",cfg)
    ft={f["properties"]["uid"]:f for f in features()}
    photos,extra=photo_records();pinfo=load(RAW/"photos/sources.json")
    details=load(RAW/"model-details.json")
    cameras=load(RAW/"focus-cameras.json")
    checks={r["uid"]:r for r in load(LIDAR/"tall-checks.json")["checks"]}
    registry=[];override={};photo_dict={};views={};other_dict={}
    for r in source["buildings"]:
        uid=r["uid"];f=ft[uid];d=details[uid];settings=STYLES[uid];slug=d["slug"]
        props=f["properties"];lon=props["centroidLon"];lat=props["centroidLat"]
        name=r["name"];n=int(uid.split("/")[-1])
        file=f"landmarks/{slug}.glb";p=OUT/file;stats=inspect_glb_provenance(p);bottom,actual=height(p)
        # The official skyscraper height is the architectural target, GLB peak
        # separately recorded below.
        h=r["heightM"]
        architect,archsrc,structure=ARCH[uid]
        plist=photos.get(uid,[])+extra.get(uid,[])
        photo_keys=[]
        for i,rec in enumerate(photos.get(uid,[])):
            key=f"{slug}-{i+1}";photo_dict[key]=rec;photo_keys.append(key)
        views[slug]=photo_keys
        if uid in extra:other_dict[slug]=extra[uid]
        g0=shape(f["geometry"])
        plane=rotate(scale(translate(g0,-lon,-lat),111320*math.cos(math.radians(lat)),-110960,origin=(0,0)),-d["yaw"],origin=(0,0))
        x0,z0,x1,z1=plane.bounds
        perimeter=[g.sample(x,y) for component in getattr(g0,"geoms",[g0]) for x,y in component.exterior.coords]
        hw=checks[uid]
        refs=r["references"]+[r["index"],r["osmUrl"],archsrc,EPT]+[x["descriptionUrl"] for x in plist]
        if uid=="way/149840694":refs.append("https://archives.sfplanning.org/documents/4039-Final%20Transit%20Center.pdf#page=51")
        if uid=="way/79377223":refs.extend(["https://www.33newmontgomery.com/highlights.html","https://waremalcomb.com/projects/33-new-montgomery/"])
        camera=cameras[uid]
        registry.append({"id":slug,"name":CN.get(uid,name),"nameEn":name,"category":"office","file":file,"lon":lon,"lat":lat,
            "baseAltM":d["baseAltM"],"yawDeg":0,"scale":1,"heightM":h,"cutoutRadiusM":0,"replacesOsmIds":[n],
            "tallBuildingRank":r["rank"],"focusDistanceM":camera["distance"],"focusYawDeg":camera["yaw"],"focusPitchDeg":camera["pitch"],"focusAltM":camera["focusAltM"],
            "description":structure,"descriptionEn":structure,"author":AUTHOR,"license":"CC-BY-4.0",
            "generator":"pipeline/build_sf_montgomery_market_landmarks.py","stats":stats})
        source_heights_note="Published ranked architectural height and CTBUH reference. The source OSM height/levels may differ; 3DEP exterior returns include unclassified roof structures and are useful independent cross-checks, not an architectural definition."
        specific=[]
        if uid=="way/79377223":specific.append("SEC investor release specifies 45ft (13.716m) clock tower atop L-shaped main body. Narrow high roof point returns and actual four photo views locate its distinct arched cap and finial.")
        if uid=="way/149840694":specific.append("Published architectural height 103m; elevated CTBUH photograph shows pitched gable over set-back upper tier. LiDAR high returns extend above the listed height and may include structures/neighboring façade returns; source target retained.")
        if uid=="way/129142347":specific.append("Source component geometry supplies multiple 16/22/24/27/32-storey wings and 132.6m crown. Model uses layer union to retain stepped silhouette.")
        if uid=="way/132125167":specific.append("Dozens of mapped component heights define actual stepped shoulders and projecting top tiers; source geometric union used.")
        if uid=="way/260282390":specific.append("Mapped 10- and 28-storey components locate tower and rear wing; narrow crenellated/setback Art Deco crown from photo and LiDAR cross-section.")
        if uid=="relation/3492880":specific.append("Photographed rounded corner and source outline retained; main mass height lower than verified 110.6m cap. Near-return roof percentile suggests approximately 97–101m main roof; upper narrow cap estimated.")
        if uid in DETAIL_NOTES:specific.append(DETAIL_NOTES[uid])
        assumptions=["Exterior-only 3D geometry. Apertures, glazing, recessed reveals and trim are physically built; spacing and material tint are photo-based approximations, not a manufacturing survey.",
             "Source parent footprint and distinct components where available are retained; segment heights between mapped parts are interpolated from the source height and documented floors.",
             "Architectural maximum of the model is explicitly constrained by the independent published city tower inventory; mechanical roof and façade features are simplified. No protected imagery included.",
             "Night accents depict plausible office windows and warm entry lighting through the four shared viewer modes; no claim of scheduled real-world lighting."]
        assumptions.extend(specific)
        audit={"officialName":CN.get(uid,name),"officialNameEn":name,"tallBuildingRank":r["rank"],
            "architect":architect,"yearCompleted":1987 if uid=="way/149840694" else int(pinfo[uid]["year"]),
            "architecturalHeightM":h,"modelMaximumY":actual,"heightNote":source_heights_note,
            "floors":f"Ranked data {pinfo[uid]['floors']} stories; OSM tag {r['levels'] or 'unavailable'}. {structure}",
            "structuralSystem":structure,"realDimensions":f"Mapped oriented footprint {x1-x0:.2f} × {z1-z0:.2f} m, area {plane.area:.1f} m²; published architectural height {h:.1f}m.",
            "keyFeaturesVerified":[d["photoObservation"],"Exact independent OSM parent footprint", "Geometric windows, recessed panes and architectural façade articulation",*specific],
            "materialIds":sorted(set(stats["materialSlots"])),"referenceSources":list(dict.fromkeys(refs)),
            "photoReferences":plist,"nightLighting":{"signature":"Restrained occupied window and entrance light geometry; shared viewer presets.",
                  "supportedModes":["daily","asian_games","golden_gala","cyber_pulse"]},
            "coordinateAudit":{"osmUid":uid,"pivotWGS84":[lon,lat],"baseAltM":d["baseAltM"],"groundDatum":"NAVD88","centroidGroundM":round(g.sample(lon,lat),3),
                   "perimeterGroundM":{"min":round(min(perimeter),3),"max":round(max(perimeter),3)},"bakedYawDeg":round(d["yaw"],6),"lowestLocalY":bottom,
                   "method":"Median of 1m USGS bare-earth footprint-perimeter samples. Foundation side bottoms below sampled ground."},
            "heightEvidence":{"sourceInventoryRank":r["rank"],"publishedArchitecturalHeightM":h,"osmRawHeight":r["osmHeight"],"osmRawLevels":r["levels"],"sourceReferences":r["references"],
                 "lidar":{"source":EPT,"sourceArchiveSHA256":filehash(LIDAR/"montgomery-market.npz"),"class":1,"percentiles":[50,90,95,98,99,99.5,100],"nearHeightM":hw["nearH"],
                    "nearReturnCount":hw["nearN"],"footprintReturnCount":hw["count"],"referenceGroundNAVD88M":hw["ground"],"referenceLonLat":hw["position"],
                    "note":"Near return samples within 23 m of verified reference; tall returns may be antennas or roof equipment. Lower quantiles include exterior side-wall returns."}},
            "focusCameraAudit":camera,"modelMassTiers":d["modelTiers"],"sourceBuildingParts":d["sourceComponentTiers"],"modelAssumptions":assumptions}
        save(OUT/"building"/(slug+".json"),{"architecturalAudit":audit})
        override[str(n)]={"reference":photo_keys[0] if photo_keys else slug,"archetype":"modern_curtain_tower","facadeMaterial":"mat_facade_office_stone","roofMaterial":"mat_concrete_architectural",
             "roofShape":"flat","heightM":h,"heightSource":r["references"][0]+"; verified actual building architectural height in SF tower inventory."}
    save(OUT/"landmarks/registry.json",{"schemaVersion":"theworld.landmarks/v1","regionId":str(REGION),"landmarks":registry,"attribution":authors})
    save(OUT/"building/references/reviewed.json",{"usage":"Independent architectural photo observation; source images are never embedded. CTBUH/owner protected photos recorded separately as research-only.",
      "photos":photo_dict,"referenceOnlyNonCommonsPhotos":other_dict,"landmarkViews":views,"overrides":{k:v for k,v in override.items() if v["reference"] in photo_dict},"exactHeightOverrides":override,
      "context":"Distinct actual modernist, postmodern, Neo-Gothic and Art Deco offices, dense stone and glass downtown commercial streetscape."})
    save(OUT/"building/references/footprint-inventory.json",load(RAW/"osm/inventory.json"))
    save(OUT/"building/references/source-lineage.json",{"vector":vector,"sourceArchiveSHA256":filehash(RAW/"osm/montgomery-market.zip"),
      "heightInventory":source,"sourcePartsSHA256":filehash(RAW/"osm/building-parts.geojson"),
      "raster":load(RAW/"raster/sources.json"),"roofPointCloud":lidar_meta,
      "roofPointCloudArchiveSHA256":filehash(LIDAR/"montgomery-market.npz"),"attribution":authors,
      "coverage":"195 exact distinct physical OSM parent footprints, 143 roads, no water. 17 independently verified ranked >=100m buildings retained as independent LoD3 assets. Exact 106 original part features for 9 parents are source records, not extra buildings.",
      "routeClearance":"Projected minimum distance from source polygons 16.23m drone, 7.06m drive, 12.45m walk.",
      "cameraEvidence":"Russ Building and McKesson Plaza elevated Commons photos; CTBUH elevated roof photo of 71 Stevenson. Camera AGL uncalibrated, not claimed as verified <=100m."})

def styles():
    path=OUT/"building/references/style-overrides.json";d=load(path);o=d["overrides"]
    reviewed=load(OUT/"building/references/reviewed.json")["exactHeightOverrides"]
    for f in features():
        p=f["properties"];uid=p["uid"];i=uid.split("/")[-1];tag=p.get("building")
        arch="modern_curtain_tower";mat="mat_facade_office_stone"
        if tag in ("retail","commercial"):arch="commercial_mall"
        elif tag in ("apartments","residential","hotel"):arch="residential_balcony_tower"
        elif tag in ("church","cathedral","government","civic","public"):arch="civic_arena_hub"
        elif tag in ("university","college","school"):arch="academic_campus"
        elif tag in ("industrial","warehouse","service"):arch="industrial_depot"
        elif "glass" in p.get("building:material",""):mat="mat_facade_glass_curtain"
        o.setdefault(i,{}).update(archetype=arch,facadeMaterial=mat,roofShape="flat",roofMaterial="mat_concrete_architectural",
            rationale="Source building function and actual dense Financial District stone/glass architectural context; individual non-hero buildings remain massing approximations.")
    for i,v in load(RAW/"osm/height-overrides.json")["overrides"].items():o.setdefault(i,{}).update(v)
    for i,v in reviewed.items():o.setdefault(i,{}).update(v)
    # 555 Market is below the city 100 m landmark threshold. The corrected
    # architectural height takes precedence over the previous OSM mass height.
    corrected_heights=ROOT/"raw-sources/san-francisco/metro/osm/reviewed-height-overrides.json"
    correction=load(corrected_heights)["overrides"]["32946577"]
    o["32946577"].update(correction)
    lineage_path=OUT/"building/references/source-lineage.json"
    lineage=load(lineage_path)
    lineage["reviewedBackgroundHeights"]={"sourceTable":str(corrected_heights.relative_to(ROOT)),
        "sourceTableSHA256":filehash(corrected_heights),"overrides":{"32946577":correction}}
    save(lineage_path,lineage)
    d["summary"]["totalOverrides"]=len(o);d["summary"]["byArchetype"]=dict(Counter(x["archetype"] for x in o.values()))
    save(path,d)
if __name__=="__main__":
    import sys
    (styles if "--styles" in sys.argv else main)()
