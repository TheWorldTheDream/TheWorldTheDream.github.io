#!/usr/bin/env python3
"""Generate Sydney Town Hall's region metadata, exact pivots and building audits."""
from __future__ import annotations
import json,math,hashlib,zipfile,struct,urllib.parse
from pathlib import Path
from collections import Counter
import numpy as np
from shapely.geometry import shape
from build_region import RasterGrid
from sync_building_provenance import inspect_glb_provenance

ROOT=Path(__file__).resolve().parents[1]
REGION=Path("oceania/australia/new-south-wales/sydney/town-hall")
OUT=ROOT/REGION
RAW=ROOT/"raw-sources/sydney/town-hall"
OSM=RAW/"osm/town-hall.zip"
AUTHOR="TheWorld contributors (Codex)"
DATUM="Approximate AHD71 metres. Vertical CRS unconfirmed in the GA WCS GeoTIFF."
HALL="https://www.cityofsydney.nsw.gov.au/building-facility-upgrades/sydney-town-hall-restoration"
QVB="https://apps.environment.nsw.gov.au/dpcheritageapp/ViewHeritageItemDetails.aspx?ID=5053525&lang=en"
CHURCH="https://archives.cityofsydney.nsw.gov.au/nodes/view/1977848"
HK="https://www.hketosydney.gov.hk/eng/hkhouse.htm"
HK_HERITAGE="https://apps.environment.nsw.gov.au/dpcheritageapp/ViewHeritageItemDetails.aspx?ID=5045069"
PLANNING="https://meetings.cityofsydney.nsw.gov.au/Data/Central%20Sydney%20Planning%20Committee/20100909/Agenda/100909_cspc_item06.pdf#page=23"
THOUSE="https://meetings.cityofsydney.nsw.gov.au/Data/Planning%20and%20Development%20Committee/201512081403/Agenda/151208_PDC_ITEM08_ATTACHMENTA.pdf#page=18"

def load(path):return json.loads(path.read_text())
def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")

def photo(title,author,license,date,obs,view="Street-level viewpoint; exact height undocumented."):
    t=title.replace(" ","_");h=hashlib.md5(t.encode()).hexdigest();enc=urllib.parse.quote(t)
    return {"title":"File:"+title,"descriptionUrl":"https://commons.wikimedia.org/wiki/File:"+enc,
        "thumbUrl":f"https://thumb.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{enc}/330px-{enc}",
        "artistHtml":author,"license":license,"date":date,"observation":obs,"viewHeightEvidence":view,
        "discoveryMode":"visualReview","usage":"Reference-only visual inspection; no imagery included in GLBs."}

PHOTOS={
 "town-hall-front":photo("Sydney Town Hall from George Street.jpg","Hugh Llewelyn","CC BY-SA 2.0","2016-03-23 (caption)",
      "Honey-yellow sandstone, entrance stair and paired projecting colonnades, four-stage clock tower, flanking small mansard-roofed pavilions, ornamental cornices and upper balustrades."),
 "town-hall-high":photo("Sydney (AU), View from Sydney Tower, Town Hall -- 2019 -- 3161.jpg","Dietmar Rabich","CC BY-SA 4.0","2019-10-25",
      "High oblique roof image reveals pale flat portions, longitudinal raised dark roof, skylights/plant and east-end slender multistage clock tower; adjacent buildings overlap the foreground.",
      "Photographer specifies Sydney Tower observation deck through glass; height exceeds 100m, exact camera AGL not established."),
 "town-hall-historic":photo("Sydney Town Hall with St Andrews cathedral visible (3575321672).jpg","Powerhouse Museum","Public Domain","circa 1900",
      "Historic streetscape with civic entrance, tall clock tower, elaborate sandstone cornices, and adjoining cathedral.",
      "Archival street-level position published near 151.207108,-33.872571. Precise AGL unknown."),
 "qvb-high":photo("QBV from above.jpg","Prue Vickery Photography","CC BY-SA 3.0","2014-01-26",
      "Whole north-south block, immense central ribbed green-copper dome and cupola, repeated subsidiary green domes, shallow gray roof and glazed linear atrium roof strips.",
      "High oblique view toward north; Canon EOS 5D Mark II. No GPS altitude in EXIF or calibrated camera position; AGL unknown."),
 "qvb-front":photo("Queen Victoria Building, Sydney.jpg","Sardaka","CC BY-SA 3.0","2007-12-25",
      "Street-block corner view showing repeated Romanesque window arches, deep warm sandstone masonry, pilasters, parapet turrets and prominent green domes.",
      "Elevated street-corner viewpoint; precise AGL unavailable."),
 "cathedral-west":photo("St Andrews Sydney 01 western towers.jpg","TTaylor","CC BY-SA 2.5","2000",
      "Paired square west towers with pointed-lancet belfry apertures, decorative Gothic tracery, pierced upper parapets and narrow corner pinnacles, pointed-arch central west window."),
 "cathedral-east":photo("St Andrew's Cathedral, Sydney, Australia.JPG","Joanjoc~commonswiki (Commons inferred author)","Public Domain","2005-10-31",
      "East facade on George Street: broad pointed-gable end, tall traceried pointed window, clustered pinnacles, buttresses, pale yellow-brown sandstone and cross finial."),
 "hong-kong-detail":photo("SydneyBuilding0001.jpg","Sardaka","CC BY-SA 3.0","2007-11-26",
      "Ornate late-Victorian relief, paired top-storey arched windows, projecting bow window stacks, dark orange and pale-colored stone, curved corner parapet."),
 "hong-kong-street":photo("AUS Sydney, Central Business District, Druitt Street 001.jpg","-wuppertaler","CC BY 4.0","2023-02-26",
      "Actual ground view at Druitt/York corner with rounded projecting corner, horizontal mouldings, repeated tall rectangular and arched apertures, restrained historic golden masonry and dark frames."),
}

LANDMARKS=[
 {"slug":"sydney-town-hall","uid":"way/104948253","name":"悉尼市政厅","english":"Sydney Town Hall","category":"city_hall","architect":"J. H. Wilson; city engineers subsequently completed project","year":1889,
  "floors":"Two principal civic public levels and additional tower stages; historic structure completed in stages 1868–1889.",
  "structure":"Victorian French Second Empire civic hall built of Pyrmont Yellowblock sandstone; Centennial Hall behind the ornate George Street front elevation.",
  "dimensions":"OSM oriented integrated footprint about 96.5 × 56.0 m. The City of Sydney documents a 55 m clock tower measured above George Street.",
  "height_note":"55 m tower height, published by the City of Sydney and Museums of History NSW; exact clock face and pavilion dimensions derived from photos.",
  "features":["55 m, tapered square clock tower with four geometric clock faces, clock-face rims, hands and lantern","Projecting double colonnade, stairs and layered golden sandstone cornices","Stepped side elevations following the mapped compound polygon","Mansard-like corner pavilions and broad longitudinal Centennial Hall roof","Northern rooftop solar-panel structure documented by municipal restoration"],
  "night":"Warm clock-face, entrance and window illumination via shared emissive material; event colors are viewer modes, not a claim about scheduled real-world light shows.",
  "sources":[HALL,"https://mhnsw.au/whats-on/events/town-hall-clock-tower-tour/","https://www.cityofsydney.nsw.gov.au/building-facility-upgrades/sydney-town-hall-restoration"],
  "photos":["town-hall-front","town-hall-high","town-hall-historic"],"focus":(140,88,24),"height":19.7,"yaw":6.594158,
  "assumptions":"The tower is source-height constrained; individual castings and window bay dimensions are reconstructed proportions, not survey measurements. Rear roof seams/plant and solar-panel geometry are simplified, not exact panel count. The source child polygons way/1577336299 and way/1577336301 are integrated into the single Town Hall mapped building."},
 {"slug":"queen-victoria-building","uid":"way/40717424","name":"维多利亚女王大厦","english":"Queen Victoria Building — QVB","category":"shopping_mall","architect":"George McRae","year":1898,
  "floors":"Three principal above-ground historic retail stories; central atrium and domed roof.",
  "structure":"Federation Romanesque heritage market building; sandstone exterior with large steel-supported double dome, external copper sheathing and glazed interior.",
  "dimensions":"Heritage NSW lists a 62 ft / 19 m central dome and 196 ft / ~59.7 m from ground to cupola, 20 lesser domes. Source footprint approximately 187.0 × 30.1 m.",
  "height_note":"Actual central dome diameter 19 m and tallest cupola model 59.8 m, consistent with heritage register approximately 59.7 m; City of Sydney account notes 58 m. Body and secondary domes estimated from photos.",
  "features":["Long continuous Romanesque heritage block, warm sandstone and repetitive arches","19 m diameter central green-copper ribbed dome and raised arcaded drum, central cupola","20 secondary green domes around perimeter, repeated according to source description","Two elongated pitched glazed atrium strips, structural seam geometry","Tall recessed window apertures, real masonry piers, geometric balustrades"],
  "night":"Warm glazing and body lights; copper roof preserved; no claim of original decorative LED locations.",
  "sources":[QVB,"https://www.qvb.com.au/about","https://news.cityofsydney.nsw.gov.au/articles/celebrating-120-years-of-the-queen-victoria-building"],
  "photos":["qvb-high","qvb-front"],"focus":(220,125,30),"height":25.8,"yaw":-2.389968,
  "assumptions":"Model central copper dome and 20 secondary domes constrained by NSW inventory; precise smaller dome positions and arch counts inferred from high-level photographs. Inner glass dome is described in source but exterior-only model."},
 {"slug":"st-andrews-cathedral","uid":"way/104948254","name":"圣安德烈座堂","english":"St Andrew’s Cathedral","category":"cathedral","architect":"Edmund Blacket; James Hume (earlier works); Cyril Blacket (Chapter House)","year":1868,
  "floors":"Single-height cathedral nave, multi-stage towers; twin towers/pinnacles completed in 1874.",
  "structure":"Perpendicular Gothic Revival sandstone Anglican cathedral, cross plan and a Chapter House annex; twin west towers and a crossing tower.",
  "dimensions":"Source mapped compound footprint approximately 50.1 × 50.1 m (includes annex and projecting transepts). Source OSM 10 m height represents body tag; modeled main nave ridge 18.2 m, tower pinnacles ~30.2 m as photo-derived estimates.",
  "height_note":"No independent surveyed pinnacle height identified; tower and roof estimates derived from published exterior photos and mapped plan; OSM 10 m generic height not used as model tower height.",
  "features":["Distinct paired square west towers with pointed belfry tracery and pinnacles","East pointed gable, tall recessed Gothic window and geometric traceries","Separate crossing and transept pitched roofs; visible crossing tower","Pale sandstone, buttresses, dark slate-like roofs and Chapter House volume"],
  "night":"Restrained warm inner-window and entry accents generated for simulation; no documented native custom LED installation.",
  "sources":[CHURCH,"https://en.wikipedia.org/wiki/St_Andrew%27s_Cathedral,_Sydney","https://eplanning.cityofsydney.nsw.gov.au/Common/Integration/FileDownload.ashx?ext=PDF&filesize=3413964&id=%21%2143%2FkRxU%2BtUI8NnXDlH8tay2ZFZqAnLWjOxPKxQ%3D%3Dj1XzAgcsLVw%3D&modified=2023-03-07T01%3A11%3A50Z#page=7"],
  "photos":["cathedral-west","cathedral-east","town-hall-historic"],"focus":(92,93,14),"height":10.7,"yaw":5.765253,
  "assumptions":"Full mapped irregular perimeter preserved at base. Main roof and chapter-house subdivisions, tower dimensions, tracery details and pinnacle geometry are photo-based approximations; no interior modeled."},
 {"slug":"hong-kong-house","uid":"way/409035171","name":"香港经贸处大楼（原格雷沙姆酒店）","english":"Hong Kong House — former Gresham Hotel","category":"office","architect":"Ambrose Thornley","year":1891,
  "floors":"Four principal exterior levels inferred from street photos. Former hotel with ground-floor banking chamber, converted in the late 1980s.",
  "structure":"Victorian Free Classical masonry corner building, ornate sandstone facade and projecting rounded corner oriel.",
  "dimensions":"Mapped oriented footprint approximately 26.4 × 18.6 m; photo-derived total model height ≈23.4 m.",
  "height_note":"No surveyed architectural height identified. Approximate dimensions from photographed floors and actual OSM plan; corner parapet rise estimated.",
  "features":["Independent 1891 heritage building at York and Druitt streets","Sculpted rounded corner oriel, mouldings and tall stacked glazing","Repeated Victorian paired window bays, classical pilasters and elevated curved parapets","Geometric recessed glazing, sills and entry accents"],
  "night":"Warm subtle window and entrance lighting approximated for the viewer's night modes.",
  "sources":[HK,HK_HERITAGE,"https://www.info.gov.hk/gia/general/201811/05/P2018110500354.htm"],
  "photos":["hong-kong-street","hong-kong-detail"],"focus":(43,45,16),"height":20.2,"yaw":-.360125,
  "assumptions":"The rounded York/Druitt southeast corner and upper parapet reconstructed from actual two street-level photos. Rear roof is simplified, with no unsupported rooftop equipment."},
]

def height(path):
    b=path.read_bytes();n=struct.unpack_from("<I",b,12)[0];d=json.loads(b[20:20+n])
    return round(max(d["accessors"][r["attributes"]["POSITION"]]["max"][1] for obj in d["meshes"] for r in obj["primitives"]),3)

def rows():
    with zipfile.ZipFile(OSM) as z:
        return json.loads(z.read("town-hall/building.geojson"))["features"]

def main():
    dem=load(RAW/"raster/dem.json");g=RasterGrid(load(RAW/"raster/ground.json"));lc=load(RAW/"raster/landcover.json")
    vector=load(RAW/"osm/attribution.json")
    authors=vector["sources"]+[dem["attribution"],lc["attribution"],{"name":AUTHOR,"license":"CC-BY-4.0","url":"https://creativecommons.org/licenses/by/4.0/","notes":"Original geometric architectural models reconstructed from independently observed public photos, heritage descriptions and footprints."}]
    def air(x,y,h):return round(g.sample(x,y)+h,3)
    def anchor(name,a,b,heading,pitch,alt_a=None,alt_b=None,dist=None):
        x,y=a
        p={"name":name,"lon":x,"lat":y,"altM":air(x,y,.27) if alt_a is None else alt_a,"headingDeg":heading,"pitchDeg":pitch}
        if b:
            u,v=b;p.update(endLon=u,endLat=v,endAltM=air(u,v,.27) if alt_b is None else alt_b)
        if dist:p["distanceM"]=dist
        return p
    b=g.bounds
    config={"schemaVersion":"theworld.region/v1","id":str(REGION),"adcode":"17200","name":"悉尼 · 市政厅历史街区","nameEn":"Sydney · Town Hall Heritage Precinct",
        "description":"悉尼市政厅、维多利亚女王大厦、圣安德烈座堂和香港经贸处大楼的连续真实历史商务街区。",
        "origin":{"lon":round((b[0]+b[2])/2,7),"lat":round((b[1]+b[3])/2,7),"altM":0},
        "coordinateSystem":{"frame":"ENU-Y-UP","units":"meters","crs":"EPSG:4326","verticalDatum":DATUM},
        "bounds":b,"waterLevelM":.03,"minimumBuildingAreaM2":.1,"lighting":{"glassGain":.17,"facadeGain":.65,"roadGain":.39},
        "spawnPoints":{
          "overview":anchor("市政厅、QVB及金融区天际线鸟瞰",(151.20995,-33.87525),None,315,-31,420,dist=590),
          "drone":anchor("George Street — QVB低空巡飞",(151.207047,-33.87249),(151.20699,-33.87079),358,-12,air(151.207047,-33.87249,83),air(151.20699,-33.87079,86)),
          "drive":anchor("York Street — 沿维多利亚女王大厦向北",(151.20647,-33.872402),(151.2063637,-33.8711661),356,-2),
          "walk":anchor("George Street — QVB东侧人行空间",(151.206978,-33.87244),(151.20696,-33.87205),358,-1)},
        "attribution":authors}
    save(OUT/"manifest.json",config);save(RAW/"region-config.json",config)
    features={f["properties"]["uid"]:f for f in rows()}
    registry=[]
    overrides={}
    for item in LANDMARKS:
        slug=item["slug"];f=features[item["uid"]];props=f["properties"]
        lon,lat=props["centroidLon"],props["centroidLat"];geom=shape(f["geometry"])
        center=g.sample(lon,lat)
        perimeter=[g.sample(x,y) for x,y in geom.exterior.coords]
        base=round(float(np.median(perimeter)),3)
        file=f"landmarks/{slug}.glb";stats=inspect_glb_provenance(OUT/file);hh=height(OUT/file)
        n=int(item["uid"].split("/")[-1]);replaces=[n]+([1577336299,1577336301] if n==104948253 else [])
        distance,yaw,pitch=item["focus"]
        registry.append({"id":slug,"name":item["name"],"nameEn":item["english"],"category":item["category"],"file":file,
            "lon":lon,"lat":lat,"baseAltM":base,"yawDeg":0,"scale":1,"heightM":hh,"cutoutRadiusM":0,
            "replacesOsmIds":replaces,"focusDistanceM":distance,"focusYawDeg":yaw,"focusPitchDeg":pitch,
            "description":item["structure"],"descriptionEn":item["structure"],"author":AUTHOR,"license":"CC-BY-4.0",
            "generator":"pipeline/build_sydney_town_hall_landmarks.py","stats":stats})
        refs=[PHOTOS[k] for k in item["photos"]]
        audit={"officialName":item["name"],"officialNameEn":item["english"],"architect":item["architect"],"yearCompleted":item["year"],
               "architecturalHeightM":hh,"heightNote":item["height_note"],"floors":item["floors"],"structuralSystem":item["structure"],
               "realDimensions":item["dimensions"],"keyFeaturesVerified":item["features"],"materialIds":sorted(set(stats["materialSlots"])),
               "referenceSources":item["sources"]+[r["descriptionUrl"] for r in refs],"photoReferences":refs,
               "nightLighting":{"signature":item["night"],"supportedModes":["daily","asian_games","golden_gala","cyber_pulse"]},
               "coordinateAudit":{"osmUid":item["uid"],"pivotWGS84":[lon,lat],"baseAltM":base,"groundDatum":DATUM,"centroidGroundM":round(center,3),
               "perimeterGroundM":{"min":round(min(perimeter),3),"max":round(max(perimeter),3)},
               "method":f"Median of Geoscience Australia 5m bare-earth samples at actual mapped perimeter; baked street-grid rotation {item['yaw']}°. Foundation extends at least 2.5 m below each sampled local ground point, minimum 2.8 m below the base plane."},
               "modelAssumptions":[item["assumptions"],"Facade components and glazing are independent geometry. Photographs are references only."]}
        save(OUT/"building"/(slug+".json"),{"architecturalAudit":audit})
        overrides[str(n)]={"reference":item["photos"][0],"archetype":"civic_arena_hub" if n!=409035171 else "modern_curtain_tower",
            "facadeMaterial":"mat_facade_office_stone","roofMaterial":"mat_concrete_architectural","roofShape":"flat",
            "heightM":item["height"],"heightSource":item["sources"][0]+"; low-tier body envelope only, see building dossier for approximate or verified full architectural height."}
    extras={
       "104948255":{"reference":"town-hall-high","archetype":"modern_curtain_tower","facadeMaterial":"mat_facade_office_stone","roofShape":"flat","heightM":102,"heightSource":THOUSE,"context":"City report: 102m high 25-storey independent Brutalist Town Hall House."},
       "387743065":{"reference":"qvb-high","archetype":"modern_curtain_tower","facadeMaterial":"mat_facade_office_stone","roofShape":"flat","heightM":51.4,"heightSource":PLANNING,"context":"City planning report verified Gowings height and heritage stone/plaster form."},
       "387743064":{"reference":"qvb-high","archetype":"modern_curtain_tower","facadeMaterial":"mat_facade_office_stone","roofShape":"flat","heightM":45.9,"heightSource":PLANNING,"context":"City planning report verified State Theatre building height."}}
    overrides.update(extras)
    save(OUT/"landmarks/registry.json",{"schemaVersion":"theworld.landmarks/v1","regionId":str(REGION),"landmarks":registry,"attribution":authors})
    save(OUT/"building/references/reviewed.json",{"usage":"Independent photo observation. No imagery embedded. Unknown AGL remains unknown.",
        "photos":PHOTOS,"landmarkViews":{v["slug"]:v["photos"] for v in LANDMARKS},"overrides":overrides,
        "context":"Large modern office towers, historic stone retail and civic buildings and contemporary mixed-use commercial block. No artificial archetype quota."})
    save(OUT/"building/references/source-lineage.json",{"vector":vector,"raster":{"terrain":dem["attribution"],"landcover":lc["attribution"],"verticalDatum":DATUM},
        "sourceArchiveHash":hashlib.sha256(OSM.read_bytes()).hexdigest(),"coverage":"77 unique OSM physical footprints, 39 part-only and 10 roof records excluded, 2 mapped Town Hall components integrated. 89 Overture candidates cross-matched with no additional buildings. No water or channels within this inland block.",
        "heightLimits":"DTM is bare earth. Missing heights estimated by the compiler unless specifically documented; Hilton Sydney's whole podium footprint has 4 OSM storeys, so the CTBUH 131m tower height is not applied to the entire footprint.",
        "cameraEvidence":"Sydney Tower deck photo demonstrates roof organization, but the viewpoint is above 100m. The Shutter metadata for QVB high image has no calibrated altitude, so no verified <=100m evidence claimed.",
        "routes":"Projected actual OSM geometry distance to nearest building footprint: York Street drive >=8.89m, George Street walk >=8.84m, George Street drone route >=7.58m."})

def styles():
    path=OUT/"building/references/style-overrides.json"
    d=load(path);o=d["overrides"];review=load(OUT/"building/references/reviewed.json")
    for f in rows():
        p=f["properties"];id=str(p["osm_id"]);tag=p.get("building")
        if tag=="cathedral" or tag=="government":
            arch="civic_arena_hub";mat="mat_facade_office_stone"
        elif tag=="university":
            arch="academic_campus";mat="mat_facade_office_stone"
        elif tag=="apartments":
            arch="residential_balcony_tower";mat="mat_facade_office_stone"
        elif tag in ["retail","commercial"]:
            arch="commercial_mall";mat="mat_facade_office_stone"
        elif tag=="service":
            arch="industrial_depot";mat="mat_facade_office_stone"
        else:
            arch="modern_curtain_tower";mat="mat_facade_office_stone" if tag in ["yes","hotel"] else "mat_facade_office_glass_blue"
        q=o.setdefault(id,{})
        q.update(archetype=arch,facadeMaterial=mat,roofMaterial="mat_concrete_architectural",roofShape="flat",
                 rationale="OSM use and local sandstone/concrete/glazed streetscape; individual non-hero facade approximate.")
    for id,v in review["overrides"].items():
        o[id].update(v)
    for id,v in review.get("towerHeightOverrides",{}).items():
        o.setdefault(id,{}).update(v)
    for id,v in load(RAW/"osm/height-overrides.json")["overrides"].items():
        o[id].update(v)
    d["summary"]["totalOverrides"]=len(o);d["summary"]["byArchetype"]=dict(Counter(v["archetype"] for v in o.values()))
    save(path,d)
if __name__=="__main__":
    import sys
    (styles if "--styles" in sys.argv else main)()
