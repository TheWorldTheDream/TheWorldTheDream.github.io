#!/usr/bin/env python3
"""Add the frozen Town Hall tower inventory and independent architectural audits."""
from __future__ import annotations
import json,hashlib,zipfile,struct
from pathlib import Path
from build_region import RasterGrid
from sync_building_provenance import inspect_glb_provenance
from build_sydney_town_hall_towers import STYLES

ROOT=Path(__file__).resolve().parents[1]
REGION=Path("oceania/australia/new-south-wales/sydney/town-hall")
OUT=ROOT/REGION
RAW=ROOT/"raw-sources/sydney/town-hall"
P=RAW/"tall-photos"
AUTHOR="TheWorld contributors (Codex)"
DATUM="Approximate AHD71 metres. Vertical CRS unconfirmed in the GA WCS GeoTIFF."
ARCH={
  "way/270316691":{"name":"花旗集团中心（The Galeries）","year":2000,"architect":"Crone & Associates; contractor Multiplex",
      "facts":"Contemporary high-rise office tower above The Galeries shopping centre, with articulated glazed elevations, slender pale vertical mullions, stepped upper shoulders and a thin metal spire over a projecting roof-cornice structure.",
      "features":["Separate mapped 60 × 48 m tower footprint above actual four-level retail podium","Tall blue-gray glazing with rectilinear pale structural framing","Stepped crown, large projecting canopy and tapered spire","206m mapped rooftop and 243m published architectural height"],
      "heightNote":"CVU lists architectural height 243.0m. Other architectural sources and the mapped OSM tower part specify a 206m roof, with the spire extending to 243m. Multiplex describes 54-storey office tower/55-level project, CVU 50, OSM part 40. Counts refer to different level conventions.",
      "photos":["citigroup"],"sources":["https://www.multiplex.global/projects/citigroup-centre/","https://en.wikipedia.org/wiki/Citigroup_Centre_(Sydney)","https://en.wikipedia.org/wiki/The_Galeries"],"mass":19.0,"cam":[400,91,24]},
  "way/173542966":{"name":"圣马丁大厦","year":1975,"architect":"Original architect not independently verified; developer St Martins Property Corporation; later alterations Btb Architecture Studio",
      "facts":"Postwar modernist concrete and glass high-rise over a 3-storey podium. Distinct repetitive solid pale horizontal floor blades intersect dark vertical shafts to form deep shadowed horizontal windows. Strong dark-and-pale crown bands.",
      "features":["Actual 31 × 32 m tower part over 49 × 34 m parent footprint","Continuous deep projecting cream horizontal bands and dark vertical piers; individually recessed slender secondary metal mullions subdivide dark glazing as seen in the close facade photo","Tall rectangular office shaft with dark mechanical crown and pale top panels","Three-level podium independently identified by municipal heritage assessment"],
      "heightNote":"CVU height 133m and 36 floors. The municipal heritage report confirms three-storey podium and 36-storey tower; source OSM equivalent duplicate geometries are components of the same independent building.",
      "photos":["st-martins","st-martins2"],"sources":["https://eplanning.cityofsydney.nsw.gov.au/Common/Integration/FileDownload.ashx?ext=PDF&filesize=8953573&id=%21%21WIU2Zb2xOu%2Baw6XOypOe%2FxEh7Qk9OTwGZH%2FbAA%3D%3DbpPkUIa%2FB5E%3D&modified=2025-03-28T01%3A47%3A18Z#page=12","https://eplanning.cityofsydney.nsw.gov.au/Common/Integration/FileDownload.ashx?ext=PDF&filesize=1384192&id=%21%214hZuGk0b31VY7EYuD1rXy4F9o1EyMCcnhA1vzg%3D%3D2U1%2FHTFUYt8%3D&modified=2019-08-21T03%3A13%3A22Z#page=1"],"mass":12.7,"cam":[205,260,24]},
  "way/270316692":{"name":"悉尼希尔顿酒店","year":1974,"architect":"Kolos & Bryant; 2005 hotel and podium reconstruction Johnson Pilton Walker",
      "facts":"Original 1970s narrow slab hotel tower, retained 44-storey bedroom module structure, pale projecting vertical fins and recessed strip-glazing. 2005 renovation introduced a new extensive glass podium, lower commercial wing and pedestrian arcade.",
      "features":["63 × 17 m source hotel tower rectangle over independently mapped mixed-use base","Dense vertical light concrete/metal ribs and dark narrow glazing strips","Lower extensive modern glass podium and office wing","Original narrow room tower retained through 2005 reconstruction"],
      "heightNote":"CVU architectural height 131m/45 floors, identical source OSM tower height 131m. Multiplex/Craft renovation references identify 44 floors of retained/renovated tower glazing. Podium four source OSM levels plus architectural/commercial lower wing.",
      "photos":["hilton"],"sources":["https://architectureau.com/articles/sydney-hilton/","https://craft-group.com/project/hilton-hotel-sydney/","https://www.architects.nsw.gov.au/download/BHTS/Hugo_Chan_Alternative_Realities_BHTS_2019.pdf#page=174"],"mass":19.3,"cam":[220,92,24]},
  "way/173542968":{"name":"国家互助中心（市场街44号）","year":1978,"architect":"FT Eastment and Sons (SkyscraperPage); 2019 podium redevelopment Woods Bagot",
      "facts":"Modern office tower with an unmistakable monumental white concrete perimeter structural frame around repeated three broad glazed façade bays. Blue reflective glazing, a flat white top border and modern retail glass-brick podium.",
      "features":["Precise 38 × 39 m rectangular source footprint","Four full-height pale primary framing members defining three deep reflective glazing bays on each broad face","Continuous white horizontal roof architrave and fine internal glazing grids","Bronze and glass-brick modern podium renovation by Woods Bagot"],
      "heightNote":"CVU architectural height 123m, 32 floors. Contemporary marketing reports 26 rentable office levels. The 1978 building and later podium reconstruction are separately documented; tower peak governed by the 123m canonical height.",
      "photos":[],"sources":["https://www.woodsbagot.com/projects/44-market-street-podium-redevelopment/","https://www.44market.com.au/the-building","https://www.ancr.com.au/44_market_street.pdf#page=1","https://skyscraperpage.com/b1590/sydney/national-mutual-centre","https://announcements.asx.com.au/asxpdf/20111011/pdf/421nm51k2csz90.pdf#page=9"],"mass":123.0,"cam":[200,330,20]},
  "way/104948255":{"name":"市政厅行政大楼（Town Hall House）","year":1977,"architect":"Ken Woolley, Ancher Mortlock & Woolley",
      "facts":"Locally listed Brutalist council tower exploiting the deep relief of load-bearing precast concrete structural panels. Actual regular punched square openings, intermediate recessed horizontal transfer level and exposed tall service core and roof plant.",
      "features":["Independent exact irregular OSM building footprint facing Druitt and Kent","Repeated sculptural, deeply recessed modular precast window openings with independent cast-concrete upper hoods, sloping soffits and projecting lower sills visible in the 2026 elevated photograph","Recessed intermediate band with distinct projecting tall structural piers","Expressed opaque south-eastern lift/service core protruding above lower main roof","Observed grouped white rooftop plant and slab cap"],
      "heightNote":"City Council 2015 report identifies 102m high building including two levels of roof plant and 23 office levels. CVU architectural height 100m and 25 floors is the ranking basis and modeled peak; rooftop plant envelope is simplified within that reference.",
      "photos":["town-hall-house"],"sources":["https://archives.cityofsydney.nsw.gov.au/nodes/view/1938292","https://meetings.cityofsydney.nsw.gov.au/Data/Planning%20and%20Development%20Committee/201512081403/Agenda/151208_PDC_ITEM08_ATTACHMENTA.pdf#page=18","https://www.cityofsydney.nsw.gov.au/-/media/corporate/files/2020-07-migrated/files_4/4-town-hall-house-456-kent-st.pdf?download=true#page=10","https://meetings.cityofsydney.nsw.gov.au/documents/s71808/Tender%20-%20T-2021-611%20-%20Town%20Hall%20House%20Facade%20Remediation.pdf#page=3"],"mass":100.0,"cam":[165,270,23]},
}

def load(p):return json.loads(p.read_text())
def save(p,value):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n")
def hashfile(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ymax(p):
    b=p.read_bytes();n=struct.unpack_from("<I",b,12)[0];d=json.loads(b[20:20+n])
    aa=[d["accessors"][r["attributes"]["POSITION"]] for m in d["meshes"] for r in m["primitives"]]
    return round(min(a["min"][1] for a in aa),3),round(max(a["max"][1] for a in aa),3)

def photos():
    source=load(P/"sources.json");pages={v["title"]:v["imageinfo"][0] for v in load(P/"metadata.json")["query"]["pages"].values()}
    detail={
       "citigroup":("Street-level view of the tall articulated pale and dark blue façade, projecting awning cap and thin spire; exact camera AGL unknown.","Street-level photograph; height not recorded."),
       "st-martins":("Elevated view confirms narrow tower above QVB, continuous white horizontal blades, dark vertical girders and white divided roof crown.","Elevated urban viewpoint; precise camera AGL not established."),
       "st-martins2":("Upward detail photograph confirms deep white projecting floor fins, dark strips of recessed horizontal glazing and vertical dark framing.","Street-level close view; exact AGL unknown."),
       "hilton":("View from George Street shows vertical pale fins, narrow deep dark stripes across slab tower and broad lower office structure.","Street-level upward view, exact AGL unknown."),
       "town-hall-house":("2026 source shows upper roof, projecting opaque lift core, white grouped rooftop plant, repeated cast concrete deeply recessed punched openings and lower intermediate recessed structural band.","Photo from Sydney Tower observation deck above 100m, exact AGL not calibrated. Commons camera coordinate 151.208239,-33.871556.")
    }
    out={}
    for key,title,url,ok in source:
        if not ok:continue
        v=pages["File:"+title];e=v["extmetadata"];obs,view=detail[key]
        out[key]={"title":"File:"+title,"descriptionUrl":v["descriptionurl"],"thumbUrl":url,
            "artistHtml":e.get("Artist",{}).get("value"),"license":e.get("LicenseShortName",{}).get("value"),
            "date":e.get("DateTimeOriginal",{}).get("value"),"observation":obs,"viewHeightEvidence":view,
            "discoveryMode":"visualReview","usage":"Visual reference only; no image data or textures embedded."}
    return out

def main():
    import sys
    rows=load(RAW/"osm/tall.json")["buildings"]
    models=load(RAW/"tower-model-details.json")
    pmap=photos()
    extra=[]
    for r in load(P/"national-photo-refs.json"):
        if not r.get("file"):continue
        extra.append({"title":"National Mutual Centre exterior — "+r["file"],"descriptionUrl":"https://www.skyscrapercenter.com/building/national-mutual-centre/19699",
            "originalUrl":r["originalUrl"],"thumbUrl":r["thumbUrl"],"artistHtml":r["artist"],"license":"Copyright retained by photographer; reference-only visual observation",
            "observation":"Photograph shows actual large white vertical concrete framing, three giant window bays, blue glass curtain wall, continuous flat white crown and ground-level entry.",
            "viewHeightEvidence":"Street-level or elevated urban perspective; exact height not documented.","usage":"No source photograph copied into any asset, package or texture.","discoveryMode":"visualReview"})
    reg=load(OUT/"landmarks/registry.json")
    reg["landmarks"]=[x for x in reg["landmarks"] if not x.get("tallBuildingRank")]
    reviewed=load(OUT/"building/references/reviewed.json")
    revised={}
    reviewed["photos"].update(pmap)
    with zipfile.ZipFile(RAW/"osm/town-hall.zip") as z:
        features={f["properties"]["uid"]:f for f in json.loads(z.read("town-hall/building.geojson"))["features"]}
    parts={f["properties"]["uid"]:f for f in load(RAW/"osm/building-parts.geojson")["features"]}
    for r in rows:
        uid=r["uid"];cfg=ARCH[uid];m=models[uid];slug=m["slug"];p=features[uid]["properties"]
        lon,lat=p["centroidLon"],p["centroidLat"];n=int(uid.split("/")[-1])
        file=f"landmarks/{slug}.glb";stat=inspect_glb_provenance(OUT/file);bottom,peak=ymax(OUT/file)
        dist,yaw,pitch=cfg["cam"]
        entry={"id":slug,"name":cfg["name"],"nameEn":r["name"],"category":"hotel" if uid=="way/270316692" else "office",
            "file":file,"lon":lon,"lat":lat,"baseAltM":m["baseAltM"],"heightM":r["heightM"],"yawDeg":0,"scale":1,
            "cutoutRadiusM":0,"replacesOsmIds":[n],"tallBuildingRank":r["rank"],
            "focusLon":r["referencePoint"][0],"focusLat":r["referencePoint"][1],"focusAltM":round(m["baseAltM"]+r["heightM"]*.55,2),
            "focusDistanceM":dist,"focusYawDeg":yaw,"focusPitchDeg":pitch,"description":cfg["facts"],"descriptionEn":cfg["facts"],
            "author":AUTHOR,"license":"CC-BY-4.0","generator":"pipeline/build_sydney_town_hall_towers.py","stats":stat}
        if r["parts"]:entry["towerPartId"]=r["parts"][0]
        reg["landmarks"].append(entry)
        photo_refs=[pmap[k] for k in cfg["photos"]]+(extra if uid=="way/173542968" else [])
        refs=r["references"]+[r["osmUrl"]]+cfg["sources"]+[a["descriptionUrl"] for a in photo_refs]
        dims=m["parentFootprintM"];tower=m["towerFootprintM"]
        audit={"officialName":cfg["name"],"officialNameEn":r["name"],"architect":cfg["architect"],"yearCompleted":cfg["year"],
            "architecturalHeightM":r["heightM"],"modelMaximumY":peak,"tallBuildingRank":r["rank"],
            "heightNote":cfg["heightNote"],"floors":f"Canonical CVU reference {r['referenceFloors']} above-ground floors. See height note for independent builder and owner counts.",
            "structuralSystem":cfg["facts"],"realDimensions":f"Actual OSM parent footprint {dims[0]:.2f} × {dims[1]:.2f} m; independent tower footprint {tower[0]:.2f} × {tower[1]:.2f} m. Architectural maximum {r['heightM']} m.",
            "keyFeaturesVerified":cfg["features"],"materialIds":sorted(set(stat["materialSlots"])),"referenceSources":list(dict.fromkeys(refs)),
            "photoReferences":photo_refs,"nightLighting":{"signature":"Office/home occupied-window accents and luminous entrance fixtures; four independent shared viewer modes. No claim of permanent building-specific festival LEDs.",
                "supportedModes":["daily","asian_games","golden_gala","cyber_pulse"]},
            "coordinateAudit":{"osmUid":uid,"towerPartId":r["parts"][0] if r["parts"] else None,"sourceComponentIds":r["parts"],"pivotWGS84":[lon,lat],
                "towerReferenceWGS84":r["referencePoint"],"baseAltM":m["baseAltM"],"groundDatum":DATUM,
                "perimeterGroundM":{"min":m["perimeterGroundM"][0],"max":m["perimeterGroundM"][1]},"bakedYawDeg":m["yaw"],
                "lowestLocalY":bottom,"method":"Median of actual 5 m DTM perimeter sampling; foundation below adjacent ground samples."},
            "heightEvidence":{"rank":r["rank"],"sourceArchitecturalHeightM":r["heightM"],"sourceFloors":r["referenceFloors"],"sourceUrl":r["heightUrl"],"sourceBuildingParts":[{k:v for k,v in parts[x]["properties"].items() if k!="reason"} for x in r["parts"]]},
            "modelMassTiers":m["modelTiers"],
            "modelAssumptions":["Tower and podium geometry use source-specific outlines; shaft dimensions, roof structure and façade spacing are reconstructed from actual source photographs and builder/site descriptions.",
              "Individual glazing apertures, structural piers, shadow reveals and crown features are real 3D geometry using shared material IDs. No photos embedded or redistributed.",
              "For source parent footprints with an independent tall tower part, low LOD shows the documented podium body; complete tower shape is represented by the independently registered LoD3 replacement."]}
        save(OUT/"building"/(slug+".json"),{"architecturalAudit":audit})
        project_overrides={"archetype":"modern_curtain_tower","facadeMaterial":"mat_facade_office_stone","roofMaterial":"mat_concrete_architectural","roofShape":"flat",
            "reference":cfg["photos"][0] if cfg["photos"] else slug,"heightM":cfg["mass"],
            "heightSource":cfg["sources"][0]+(" — lower podium approximate envelope, independently mapped tall tower part is registered." if r["parts"] else " — verified independent tower architectural height, see CVU "+r["heightUrl"])}
        revised[str(n)]=project_overrides
        reviewed["landmarkViews"][slug]=cfg["photos"]
        if cfg["photos"]:reviewed["overrides"][str(n)]=project_overrides
    reviewed["towerHeightOverrides"]=revised
    reviewed["referenceOnlyNonCommonsPhotos"]={"national-mutual-centre":extra}
    reviewed["towerInventory"]=load(RAW/"osm/tall.json")
    reviewed["context"]+=" Independently confirmed completed tall stock (5 assets) includes the 2000 Citigroup, modernist/St Martins, Hilton, National Mutual and precast Brutalist Town Hall House."
    save(OUT/"landmarks/registry.json",reg)
    save(OUT/"building/references/reviewed.json",reviewed)
    q=OUT/"building/references/source-lineage.json";lineage=load(q)
    lineage["completedTallInventory"]=load(RAW/"osm/tall.json")
    lineage["completedTallInventorySHA256"]=hashfile(RAW/"osm/tall.json")
    lineage["towerBuildingPartsSHA256"]=hashfile(RAW/"osm/building-parts.geojson")
    lineage["towerSkylineLimits"]="Low LOD keeps actual mapped commercial podium envelopes for three separate tower parts. Independently registered high detail renders the complete mapped tall tower and podium. Other two tall buildings use canonical source heights."
    save(q,lineage)
if __name__=="__main__":main()
