#!/usr/bin/env python3
"""Assign contextual building styles from the actual OSM land-use polygons.

Run with the OSM/Overture Python environment after the reference scout.
The source outlines are unchanged. GERS IDs remain Overture IDs.
"""
import json
import zipfile
from collections import Counter
from pathlib import Path

import osmium
import shapely
from shapely.geometry import Point

ROOT=Path(__file__).resolve().parents[1]
REGION=ROOT/"asia/china/chongqing/chongqing/banan"
RAW=ROOT/"raw-sources"
REF=REGION/"building/references"

def load(path):
    return json.loads(path.read_text())

def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")

STYLES={
    "residential":{"archetype":"residential_balcony_tower","facadeMaterial":"mat_facade_residential_warm","roofMaterial":"mat_concrete_architectural","roofShape":"parapet_penthouse"},
    "academic":{"archetype":"academic_campus","facadeMaterial":"mat_facade_brick_academic","roofMaterial":"mat_concrete_architectural","roofShape":"cornice_parapet"},
    "commercial":{"archetype":"commercial_mall","facadeMaterial":"mat_facade_office_stone","roofMaterial":"mat_concrete_architectural","roofShape":"stepped_parapet"},
    "civic":{"archetype":"civic_arena_hub","facadeMaterial":"mat_glass_curtain_charcoal","roofMaterial":"mat_concrete_architectural","roofShape":"stepped_parapet"},
}

def category(tags):
    if tags.get("amenity") in ("school","college","kindergarten","hospital"):
        return "academic"
    if tags.get("landuse") in ("commercial","retail") or tags.get("amenity")=="marketplace":
        return "commercial"
    if tags.get("landuse")=="residential":
        return "residential"
    if tags.get("leisure") in ("sports_centre","stadium","sports_hall"):
        return "civic"
    return None

def main():
    manifest=load(REGION/"manifest.json")
    extent=shapely.box(*manifest["bounds"])
    factory=osmium.geom.WKBFactory()
    contexts=[]
    for o in (osmium.FileProcessor(RAW/"chongqing/osm/chongqing.osm.pbf").with_areas()
              .with_filter(osmium.filter.EntityFilter(osmium.osm.AREA))
              .with_filter(osmium.filter.KeyFilter("landuse","amenity","leisure"))):
        style=category(o.tags)
        if style is None:
            continue
        polygon=shapely.from_wkb(factory.create_multipolygon(o))
        if not polygon.intersects(extent):
            continue
        tag_type="way" if o.from_way() else "relation"
        contexts.append({"id":f"{tag_type}/{o.orig_id()}","name":o.tags.get("name",""),"style":style,"geometry":polygon})
    # Reduce ambiguous nested tags by choosing the most local actual parcel.
    contexts.sort(key=lambda x:x["geometry"].area)
    overrides_path=REF/"style-overrides.json"
    payload=load(overrides_path)
    overrides=payload["overrides"]
    counts=Counter()
    with zipfile.ZipFile(RAW/"banan/osm/banan-merged.zip") as archive:
        features=json.loads(archive.read(next(n for n in archive.namelist() if n.endswith("/building.geojson"))))["features"]
    for item in features:
        props=item["properties"]
        fid=str(props.get("osm_id") or props["id"])
        if fid in overrides:
            continue
        center=Point(props["centroidLon"],props["centroidLat"])
        context=next((c for c in contexts if c["geometry"].covers(center)),None)
        if context is None:
            continue
        use=context["style"]
        ref=f"https://www.openstreetmap.org/{context['id']}"
        style=dict(STYLES[use])
        # The aerial project photos show warm neutral concrete tones and
        # recessed balconies; leave local palette diversity to the compiler.
        overrides[fid]={"osmId":fid,"name":"","landUseReference":ref,
                        "landUseName":context["name"],**style,
                        "rationale":"建筑轮廓中心落在实地OSM用途边界内，建筑外观用当地相应原型近似。"}
        counts[use]+=1
    payload["summary"]["totalOverrides"]=len(overrides)
    payload["summary"]["byArchetype"]=dict(Counter(v["archetype"] for v in overrides.values()))
    payload["summary"]["contextualLandUseMatches"]=dict(counts)
    save(overrides_path,payload)
    ledger={"usage":"用途来自地图真实面状要素；仅用于背景风格分类，逐栋外观未测量。主馆建成鸟瞰示住宅浅暖色竖带和深灰屋顶。精模单独核对照片。",
            "osmSnapshot":"2026-12-30T21:21:26Z","osmLicense":"ODbL-1.0",
            "matching":"Building centroid inside smallest typed landuse/amenity polygon",
            "contextMappings":dict(counts),
            "contexts":[{"osmId":c["id"],"name":c["name"],"style":c["style"],
                         "source":f"https://www.openstreetmap.org/{c['id']}"} for c in contexts]}
    save(REF/"landuse-context.json",ledger)
    print("Contextual overrides:",dict(counts))

if __name__=="__main__":
    main()
